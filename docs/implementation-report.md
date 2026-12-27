# Implementation Report

**Project:** AI-Powered Two-Tier Chatbot with Automated CI/CD Deployment using Docker, Jenkins and AWS EC2
**Date:** December 2026

> Sections marked **[to complete]** depend on your own AWS and Jenkins run.
> Fill them in with your screenshots and observations after you deploy.

## 1. Abstract

This project builds a ChatGPT-style web chatbot and the cloud infrastructure
to run it. A Flask backend sends each user message, with recent conversation
history, to the Google Gemini API and stores the exchange in MySQL. The
application and the database run as separate Docker containers on a private
bridge network, orchestrated with Docker Compose. They are deployed on an AWS
EC2 Ubuntu server. A Jenkins pipeline, triggered by a GitHub webhook, builds,
tests, deploys and health-checks every change, and rolls back automatically
when a deployment fails.

## 2. Objectives

1. Build a working, secure, responsive AI chatbot with persistent history.
2. Learn containerization: images, layers, multi-stage builds, networks, volumes.
3. Deploy to a public cloud server and understand its networking and security.
4. Automate build → test → deploy → verify with a CI/CD pipeline.
5. Keep the project usable without paid services (mock AI mode, Gemini free tier).

## 3. Technology stack

| Layer | Technology | Reason for choice |
| --- | --- | --- |
| Frontend | HTML, CSS, vanilla JavaScript | No build step; fundamentals stay visible |
| Markdown | marked + DOMPurify (vendored) | Standard parser plus a well-tested sanitizer |
| Backend | Python 3.11, Flask 3.1, Gunicorn | Small, readable, production server available |
| AI | Google Gemini REST API | Free tier without a credit card |
| Database | MySQL 8.4 LTS, PyMySQL | Relational history with foreign keys; pure-Python driver |
| Containers | Docker, Docker Compose | Same environment on laptop and server |
| Cloud | AWS EC2, Ubuntu 24.04 LTS | Industry-standard IaaS |
| CI/CD | Jenkins (declarative pipeline), GitHub webhook | Widely used, self-hosted, free |
| Testing | pytest | Simple, expressive Python testing |

## 4. System design

See [architecture.md](architecture.md) for the diagrams, REST API, database
schema, networking and security controls. Summary:

- **Two tiers:** `app` (Flask/Gunicorn) and `db` (MySQL) on network `chatbot-net`.
- **Only the app is exposed**, on host port 80 (EC2) or 5000 (local). MySQL has
  no published port.
- **Session isolation** through a signed cookie holding a random UUID.
  Every query filters by it.
- **Pluggable AI provider and storage**, injected into the Flask app factory,
  which keeps the code testable.

## 5. Implementation by phase

### Phase 1: Environment setup
Verified Python 3.11.9, Git 2.54.0, Docker 29.5.3 and Docker Compose 5.1.4.
Docker Engine was confirmed by running the `hello-world` container. Created a
virtual environment (`.venv`), installed the dependencies and pinned exact
versions in `requirements.txt` (runtime) and `requirements-dev.txt` (adds pytest).

### Phase 2: Frontend
Built a single-page interface: a sidebar (new chat, history list with delete
buttons, theme toggle, provider badge), a main chat area (welcome screen with
suggestion cards, user bubbles, assistant messages with avatars) and an
auto-growing composer (Enter sends, Shift+Enter adds a new line). The themes use CSS
custom properties. Below 768 px the sidebar becomes an off-canvas drawer.
Assistant messages are rendered as Markdown with code-block headers and copy
buttons. The copy button falls back to `execCommand` on plain HTTP, where the
Clipboard API is unavailable.

### Phase 3: Backend
Flask application factory (`create_app`) with these endpoints: health, list,
get, delete conversations, and chat. Input validation covers the JSON content
type, non-empty string, 4,000-character limit and positive integer IDs. All
errors return JSON with an appropriate status code. Mock mode returns
Markdown that exercises code blocks, tables and context.

### Phase 4: AI integration (Gemini)
`GeminiProvider` calls `models/{model}:generateContent` with a system
instruction and the conversation history (assistant turns are mapped to the
`model` role). The API key is sent in the `x-goog-api-key` header. It uses a
30-second timeout and retries 429/500/503 responses with exponential backoff
(1 s, 2 s). Rate limits, timeouts, invalid keys, unknown models and blocked
prompts each produce a clear user-facing message. The key exists only in
server-side environment variables.

### Phase 5: MySQL integration
Tables `conversations` and `messages` (InnoDB, utf8mb4, foreign key with
`ON DELETE CASCADE`, covering indexes). Each user/assistant exchange is saved
in **one transaction**, and only after the AI succeeds. All SQL uses
parameterized `%s` placeholders.

### Phase 6: Docker
Multi-stage `Dockerfile` on `python:3.11-slim`:
`base` (dependencies first for layer caching, then code) → `test` (adds pytest
and tests) → `runtime` (non-root user, `HEALTHCHECK`, Gunicorn with gthread
workers). Runtime image size: **229 MB**.

Key concepts:

- An **image** is a read-only stack of **layers**, one per instruction.
- A **container** is a running instance of an image with a thin writable layer.
- **Port mapping** `host:container` (for example `80:5000`) forwards host
  traffic into the container.

### Phase 7: Docker Compose and networking
`compose.yaml` defines `db` (MySQL 8.4, named volume, init script, health
check) and `app` (built image, `depends_on: service_healthy`, environment
from `.env`). Both are on the bridge network `chatbot-net`, and the app reaches
MySQL by the service name `db`. A fixed project name (`cloud-chatbot`) lets
the manual deployment and Jenkins manage the same stack.

### Phase 8: Git and GitHub
`.gitignore` excludes `.env`, keys and the virtual environment.
`.dockerignore` also keeps `.git`, docs and secrets out of the build context.
The work is committed in small logical commits (see `git log`).

### Phase 9: AWS EC2 deployment **[to complete]**
Follow [deployment.md](deployment.md). Record: region, instance type,
security group rules, public URL and screenshots of the running app.

### Phase 10: Jenkins CI/CD **[to complete]**
`Jenkinsfile` stages: Checkout → Build image → Run tests → Deploy → Verify
health. The production `.env` is injected from a *Secret file* credential.
Images are tagged by build number. A failed deploy or health check redeploys
the `:previous` image (`post { failure }`). Record: pipeline screenshots, a
webhook-triggered build, and one intentionally failing build.

## 6. Testing

### 6.1 Automated tests (pytest)
**38 tests, all passing**, both locally (Windows, ~2 s) and inside the Docker
`test` stage. They cover:

| Area | Examples |
| --- | --- |
| Pages and health | index renders and sets a cookie; health 200; health 503 when the DB is down; JSON 404 |
| Chat flow | new conversation created; follow-up receives the full context; context window trimmed and starts with a user turn |
| CRUD | list, get with messages, delete, second delete returns 404 |
| Isolation | a second browser can't list, read, post to or delete the first browser's conversation |
| Validation | empty, whitespace, non-string, too long, bad `conversation_id` types, non-object JSON, non-JSON body (415) |
| AI failures | 429, 502, 504 are passed through and nothing is saved |
| Gemini client | payload roles, key not in URL, retry then success, rate limit after retries, timeout, invalid key, blocked prompt, thought parts ignored |
| Security | CSP, nosniff and frame headers present; HTML in messages stored as text |

### 6.2 Integration tests (Docker Compose, real MySQL)
Performed on the local Docker Desktop stack:

| Check | Result |
| --- | --- |
| Both containers report `healthy`; MySQL shows no host port | ✅ |
| `/api/health` → `{"status":"ok","database":"up"}` | ✅ |
| Chat creates a conversation; follow-up shows the previous message in context | ✅ |
| `docker compose restart`: all 4 messages still present | ✅ |
| Second cookie jar: empty list, 404 on the first browser's conversation | ✅ |
| DELETE → 204; row counts in MySQL fall to 0 (cascade works) | ✅ |
| Container runs as `uid=10001(appuser)` | ✅ |

### 6.3 Browser tests (headless Microsoft Edge)
Desktop and mobile (390 px) layouts, light and dark themes, the theme kept after
reload, the loading animation, code-block rendering, a sidebar update after
sending, delete through the UI, and **zero console errors**. An XSS payload
(`<img src=x onerror=alert(1)>`) appeared as literal text and was not
executed. The strict CSP even blocked the test tool's own injected `eval`,
which confirms the policy is enforced.

### 6.4 Pipeline dry run
The Jenkinsfile's deploy, health-verification and rollback shell steps were run
locally against Docker Desktop: build 7 was deployed and verified by its
version number, then rolled back to `:previous` and confirmed healthy.

## 7. Challenges and solutions

| Challenge | Solution |
| --- | --- |
| Testing without MySQL or an API key | Dependency injection: `MemoryStore` and fake providers in tests |
| AI call fails after the user message was saved, leaving duplicates on retry | Call the AI first; save both messages in one transaction afterwards |
| MySQL reports "healthy" during first-time initialization | The health check pings via TCP `127.0.0.1`, which only answers once the real server is up |
| MySQL 8.4 default auth (`caching_sha2_password`) with PyMySQL | Added the `cryptography` package |
| Jenkins runs from a different folder than the manual deploy | Fixed Compose project name `cloud-chatbot` |
| Rendering untrusted AI output safely | Escape raw HTML, DOMPurify, strict CSP |
| Clipboard API unavailable on plain HTTP | `execCommand('copy')` fallback |
| Jenkins plus MySQL on a small instance | ≥ 2 GB instance plus 2 GB swap |

## 8. Future work

- HTTPS with a domain (Caddy or Nginx plus Let's Encrypt) and `COOKIE_SECURE=true`
- User accounts (login) instead of anonymous sessions
- Streaming responses (server-sent events) for word-by-word output
- Per-IP rate limiting
- Push images to a registry (Amazon ECR) and deploy by digest
- Managed database (Amazon RDS) and infrastructure as code (Terraform)
- Monitoring with CloudWatch, plus automated database backups to S3

## 9. Conclusion

The project shows a full path from code to cloud: a secure, tested two-tier
application, containerized and connected over a private Docker network, made
reproducible with Compose, deployed on EC2, and delivered automatically through
a Jenkins pipeline with tests, health verification and rollback.
