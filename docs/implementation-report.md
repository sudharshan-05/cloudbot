# Implementation Report

**Project:** AI-Powered Two-Tier Chatbot with Automated CI/CD Deployment using Docker, Jenkins and AWS EC2
**Report date:** 28 December 2026
**Deployment plan in use:** local. Windows 11 → Ubuntu 24.04 in WSL 2 → Docker Desktop → Jenkins.
AWS EC2 is postponed because the console isn't accessible.

**Status key:** ✅ done and verified · 🧑 needs your manual action · ⏳ not done / not tested · ⏸ postponed (AWS)

> **Honesty note.** Every ✅ below was actually run on this PC and its result
> checked. The outputs in section 5 are copied from real runs, with secrets
> removed. **Nothing has been deployed to AWS.** Update: you completed the Jenkins
> wizard and added a Gemini key; build #8 deployed the app with real Gemini
> answers (section 5.5).

---

## 1. What has been completed

### Stage A: the application (earlier sessions)

| Area | Result | Status |
| --- | --- | --- |
| Frontend | ChatGPT-style UI: sidebar history, new/delete chat, dark/light mode, mobile drawer, loading animation, copy buttons, safe Markdown, version badge | ✅ |
| Backend | Flask + Gunicorn, REST API, validation, JSON errors, `/api/health`, security headers, signed session cookie | ✅ |
| AI | Mock provider; Gemini provider with timeout, retries and error mapping | ✅ mock · ✅ real Gemini (`gemini-flash-lite-latest`) |
| Database | MySQL 8.4 schema with FK cascade, parameterized SQL, transactions, per-browser isolation | ✅ |
| Docker | Multi-stage image (229 MB, non-root, HEALTHCHECK); Compose with private network, named volume, health-gated startup | ✅ |
| Tests | 39 unit/API, 10 MySQL integration, 12-check smoke test, 5 browser tests | ✅ |
| GitHub | Repository <https://github.com/sudharshan-05/cloudbot>, small conventional commits, no secrets | ✅ |

### Stage B: local DevOps environment (this phase)

| Phase | What was done | Status |
| --- | --- | --- |
| 1. Ubuntu | Installed Ubuntu 24.04.5 LTS in WSL 2 and made it the default distro; systemd is PID 1; user `sudharshan` created; 181 packages upgraded and 20 tools installed; Docker Desktop WSL integration enabled | ✅ (password 🧑) |
| 2. Linux & SSH | OpenSSH on `127.0.0.1:2222`: keys only, no root, one allowed user; ED25519 key pair on Windows; `ssh wsl-ubuntu` alias; host key pinned in `known_hosts` | ✅ |
| 3. Chatbot | Mock and real Gemini modes work; endpoints and UI verified; repo cloned and tested inside Ubuntu (Python 3.12) | ✅ |
| 4. Docker | Build, run, network, DNS, isolation, volume and persistence verified with a new 15-check script | ✅ |
| 5. Git | Ignore rules verified, LF line endings enforced, secret scan before every push, 7 new commits pushed | ✅ |
| 6. Jenkins | Java 21 + Jenkins 2.580.3 LTS (systemd, `127.0.0.1:8080`); `jenkins` user in `docker` group; plugins, Secret-file credential and pipeline job created; wizard completed by you, API token in use | ✅ |
| 7. CI/CD | Jenkinsfile with local/aws targets, SCM polling, app-only deploys, failure simulation; 6 real builds covering success, auto-trigger on push, test failure, failed deploy with rollback, and recovery | ✅ |
| 8. Verification | Final run of all test layers and service checks (section 5) | ✅ |
| 9. Docs | README, [local-deployment.md](local-deployment.md), this report | ✅ |

---

## 2. Software installed

| Where | Software | Version | Why |
| --- | --- | --- | --- |
| Windows | WSL | 2.7.8.0 (kernel 6.18.33.1) | Runs the Linux VM |
| Windows | Ubuntu distro | 24.04.5 LTS | The "server" (stands in for EC2) |
| Windows | Docker Desktop (already installed; WSL integration turned on) | Engine 29.5.3, Compose v5.1.4 | Container engine shared by Windows and Ubuntu |
| Ubuntu | git, curl, wget, jq, unzip, tree, htop, net-tools, iproute2, dnsutils, lsof, gnupg, python3-venv | Ubuntu 24.04 packages | Everyday admin and debugging tools |
| Ubuntu | openssh-server | Ubuntu 24.04 package | SSH practice (key-only) |
| Ubuntu | OpenJDK 21 JRE + fontconfig | 21.0.13.1 | Jenkins needs Java 17+ |
| Ubuntu | Jenkins LTS (official apt repo, key `jenkins.io-2026.key`) | 2.580.3 | CI/CD server |
| Jenkins | git 5.11.1, workflow-aggregator 608.v67378e9d3db_1, credentials-binding 728.v902a_273b_8947, timestamper 1042.v7996c05c9c96, pipeline-stage-view 2.41 (+ dependencies) | | Pipeline from SCM, secret files, timestamps, stage view |
| Ubuntu (user) | Python venv `~/.venvs/cloudbot` | Python 3.12.3 | Run the test suite inside Linux |

Nothing was purchased and no AWS resources were created.

---

## 3. Files created and modified

### In the repository

| File | New/changed | Purpose |
| --- | --- | --- |
| `.gitattributes` | New | Forces LF line endings for scripts, Jenkinsfile, Dockerfile, YAML, SQL and Python. Windows CRLF breaks bash with `$'\r': command not found` |
| `scripts/wsl/01-base-setup.sh` | New | Creates the user (no password: you set it), `/etc/wsl.conf` (systemd, default user), apt upgrade, tools |
| `scripts/wsl/02-ssh-setup.sh` | New | Installs sshd, adds the hardened drop-in `/etc/ssh/sshd_config.d/10-local-lab.conf`, installs `authorized_keys`, validates with `sshd -t`, switches from `ssh.socket` to `ssh.service` |
| `scripts/wsl/03-jenkins-setup.sh` | New | Java 21, Jenkins repo key and package, systemd override (127.0.0.1, port 8080, IPv4), `usermod -aG docker jenkins` |
| `scripts/wsl/04-jenkins-configure.sh` | New | Uses Jenkins' REST API and script console to install plugins, store `.env` as a Secret-file credential, and create or update the `cloud-chatbot` job |
| `scripts/wsl/jenkins-api.sh` | New | `lint`, `build`, `wait`, `log`, `last`, `creds` from the command line; the password or token never appears in process arguments |
| `scripts/verify_docker.sh` | New | 15 PASS/FAIL checks: health, non-root, network, DNS, TCP, MySQL isolation, volume, persistence across restart |
| `Jenkinsfile` | Rewritten | `DEPLOY_TARGET` (local/aws), `SIMULATE_FAILURE`, `pollSCM`, app-only deploy (`--no-deps`), version-aware health check, rollback, cleanup |
| `app.py`, `templates/index.html` | Changed | Badge shows the deployed version (`AI: mock · v6`); used to show the pipeline deploying a visible change |
| `tests/test_app.py` | Changed | New test `test_index_shows_deployed_version` (38 → 39 tests) |
| `README.md` | Changed | Status, Option C (local lab), new files, test counts, deploy links |
| `docs/local-deployment.md` | New | Complete local guide: setup, start/stop, Jenkins, troubleshooting, security |
| `docs/implementation-report.md` | Rewritten | This report. The previous AWS-oriented version is in Git history (commit `bc23f6c`) |
| `docs/deployment.md` | Kept | AWS guide, unchanged in this phase |

### Outside the repository (on this PC)

| Location | Change |
| --- | --- |
| `%APPDATA%\Docker\settings-store.json` | WSL integration on for Ubuntu-24.04 (backup: `settings-store.json.bak-before-wsl-integration`) |
| `C:\Users\<you>\.ssh\wsl_ubuntu_ed25519` (+ `.pub`) | New SSH key pair (private key: no passphrase yet) |
| `C:\Users\<you>\.ssh\config` / `known_hosts` | `wsl-ubuntu` host alias; pinned host key for `[127.0.0.1]:2222` |
| Ubuntu `/etc/wsl.conf` | `[boot] systemd=true`, `[user] default=sudharshan` |
| Ubuntu `/etc/ssh/sshd_config.d/10-local-lab.conf` | SSH hardening |
| Ubuntu `/etc/systemd/system/jenkins.service.d/override.conf` | Jenkins listen address, port, `preferIPv4Stack` |
| Ubuntu `/etc/apt/keyrings/jenkins-keyring.asc` + sources list | Official Jenkins repository |
| Ubuntu `~sudharshan/cloudbot`, `~/.venvs/cloudbot` | Clone + venv for Linux-side testing |
| Jenkins home `/var/lib/jenkins` (108 MB) | Plugins, credential `cloud-chatbot-env`, job `cloud-chatbot`, build history |

---

## 4. Important commands and what they do

| Command | Purpose |
| --- | --- |
| `wsl --install -d Ubuntu-24.04 --no-launch` | Download and register Ubuntu without opening an interactive first-run window |
| `wsl --set-default Ubuntu-24.04` | `wsl` and Docker Desktop integration use Ubuntu by default |
| `wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/01-base-setup.sh sudharshan` | Run a setup script as root inside Ubuntu, directly from the Windows project folder |
| `ps -p 1 -o comm=` | Show what runs as PID 1. `systemd` means services can start automatically |
| `docker version` / `docker compose version` (in Ubuntu) | Prove Ubuntu reaches Docker Desktop's engine |
| `ssh-keygen -t ed25519 -f ~/.ssh/wsl_ubuntu_ed25519` | Create a modern SSH key pair |
| `sshd -t` | Validate the SSH config before restarting, to avoid locking yourself out |
| `systemctl disable --now ssh.socket; systemctl enable --now ssh.service` | Ubuntu 24.04 starts sshd by socket activation, which ignores `Port`/`ListenAddress` in drop-ins; the classic service honours them |
| `ssh -o PreferredAuthentications=password wsl-ubuntu` | Negative test: password login must be refused |
| `ss -tln` (Ubuntu) / `netstat -ano \| findstr LISTENING` (Windows) | Which addresses and ports are listening (must be 127.0.0.1) |
| `systemctl edit jenkins` (as a file: `override.conf`) | Change Jenkins' settings without editing the packaged unit file |
| `sudo -u jenkins docker info` | Prove the Jenkins user can use Docker |
| `curl -K <config>` | Pass credentials to curl in a file (mode 600), so they don't appear in `ps` |
| `bash scripts/wsl/jenkins-api.sh lint Jenkinsfile` | Validate pipeline syntax on the server before pushing |
| `bash scripts/wsl/jenkins-api.sh build SIMULATE_FAILURE=deploy` | Start a build with parameters |
| `docker compose up -d --no-build --no-deps app` | Replace only the app container with an already-built image; MySQL untouched |
| `docker tag cloud-chatbot-app:latest cloud-chatbot-app:previous` | Bookmark the running version for rollback |
| `bash scripts/verify_docker.sh` | Full Docker network, isolation and persistence check |
| `git add --renormalize .` | Re-apply line-ending rules after adding `.gitattributes` |
| `git ls-files --eol` | Show line endings in the index and the working tree (all `lf`) |

---

## 5. Actual outputs and test results

### 5.1 Final verification run (Phase 8)

| # | Check | Result |
| --- | --- | --- |
| 1 | Ubuntu | `Ubuntu 24.04.5 LTS, kernel 6.18.33.1-microsoft-standard-WSL2, PID1=systemd, user=sudharshan` ✅ |
| 2 | SSH | `key login OK as sudharshan; sshd: active on 127.0.0.1:2222` ✅ |
| 3 | Docker from both sides | `Ubuntu -> engine 29.5.3`, `Windows -> engine 29.5.3`, `Docker Compose version v5.1.4` ✅ |
| 4 | Jenkins service | `service: active, boot: enabled, version: 2.580.3, java: openjdk version 21.0.13.1`; listening `127.0.0.1:8080` ✅ |
| 5 | Jenkins → Docker | `jenkins docker access: 29.5.3`; `groups=108(jenkins),1001(docker)` ✅ |
| 6 | Jenkins credential | `cloud-chatbot-env \| Secret file \| Chatbot .env (secrets for docker compose)` (no value shown) ✅ |
| 7 | Jenkins after 2 idle minutes | `HTTP 200` from Windows ✅ |
| 8 | Unit/API tests (Docker test image) | `39 passed, 11 skipped` ✅ (the 11 skipped are the MySQL and browser tests, run separately below) |
| 9 | MySQL integration tests (inside `chatbot-net`) | `10 passed in 4.06s` ✅ |
| 10 | Smoke test, run from Ubuntu over SSH | `12 passed/skipped, 0 failed` ✅ |
| 11 | Docker verification, run from Ubuntu over SSH | `15 passed, 0 failed` ✅ |
| 12 | Browser tests (Playwright + Edge) | `5 passed in 20.21s` ✅ |
| 13 | Windows listeners | `127.0.0.1:2222` and `127.0.0.1:8080` (wslrelay.exe), `127.0.0.1:5000` (com.docker.backend.exe); nothing on 3306; nothing on 0.0.0.0 ✅ |

```
$ docker compose ps
SERVICE   IMAGE                 STATUS                    PORTS
app       cloud-chatbot-app:6   Up 49 seconds (healthy)   127.0.0.1:5000->5000/tcp
db        mysql:8.4             Up 49 seconds (healthy)   3306/tcp, 33060/tcp

$ curl http://localhost:5000/api/health
{"ai_provider":"mock","database":"up","status":"ok","version":"6"}
```

(`Up 49 seconds` because `verify_docker.sh` had just restarted the stack to prove persistence.)

### 5.2 Docker verification script output (excerpt)

```
  [PASS] app runs as non-root (uid 10001)
  [PASS] GET /api/health -> database up
  [PASS] app and db both on cloud-chatbot_chatbot-net
  [PASS] app resolves service name 'db' -> 172.19.0.3 (Docker DNS)
  [PASS] app opens TCP connection to db:3306
  [PASS] db publishes no ports to the host
  [PASS] localhost:3306 refused
  [PASS] container outside the network cannot reach 'db'
  [PASS] MySQL data on named volume cloud-chatbot_mysql-data
  [PASS] conversation survived 'docker compose restart' (2 messages)
  [PASS] test conversation deleted
15 passed, 0 failed
```

### 5.3 SSH security tests

| Test | Expected | Actual |
| --- | --- | --- |
| Key login `ssh wsl-ubuntu` | Logged in | Logged in as `sudharshan` ✅ |
| Password login forced | Refused | `Permission denied (publickey)` ✅ |
| Root login with a valid key | Refused | Refused ✅ |
| Host key | Matches `known_hosts` | `SHA256:L53P8dRK2gn4D1I4sKUQ+GSfQsVb7YwA6mo0qx1VPwg` ✅ |
| Port 2222 on a non-loopback address | Not reachable | Only `127.0.0.1 wslrelay` listens; a test connection to `172.20.64.1:2222` failed ✅ |

### 5.4 Jenkins pipeline runs (Phase 7)

| Build | Started by | Parameter | Result | What it proved |
| --- | --- | --- | --- | --- |
| #1 | user | none | ❌ FAILURE | Found a real bug (`DEPLOY_AI_OVERRIDE: parameter not set`, section 6). Rollback correctly reported "No previous image exists"; the running app was unaffected |
| #2 | user | none | ✅ SUCCESS (22 s) | Full pipeline; log: "MySQL is healthy: replacing ONLY the app container"; health `version 2`; database uptime unchanged; existing conversations kept |
| #3 | **"Started by an SCM change"** | none | ✅ SUCCESS (33 s) | **Push → automatic deploy.** Version-badge commit pushed at 23:46:43, detected at 23:48:21 (~1.5 min); UI showed `AI: mock · v3` |
| #4 | user | `tests` | ❌ FAILURE (10 s, expected) | `ERROR: file or directory not found: tests/simulated_missing_test.py` → "Failed before deployment: the running version was not touched." App stayed on v3 |
| #5 | user | `deploy` | ❌ FAILURE (119 s, expected) | Broken config shipped → "Health check failed" → "Deployment failed: rolling back" → "Rollback is healthy."; health `version rollback-from-5`; MySQL untouched |
| #6 | user | none | ✅ SUCCESS (19 s) | Recovery; health `{"ai_provider":"mock","database":"up","status":"ok","version":"6"}` |

### 5.5 Real Gemini (after you added the key)

| Check | Result |
| --- | --- |
| Key valid (model metadata request) | HTTP 200, `models/gemini-flash-latest` ✅ |
| `gemini-flash-latest` generation | 1st call 89.8 s (over the app's 30 s limit), then HTTP 503 "overloaded" twice ⚠️ |
| `gemini-flash-lite-latest` generation | 1.7 s; follow-up answered from context ("Jenkins") ✅ → chosen as `GEMINI_MODEL` |
| Jenkins credential updated with the new `.env` (via your API token; no restart) | `credential cloud-chatbot-env stored (1350 bytes)` ✅ |
| Build #8 | SUCCESS; health `{"ai_provider":"gemini","database":"up","status":"ok","version":"8"}`; UI badge `AI: gemini · v8` ✅ |
| Live API chat | HTTP 200 in 3.5 s with a real answer; follow-up "Which CI tool did I say I'm learning?" → "Jenkins" (5.0 s); 4 messages stored in MySQL; test conversation deleted ✅ |

Image tags after build #6: `4 5 6 previous latest` (+ `test`). The cleanup step
keeps the 3 newest numbered tags. The runtime image is 229 MB; the test image is 247 MB.

---

## 6. Errors encountered and how they were resolved

| # | Error / issue | Cause | Resolution |
| --- | --- | --- | --- |
| 1 | PowerShell syntax errors with `wsl -- bash -c "..."` | Nested quotes are interpreted by PowerShell before bash sees them | Put the steps in script files (`scripts/wsl/*.sh`); for one-liners, use Git Bash with `MSYS_NO_PATHCONV=1` |
| 2 | `utf8NoBOM` encoding not found | Windows PowerShell 5.1 doesn't have it (PowerShell 7 does) | Wrote the files with `[IO.File]::WriteAllText` (UTF-8 without BOM) |
| 3 | Jenkins answered inside Ubuntu but not at `localhost:8080` from Windows | Java listened on `[::ffff:127.0.0.1]` (IPv6-mapped); WSL forwards only IPv4 localhost | `-Djava.net.preferIPv4Stack=true` in `JAVA_OPTS`; Windows then got HTTP 200 via `wslrelay` |
| 4 | Risk: scripts failing with `$'\r'` in Linux | Windows Git checks files out with CRLF | `.gitattributes` with `eol=lf`, then `git add --renormalize .`; verified `i/lf w/lf` for all files |
| 5 | A grouped commit chain aborted | `--renormalize` had pre-staged files, so they landed in the wrong commit | `git reset --soft origin/main` + `git reset` (nothing pushed yet), then 4 clean commits |
| 6 | Secret-scan one-liner: `[: -eq: unary operator expected` | Empty variable in `[ $x -eq 0 ]` | Rewrote it as a `while read` loop |
| 7 | **Build #1:** `DEPLOY_AI_OVERRIDE: parameter not set` | Jenkins **drops** environment variables set to `''`, and the shell step uses `set -u` | `${DEPLOY_AI_OVERRIDE:-}`; fixed in commit `7f480f5`, then build #2 passed |
| 8 | `jenkins-api.sh build` fallback never ran | curl returns 0 on HTTP errors without `-f` | Added `-f`; silenced noisy JSON errors while a build is queued |
| 9 | Deploy would recreate MySQL needlessly | Jenkins' workspace path differs from the Windows folder, so the `init.sql` bind mount changes db's config | Deploy replaces only `app` (`--no-deps`) when db is healthy |
| 10 | `jenkins-api.sh creds`: `curl: (3) bad range in URL` | curl treats `[ ]` in URLs as glob patterns | Added `-g` (`--globoff`) |
| 12 | Gemini replies timed out / 503 | `gemini-flash-latest` was overloaded on the free tier (90 s, then 503) | Switched `GEMINI_MODEL` to `gemini-flash-lite-latest` (≈2 s). Switch back in `.env` + update the Jenkins credential when you like |
| 13 | Jenkins token typed into the app `.env` | That file is uploaded to Jenkins as the app's secret, so the token would travel with every build | Moved to `C:\Users\<you>\.jenkins-cli.env` (outside the repo); `04-jenkins-configure.sh` now restarts Jenkins only if it installed plugins |
| 11 | `ssh wsl-ubuntu '...(...)...'` from PowerShell: `syntax error near '('` | PowerShell 5.1 strips the inner quotes of arguments passed to native programs | Pipe the commands to `ssh wsl-ubuntu bash -s`, or run them from Git Bash |

Earlier application-phase errors, such as CSP blocking Playwright's eval, the
raw-HTML/XSS fix, the `APP_BIND` fix and the MySQL auth plugin, are recorded in
the previous version of this report (`git show bc23f6c:docs/implementation-report.md`).

---

## 7. Local architecture

```
Windows 11
  Browser ──► localhost:5000 (app)    Browser ──► localhost:8080 (Jenkins)
  PowerShell ──► ssh wsl-ubuntu (127.0.0.1:2222)
        │                    │                          │
        │        wslrelay.exe forwards 127.0.0.1 ports into WSL
        │                    ▼                          ▼
        │   ┌─────────── WSL 2 · Ubuntu 24.04 (systemd) ───────────┐
        │   │  sshd :2222 (keys only)    Jenkins :8080 (Java 21)   │
        │   │                               │ docker CLI           │
        │   └───────────────────────────────┼──────────────────────┘
        │                                   ▼ /var/run/docker.sock
        │   ┌─────────── Docker Desktop engine ────────────────────┐
        └──►│  127.0.0.1:5000 ──► app (Gunicorn, uid 10001)        │
            │                      │  network cloud-chatbot_chatbot-net
            │                      ▼  DNS name "db", port 3306     │
            │                     db (MySQL 8.4, no host port)     │
            │                      │                               │
            │                      ▼ volume cloud-chatbot_mysql-data
            └──────────────────────────────────────────────────────┘
  Jenkins ──(outbound HTTPS, every ~2 min)──► GitHub sudharshan-05/cloudbot
  app ──(outbound HTTPS, only if AI_PROVIDER=gemini)──► Gemini API
```

---

## 8. Workflows

### 8.1 Application workflow (one chat message)

1. The browser sends `POST /api/chat {message, conversation_id?}` with its signed `session_id` cookie.
2. Flask validates the input: a non-empty string of at most 4000 characters and a valid id. Invalid input gets a 400.
3. The app loads the last 20 messages of that conversation from MySQL. Every query filters by `session_id`.
4. The provider (mock, or Gemini over HTTPS with a timeout and retries) produces the answer.
5. Question and answer are saved in **one transaction**. If the AI call failed, nothing is saved.
6. The JSON reply goes back. The browser escapes raw HTML, renders Markdown, sanitizes with DOMPurify, and the CSP blocks any script.

### 8.2 Docker networking workflow

1. `docker compose up` creates the bridge network `cloud-chatbot_chatbot-net` and attaches both containers.
2. Docker's built-in DNS resolves the service name `db` to the MySQL container's IP (172.19.0.3 in the last run). The app never uses an IP address.
3. Only `app` has a `ports:` entry, `127.0.0.1:5000→5000`. Docker Desktop forwards it to Windows localhost and into the WSL distro.
4. `db` has no published port: from the host, port 3306 is *connection refused*, and a container outside the network can't even resolve `db`.
5. MySQL's files live in the named volume, which survives `restart`, `down`/`up` and image rebuilds. Only `down -v` deletes it.

> **Analogy:** the Docker network is a private office with an internal phone
> directory. `app` dials "db" by name; the receptionist (Docker DNS) connects
> the call. The office has only one public door, port 5000 to the app, and
> the database room has no outside door at all.

### 8.3 SSH workflow

1. `ssh wsl-ubuntu` reads `~/.ssh/config`: 127.0.0.1, port 2222, user `sudharshan`, key `wsl_ubuntu_ed25519`.
2. `wslrelay.exe` forwards Windows `127.0.0.1:2222` into Ubuntu, where sshd listens on `127.0.0.1:2222`.
3. The client checks the server's host key against `known_hosts`, which prevents man-in-the-middle attacks.
4. The server sends a challenge that only the private key can sign; it checks the signature with `authorized_keys`. No password is ever sent.
5. Policy: only `AllowUsers sudharshan`, `PermitRootLogin no`, `PasswordAuthentication no`, `MaxAuthTries 3`.

### 8.4 Jenkins CI/CD workflow

```
git push ─► GitHub ◄─ pollSCM H/2 ─ Jenkins
Checkout ─► Build image :N ─► Run tests (test stage) ─► Deploy ─► Verify health (version == N)
                                  │ fail                  │ fail        │ fail
                                  ▼                       └──────┬──────┘
                       "nothing deployed"            rollback: :previous → app, health check
post cleanup (always): delete .env, delete test image, keep 3 newest tags, prune
```

- **Deploy details:**
  - `.env` comes from the Secret-file credential and is set to `chmod 600`.
  - `:latest` is re-tagged `:previous`, and `:N` becomes `:latest`.
  - If db is healthy, `compose up -d --no-build --no-deps app` replaces only the app container.
  - `APP_VERSION=N` is passed in so the health check can prove which build is answering.
- **Targets:**
  - `local` publishes on `127.0.0.1:5000`; `aws` publishes on `0.0.0.0:80`.
  - Chosen by the `DEPLOY_TARGET` parameter or the Jenkins setting `CHATBOT_TARGET`.
  - The same Jenkinsfile serves both.

---

## 9. Starting and stopping every service

The full table is in [local-deployment.md §3](local-deployment.md#3-starting-and-stopping-everything). In short:

| Service | Start | Stop |
| --- | --- | --- |
| Docker Desktop | Start menu (AutoStart is off) | Tray → Quit |
| Ubuntu | any `wsl` / `ssh wsl-ubuntu` command | `wsl --terminate Ubuntu-24.04` |
| App + MySQL | `docker compose up -d` | `docker compose stop` / `down` (**never `down -v`** unless you want to erase chats) |
| Jenkins | starts with Ubuntu; `sudo systemctl start jenkins` | `sudo systemctl stop jenkins` |
| SSH | starts with Ubuntu; `sudo systemctl start ssh` | `sudo systemctl stop ssh` |

---

## 10. Troubleshooting

See [local-deployment.md §7](local-deployment.md#7-troubleshooting) for the
full table. The issues that actually happened here: IPv6-mapped Jenkins
listener, CRLF line endings, `set -u` with empty Jenkins variables, PowerShell
quoting, curl URL globbing (all in section 6).

---

## 11. Pending tasks (local)

| # | Task | Who | How |
| --- | --- | --- | --- |
| 1 | ~~Ubuntu password~~ | ✅ done | `passwd -S` shows `P` (set) |
| 2 | ~~Jenkins wizard~~, ~~API token~~, ~~Gemini key~~ | ✅ done | Completed on 28 Dec 2026 (see 5.5) |
| 5 | Optional: passphrase on the SSH key | 🧑 you | `ssh-keygen -p -f $HOME\.ssh\wsl_ubuntu_ed25519` |
| 6 | Fix the Git email typo (`...@gmail.con`) | 🧑 you | `git config --global user.email "<correct address>"` (only affects future commits) |
| 7 | Optional cleanup of test conversations (17 conversations / 36 messages, mostly from tests) | 🧑 you | Delete them in the UI; never use `down -v` |
| 8 | Optional: Docker Desktop AutoStart | 🧑 you | Docker Desktop → Settings → General → "Start Docker Desktop when you sign in" |

---

## 12. Postponed AWS tasks ⏸

Fully documented in [deployment.md](deployment.md). None of these were done:

1. Launch an Ubuntu EC2 instance (free-tier eligible type), create a key pair, set a budget alert.
2. Security group: SSH 22 from your IP only, HTTP 80, Jenkins 8080 from your IP (+ GitHub hook ranges if you use webhooks). **No 3306.**
3. Install Docker Engine, Compose plugin, Java 21 and Jenkins on the instance (the steps in `03-jenkins-setup.sh` apply, minus the localhost bind).
4. `.env` on the server with `APP_BIND=0.0.0.0`, `APP_PORT=80`; the same Secret-file credential.
5. Jenkins: set `CHATBOT_TARGET=aws` (global property) or build with `DEPLOY_TARGET=aws`.
6. GitHub webhook (or keep SCM polling).
7. Verify with `scripts/smoke_test.py http://<public-ip>` and `scripts/verify_docker.sh http://localhost`.
8. **Clean up afterwards**: terminate the instance, release any Elastic IP, delete volumes and snapshots.

---

## 13. Security concerns and limitations

| Concern | Risk | Mitigation now / recommendation |
| --- | --- | --- |
| `jenkins` in the `docker` group | Effectively **root over Docker Desktop**: any job can mount the host filesystem | Jenkins bound to 127.0.0.1, single user. Never expose Jenkins; on shared servers use dedicated agents or rootless/remote builders |
| Jenkins API token stored in `C:\Users\<you>\.jenkins-cli.env` | Readable by anyone with access to your Windows account | Outside the repo; revoke it in Jenkins (your user → Security) if the PC is shared or the file leaks |
| Jenkins over plain HTTP | Credentials readable on the network | Acceptable on loopback only; HTTPS reverse proxy anywhere else |
| SSH private key without passphrase | A stolen laptop file = access to the lab VM | Add a passphrase (task 5); the server only listens on localhost |
| `.env` holds DB passwords (and later the Gemini key) | Leak via Git or logs | Git-ignored, Docker-ignored, Jenkins Secret file, deleted after each build, never printed; secret scan before every push |
| Public GitHub repository | Code (not secrets) is public | Verified no secrets are tracked; if a key ever leaks, **revoke it**, since deleting the commit isn't enough |
| Rollback is image-only | Database schema changes are not undone | Keep schema changes backwards-compatible |
| SCM polling delay | Up to ~2 minutes from push to build | Acceptable locally; webhooks on EC2 |
| WSL idle shutdown / reboots | Jenkins stops with the VM; Docker Desktop doesn't auto-start | Start Docker Desktop, then any `wsl` command (local-deployment §3) |
| No HTTPS, no user accounts, no rate limiting in the app | Fine for a local demo, not for the internet | See Q22 in section 15 |

---

## 14. Decisions made without explicit guidance

| Decision | Reason |
| --- | --- |
| Ubuntu **24.04 LTS** | Current LTS with the longest support; matches typical EC2 AMIs |
| SSH on **port 2222** and **127.0.0.1** | Avoids clashing with Windows' own OpenSSH (22) and keeps it private |
| `ssh.service` instead of Ubuntu's default `ssh.socket` | Socket activation ignores `Port`/`ListenAddress` drop-ins |
| Jenkins installed **natively** with apt (not in Docker) | Matches the official Linux install docs and the EC2 guide; simpler Docker access |
| **Java 21** | Supported by current Jenkins LTS, and the long-term default going forward |
| `-Djava.net.preferIPv4Stack=true` | Needed for Windows' localhost forwarding (error #3) |
| Configured Jenkins via its REST API/script console with the initial admin password | Repeatable and verifiable from the terminal; the wizard is left for you so you create your own account |
| Minimal plugin set (5 + dependencies) | Smaller attack surface; the wizard's "suggested plugins" can still be added |
| `.env` as a **Secret file** credential | One credential for all settings, same as the EC2 plan |
| `gemini-flash-lite-latest` instead of `gemini-flash-latest` | The default model was overloaded (90 s / 503); lite answers in ~2 s |
| **SCM polling `H/2`** instead of a webhook | You asked for no public exposure; `H` spreads load |
| Deploy only the `app` service when MySQL is healthy | Avoids needless MySQL restarts (error #9); database stays up during deploys |
| `SIMULATE_FAILURE` parameter | Lets you safely practise both failure paths on demand |
| Version number in the UI badge | A visible change to prove that a push really reached production |
| Kept 3 newest numbered images | Disk-space hygiene; `:previous` always kept for rollback |
| Replaced this report rather than appending | The task asked for a local-deployment report; the old AWS-plan report is preserved in Git history |

---

## 15. Interview concepts

**Q1. What is WSL 2 and how does it differ from a normal VM?**
A lightweight Hyper-V VM running a real Linux kernel, managed by Windows. It
starts in about a second, shares files (`/mnt/c`) and forwards localhost ports
to Windows. Unlike a full VM, you don't manage its hardware, but it is still
a separate network namespace (NAT).

**Q2. Why does systemd matter here?**
systemd (PID 1) starts and supervises services such as `jenkins` and `ssh`, restarts
them, and gives you `systemctl` and `journalctl`. Without it you'd have to
start daemons by hand every time Ubuntu boots.

**Q3. How can Ubuntu use Docker without Docker installed?**
Docker Desktop's WSL integration mounts its CLI and exposes the engine's socket
`/var/run/docker.sock` in the distro. The `docker` CLI is only a client and
talks to the engine over that socket.

**Q4. Why is adding `jenkins` to the `docker` group a security concern?**
Access to the Docker socket equals root: `docker run -v /:/host` can read or
modify anything. So anyone who can configure a Jenkins job controls the host.

**Q5. Binding to `127.0.0.1` vs `0.0.0.0`?**
`127.0.0.1` accepts connections from the same machine only; `0.0.0.0` accepts
connections on every network interface. Locally everything binds to
`127.0.0.1`; on EC2 the app binds `0.0.0.0` and the security group filters traffic.

**Q6. Why did Jenkins work inside Ubuntu but not from Windows?**
Java opened an IPv6 socket (`::ffff:127.0.0.1`). WSL's localhost relay only
forwards IPv4 loopback listeners. Forcing the IPv4 stack fixed it. It's a
real example of checking *which address* a service binds to with `ss -tlnp`.

**Q7. Key-based SSH: how does it work and why is it better?**
The server stores your public key. At login it challenges the client to sign
data with the private key, which never leaves your PC. No password crosses the
network, there's nothing to brute-force, and keys can be revoked one by one.

**Q8. Webhook vs SCM polling?**
A webhook means GitHub *pushes* an event to Jenkins: instant, but Jenkins must
be reachable from the internet. Polling means Jenkins *asks* GitHub
periodically: a short delay, but outbound-only. That's right for a private
machine. `H/2` hashes the job name to spread load.

**Q9. Walk me through your pipeline.**
Checkout and pick the target, build the image tagged with the build number,
build the test stage and run pytest in it, deploy with the secret `.env`
(tagging the current image `:previous`), then poll `/api/health` until it
reports the new version. If anything after deploy fails, it rolls back to
`:previous`. Cleanup always removes the secret and old images.

**Q10. How did you test the failure handling?**
With a `SIMULATE_FAILURE` parameter. `tests` made the test stage fail, so the
app wasn't touched (build #4). `deploy` shipped a broken config, so the health
check failed and the pipeline rolled back automatically (build #5). Health
then showed `rollback-from-5` and the database was untouched.

**Q11. Why does the health check compare the version?**
Right after `compose up`, the old container (or a crash-looping new one) could
still make `/api/health` look fine. Requiring `"version":"N"` proves build N is
serving traffic.

**Q12. Why deploy only the app container (`--no-deps`)?**
The database is stateful and has no reason to restart on an app release.
Replacing only `app` keeps MySQL up (uptime continued across builds 2–6) and
avoids Compose recreating `db` because of a different bind-mount path.

**Q13. What's an immutable, versioned image and why tag by build number?**
Each build produces `cloud-chatbot-app:N` that never changes. You always know
exactly what's running, and rolling back is just pointing back to an older tag.

**Q14. A Jenkins env var bug broke build #1. What happened?**
Setting `env.X = ''` in Jenkins *removes* the variable, and the `sh` step ran
with `set -u`, which aborts on unset variables. The fix was `${X:-}`. Lesson:
pipelines need the same defensive shell habits as any script.

**Q15. Why `.gitattributes`?**
Windows Git converts LF to CRLF on checkout. Bash then sees `\r` at line ends
and fails with `$'\r': command not found`. `eol=lf` keeps scripts runnable in
Linux containers, WSL and EC2.

**Q16. How are secrets handled end-to-end?**
`.env` is never in Git or the image. Jenkins stores it encrypted as a Secret
file, writes it to the workspace with mode 600 only during deploy, and deletes
it in `post { cleanup }`. Scripts pass passwords to curl via a config file, not
argv. I scan for secrets before every push.

**Q17. How do containers find each other?**
Through Docker's embedded DNS on a user-defined bridge network. The service
name `db` resolves to the container's current IP, which changed from .2 to .3
after a restart. That's why you never hard-code IPs.

**Q18. How did you prove MySQL isn't exposed?**
No `ports:` on `db`. `localhost:3306` is refused, `netstat` on Windows shows
nothing on 3306, and a container outside the network can't resolve `db`.

**Q19. How does data survive deployments?**
MySQL writes to the named volume `cloud-chatbot_mysql-data`. Containers are
disposable; the volume isn't. Verified by restart tests and six deployments
that kept every conversation.

**Q20. What would change to move this to AWS?**
Only infrastructure. Ubuntu on EC2 instead of WSL, Docker Engine instead of
Docker Desktop, a security group instead of localhost binding, and
`DEPLOY_TARGET=aws` so the app binds `0.0.0.0:80`. A webhook could replace
polling. The application, images, Compose file and Jenkinsfile stay the same.

**Q21. Two-tier vs three-tier?**
Here Flask serves both UI and API (tier 1) and MySQL is the data tier (tier 2).
A three-tier version adds a separate web tier, such as Nginx or a CDN serving
static files and proxying to the app.

**Q22. What would you improve for production?**
HTTPS (Nginx/ALB), a managed DB (RDS), secrets in Secrets Manager, images in
ECR, infrastructure as code (Terraform), CloudWatch logs and alarms, user
authentication, rate limiting, and blue/green or rolling deployments on ECS/EKS.

### Resume bullets (true as of today)

- Built a two-tier AI chatbot (Flask, JavaScript, MySQL, Gemini/mock) with
  session-isolated history and defence-in-depth security (parameterized SQL,
  DOMPurify + CSP, environment-based secrets).
- Containerized it with a multi-stage, non-root Docker image and Docker
  Compose (private network, persistent volume, health-gated startup), with 15
  automated network, isolation and persistence checks.
- Set up a local DevOps environment on Ubuntu (WSL 2): hardened key-only SSH,
  Jenkins LTS under systemd, and a declarative pipeline that auto-deploys on
  every GitHub push, with a version-aware health check and an automatic
  rollback that was tested.

> Add "deployed on AWS EC2" only after you actually do it.
