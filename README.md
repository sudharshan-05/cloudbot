# Cloud Chatbot

**AI-Powered Two-Tier Chatbot with Automated CI/CD Deployment using Docker, Jenkins and AWS EC2**

A ChatGPT-style chatbot. A Flask backend calls Google Gemini (or a built-in
mock), stores chat history in MySQL, runs as two Docker containers and is
deployed automatically by a Jenkins pipeline.

**Current status:** the full pipeline runs and is verified **locally** on
Windows with Ubuntu in WSL 2, Docker Desktop and Jenkins: see
[docs/local-deployment.md](docs/local-deployment.md). AWS EC2 deployment is
documented in [docs/deployment.md](docs/deployment.md) but not done yet.

```
Browser ──► Flask + Gunicorn (app container) ──► MySQL 8.4 (db container)
                     │                              └── persistent volume
                     └──► Google Gemini API
```

## Features

- ChatGPT-inspired UI: sidebar with history, chat bubbles, welcome suggestions
- Responsive desktop and mobile layout, dark and light modes (remembered)
- AI replies from **Gemini**, or a **mock mode** that needs no API key
- Conversation context for follow-up questions (last 20 messages)
- Create, view and delete conversations, stored in MySQL
- Each browser sees only its own conversations (signed session cookie)
- Markdown, tables and code blocks with language labels and copy buttons
- Raw HTML escaped plus DOMPurify sanitization and a strict Content-Security-Policy
- Loading animation, error messages and automatic retry on Gemini 429/503 errors
- `/api/health` endpoint used by Docker, Jenkins and you
- Deployed version shown in the UI badge (`AI: mock · v6` = Jenkins build 6)
- Four test layers: 39 unit/API tests (run by the CI pipeline), 10 MySQL
  integration tests, a 12-check smoke test for any deployment, and 5 browser tests

## Project structure

```
cloud-chatbot/
├── app.py                 Flask app: routes, validation, errors, security headers
├── ai_client.py           Mock + Gemini providers (timeouts, retries, error mapping)  *
├── storage.py             MySQL store (parameterized SQL) + in-memory store          *
├── requirements.txt       Runtime dependencies (pinned versions)
├── requirements-dev.txt   + pytest, used by the test stage                           *
├── pytest.ini             Tells pytest where tests and code are                      *
├── Dockerfile             Multi-stage: base → test → runtime
├── compose.yaml           app + db services, bridge network, volume, health checks
├── Jenkinsfile            Checkout → Build → Test → Deploy → Verify (+ rollback); local or aws
├── .env.example           Template for configuration (copy to .env)
├── .gitignore / .dockerignore
├── .gitattributes         Forces LF line endings so scripts run in Linux              *
├── templates/index.html
├── static/
│   ├── style.css
│   ├── script.js
│   ├── theme.js           Applies dark/light theme before first paint                *
│   └── vendor/            marked + DOMPurify, kept locally (no CDN)                  *
├── database/init.sql      Schema (runs automatically on first MySQL start)
├── tests/
│   ├── test_app.py                Unit/API tests (no DB or key needed)
│   ├── test_mysql_integration.py  Real-MySQL tests, run inside the Docker network      *
│   └── e2e/test_ui.py             Optional Playwright browser tests                    *
├── scripts/
│   ├── smoke_test.py      Checks any running deployment (local or EC2)               *
│   ├── verify_docker.sh   Checks Docker networking, isolation and persistence        *
│   └── wsl/               Ubuntu, SSH and Jenkins setup for the local WSL 2 lab      *
│       ├── 01-base-setup.sh        user, systemd, updates, tools
│       ├── 02-ssh-setup.sh         key-only SSH server on 127.0.0.1:2222
│       ├── 03-jenkins-setup.sh     Java 21 + Jenkins LTS on 127.0.0.1:8080, docker group
│       ├── 04-jenkins-configure.sh plugins, Secret-file credential, pipeline job
│       └── jenkins-api.sh          lint / build / wait / log from the command line
└── docs/
    ├── architecture.md    Diagrams, API, schema, networking, security
    ├── local-deployment.md  Run everything on Windows + WSL 2 + Jenkins             *
    ├── deployment.md      Step-by-step EC2 + Jenkins guide, costs, cleanup
    ├── learning-guide.md  Phase-by-phase explanations, errors, analogies             *
    └── implementation-report.md
```

`*` = extra files beyond the original plan:

- `ai_client.py` and `storage.py` keep `app.py` short and let the tests swap
  in fake AI and database objects.
- `requirements-dev.txt` keeps pytest out of the production image.
- `pytest.ini` lets `pytest` find the app modules without extra setup.
- `theme.js` must run before the page is drawn, and the CSP forbids inline scripts.
- `static/vendor/` holds the two JavaScript libraries locally, so the page
  works without a CDN and the CSP can stay strict (`script-src 'self'`).
- The extra test files and `scripts/smoke_test.py` are the Phase 11 test
  layers; `docs/learning-guide.md` covers the teaching requirements.
- `scripts/wsl/`, `scripts/verify_docker.sh`, `.gitattributes` and
  `docs/local-deployment.md` were added for the local WSL 2 + Jenkins setup.

## Quick start (Windows)

### Option A: Docker (recommended: the full two-tier stack)

```powershell
cd cloud-chatbot
copy .env.example .env
# Edit .env: set SECRET_KEY, MYSQL_ROOT_PASSWORD and MYSQL_PASSWORD to random values.
# Generate one with:  python -c "import secrets; print(secrets.token_hex(24))"

docker compose up -d --build
docker compose ps                 # wait until both are "healthy"
```

Open <http://localhost:5000>.

### Option B: Python only (no MySQL, in-memory storage)

```powershell
cd cloud-chatbot
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements-dev.txt
copy .env.example .env            # DB_BACKEND=memory is already set
python app.py
```

Open <http://127.0.0.1:5000>. Chats are lost when you stop the app.

### Option C: full local DevOps lab (Ubuntu in WSL 2 + Jenkins CI/CD)

Runs the same pipeline you'd run on EC2, entirely on this PC: SSH into
Ubuntu, Jenkins deploys every `git push` (by polling GitHub) and rolls back if
the health check fails. Follow [docs/local-deployment.md](docs/local-deployment.md).

| What | Address |
| --- | --- |
| Chatbot | <http://localhost:5000> |
| Jenkins | <http://localhost:8080> |
| Ubuntu over SSH | `ssh wsl-ubuntu` (127.0.0.1:2222) |

### Turn on Gemini

1. Get a free key at <https://aistudio.google.com/apikey>.
2. In `.env`: `AI_PROVIDER=gemini` and `GEMINI_API_KEY=<your key>`.
3. Restart: `docker compose up -d` (Docker) or rerun `python app.py`.

The provider badge at the bottom of the sidebar shows which one is active.

## Run the tests

```powershell
# 1. Unit/API tests: no database, Docker or key needed (39 passed, 11 skipped)
.\.venv\Scripts\python.exe -m pytest -v

# 2. Same tests inside Docker, exactly as Jenkins runs them
docker build --target test -t cloud-chatbot-app:test .
docker run --rm cloud-chatbot-app:test

# 3. MySQL integration tests: the test container joins the Compose network
#    (needs: docker compose up -d)
docker run --rm --network cloud-chatbot_chatbot-net --env-file .env -e MYSQL_TEST_HOST=db cloud-chatbot-app:test python -m pytest -v tests/test_mysql_integration.py

# 4. Smoke test against any running deployment
python scripts\smoke_test.py http://localhost:5000

# 5. Optional browser tests (app must run with AI_PROVIDER=mock)
pip install playwright pytest; playwright install chromium
$env:E2E_BASE_URL="http://localhost:5000"; python -m pytest -v tests/e2e
```

```bash
# 6. Docker networking / isolation / persistence (from Ubuntu, 15 checks)
bash scripts/verify_docker.sh
```

## Useful Docker commands

```powershell
docker compose logs -f app        # follow app logs
docker compose restart            # restart; data persists
docker compose down               # stop and remove containers; data persists in the volume
docker compose down -v            # ALSO deletes the database volume (all chats)
docker compose exec db sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE"'
```

## Configuration

All settings are environment variables. See [.env.example](.env.example) for
the full list with comments. The most important ones:

| Variable | Default | Meaning |
| --- | --- | --- |
| `AI_PROVIDER` | `mock` | `mock` or `gemini` |
| `GEMINI_API_KEY` | (empty) | Required when `AI_PROVIDER=gemini` |
| `GEMINI_MODEL` | `gemini-flash-latest` | Any model name from AI Studio |
| `SECRET_KEY` | (none) | Signs session cookies; **must** be set and kept stable |
| `APP_PORT` | `5000` | Host port (`80` on EC2) |
| `APP_BIND` | `127.0.0.1` | `127.0.0.1` = this computer only; `0.0.0.0` on EC2 |
| `MAX_HISTORY_MESSAGES` | `20` | Messages sent as context |

## Git and GitHub

```powershell
git status                        # .env and .venv must NOT appear here
git add <files>
git commit -m "feat: describe the change"
git push                          # local Jenkins picks it up within ~2 minutes (SCM polling)
```

Repository: <https://github.com/sudharshan-05/cloudbot>

Before every push, run `git status` and `git diff --staged` and check that no
secrets are included. If a key is ever pushed, **revoke it immediately** in AI
Studio: deleting the commit is not enough.

## Deploying

- **Locally (done and verified):** [docs/local-deployment.md](docs/local-deployment.md).
  Covers WSL 2, SSH, Docker Desktop, Jenkins, the pipeline parameters
  (`DEPLOY_TARGET`, `SIMULATE_FAILURE`), and starting and stopping each service.
- **AWS EC2 (postponed):** [docs/deployment.md](docs/deployment.md).
  Covers EC2 launch, SSH, Docker, Jenkins, webhook, costs and cleanup.
  The same Jenkinsfile deploys there with `DEPLOY_TARGET=aws` (or the
  Jenkins setting `CHATBOT_TARGET=aws`).

What was done, tested and is still pending:
[docs/implementation-report.md](docs/implementation-report.md).
