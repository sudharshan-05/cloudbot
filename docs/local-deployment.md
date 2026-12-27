# Local Deployment: Windows + Ubuntu (WSL 2) + Docker Desktop + Jenkins

This guide runs the **whole project on one Windows PC**: the two-tier app,
an SSH server, and a Jenkins CI/CD pipeline that builds, tests and deploys
every change pushed to GitHub. Nothing is reachable from outside the PC and
nothing costs money.

It is the local version of [deployment.md](deployment.md), which covers AWS EC2.
The two guides use the same `Jenkinsfile`, `compose.yaml` and `.env` settings.

> **Analogy:** the AWS plan rents a computer in Amazon's data centre.
> This plan builds the same setup inside a "computer within your computer".
> WSL 2 is a lightweight Ubuntu virtual machine that Windows starts on demand,
> and it plays the role of the EC2 server.

---

## 1. What runs where

```
Windows 11 (your PC)
  Browser ──► http://localhost:5000 ─────────────────────────────┐
  Browser ──► http://localhost:8080 ──────────┐                  │
  ssh wsl-ubuntu ──► 127.0.0.1:2222 ──┐       │                  │
                                      ▼       ▼                  │
  ┌──────────── WSL 2: Ubuntu 24.04 ───────────────┐             │
  │  sshd     127.0.0.1:2222   (keys only)         │             │
  │  Jenkins  127.0.0.1:8080   (systemd service)   │             │
  │     └── docker CLI ──┐                         │             │
  └──────────────────────┼─────────────────────────┘             │
                         ▼  /var/run/docker.sock                 │
  ┌──────────── Docker Desktop engine ─────────────────────────┐ │
  │  network: cloud-chatbot_chatbot-net                        │ │
  │   ┌──────────────────┐  db:3306   ┌──────────────────┐     │ │
  │   │ app (Gunicorn)   │ ─────────► │ db (MySQL 8.4)   │     │ │
  │   │ port 5000        │            │ no published port│     │ │
  │   └────────▲─────────┘            └────────┬─────────┘     │ │
  │            │                               ▼               │ │
  │            │                 volume cloud-chatbot_mysql-data │
  └────────────┼───────────────────────────────────────────────┘ │
               └──── published on 127.0.0.1:5000 ◄───────────────┘

  Jenkins ──► GitHub: "any new commits?" every ~2 min (outbound only)
```

| Service | Where it runs | Address | Reachable from |
| --- | --- | --- | --- |
| Chatbot app | Docker container `app` | `127.0.0.1:5000` | this PC only |
| MySQL | Docker container `db` | `db:3306` inside the Docker network | the `app` container only |
| Jenkins | Ubuntu (systemd service) | `127.0.0.1:8080` | this PC only |
| SSH server | Ubuntu (systemd service) | `127.0.0.1:2222` | this PC only |

**Why there is no webhook:** GitHub can't reach a PC behind a home router, and
opening a public tunnel would expose Jenkins to the internet. Instead Jenkins
**polls**: about every 2 minutes it asks GitHub "any new commits?" Polling
only makes outbound requests, so nothing is exposed.

---

## 2. One-time setup

The `scripts/wsl/` folder automates every step. Each script explains what it
changes and is safe to run again. Run the commands from **PowerShell, in the
project folder**. Inside Ubuntu, that folder is
`/mnt/c/Users/<you>/OneDrive/Desktop/EC2/cloud-chatbot` (`C:` is mounted at `/mnt/c`).

### 2.1 Ubuntu in WSL 2

```powershell
wsl --install -d Ubuntu-24.04 --no-launch     # downloads Ubuntu (admin prompt possible)
wsl --set-default Ubuntu-24.04
wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/01-base-setup.sh <linux-username>
wsl -d Ubuntu-24.04 -u root passwd <linux-username>   # YOU choose the password (needed for sudo)
```

`01-base-setup.sh` creates your user and turns on systemd, which starts
services such as Jenkins and SSH automatically. It also makes your user the
default login, updates Ubuntu and installs everyday tools such as git, curl,
jq, htop and net-tools.

### 2.2 Docker Desktop WSL integration

Docker Desktop → **Settings → Resources → WSL integration** → turn on
**Ubuntu-24.04** → Apply & restart. Then check from Ubuntu:

```bash
docker version --format '{{.Server.Version}}'   # engine version, e.g. 29.5.3
docker compose version
```

Ubuntu doesn't run its own Docker engine. Its `docker` command talks to
Docker Desktop's engine through the socket `/var/run/docker.sock`, so
PowerShell and Ubuntu see the **same** containers, images and volumes.

### 2.3 SSH server (key-only, localhost-only)

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\wsl_ubuntu_ed25519 -C "wsl-lab"
wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/02-ssh-setup.sh <linux-username> /mnt/c/Users/<you>/.ssh/wsl_ubuntu_ed25519.pub
```

Then add this to `C:\Users\<you>\.ssh\config`:

```
Host wsl-ubuntu
    HostName 127.0.0.1
    Port 2222
    User <linux-username>
    IdentityFile ~/.ssh/wsl_ubuntu_ed25519
    IdentitiesOnly yes
```

Now `ssh wsl-ubuntu` logs in. The server listens only on 127.0.0.1, accepts
keys only (no passwords), refuses root and allows only your user. These are
the same rules you'd use on EC2.

> **Analogy:** a password is a code anyone can try to guess. A key pair is a
> physical key: the lock (public key) is installed on the server, and only the
> holder of the matching key (private key, which never leaves your PC) gets in.

### 2.4 Jenkins

```powershell
wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/03-jenkins-setup.sh
wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/04-jenkins-configure.sh /mnt/c/Users/<you>/OneDrive/Desktop/EC2/cloud-chatbot/.env
```

`03-jenkins-setup.sh` does the following:
- installs Java 21 and Jenkins LTS from the official signed apt repository;
- makes Jenkins listen on 127.0.0.1:8080 only, through the systemd override
  `/etc/systemd/system/jenkins.service.d/override.conf`;
- forces IPv4, which Windows' localhost forwarding needs;
- adds the `jenkins` user to the `docker` group.

`04-jenkins-configure.sh` installs the plugins, stores `.env` as the
**Secret file** credential `cloud-chatbot-env` and creates the pipeline job
`cloud-chatbot`.

**Finish the setup wizard. You have to do this step yourself.**
1. Open <http://localhost:8080>.
2. Get the unlock password:
   `wsl -d Ubuntu-24.04 -u root -- cat /var/lib/jenkins/secrets/initialAdminPassword`
3. Choose **Install suggested plugins**.
4. **Create your own admin user**, with a strong password.
5. Keep the Jenkins URL as `http://localhost:8080/`.
6. Recommended: delete the old `admin` account under Manage Jenkins → Users.
7. For command-line use, create an API token on your user page (your name →
   Security → API Token).

> ⚠️ **Security: what `docker` group membership means.** A user in the
> `docker` group can start a container that mounts the host's disk, so it is
> **effectively root** on the Docker host. Here, anyone who can run a Jenkins
> job controls Docker Desktop. That is acceptable for a single-user lab where
> Jenkins is bound to localhost and only you have an account. It is the main
> reason Jenkins must **never** be exposed publicly without HTTPS, strong
> authentication and restricted job permissions.

---

## 3. Starting and stopping everything

| Service | Start | Stop | Status |
| --- | --- | --- | --- |
| Docker Desktop | Start menu → Docker Desktop. AutoStart is off, so start it after each reboot | Tray icon → Quit | `docker info` |
| Ubuntu (WSL 2) | Starts on demand with any `wsl` or `ssh wsl-ubuntu` command | `wsl --terminate Ubuntu-24.04`; `wsl --shutdown` stops all distros | `wsl -l -v` |
| App + MySQL | `docker compose up -d` (in the project folder) | `docker compose stop` (keeps containers) or `docker compose down` (removes containers, **keeps data**) | `docker compose ps` |
| Jenkins | `sudo systemctl start jenkins` (starts with Ubuntu automatically) | `sudo systemctl stop jenkins` | `systemctl status jenkins` |
| SSH server | `sudo systemctl start ssh` (starts with Ubuntu automatically) | `sudo systemctl stop ssh` | `systemctl status ssh` |

**Order after a reboot:**
1. Start Docker Desktop.
2. Run `wsl -d Ubuntu-24.04 -- true` to boot Ubuntu, which starts Jenkins and SSH.
3. The `app` and `db` containers restart by themselves (`restart: unless-stopped`).

**Never run `docker compose down -v` unless you want to delete all chats.**
`-v` removes the `mysql-data` volume.

> **Note on WSL idle shutdown:** WSL stops a distro after a period without
> activity. Jenkins and SSH keep running while Ubuntu is up. If Jenkins
> doesn't answer, any `wsl` command starts Ubuntu again. The app and MySQL
> containers belong to Docker Desktop, so they don't depend on Ubuntu running.

---

## 4. Using the chatbot

Open <http://localhost:5000>. The sidebar badge shows the provider and the
deployed version, for example `AI: mock · v6`, where `v6` is Jenkins build #6.

```powershell
curl.exe http://localhost:5000/api/health
# {"ai_provider":"mock","database":"up","status":"ok","version":"6"}
```

### Switching to Gemini (when you have a key)

1. Create a free key at <https://aistudio.google.com/apikey>.
2. In `.env`, set `AI_PROVIDER=gemini` and `GEMINI_API_KEY=<key>`. Never commit `.env`.
3. Give Jenkins the new `.env`, since it deploys from its own copy:
   ```powershell
   wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/04-jenkins-configure.sh /mnt/c/Users/<you>/OneDrive/Desktop/EC2/cloud-chatbot/.env
   ```
   After the wizard the script needs your Jenkins API token. Keep it **out of
   the project `.env`** (that file is uploaded to Jenkins) in
   `C:\Users\<you>\.jenkins-cli.env` (`JENKINS_USER=...`, `JENKINS_TOKEN=...`) and load it first:
   inside Ubuntu `set -a; . /mnt/c/Users/<you>/.jenkins-cli.env; set +a`, then run the script as root.
   It restarts Jenkins only if it had to install plugins.
4. Run the job (**Build with Parameters → Build**). The badge then shows `AI: gemini`.

---

## 5. The CI/CD pipeline

```
git push ──► GitHub ◄── poll (~2 min) ── Jenkins (Ubuntu)
                                           │
 Checkout ─► Build image ─► Run tests ─► Deploy ─► Verify health ─► ✔ success
                               │            │           │
                               ✖            └───── ✖ ───┴─► rollback to :previous
                       (nothing deployed)
```

| Stage | What happens |
| --- | --- |
| Checkout | Clones the commit and picks the target: `local` gives 127.0.0.1:5000, `aws` gives 0.0.0.0:80 |
| Build image | `docker build --target runtime -t cloud-chatbot-app:<build#>` |
| Run tests | Builds the `test` stage of the Dockerfile and runs pytest inside it |
| Deploy | Copies the secret `.env` from the credential and tags the running image `:previous`. If MySQL is healthy it replaces **only** the app container (`--no-deps app`), so the database is never restarted |
| Verify health | Polls `/api/health` until it reports `"version":"<build#>"`, which proves the new build is the one answering |
| post failure | If deployment had started: re-deploys `:previous` and checks health. If tests failed: nothing was touched |
| post cleanup | Always deletes `.env` from the workspace, removes the test image and keeps the 3 newest numbered images |

### Job parameters (Build with Parameters)

| Parameter | Values | Use |
| --- | --- | --- |
| `DEPLOY_TARGET` | `default`, `local`, `aws` | `default` uses the Jenkins environment variable `CHATBOT_TARGET`, or `local` when it isn't set. On EC2, set `CHATBOT_TARGET=aws` once (Manage Jenkins → System → Global properties) |
| `SIMULATE_FAILURE` | `none`, `tests`, `deploy` | Practice failure handling. `tests` makes the test stage fail. `deploy` ships a broken config, so the health check fails and the rollback runs |

> Polling builds always use the default values (`none` and `default`).

### Deploying a change (the everyday workflow)

```powershell
# edit code, then:
.\.venv\Scripts\python.exe -m pytest -q        # quick local check
git add <files>; git commit -m "feat: ..."; git push
# within ~2 minutes: Jenkins → cloud-chatbot → a new build "Started by an SCM change"
curl.exe http://localhost:5000/api/health      # "version" = the new build number
```

### Command-line helper (inside Ubuntu)

```bash
cd /mnt/c/Users/<you>/OneDrive/Desktop/EC2/cloud-chatbot
export JENKINS_USER=<you> JENKINS_TOKEN=<api-token>   # after the wizard
bash scripts/wsl/jenkins-api.sh lint Jenkinsfile              # syntax check
bash scripts/wsl/jenkins-api.sh build SIMULATE_FAILURE=none   # start a build
bash scripts/wsl/jenkins-api.sh wait 7                        # wait for build #7
bash scripts/wsl/jenkins-api.sh log 7 | tail -40              # console output
bash scripts/wsl/jenkins-api.sh last
bash scripts/wsl/jenkins-api.sh creds                         # credential IDs only
```

The token is passed to curl through a temporary config file (mode 600), not
on the command line, so it doesn't show up in `ps` output.

### Manual deployments and Jenkins share the same stack

`compose.yaml` sets `name: cloud-chatbot`, so `docker compose` run from the
Windows folder and from Jenkins' workspace manages the **same** containers,
network (`cloud-chatbot_chatbot-net`) and volume (`cloud-chatbot_mysql-data`).

- **Let Jenkins do the deployments.** If you run `docker compose up -d --build`
  by hand, you overwrite the `:latest` tag and the version shows as `dev`.
  The next Jenkins build fixes that.
- **To change only the app by hand:** `docker compose up -d --no-deps app`.
  Without `--no-deps`, Compose may recreate `db`, because the
  `database/init.sql` mount comes from a different folder. The data is safe
  in the volume, but MySQL restarts for nothing.

---

## 6. Verifying the setup

```powershell
# Unit/API tests (39 passed, 11 skipped)
.\.venv\Scripts\python.exe -m pytest -q
# Smoke test against the running app (12 checks)
python scripts\smoke_test.py http://localhost:5000
# MySQL integration tests inside the Docker network (10 tests)
docker build --target test -t cloud-chatbot-app:test .
docker run --rm --network cloud-chatbot_chatbot-net --env-file .env -e MYSQL_TEST_HOST=db cloud-chatbot-app:test python -m pytest -q tests/test_mysql_integration.py
```

```bash
# Docker networking, isolation and persistence (15 checks; restarts the stack once)
ssh wsl-ubuntu
cd /mnt/c/Users/<you>/OneDrive/Desktop/EC2/cloud-chatbot && bash scripts/verify_docker.sh
```

Check that nothing listens publicly. Every line should show `127.0.0.1`,
never `0.0.0.0`:

```powershell
netstat -ano | findstr LISTENING | findstr ":5000 :8080 :2222 :3306"
```

---

## 7. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `docker: command not found` in Ubuntu | WSL integration is off, or Docker Desktop isn't running | Start Docker Desktop and enable Ubuntu-24.04 under Settings → Resources → WSL integration |
| `permission denied ... docker.sock` | The user isn't in the `docker` group, or the group change isn't active yet | `sudo usermod -aG docker <user>`, then `wsl --terminate Ubuntu-24.04` |
| Jenkins works inside Ubuntu but not at `localhost:8080` in Windows | Java listens on an IPv6-mapped address, which WSL doesn't forward | Keep `-Djava.net.preferIPv4Stack=true` in the override, then `sudo systemctl restart jenkins` |
| Jenkins page doesn't load at all | Ubuntu stopped (idle) or Jenkins is still starting | `wsl -d Ubuntu-24.04 -- systemctl status jenkins`; startup takes about 30 seconds |
| Build fails with `docker: permission denied` | Jenkins started before it was added to the `docker` group | `sudo systemctl restart jenkins` |
| Build fails at `withCredentials` | The credential `cloud-chatbot-env` is missing | Re-run `04-jenkins-configure.sh` |
| `parameter not set` in a `sh` step | Jenkins drops environment variables set to `''`, and `set -u` rejects unset ones | Use `${VAR:-}` (already fixed in this Jenkinsfile) |
| `$'\r': command not found` | The script has Windows (CRLF) line endings | `.gitattributes` forces LF. Re-checkout or run `sed -i 's/\r$//' file` |
| No build after a push | Polling runs every ~2 minutes, and the job must have run once to register the trigger | Wait, or check *Git Polling Log* on the job page |
| `ssh wsl-ubuntu` hangs or is refused | Ubuntu is stopped, or `ssh.socket` is still active instead of `ssh.service` | Run any `wsl` command, then `sudo systemctl status ssh` |
| `Permission denied (publickey)` | Wrong key or permissions | `ssh -v wsl-ubuntu`. The server needs `~/.ssh` at 700 and `authorized_keys` at 600 |
| Gemini replies time out or say the service is busy (503) | The chosen model is overloaded (happened with `gemini-flash-latest`) | Use `GEMINI_MODEL=gemini-flash-lite-latest`, update the Jenkins credential, rebuild |
| App unhealthy after deploy | Bad `.env` value or code error | `docker compose logs --tail=50 app`. The pipeline has already rolled back |
| Port 5000 already in use | Another program, such as `python app.py`, holds it | Stop it, or set `APP_PORT` in `.env` |

---

## 8. Security summary for this local setup

- **Nothing is published to the network.** The app, Jenkins and SSH bind to
  127.0.0.1 only, and MySQL has no published port at all. Verified with
  `netstat` from Windows.
- **No secrets in Git.** `.env` is in `.gitignore` and `.dockerignore`.
  Jenkins keeps it as an encrypted Secret-file credential and deletes the
  workspace copy after every build.
- **SSH uses keys only.** Passwords and root login are disabled, one user is
  allowed, and it listens on localhost.
- **The `jenkins` user in the `docker` group is effectively root on Docker.**
  That is acceptable for a single-user lab, but don't expose Jenkins.
- **The SSH private key has no passphrase** for convenience. Add one with
  `ssh-keygen -p -f $HOME\.ssh\wsl_ubuntu_ed25519`.
- **Jenkins is HTTP-only.** That's fine on localhost; it would need HTTPS anywhere else.

---

## 9. Moving to AWS later

Nothing in the application changes. Follow [deployment.md](deployment.md).
The differences from this setup:

| Local (this guide) | AWS EC2 |
| --- | --- |
| Ubuntu in WSL 2 | Ubuntu EC2 instance |
| Docker Desktop's engine | Docker Engine installed on the instance |
| `APP_BIND=127.0.0.1`, `APP_PORT=5000` | `APP_BIND=0.0.0.0`, `APP_PORT=80`, filtered by the security group |
| Jenkins parameter `DEPLOY_TARGET=local` | `CHATBOT_TARGET=aws` or `DEPLOY_TARGET=aws` |
| SSH on 127.0.0.1:2222 with your own key | SSH on port 22 with the EC2 key pair, from your IP only |
| SCM polling | GitHub webhook (Jenkins reachable from GitHub's IP ranges) or polling |
