# Implementation Report

**Project:** AI-Powered Two-Tier Chatbot with Automated CI/CD Deployment using Docker, Jenkins and AWS EC2
**Report date:** 27 December 2026
**Status key:** ✅ done and verified · 🧪 implemented, tested locally only · 🧑 needs your manual action · ⏳ not yet tested

> **Honesty note.** Everything marked ✅ was actually run and checked on the
> development laptop (Windows 11, Docker Desktop). **Nothing has been deployed
> to AWS and no Jenkins server has run this pipeline yet.** The Gemini
> integration has been tested with mocked responses and one real request with
> a deliberately invalid key; no real answer has been generated yet. Those
> steps are yours (section 11).

---

## 1. Project summary

A ChatGPT-style web chatbot. Users type questions in a browser. A Python Flask
backend sends each question, with recent conversation history, to Google
Gemini (or a built-in mock that needs no API key), stores the question and
answer in MySQL, and returns the answer. The answer is shown as safely rendered
Markdown.

The purpose is to learn Cloud and DevOps hands-on. The application is split
into two tiers (app and database), each in its own Docker container on a
private Docker network. Docker Compose orchestrates them, they are designed to
run on AWS EC2, and a Jenkins pipeline builds, tests, deploys, health-checks and
rolls back automatically.

---

## 2. Work completed

| Area | What was done | Status |
| --- | --- | --- |
| Environment | Verified Python 3.11.9, Git 2.54.0, Docker 29.5.3, Compose 5.1.4; Docker Engine verified with `hello-world`; venv created; dependencies pinned | ✅ |
| Frontend | Chat UI with sidebar history, new chat, delete, dark/light mode, responsive mobile drawer, loading animation, copy buttons, Markdown and code blocks, sanitization | ✅ |
| Backend | Flask REST API, validation, JSON errors, health endpoint, security headers, signed session cookie, Gunicorn | ✅ |
| AI | Mock provider; Gemini provider with timeout, retry/backoff, rate-limit/key/model/blocked handling; key kept server-side | 🧪 mocked and fake-key tests only; real key 🧑 |
| Database | Schema with FK cascade and indexes; parameterized CRUD; transactions; per-session isolation | ✅ |
| Docker | Multi-stage Dockerfile (test and runtime), non-root, HEALTHCHECK, 229 MB image | ✅ |
| Compose and networking | Two services, bridge network, service-name DNS, persistent volume, DB health check, MySQL not published, app bound to 127.0.0.1 by default | ✅ |
| Git | Repository initialised, ignore files, small conventional commits | ✅ (pushing to GitHub 🧑) |
| AWS EC2 | Complete step-by-step guide with costs, budget alert, cleanup | Guide written; deployment 🧑 |
| Jenkins | Declarative Jenkinsfile (5 stages, credentials, rollback, cleanup); shell steps dry-run locally | 🧪 shell steps only; real Jenkins 🧑 |
| Testing | 38 unit, 10 MySQL integration, 12-check smoke test, 5 browser tests, networking, persistence, failure, security scans | ✅ |
| Documentation | README, architecture, deployment guide, learning guide, this report | ✅ |

---

## 3. Files created and modified

| File | Purpose | Important functionality |
| --- | --- | --- |
| `app.py` | Flask backend | `create_app()` factory; routes `/`, `/api/health`, `/api/conversations[/<id>]`, `/api/chat`; validation; session id cookie; JSON error handlers; CSP and other security headers; context window |
| `ai_client.py` | AI providers | `MockProvider`; `GeminiProvider` (REST call, key in header, 30 s timeout, retry 429/500/503 with backoff, error mapping, skips "thought" parts); `AIError` |
| `storage.py` | Database layer | `MySQLStore` (parameterized SQL, transactions, `session_id` filter on every query, `StorageError`); `MemoryStore` for tests and local runs |
| `database/init.sql` | Schema | `conversations` and `messages`, utf8mb4, FK `ON DELETE CASCADE`, indexes |
| `templates/index.html` | Page markup | Sidebar, chat area, welcome suggestions, composer; loads only local scripts |
| `static/style.css` | Styling | CSS-variable themes, responsive layout, code blocks, typing animation, reduced-motion support |
| `static/script.js` | Frontend logic | `fetch` API helper with timeout; Markdown → escape raw HTML → DOMPurify; code-block headers; clipboard fallback; conversation list and open/delete; stale-response guard; theme; mobile drawer |
| `static/theme.js` | Theme loader | Applies the saved or system theme before first paint |
| `static/vendor/marked.umd.js` | Library | marked 18.4.4 (Markdown parser), stored locally |
| `static/vendor/purify.min.js` | Library | DOMPurify 3.5.2 (HTML sanitizer), stored locally |
| `requirements.txt` | Runtime dependencies | Flask, Gunicorn, PyMySQL, cryptography, requests, python-dotenv (pinned) |
| `requirements-dev.txt` | Dev dependencies | Runtime plus pytest |
| `pytest.ini` | Test config | Test path, import path |
| `tests/test_app.py` | Unit/API tests (38) | Health, pages, chat, context, CRUD, isolation, validation, AI failures, Gemini client, headers |
| `tests/test_mysql_integration.py` | DB integration tests (10) | Real MySQL: connectivity, schema, round trip, SQL-injection text, ordering, limit, isolation, cascade, bad password, bad host |
| `tests/e2e/test_ui.py` | Browser tests (5) | Loading then reply, XSS not executed, reload and theme persistence, new chat and delete, mobile drawer, zero console errors |
| `scripts/smoke_test.py` | Deployed-system check | 12 checks using only the standard library; usable on EC2; `--skip-chat` saves AI quota |
| `Dockerfile` | Image build | `base` → `test` → `runtime`; layer caching; non-root user; HEALTHCHECK; Gunicorn gthread |
| `.dockerignore` | Build context filter | Excludes `.env`, keys, `.git`, `.venv`, docs |
| `compose.yaml` | Orchestration | `db` + `app`, `chatbot-net` bridge, `mysql-data` volume, health checks, `depends_on: service_healthy`, `APP_BIND`/`APP_PORT`, fixed project name |
| `Jenkinsfile` | CI/CD | Checkout, Build, Test, Deploy (secret-file credential), Verify (version-aware health), rollback, cleanup |
| `.env.example` | Config template | Every setting with comments; no real secrets |
| `.gitignore` | Git filter | `.env`, keys, venv, caches |
| `README.md` | Entry point | Features, structure, quick start, tests, Git push |
| `docs/architecture.md` | Design | Diagrams, API, schema, networking, security controls |
| `docs/deployment.md` | Operations | EC2, SSH, Docker, Jenkins, webhook, costs, cleanup, troubleshooting |
| `docs/learning-guide.md` | Teaching | Phase-by-phase what, why, how, commands, errors, real world, analogies |
| `docs/implementation-report.md` | This report | |

Additional files beyond the original plan, and why: `ai_client.py` and
`storage.py` (separation of concerns, testability); `requirements-dev.txt`
(keeps pytest out of production); `pytest.ini`; `static/theme.js` (CSP forbids
inline scripts); `static/vendor/` (no CDN, strict CSP);
`tests/test_mysql_integration.py`, `tests/e2e/test_ui.py` and
`scripts/smoke_test.py` (Phase 11 test layers); `docs/learning-guide.md`
(teaching requirements).

---

## 4. Commands executed

| Command | Purpose | Result |
| --- | --- | --- |
| `python --version`, `git --version`, `docker --version`, `docker compose version` | Verify tools | 3.11.9, 2.54.0, 29.5.3, v5.1.4 |
| `docker run --rm hello-world` | Verify Docker Engine end to end | "Hello from Docker!" |
| `python -m venv .venv`; `pip install flask gunicorn pymysql requests python-dotenv pytest cryptography` | Isolated environment and dependencies | Installed; versions pinned into requirements files |
| `curl https://registry.npmjs.org/<pkg>/latest`; `curl -o ... cdn.jsdelivr.net/...` | Find and store the latest marked and DOMPurify | marked 18.4.4, DOMPurify 3.5.2 saved to `static/vendor/` |
| `python -m pytest` | Unit tests | 38 passed (11 integration/e2e skipped by design) |
| `docker compose config --quiet` | Validate compose.yaml | OK |
| `docker compose up -d --build` | Build and start both tiers | Both containers `healthy` |
| `curl -i http://localhost:5000/api/health` | Health and headers | 200, `{"database":"up","status":"ok"}`, `Server: gunicorn`, CSP present |
| curl chat → follow-up → `docker compose restart` → read | Context and persistence | 4 messages survived restart |
| Second cookie jar → GET other browser's conversation | Isolation | `[]` and 404 |
| `mysql ... SELECT COUNT(*)` after DELETE | Cascade | 0 conversations, 0 messages |
| `docker build --target test` + `docker run` | Tests as Jenkins runs them | 38 passed |
| `docker run --entrypoint id cloud-chatbot-app` | Non-root check | `uid=10001(appuser)` |
| Playwright (headless Edge) script | UI check, light/dark/mobile | Works; 0 console errors after fixes |
| Jenkinsfile deploy/verify/rollback shell, run by hand | Pipeline logic dry run | Build 7 live, verified, rolled back to `:previous`, healthy |
| `git init -b main`; 7 × `git commit` | Version control | Clean tree, no secrets tracked |
| `docker network inspect`; `gethostbyname('db')`; TCP to `db:3306`; host → 3306; outside container → `db` | Docker networking | Both on `chatbot-net`; `db → 172.19.0.2`; connect OK; host refused; outside can't resolve |
| `docker run --network cloud-chatbot_chatbot-net --env-file .env -e MYSQL_TEST_HOST=db ... pytest tests/test_mysql_integration.py` | DB integration | 10 passed |
| `python scripts/smoke_test.py http://localhost:5000` | End-to-end smoke | 12/12 passed |
| `docker compose down` → `up -d --wait` → GET conversation | Persistence when containers are destroyed | Conversation still present |
| `docker compose stop db` → health/API → `start db` | Failure and recovery | 503 JSON errors, then automatic recovery to 200 |
| App with `AI_PROVIDER=gemini` and an empty key, then a fake key (one real request to Google) | AI failure handling | Startup error "GEMINI_API_KEY must be set"; fake key → 502 "rejected the API key" |
| `pytest tests/e2e` (Playwright, Edge) ×3 | Browser tests | 5 passed, three runs in a row (after a test fix) |
| `ls /app` in the runtime image | No secrets or tests in image | Only app code, static files, templates |
| `pip-audit -r requirements.txt` | Dependency vulnerabilities | No known vulnerabilities found |

---

## 5. Technologies used

| Technology | Why selected | Role in the project |
| --- | --- | --- |
| HTML/CSS/JavaScript | Fundamentals, no build step | User interface |
| marked + DOMPurify | Standard Markdown parser plus a trusted sanitizer | Safe rendering of AI output |
| Python 3.11 + Flask | Readable, minimal, widely used | REST API and page serving |
| Gunicorn | Production WSGI server (Flask's server is dev-only) | Runs 2 processes × 4 threads in the container |
| Google Gemini API | Free tier, no card required | Generates answers |
| requests | Simple HTTP client with timeouts | Calls Gemini REST |
| MySQL 8.4 LTS | Relational, FK cascades, industry standard | Stores conversations and messages |
| PyMySQL (+ cryptography) | Pure-Python driver; cryptography needed for MySQL 8 default auth | DB connections |
| python-dotenv | Loads `.env` for local runs | Environment-based configuration |
| Docker | Same environment everywhere | Packages each tier |
| Docker Compose | Declarative multi-container setup | Network, volume, health checks, start order |
| Git + GitHub | Version control and collaboration | Source of truth; webhook triggers CI |
| Jenkins | Free, self-hosted, industry-standard CI/CD | Build, test, deploy, verify, roll back |
| AWS EC2 (Ubuntu 24.04) | Core IaaS service; teaches the fundamentals | Hosts Docker and Jenkins |
| pytest, Playwright, pip-audit | Standard testing and security tools | Unit, integration, browser tests, dependency scan |

---

## 6. Application architecture

```
                                 ┌──────────────────────────┐
     Developer ──git push──────► │         GitHub           │
                                 │  repository + webhook    │
                                 └────────────┬─────────────┘
                                              │ HTTP POST /github-webhook/ (:8080)
  ┌───────────────────────────────────────────▼──────────────────────────────────────┐
  │ AWS EC2 instance (Ubuntu 24.04) ── protected by a Security Group:                │
  │                                     22 (my IP), 80 (all), 8080 (my IP + GitHub)  │
  │                                                                                  │
  │  ┌──────────────┐  docker build / test / compose up                              │
  │  │   Jenkins    │───────────────────────────────┐                                │
  │  │   (:8080)    │  .env from credentials store  │                                │
  │  └──────────────┘                               ▼                                │
  │            ┌──────────── Docker bridge network "chatbot-net" ─────────────┐      │
  │  host :80 ─┼─► ┌────────────────────────────┐    SQL     ┌──────────────┐  │      │
  │            │   │ app container               │──────────►│ db container │  │      │
  │            │   │ Flask + Gunicorn :5000      │  host "db" │ MySQL 8.4    │  │      │
  │            │   │ serves HTML/CSS/JS + /api/* │   :3306    │ (no host port)│ │      │
  │            │   └─────────────┬──────────────┘            └──────┬───────┘  │      │
  │            └─────────────────┼──────────────────────────────────┼──────────┘      │
  │                              │                           volume mysql-data        │
  └──────────────────────────────┼────────────────────────────────────────────────────┘
          ▲                      │ HTTPS + x-goog-api-key header
          │ HTTP :80             ▼
   ┌──────┴───────┐     ┌──────────────────────┐
   │ User browser │     │ Google Gemini API    │
   │ (frontend)   │     └──────────────────────┘
   └──────────────┘
```

Detailed Mermaid diagrams: [architecture.md](architecture.md).

---

## 7. Complete application workflow (one message)

1. **Typing:** the user types and presses Enter. `script.js` adds the user
   bubble (as plain text), clears the box and shows the bouncing-dots
   animation.
2. **Request:** `fetch("POST /api/chat", {message, conversation_id})` with the
   signed session cookie attached automatically.
3. **Network path:** on EC2 the browser reaches public IP:80. The security group
   allows it, Docker maps host :80 to the app container's :5000, and Gunicorn
   gives the request to a Flask thread.
4. **Validation:** JSON content type, non-empty string, ≤ 4,000 characters,
   valid `conversation_id`. Bad input returns 400/415 and stops here.
5. **Identity:** Flask checks the cookie signature and reads `sid` (or creates
   a new UUID for a first-time visitor).
6. **Context:** for an existing conversation, the app checks it belongs to
   `sid` (otherwise 404), then loads the last 20 messages from MySQL over
   `chatbot-net` using the hostname `db`.
7. **AI call:** history plus the new message go to Gemini (or the mock). There's
   a 30 s timeout, and 429/5xx get up to 2 retries. On failure, a friendly
   error is returned with status 429/502/504, **nothing is saved**, and the
   browser restores the typed text.
8. **Save:** one MySQL transaction creates the conversation if it's new (title
   = first message), inserts the user and assistant messages, and updates
   `updated_at`.
9. **Response:** `{conversation, reply}` comes back as JSON with security headers.
10. **Display:** the typing dots are removed. The reply is parsed by marked
    (raw HTML escaped), cleaned by DOMPurify and inserted, code blocks get
    language labels and copy buttons, the URL becomes `#/c/<id>`, and the
    sidebar list is refreshed.

---

## 8. Complete CI/CD workflow

1. A developer commits and runs `git push origin main`.
2. GitHub sends a webhook POST to `http://<EC2-IP>:8080/github-webhook/`.
3. Jenkins starts the `cloud-chatbot` job (one at a time:
   `disableConcurrentBuilds`).
4. **Checkout:** it clones the pushed commit and reads the `Jenkinsfile`.
5. **Build image:** `docker build --target runtime -t cloud-chatbot-app:<BUILD_NUMBER> .`
6. **Run tests:** it builds the `test` stage and runs pytest in a throwaway
   container. **Any failure stops the pipeline, and production is untouched.**
7. **Deploy:** the secret file `cloud-chatbot-env` is copied to `.env`
   (chmod 600). The current `:latest` is tagged `:previous` and the new build
   becomes `:latest`. Then `docker compose up -d --no-build` recreates only the
   app container. MySQL and its volume are untouched.
8. **Verify health:** it polls `/api/health` up to 20 × 5 s until the response
   shows `"version":"<BUILD_NUMBER>"`.
9. **Success:** the console prints `Build N is live and healthy.`
10. **Failure in Deploy/Verify:** `post { failure }` re-tags `:previous` as
    `:latest` and restarts it (rollback).
11. **Always (cleanup):** it deletes `.env`, removes the test image, and keeps
    only the newest 3 numbered images.

---

## 9. Testing results

| # | Test case | Expected | Actual | Status |
| --- | --- | --- | --- | --- |
| 1 | Docker Engine `hello-world` | Hello message | Hello message | ✅ Pass |
| 2 | Unit/API suite (`tests/test_app.py`) | All pass | 38 passed (local and in the Docker test stage) | ✅ Pass |
| 3 | Health endpoint, DB up | 200, `database: up` | 200, `database: up` | ✅ Pass |
| 4 | Health endpoint, DB stopped | 503, `database: down` | 503, `degraded/down` | ✅ Pass |
| 5 | API while DB stopped | JSON 503, no crash | `{"error":"The database is unavailable..."}` 503 | ✅ Pass |
| 6 | Recovery after DB restarts | Returns to 200 without restarting the app | 200 | ✅ Pass |
| 7 | Docker HEALTHCHECK | Both containers healthy | `(healthy)` | ✅ Pass |
| 8 | New conversation via chat | 200, conversation created | 200 | ✅ Pass |
| 9 | Follow-up gets context | Previous message reaches AI | Mock quoted previous message; unit test checks exact history | ✅ Pass |
| 10 | Context window trimmed, starts with user | Last N, user first | As expected | ✅ Pass |
| 11 | List, view, delete conversations | 200/200/204, then 404 | As expected | ✅ Pass |
| 12 | Session isolation (API, 2 browsers) | Other browser gets `[]` and 404 | As expected | ✅ Pass |
| 13 | Session isolation (SQL level) | Other session can't read, delete or append | As expected | ✅ Pass |
| 14 | Invalid input: empty, whitespace, non-string, > 4000, bad id types, non-object | 400 | 400 | ✅ Pass |
| 15 | Non-JSON body | 415 | 415 | ✅ Pass |
| 16 | Unknown conversation | 404 | 404 | ✅ Pass |
| 17 | Unknown route | JSON 404 | JSON 404 | ✅ Pass |
| 18 | AI failures 429/502/504 (mocked) | Same status, nothing saved | As expected | ✅ Pass |
| 19 | Gemini client: payload roles, key in header not URL | Correct | Correct | ✅ Pass |
| 20 | Gemini client: retry 503 → success; 429 × 3 → AIError 429 | Correct | Correct | ✅ Pass |
| 21 | Gemini client: timeout / blocked prompt / thought parts | 504 / 422 / ignored | As expected | ✅ Pass |
| 22 | Gemini missing key at startup | Clear error | "GEMINI_API_KEY must be set..." | ✅ Pass |
| 23 | Gemini real API with fake key | 502 "rejected the API key" | As expected | ✅ Pass |
| 24 | **Gemini real API with valid key** | Real answer | — | ⏳ Not tested (needs your key) |
| 25 | MySQL integration suite | All pass | 10 passed | ✅ Pass |
| 26 | SQL-injection-like text | Stored as text; tables intact | As expected | ✅ Pass |
| 27 | Unicode / emoji / Hindi text | Round trip unchanged | As expected | ✅ Pass |
| 28 | Cascade delete | Messages removed | 0 rows | ✅ Pass |
| 29 | Wrong DB password / unknown host | StorageError | StorageError | ✅ Pass |
| 30 | Docker DNS: app resolves `db` | IP on chatbot-net | 172.19.0.2 | ✅ Pass |
| 31 | App → db TCP 3306 | Connects | Connects | ✅ Pass |
| 32 | Host → MySQL 3306 | Refused | Refused | ✅ Pass |
| 33 | Container outside network → `db` | Can't resolve | Can't resolve | ✅ Pass |
| 34 | App port bound to 127.0.0.1 locally | Not on LAN | `127.0.0.1:5000->5000` | ✅ Pass |
| 35 | Persistence: `restart` | Data kept | Kept | ✅ Pass |
| 36 | Persistence: `down` + `up` | Data kept | Kept | ✅ Pass |
| 37 | Smoke test (12 checks) | 0 failed | 12/12 | ✅ Pass |
| 38 | Browser: loading animation → reply with code block | Visible | Visible | ✅ Pass |
| 39 | Browser: `<img onerror>` payload | Shown as text, not executed | As expected | ✅ Pass |
| 40 | Browser: reload keeps chat; theme persists | Yes | Yes | ✅ Pass |
| 41 | Browser: new chat and delete via UI | Works | Works | ✅ Pass |
| 42 | Browser: mobile drawer open/close | Works | Works | ✅ Pass |
| 43 | Browser console errors | None | None | ✅ Pass |
| 44 | CSP blocks eval/inline script | Blocked | Blocked (it even blocked Playwright's injected eval) | ✅ Pass |
| 45 | Runtime image runs as non-root | uid ≠ 0 | uid 10001 | ✅ Pass |
| 46 | No secrets/tests in image | Only app files | Only app files | ✅ Pass |
| 47 | No secrets tracked by Git | None | None | ✅ Pass |
| 48 | Dependency vulnerability scan | None known | None known | ✅ Pass |
| 49 | Pipeline deploy/verify/rollback shell (dry run) | Works | Works | 🧪 Pass (locally) |
| 50 | Real Jenkins pipeline run | 5 stages green | — | ⏳ Not tested (needs EC2 + Jenkins) |
| 51 | GitHub webhook triggers build | Build starts on push | — | ⏳ Not tested |
| 52 | App reachable at `http://<EC2-IP>` | Chat page | — | ⏳ Not tested |

---

## 10. Errors encountered and how they were resolved

| # | Error / issue | Cause | Resolution |
| --- | --- | --- | --- |
| 1 | `EvalError ... violates Content Security Policy` in the UI test tool | Playwright's `wait_for_function` evaluates a string, and our CSP forbids `eval` | Switched to selector-based waits. This confirmed the CSP is enforced. |
| 2 | Browser console showed `404 /x` during the XSS test | marked passed raw HTML through; DOMPurify removed `onerror` but kept `<img src=x>` | Configured marked to escape raw HTML, so HTML now shows as text. DOMPurify stays as the second layer. |
| 3 | App port published on `0.0.0.0:5000` | Docker's default publishes on all interfaces, so the LAN could reach it | Added `APP_BIND` (default `127.0.0.1`; `0.0.0.0` only on EC2 and in the Jenkinsfile) |
| 4 | `ls: cannot access 'C:/Program Files/Git/app'` | Git Bash converts `/app` arguments into Windows paths | `MSYS_NO_PATHCONV=1` for that command |
| 5 | E2E test: `assert 0 == 1` on the sidebar count | Race condition: the sidebar refreshes a moment after the reply | Wait for the element; then stable 3/3 runs (not an app bug) |
| 6 | (Prevented) MySQL 8.4 auth error with PyMySQL | The default `caching_sha2_password` needs RSA support | Added `cryptography` to requirements |
| 7 | (Prevented) MySQL reported "healthy" during first-time init | The init server listens on a socket only | The health check pings over TCP `127.0.0.1` |
| 8 | (Prevented) Jenkins and the manual deploy creating two stacks | Compose names projects after the folder | Fixed `name: cloud-chatbot` in compose.yaml |

---

## 11. Project status

### Completed (and verified locally)
Everything in section 2 marked ✅: the application, Docker images, Compose
stack, networking, persistence, all four test layers, security checks, Git
repository and documentation.

### Pending
- A real Gemini conversation with a valid key (test 24).
- EC2 deployment (test 52) and the real Jenkins pipeline and webhook (tests 50–51).
- Pushing the repository to GitHub.

### Requires your manual configuration
1. **Gemini key:** create it at <https://aistudio.google.com/apikey>, put it in
   `.env` (`AI_PROVIDER=gemini`, `GEMINI_API_KEY=...`), run
   `docker compose up -d`, and send a message.
2. **Git email:** your global Git email is `t.r.sudharshan05@gmail.con`
   (`.con`). Fix it with `git config --global user.email ...@gmail.com` so
   commits link to your GitHub account.
3. **GitHub:** create an empty repo and push (README → *Git and GitHub*).
4. **AWS:** budget alert, EC2 launch, security group, SSH, Docker, `.env` with
   `APP_PORT=80` and `APP_BIND=0.0.0.0` (deployment.md §2–6).
5. **Jenkins:** install it, create the `cloud-chatbot-env` secret file and the
   pipeline job, and add the webhook (deployment.md §7–8).
6. **Report evidence:** add screenshots of the EC2 console, the running app,
   Jenkins stage view and the webhook deliveries.

### Known limitations
- Plain HTTP on EC2 (no domain or TLS). Cookies aren't `Secure`, and the
  clipboard falls back to `execCommand`.
- No user accounts. History is tied to a browser cookie, so clearing cookies
  loses access to it.
- No per-user rate limiting. One user could use up the Gemini quota.
- Answers arrive all at once (no word-by-word streaming).
- Single server: no high availability, no load balancing. The database runs on
  the same instance with no automatic backups.
- One MySQL connection per request (fine at this scale; a pool would be needed
  at high traffic).
- Rollback covers the app image only, not database schema changes.
- Mock mode doesn't generate intelligent answers. It only proves the flow.

### Security concerns
- Jenkins in the `docker` group is effectively root on the host. Keep port 8080
  restricted and use a strong admin password.
- Port 8080 must be open to GitHub's webhook IP ranges for automatic builds.
- The `.env` file on the server holds secrets in plain text (chmod 600). Secrets
  Manager or SSM Parameter Store would be better.
- MySQL root password is in `.env`. The app itself uses a separate non-root
  database user.
- Running without HTTPS means traffic (including chat text) is unencrypted.

### Decisions made without explicit guidance
| Decision | Reason |
| --- | --- |
| Gemini called via REST (`requests`), not the Google SDK | Fewer dependencies; the HTTP contract is visible for learning |
| Default model `gemini-flash-latest` (configurable) | An alias that follows the current Flash model, so it won't break when old versions retire |
| Anonymous signed-cookie sessions instead of login | Meets "isolate between users or sessions" without building authentication |
| Save messages only after the AI succeeds | Avoids orphan and duplicate messages on retry |
| Conversations are created by their first message (no empty-create endpoint) | Same as ChatGPT; no empty chats |
| Context window of 20 messages; 4,000-character limit; 64 KB body limit | Balance of quality, cost and abuse protection |
| marked + DOMPurify stored locally instead of CDN | Strict CSP, works offline, no third-party script risk |
| MySQL 8.4 LTS, Python 3.11-slim base | Long-term support; matches your local Python |
| Gunicorn gthread, 2 workers × 4 threads, 120 s timeout | AI calls are I/O-bound and can be slow |
| Jenkins installed on the same EC2 as the app | Cheapest setup for learning (one instance) |
| Ubuntu 24.04 LTS, `t3.small` (≥ 2 GB) + 2 GB swap, 20 GB disk | Jenkins + MySQL don't fit in 1 GB |
| `APP_BIND=127.0.0.1` default | Don't expose anything without your explicit choice |
| Local commits on `main` (not pushed) | Pushing publishes code, which needs your permission |
| One real request to Gemini with a fake key | Verifies real error-format handling; no account, no cost |
| Extra files (section 3) | Modularity, testability and the Phase 11 test layers |

---

## 12. How to run the project

**Locally with Python (in-memory storage, no MySQL):**
```powershell
cd cloud-chatbot
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
copy .env.example .env            # then set SECRET_KEY; DB_BACKEND=memory is preset
.\.venv\Scripts\python.exe app.py # http://127.0.0.1:5000
.\.venv\Scripts\python.exe -m pytest
```

**Locally with Docker Compose (full two-tier stack):**
```powershell
cd cloud-chatbot
copy .env.example .env            # set SECRET_KEY, MYSQL_ROOT_PASSWORD, MYSQL_PASSWORD
docker compose up -d --build
docker compose ps                 # wait for (healthy)
python scripts\smoke_test.py      # 12 checks
# open http://localhost:5000
docker compose down               # stop (data kept)
```

**On AWS EC2 (after following deployment.md §3–5):**
```bash
git clone https://github.com/sudharshan-05/cloudbot.git && cd cloudbot
cp .env.example .env && nano .env      # secrets, APP_PORT=80, APP_BIND=0.0.0.0, Gemini key
chmod 600 .env
docker compose up -d --build
python3 scripts/smoke_test.py http://localhost
# open http://<PUBLIC_IP>
```
Then set up Jenkins (deployment.md §7–8) so every push deploys automatically.

---

## 13. Concepts learned

- **Cloud (AWS):** regions, EC2, AMIs, instance types, key pairs, public vs
  private IPs, security groups (stateful firewall), EBS, Elastic IPs, pricing,
  budgets, resource cleanup.
- **Networking:** client/server HTTP, ports, port mapping, binding to
  `127.0.0.1` vs `0.0.0.0`, DNS (Docker's built-in DNS), bridge networks,
  private vs published ports, NAT, webhooks, CORS/CSRF basics.
- **Linux:** apt repositories and signing keys, systemd services, users and
  groups (`docker` group), file permissions (`chmod 600`), swap, SSH.
- **Docker:** images, layers and caching, containers, multi-stage builds,
  `.dockerignore`, non-root users, HEALTHCHECK, volumes, tags, image pruning.
- **Docker Compose:** services, networks, named volumes, environment
  interpolation, `depends_on` with health conditions, project names.
- **Backend:** REST design, status codes, validation, app factory, dependency
  injection, WSGI/Gunicorn, signed cookies, 12-factor configuration.
- **Database:** relational modelling, primary and foreign keys, cascade,
  indexes, transactions, parameterized queries, utf8mb4, least-privilege users.
- **AI integration:** stateless LLM APIs, context windows, system prompts,
  timeouts, retries with exponential backoff, rate limits, secret handling.
- **Security:** XSS and sanitization, CSP, clickjacking headers, CSRF via
  SameSite and JSON-only APIs, SQL injection, secret management, dependency
  auditing, attack surface reduction.
- **CI/CD:** pipelines as code, stages, credentials, webhooks, immutable
  versioned images, health-gated deployment, rollback, concurrency control.
- **Testing:** test pyramid, unit vs integration vs smoke vs end-to-end, mocks
  and fakes, testing failure paths, race conditions in UI tests.

---

## 14. Interview preparation: 20 questions with answers

**1. Walk me through the architecture.**
Two tiers in Docker on one EC2 host. A Flask/Gunicorn container serves the UI
and a REST API, and a MySQL container stores conversations. They share a private
bridge network. Only the app's port is published, and MySQL isn't reachable from
outside. The app calls the Gemini API over HTTPS. Jenkins on the same host
builds, tests and deploys on every GitHub push.

**2. Why "two-tier"? What would three-tier look like?**
The presentation and application logic are served by one tier (Flask), and
data is the second tier. Three-tier would split the frontend into its own
web/static tier, such as Nginx or a CDN serving the static files and
reverse-proxying to the app.

**3. How does the app container find the database?**
Through Docker's embedded DNS on the user-defined bridge network. The service
name `db` resolves to the MySQL container's IP. I verified it returns
172.19.0.2. Names are stable even when container IPs change.

**4. How did you make sure MySQL isn't exposed?**
The `db` service has no `ports:` mapping. I tested that the host gets
*connection refused* on 3306 and that a container outside the network can't
resolve `db`. The EC2 security group also has no 3306 rule.

**5. How does data survive container restarts?**
MySQL writes to the named volume `mysql-data`, which lives outside the
container's writable layer. I tested both `restart` and `down`/`up`. Only
`down -v` removes it.

**6. Explain your Dockerfile.**
Three stages. `base` installs pinned dependencies before copying code, for
layer caching. `test` adds pytest and the tests, and Jenkins runs it. `runtime`
creates a non-root user, adds a HEALTHCHECK on `/api/health` and runs Gunicorn.
The result is 229 MB on `python:3.11-slim`.

**7. Why Gunicorn instead of `flask run`?**
Flask's server is single-process and meant for development. Gunicorn manages
several worker processes and threads, restarts crashed workers and handles
timeouts. I used gthread workers because most time is spent waiting on the AI API.

**8. How do follow-up questions work if the LLM is stateless?**
On each request I load the last 20 messages of that conversation from MySQL and
send them, plus the new question, to Gemini. The limit bounds latency and cost
and stays within the context window.

**9. How do you handle AI API failures?**
A 30 s timeout, and retries with exponential backoff on 429/500/503. Specific
errors become friendly messages with matching status codes: 429, 504 for
timeout, 502 for a bad key or unknown model, 422 for a blocked prompt. Nothing
is saved on failure, so the user can just resend.

**10. Where is the API key, and how is it protected?**
Only in server-side environment variables: `.env` locally, a Jenkins *Secret
file* credential in CI. It's sent as a header, not in the URL, so it doesn't
appear in logs. `.env` is in `.gitignore` and `.dockerignore`, and the browser
never sees it.

**11. How do you prevent SQL injection?**
Every query uses `%s` placeholders, so the driver sends values separately from
the SQL. An integration test stores `'); DROP TABLE messages;--` and checks
it comes back as text with the table intact.

**12. How do you render AI Markdown safely?**
Three layers: marked escapes raw HTML, DOMPurify sanitizes the output, and a CSP
with `script-src 'self'` blocks any injected script. A browser test confirmed
an `<img onerror>` payload is shown as text.

**13. How are conversations isolated between users without login?**
Each browser gets a random UUID in a cookie signed with `SECRET_KEY`, so it
can't be forged or read by JavaScript. Every SQL query filters by it, and
someone else's conversation returns 404. Tests cover this at both the API and
SQL level.

**14. Describe your Jenkins pipeline.**
Checkout, Build image (tagged with the build number), Run tests (Dockerfile
test stage), Deploy (secret `.env` from credentials, tag current as `:previous`,
`compose up --no-build`), and Verify health (poll until `/api/health` reports
the new version). On failure it rolls back to `:previous`. Cleanup always
deletes `.env` and prunes old images.

**15. How does rollback work and what are its limits?**
Before deploying, the running image is tagged `:previous`. If the health check
never shows the new version, `post { failure }` redeploys `:previous`. It
doesn't undo database changes, so schema changes must be backwards-compatible.

**16. Why does the health check compare the version number?**
Right after `compose up`, the old container might still answer. Matching
`"version":"<BUILD_NUMBER>"` proves the new build is the one serving traffic.

**17. What does the security group do, and which rules did you use?**
It's a stateful, deny-by-default firewall on the instance. SSH 22 from my IP
only, HTTP 80 from anywhere, Jenkins 8080 from my IP and GitHub's webhook
ranges. No 3306.

**18. What testing did you do?**
Four layers. 38 unit/API tests with fakes. 10 MySQL integration tests run in a
container on the Compose network. A 12-check smoke test for any running
deployment. 5 Playwright browser tests. Plus networking, persistence and
DB-outage checks, a dependency scan, and an image content check.

**19. What happens when the database goes down?**
`/api/health` returns 503 (`database: down`), API calls return a JSON 503
instead of crashing, Docker's health check flags the container, and when MySQL
comes back the next request reconnects automatically. I tested this by stopping
the `db` container.

**20. What would you improve for production?**
HTTPS behind Nginx or an ALB, RDS instead of containerized MySQL, secrets in
Secrets Manager, images in ECR, Terraform for infrastructure, CloudWatch logs
and alarms, user authentication, rate limiting, streaming responses, and
ECS/EKS for scaling.

---

## 15. Resume description

- Built a ChatGPT-style chatbot (Flask, JavaScript, MySQL) with Gemini API
  integration, conversation context, session-isolated chat history, and
  defence-in-depth security (parameterized SQL, DOMPurify + CSP, secrets kept in
  environment variables).
- Containerized the two-tier application with a multi-stage Dockerfile
  (non-root, health-checked, 229 MB) and Docker Compose (private bridge
  network, persistent volume, health-gated start-up), and verified networking,
  persistence and database-failure recovery.
- Wrote a declarative Jenkins pipeline (build, test, deploy, version-aware
  health check, automatic rollback) and a 4-layer test suite (unit,
  MySQL integration, smoke, Playwright end-to-end) totalling 60+ automated
  checks, with a step-by-step AWS EC2 deployment guide.

> After you deploy, you can truthfully change the last bullet to
> "Deployed to AWS EC2 with automated CI/CD from GitHub via Jenkins webhooks".
> Don't claim it before then.

---

## 16. Future improvements

| Upgrade | What it changes |
| --- | --- |
| **Nginx reverse proxy** | Serves static files, compresses, rate-limits per IP, and terminates TLS in front of Gunicorn |
| **HTTPS** | Domain + Let's Encrypt (Certbot or Caddy) or AWS Certificate Manager on an ALB; then `COOKIE_SECURE=true` and HSTS |
| **AWS RDS for MySQL** | Managed database: automated backups, patching, Multi-AZ failover. The app only changes `DB_HOST` |
| **Terraform** | Defines VPC, security groups, EC2, RDS and budgets as code: reviewable, repeatable, destroyable with one command |
| **CloudWatch** | Agent ships container logs; alarms on CPU, memory, disk and failed health checks; dashboards |
| **Load balancing (ALB + Auto Scaling)** | Multiple app instances across Availability Zones behind an Application Load Balancer that uses `/api/health` |
| **Kubernetes (EKS) or ECS** | Deployments with rolling updates, Services for DNS, Secrets, Horizontal Pod Autoscaler, readiness probes on `/api/health` |
| **Amazon ECR** | Jenkins pushes versioned images to a registry; servers pull by tag or digest |
| **Secrets Manager / SSM** | Replaces the `.env` file; IAM role grants access |
| **RAG (Retrieval-Augmented Generation)** | Split documents into chunks, store embeddings in a vector store (pgvector, OpenSearch), retrieve the relevant chunks for each question and add them to the prompt, so the bot answers from your own documents with citations |
| **Streaming responses** | Server-sent events for word-by-word answers |
| **Auth and rate limiting** | User accounts (Cognito or Flask-Login) and per-user quotas |
