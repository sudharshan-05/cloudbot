# Architecture

## 1. Overview

Cloud Chatbot is a **two-tier** web application:

| Tier | Container | Technology | Responsibility |
| --- | --- | --- | --- |
| Application tier | `app` | Python 3.11, Flask, Gunicorn | Serves the web UI, exposes the REST API, calls the AI provider |
| Data tier | `db` | MySQL 8.4 | Stores conversations and messages |

The browser-side UI (HTML/CSS/JavaScript) is served by the application tier,
so the two tiers are the two containers.

```mermaid
flowchart LR
    U[Browser<br/>HTML + CSS + JS] -- "HTTP :80" --> SG{{AWS security group}}
    SG --> APP
    subgraph EC2["EC2 instance (Ubuntu)"]
        subgraph NET["Docker bridge network: chatbot-net"]
            APP["app container<br/>Flask + Gunicorn :5000"] -- "MySQL protocol<br/>host 'db' :3306" --> DB[("db container<br/>MySQL 8.4")]
        end
        DB --- VOL[("volume<br/>mysql-data")]
        J[Jenkins :8080] -- "docker build / compose up" --> APP
    end
    APP -- "HTTPS (API key in header)" --> G[Google Gemini API]
    GH[GitHub] -- "webhook on push" --> J
```

The same picture in plain text:

```
                 Internet
                    │
          ┌─────────▼──────────┐
          │  Security group    │  allows 22 (my IP), 80 (all), 8080 (my IP + GitHub)
          └─────────┬──────────┘
┌───────────────────▼──────────────────────────────────────────┐
│ EC2 instance (Ubuntu 24.04)                                  │
│                                                              │
│   host :80 ──► ┌────────────────── chatbot-net (bridge) ──┐  │
│                │  app  (Flask/Gunicorn :5000)             │  │
│                │    │  DB_HOST=db                         │  │
│                │    ▼                                     │  │
│                │  db   (MySQL :3306, NOT published)       │  │
│                └────────────┬─────────────────────────────┘  │
│                             └── volume: mysql-data           │
│   Jenkins :8080 ── builds images and runs docker compose     │
└──────────────────────────────────────────────────────────────┘
          app ──HTTPS──► generativelanguage.googleapis.com (Gemini)
```

## 2. Request flow: sending a message

```mermaid
sequenceDiagram
    participant B as Browser (script.js)
    participant F as Flask (app.py)
    participant S as storage.py (MySQL)
    participant A as ai_client.py (Gemini / mock)

    B->>F: POST /api/chat {message, conversation_id}
    F->>F: validate input, read session id from signed cookie
    F->>S: get_conversation(session, id)  (ownership check)
    F->>S: get_messages(...)  (last 20 messages = context)
    F->>A: generate(history + new message)
    A-->>F: reply text (or AIError: timeout / rate limit / ...)
    F->>S: save_exchange(...)  (one transaction: both messages)
    F-->>B: {conversation, reply}
    B->>B: marked → DOMPurify → render Markdown
```

Design decisions:

- **Save only after the AI succeeds.** The question and the answer are
  written in one database transaction. If the AI call fails, nothing is
  saved and the browser puts the text back in the input box. This avoids
  half-finished conversations and duplicate messages on retry.
- **A conversation is created by its first message.** *New chat* only clears
  the screen. The conversation row is created when the first answer arrives,
  as in ChatGPT, so no empty conversations pile up.
- **Context window.** The last `MAX_HISTORY_MESSAGES` (default 20) messages
  are sent with each request, so follow-up questions work while request size
  and cost stay bounded.

## 3. Components

| File | Role |
| --- | --- |
| `app.py` | Flask app factory, routes, validation, error handlers, security headers |
| `ai_client.py` | `MockProvider` and `GeminiProvider` with the same `generate(history)` interface; timeout, retry and error mapping |
| `storage.py` | `MySQLStore` (parameterized SQL, transactions) and `MemoryStore` (tests and local runs) with the same interface |
| `templates/index.html` | Page markup |
| `static/style.css` | Layout, light/dark themes (CSS variables), responsive rules |
| `static/script.js` | API calls, chat UI, sidebar, Markdown rendering, copy buttons |
| `static/theme.js` | Applies the saved theme before first paint |
| `static/vendor/` | Local copies of `marked` (Markdown) and `DOMPurify` (HTML sanitizer), so the page needs no CDN |
| `database/init.sql` | Schema, run automatically by MySQL on first start |

Because the provider and the store are passed into `create_app()`, the tests
replace them with fakes. This is called **dependency injection**: the tests need
no database, network or API key.

## 4. REST API

| Method | Path | Description | Success |
| --- | --- | --- | --- |
| GET | `/` | Chat page | 200 |
| GET | `/api/health` | `{status, database, ai_provider, version}`; 503 if MySQL is down | 200 |
| GET | `/api/conversations` | This browser's conversations, newest first | 200 |
| GET | `/api/conversations/<id>` | One conversation with its messages | 200 / 404 |
| DELETE | `/api/conversations/<id>` | Delete a conversation and its messages | 204 / 404 |
| POST | `/api/chat` | `{message, conversation_id?}` → `{conversation, reply}` | 200 |

Errors are always JSON, `{"error": "human readable message"}`, with a
meaningful status code: 400 bad input, 404 not found or not yours, 413 body too
large, 415 not JSON, 422 AI refused, 429 AI rate limit, 502 AI error, 503 database
down, 504 AI timeout.

## 5. Database schema

```
conversations                         messages
─────────────────────────────         ─────────────────────────────────
id          BIGINT PK  ◄──────┐       id               BIGINT PK
session_id  CHAR(36)  (index) └────── conversation_id  BIGINT FK (ON DELETE CASCADE)
title       VARCHAR(255)              role             ENUM('user','assistant')
created_at  DATETIME(3)               content          MEDIUMTEXT
updated_at  DATETIME(3)               created_at       DATETIME(3)
```

- `utf8mb4` stores every Unicode character, including emoji.
- `ON DELETE CASCADE` removes the messages when their conversation is deleted.
- Indexes on `(session_id, updated_at)` and `(conversation_id, id)` match the
  two most frequent queries.

## 6. Session isolation

There are no user accounts. On the first visit Flask gives the browser a
random UUID inside a **signed, HttpOnly cookie**. Because it is signed with
`SECRET_KEY`, the user can't change it, and JavaScript can't read it. Every SQL
statement includes `WHERE session_id = %s`, so asking for another browser's
conversation ID returns 404, the same as a conversation that doesn't exist.

Trade-off: clearing cookies or switching browsers starts a fresh, empty
history. Real user accounts (login) would be the next step.

## 7. Docker networking

- Compose creates the user-defined bridge network `chatbot-net`. Docker's
  embedded DNS resolves the **service name** `db` to the MySQL container's IP,
  which is why `DB_HOST=db` works and no IP address is hard-coded.
- Only the app publishes a port (`APP_PORT:5000`). MySQL has **no `ports:`
  entry**, so it can't be reached from outside the Docker network, let alone
  from the internet.
- `depends_on: condition: service_healthy` starts the app only after MySQL's
  health check (`mysqladmin ping`) passes.
- The named volume `mysql-data` keeps the data outside the container's
  writable layer, so it survives restarts, rebuilds and `docker compose down`.

## 8. Security controls

| Threat | Control |
| --- | --- |
| API key leakage | The key lives only in server-side env vars, is sent in a request header (never in a URL), and never reaches the browser. `.env` is in `.gitignore` and `.dockerignore`. In Jenkins it is a *Secret file* credential. |
| SQL injection | Every query uses `%s` placeholders, never string formatting. |
| XSS through AI output | Raw HTML in Markdown is escaped (marked renderer), then DOMPurify sanitizes the output. User messages are inserted with `textContent`. |
| XSS (defence in depth) | Content-Security-Policy `script-src 'self'`: no inline or third-party scripts can run. |
| Clickjacking | `X-Frame-Options: DENY` and `frame-ancestors 'none'`. |
| CSRF | SameSite=Lax cookie, and the API only accepts `application/json` bodies (cross-site forms can't send JSON). |
| Reading other users' chats | Session-scoped queries (section 6). |
| Oversized requests | 4,000-character message limit and a 64 KB request body limit. |
| Database exposure | Not published to the host. The app uses a non-root MySQL user. |
| Container breakout impact | The app runs as an unprivileged user (UID 10001) in a slim image. |
| Server access | SSH key only, port 22 limited to your IP, Jenkins port limited to your IP and GitHub. |

Known limitations: plain HTTP (add TLS with a domain), no login, no
per-user rate limiting, and Jenkins with Docker access is equivalent to root
on the host.

## 9. CI/CD pipeline

```mermaid
flowchart LR
    P[git push] --> W[GitHub webhook] --> C[Checkout]
    C --> B[Build image<br/>tag = build number]
    B --> T[Run tests<br/>Dockerfile 'test' stage]
    T -->|pass| D[Deploy<br/>docker compose up]
    T -->|fail| X[Stop: old version keeps running]
    D --> H{Health check<br/>/api/health reports new version?}
    H -->|yes| OK[Success]
    H -->|no| R[Rollback to :previous image]
```

Each build is tagged with its Jenkins build number. Before deploying, the
running image is tagged `:previous`. If the health check never reports the new
version, the pipeline redeploys `:previous`.
