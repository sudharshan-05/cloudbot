# Learning Guide: Phase by Phase

This guide explains **what** was built in each phase, **why**, **how it works
inside**, which **files** and **commands** are involved, what **output** to
expect, **common errors**, and how the concept is used in **real-world** Cloud
and DevOps teams. Each phase also has an analogy to help the idea stick.

Read it alongside the code. Every important section of the code has comments
that match this guide.

---

## Phase 1: Environment setup

**What:** Check the tools, prove Docker Engine works, create the project and a
Python virtual environment, and install pinned dependencies.

**Why:** Every later phase depends on these tools. Pinning versions
(`Flask==3.1.3`) means your laptop, the Docker image and the EC2 server all run
exactly the same code. "It works on my machine" bugs usually come from version
drift.

**How it works inside:**
- `python -m venv .venv` creates a folder with its own Python and its own
  `site-packages`. Packages installed there don't touch the system Python.
- `docker run hello-world` checks the whole Docker chain. The CLI talks to the
  daemon (inside WSL 2 on Windows), the daemon pulls an image from Docker Hub,
  creates a container and streams its output back.

**Files:** `requirements.txt` (runtime), `requirements-dev.txt` (adds pytest).

**Commands:**
```powershell
python --version; git --version; docker --version; docker compose version
docker run --rm hello-world            # expected: "Hello from Docker!"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

**Common errors:**
| Error | Fix |
| --- | --- |
| `docker: error during connect ... pipe/docker_engine` | Docker Desktop isn't running. Start it and wait for the whale icon to stop animating. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or call `.venv\Scripts\python.exe` directly. |
| `pip` installs into the wrong Python | Always use `python -m pip`. |

**Real world:** Teams pin dependencies (or use lock files) and check them with
tools like `pip-audit` or Dependabot.

**Analogy:** A virtual environment is a separate toolbox for each project, so
borrowing a hammer for one job doesn't take it away from another.

---

## Phase 2: Frontend

**What:** A single page (`index.html`), styles (`style.css`) and logic
(`script.js`): sidebar, chat bubbles, composer, dark and light themes, mobile
drawer, Markdown rendering, copy buttons and loading animation.

**Why:** No framework (React and so on), so you see the fundamentals: the DOM,
events, `fetch`, CSS variables and media queries. These are what every
framework is built on.

**How it works inside:**
- **Themes:** all colours are CSS variables in `:root`. `[data-theme="dark"]`
  overrides them, so toggling one attribute on `<html>` restyles the whole page.
  `theme.js` runs in `<head>` *before* the page paints, which prevents a white
  flash. The choice is saved in `localStorage`.
- **Responsive design:** `@media (max-width: 768px)` turns the sidebar into an
  off-canvas drawer (`transform: translateX(-100%)`).
- **Talking to the backend:** `fetch("/api/chat", {method: "POST", body: JSON})`.
  An `AbortController` adds a timeout.
- **Markdown safety (three layers):** (1) `marked` turns Markdown into HTML,
  and raw HTML inside the Markdown is *escaped*. (2) `DOMPurify` removes
  anything dangerous that is left. (3) The Content-Security-Policy header stops
  any script that isn't from our own server. User messages use `textContent`,
  which can never become HTML.
- **Copy button:** `navigator.clipboard` only works on HTTPS or localhost.
  On `http://EC2-IP` the code falls back to `document.execCommand("copy")`.

**Files:** `templates/index.html`, `static/style.css`, `static/script.js`,
`static/theme.js`, `static/vendor/marked.umd.js`, `static/vendor/purify.min.js`.

**Expected output:** a welcome screen with four suggestion cards. Typing and
pressing Enter shows your bubble, then bouncing dots, then the reply.

**Common errors:** opening `index.html` directly as a file (it must be served
by Flask, because `{{ url_for(...) }}` is a template); CSP errors in the
browser console if you add inline `<script>` or `onclick=` (put the code in
`script.js` instead).

**Real world:** XSS (cross-site scripting) is one of the most common web
vulnerabilities. Rendering untrusted output, including LLM output, through a
sanitizer plus a CSP is standard practice.

**Analogy:** DOMPurify is airport security for HTML. Everything gets scanned,
and dangerous items are confiscated before boarding the page.

---

## Phase 3: Backend (Flask REST API)

**What:** `app.py` with an *application factory* `create_app()`, JSON
endpoints, input validation, error handlers and security headers.

**Why:** The browser must never hold the API key or talk to the database
directly. The backend is the trusted middleman that validates every request.

**How it works inside:**
- **Request lifecycle:** Gunicorn receives the HTTP request and hands it to Flask.
  Flask matches the URL to a function (`@app.post("/api/chat")`), the function
  returns JSON, and `@app.after_request` adds security headers.
- **Application factory:** `create_app(overrides, store, provider)` builds a new
  app each time. Tests pass fake store and provider objects. This is
  *dependency injection*.
- **Sessions:** Flask stores `{"sid": "<uuid>"}` in a cookie signed with
  `SECRET_KEY` (HMAC). If a user edits the cookie, the signature no longer
  matches and Flask ignores it.
- **Validation:** content type, type checks, empty or whitespace text, a
  4,000-character limit, positive integer IDs and a 64 KB body limit.
- **Errors:** every error is JSON with the right status code (400, 404, 415, 503
  and so on), so the frontend can always show `data.error`.

**Endpoints:** see [architecture.md §4](architecture.md#4-rest-api).

**Commands:**
```powershell
python app.py                                   # dev server on http://127.0.0.1:5000
curl.exe http://127.0.0.1:5000/api/health       # {"status":"ok",...}
```

**Common errors:** `415 Unsupported Media Type` (you forgot
`Content-Type: application/json`); a `SECRET_KEY is not set` warning (set it in
`.env`, or chats disappear on every restart).

**Real world:** REST plus JSON is the default contract between frontends,
mobile apps and backends. App factories are standard in Flask, and FastAPI uses
the same dependency-injection idea.

**Analogy:** The backend is a bank teller. Customers (browsers) never go into
the vault (database) or the head office (AI API) themselves. The teller checks
each request and does it for them.

---

## Phase 4: AI integration (Gemini)

**What:** `ai_client.py` has two classes with the same method,
`generate(history) -> str`: `MockProvider` (offline) and `GeminiProvider`
(REST API).

**Why:** A shared interface means the rest of the app doesn't care which AI is
behind it. Mock mode lets you build and test for free, offline, with
predictable results.

**How it works inside:**
- **The request:** `POST https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`
  with the header `x-goog-api-key: <key>`. The body has `systemInstruction`
  (bot personality) and `contents`, the conversation history with roles
  `user` and `model`.
- **Context:** LLMs are *stateless*: they remember nothing between calls. To
  "remember", we send the last 20 messages every time. That's why follow-ups
  work, and why the limit exists (more history means a slower and costlier
  request).
- **Resilience:** a 30-second `timeout` stops a request waiting forever.
  HTTP 429, 500 and 503 are retried with *exponential backoff* (1 s, then 2 s).
  Other failures are turned into a clear `AIError(message, status)`.
- **Secrets:** the key exists only in the server's environment. It is sent in a
  header, not in the URL, because URLs end up in logs.

**Files:** `ai_client.py`; configured by `AI_PROVIDER`, `GEMINI_API_KEY`,
`GEMINI_MODEL` and `AI_TIMEOUT` in `.env`.

**Expected output:** with `AI_PROVIDER=gemini` and a valid key, real answers
and the sidebar badge shows `AI: gemini`.

**Common errors:**
| Message in chat | Cause |
| --- | --- |
| "rejected the API key" | Wrong or revoked key |
| "rate limit was reached" | Free tier quota: wait a minute |
| "model ... was not found" | Set `GEMINI_MODEL` to a name listed in AI Studio |
| "took too long" | Network or Gemini slow; raise `AI_TIMEOUT` |

**Real world:** Production LLM apps add exactly these things: timeouts,
retries with backoff, fallbacks, provider abstraction, and key management
(often AWS Secrets Manager).

**Analogy:** Talking to the LLM is like phoning someone with no memory. Each
call, you read them the conversation so far before asking the new question.

---

## Phase 5: MySQL integration

**What:** Two tables (`conversations` and `messages`) and `storage.py` with
create, read and delete operations.

**Why:** Chat history must survive restarts and be queryable. The data is
naturally relational: one conversation has many messages.

**How it works inside:**
- **Schema:** a `FOREIGN KEY ... ON DELETE CASCADE` makes MySQL delete a
  conversation's messages automatically. Indexes match the queries (find by
  session, ordered by time). `utf8mb4` stores all Unicode, including emoji.
- **Parameterized queries:** `cur.execute("... WHERE id = %s", (id,))`. The
  driver sends the value separately from the SQL, so text like
  `'); DROP TABLE messages;--` is stored as plain text, never run. An
  integration test checks exactly this.
- **Transactions:** `save_exchange` inserts both messages and updates the
  conversation as one unit. Either all of it is saved or none of it.
- **Isolation:** every query has `AND session_id = %s`.
- **Connection per request:** simple and robust. If MySQL restarts, the next
  request just reconnects. (High-traffic apps use a connection pool.)

**Files:** `database/init.sql`, `storage.py`.

**Commands (inspect the data):**
```powershell
docker compose exec db sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE"'
mysql> SELECT id, title, updated_at FROM conversations;
mysql> SELECT role, LEFT(content, 40) FROM messages WHERE conversation_id = 1;
```

**Common errors:** `Access denied` after changing passwords in `.env` (MySQL
keeps the *first* passwords stored in the volume); `Unknown table` if
`init.sql` didn't run (it only runs on an *empty* volume).

**Real world:** Parameterized queries are a basic requirement in every
security review. ORMs such as SQLAlchemy and Django ORM generate them for you.

**Analogy:** A transaction is a bank transfer. Money leaves one account and
arrives in the other, or neither happens. You never lose it halfway.

---

## Phase 6: Docker

**What:** A multi-stage `Dockerfile` that packages the app into an image.

**Why:** The image contains the OS libraries, Python, the dependencies and the
code: everything needed to run. It runs the same way on Windows, on Ubuntu EC2
and in Jenkins.

**How it works inside:**
- **Image:** a read-only stack of **layers**. Each `RUN` or `COPY` adds one.
  Layers are cached: `requirements.txt` is copied and installed *before* the
  code, so a code change rebuilds only the last layers, in seconds.
- **Container:** a running instance of an image plus a thin writable layer.
  It's an isolated process (Linux namespaces and cgroups), not a full VM.
- **Multi-stage:** `base` (shared) → `test` (adds pytest and tests; Jenkins
  runs it) → `runtime` (the default; non-root user, no test code). The test
  stage tests exactly the code that ships.
- **Gunicorn:** Flask's built-in server is single-process and for development
  only. Gunicorn runs 2 worker processes × 4 threads.
- **HEALTHCHECK:** Docker calls `/api/health` every 30 s and marks the
  container `healthy` or `unhealthy`.
- **Port mapping:** `-p 127.0.0.1:5000:5000` means host IP : host port →
  container port.

**Files:** `Dockerfile`, `.dockerignore` (keeps `.env`, `.git` and `.venv` out
of the image).

**Commands:**
```powershell
docker build -t cloud-chatbot-app .                     # build the runtime image
docker build --target test -t cloud-chatbot-app:test . # build the test image
docker run --rm cloud-chatbot-app:test                  # expected: "38 passed, 11 skipped"
docker images cloud-chatbot-app                         # ~229 MB
docker history cloud-chatbot-app:latest                 # see the layers
```

**Common errors:** `COPY failed: file not found` (it's in `.dockerignore`,
or you're in the wrong folder); every build reinstalls packages (you copied the
code before `requirements.txt`).

**Real world:** Images are pushed to a registry (Docker Hub, Amazon ECR) and
run by ECS, Kubernetes and others. Multi-stage builds and non-root users are
standard best practice.

**Analogy:** An image is a recipe plus pre-packed ingredients. A container is
the dish cooked from it, and you can cook many identical dishes from one recipe.

---

## Phase 7: Docker Compose and networking

**What:** `compose.yaml` runs `app` and `db` together on a private bridge
network, with a persistent volume, health checks and start-up ordering.

**Why:** One command (`docker compose up -d`) starts the whole two-tier system,
the same way every time.

**How it works inside:**
- **Bridge network `chatbot-net`:** a virtual switch. Each container gets a
  private IP (we saw `172.19.0.2` for db and `.3` for app).
- **Service-name DNS:** Docker runs a small DNS server for each network, so
  `db` resolves to the MySQL container's IP. IPs change on every recreate;
  names don't. That's why the app uses `DB_HOST=db`.
- **Not publishing MySQL:** `db` has no `ports:`. Only containers on
  `chatbot-net` can reach it. We tested that the host gets *connection
  refused*, and that a container outside the network can't even resolve `db`.
- **Volume `mysql-data`:** stored outside the container's writable layer, so it
  survives `restart`, `down`/`up` and image rebuilds. Only `down -v` deletes it.
- **`depends_on: condition: service_healthy`:** the app starts only after
  `mysqladmin ping` succeeds.
- **`APP_BIND`:** `127.0.0.1` on your laptop (only you can open it) and
  `0.0.0.0` on EC2 (the security group then decides who can reach it).

**Commands:**
```powershell
docker compose up -d --build
docker compose ps                               # both "(healthy)"
docker network inspect cloud-chatbot_chatbot-net
docker compose exec app python -c "import socket; print(socket.gethostbyname('db'))"
docker volume ls                                # cloud-chatbot_mysql-data
docker compose down; docker compose up -d       # data survives
```

**Common errors:** `required variable MYSQL_PASSWORD is missing` (no `.env`);
`port is already allocated` (something else uses 5000: change `APP_PORT`);
app keeps restarting (`docker compose logs app`).

**Real world:** Compose is used for local development and small deployments.
In Kubernetes the same ideas are called Services (DNS names), NetworkPolicies
and PersistentVolumes.

**Analogy:** The bridge network is an office's internal phone system. Staff
dial each other by extension name ("db"), and outside callers can only reach
the reception desk (the published app port).

---

## Phase 8: Git and GitHub

**What:** A local repository with small, meaningful commits, plus ignore files
that keep secrets out.

**Why:** Version history, collaboration, and the trigger for CI/CD. A push is
what starts Jenkins.

**How it works inside:** `.gitignore` stops Git from tracking `.env`, `*.pem`
and `.venv`. `.dockerignore` does the same for the Docker build context. Commit
messages follow the *Conventional Commits* style: `feat:`, `fix:`, `test:`,
`build:`, `ci:`, `docs:`.

**Commands:**
```powershell
git status                       # .env must NOT be listed
git log --oneline
git remote add origin https://github.com/sudharshan-05/cloudbot.git
git push -u origin main
```

**Common errors:** a secret was committed by accident. Deleting it in a new
commit is **not enough**, because it's still in history. **Revoke the key**
first, then clean history if needed. Also: `rejected (fetch first)` because
you created the GitHub repo with a README; pull first, or create it empty.

**Real world:** Teams protect `main` with pull requests and reviews, and run
secret scanners (GitHub secret scanning, gitleaks) on every push.

**Analogy:** Commits are save points in a game, and `.gitignore` is the list of
things you never pack into the save file.

---

## Phase 9: AWS EC2 deployment

**What:** Rent an Ubuntu virtual machine, open only the needed ports, install
Docker, and run the same Compose stack there. Step by step in
[deployment.md](deployment.md).

**Why:** A public, always-on server is the "cloud" part. You manage it yourself
(IaaS), which teaches what managed services later automate.

**How it works inside:**
- **Security group:** a stateful firewall. Inbound is denied unless a rule
  allows it, and replies to allowed traffic are allowed automatically.
  22 is open to your IP only, 80 to everyone, 8080 to your IP plus GitHub's
  webhook ranges.
- **SSH key pair:** asymmetric cryptography. The server holds the public key,
  and only your `.pem` private key can prove who you are. No passwords.
- **Public vs private IP:** the public IP is mapped onto the instance's private
  VPC IP by AWS (NAT). The public IP changes on stop/start unless you use an
  Elastic IP.
- **Traffic path:** browser → public IP:80 → security group → instance →
  Docker port mapping 0.0.0.0:80 → app container :5000 → (bridge network) → db.

**Commands (on EC2):** see deployment.md §5 and §6. To verify:
```bash
docker compose ps
python3 scripts/smoke_test.py http://localhost        # expect "0 failed"
```

**Common errors:** SSH timeout (your IP changed), `UNPROTECTED PRIVATE KEY
FILE` (run `icacls`), site unreachable (no port 80 rule, or `APP_BIND` not
`0.0.0.0`). See the troubleshooting table in deployment.md.

**Real world:** The same building blocks (VPC, security groups, key pairs and
AMIs) sit underneath every AWS service, including ECS, EKS and RDS.

**Analogy:** EC2 is renting an apartment. The security group is the building's
doorman with a guest list, and the key pair is your door key.

---

## Phase 10: Jenkins CI/CD

**What:** A declarative `Jenkinsfile` with these stages: Checkout → Build image →
Run tests → Deploy → Verify health, plus automatic rollback.

**Why:** Manual deployments are slow and error-prone. A pipeline makes every
change go through the same checked steps. **CI** (continuous integration) is
build and test on every push; **CD** (continuous deployment) releases it
automatically.

**How it works inside:**
- A **GitHub webhook** sends an HTTP POST to `/github-webhook/` on every push,
  and Jenkins starts the job.
- **Checkout** clones the exact commit.
- **Build** creates `cloud-chatbot-app:<build number>`, which gives every
  release a unique, traceable version.
- **Test** builds the Dockerfile's `test` stage and runs pytest inside it.
  If any test fails, the pipeline stops and nothing is deployed.
- **Deploy** copies the secret `.env` from the Jenkins credential store, tags
  the running image as `:previous`, then `docker compose up -d --no-build`
  replaces only the app container. MySQL and its data are left alone.
- **Verify** polls `/api/health` until it reports the *new* version number.
- **Rollback:** if Deploy or Verify fails, `post { failure }` redeploys
  `:previous`.
- **Cleanup:** the `.env` copy is deleted and old images are pruned.

**Commands:** none locally. You configure everything in the Jenkins UI
(deployment.md §7–8).

**Expected output (console):** `Build 5 is live and healthy.` and
`Finished: SUCCESS`.

**Common errors:** `permission denied /var/run/docker.sock` (add jenkins to the
`docker` group and restart Jenkins); `cloud-chatbot-env not found` (wrong
credential ID); the webhook never fires (port 8080 isn't open to GitHub's IPs).

**Real world:** The same pattern runs in GitHub Actions, GitLab CI and AWS
CodePipeline. Bigger teams add staging environments, blue/green or canary
deployments, and approval gates.

**Analogy:** The pipeline is a factory assembly line with quality control.
Every product goes through the same stations, and a failed inspection stops it
before it reaches customers.

---

## Phase 11: Testing and security

**What:** Four test layers plus security checks.

| Layer | Tool | Needs | What it proves |
| --- | --- | --- | --- |
| Unit / API | pytest, `tests/test_app.py` (38) | nothing | Routes, validation, isolation, AI error handling (mocked) |
| Database integration | pytest, `tests/test_mysql_integration.py` (10) | running stack | Real SQL, cascade, injection safety, wrong password, Docker DNS |
| Smoke | `scripts/smoke_test.py` (12 checks) | running app | The deployed system works end to end (also on EC2) |
| Browser end-to-end | Playwright, `tests/e2e/test_ui.py` (5) | running app + browser | The real UI: loading, rendering, XSS, theme, mobile, delete |

**Why several layers:** unit tests are fast and pinpoint bugs. Integration
tests catch what fakes hide, such as real SQL. Smoke tests check the deployed
system as a whole. This is the *test pyramid*: many fast tests, a few slow ones.

**Commands:**
```powershell
.\.venv\Scripts\python.exe -m pytest                      # unit (38 passed, 11 skipped)
docker build --target test -t cloud-chatbot-app:test .
docker run --rm --network cloud-chatbot_chatbot-net --env-file .env -e MYSQL_TEST_HOST=db cloud-chatbot-app:test python -m pytest -v tests/test_mysql_integration.py
python scripts\smoke_test.py http://localhost:5000
docker compose stop db; curl.exe http://localhost:5000/api/health; docker compose start db   # failure test
```

**Security practices applied:** see architecture.md §8, plus `pip-audit` (no
known vulnerabilities) and a check that the production image holds only app
code, with no `.env`, tests or `.git`.

**Real world:** CI pipelines run unit and integration tests on every commit,
smoke tests after every deployment, and security scanners on dependencies,
images (Trivy) and code (CodeQL).

**Analogy:** Testing a car: each part on a bench (unit), the engine connected
to the gearbox (integration), a quick drive around the block after assembly
(smoke), and a full road test by a driver (end-to-end).
