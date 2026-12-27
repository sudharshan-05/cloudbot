# Deployment Guide: AWS EC2 + Docker Compose + Jenkins

This guide takes the chatbot from your Windows laptop to a public URL on AWS,
then automates every future deployment with Jenkins.

Work through the parts in order:

1. [AWS concepts in five minutes](#1-aws-concepts-in-five-minutes)
2. [Costs and a budget alert (do this first)](#2-costs-and-a-budget-alert-do-this-first)
3. [Launch the EC2 instance](#3-launch-the-ec2-instance)
4. [Connect with SSH from Windows](#4-connect-with-ssh-from-windows)
5. [Prepare the server and install Docker](#5-prepare-the-server-and-install-docker)
6. [Deploy the app manually](#6-deploy-the-app-manually)
7. [Install and configure Jenkins](#7-install-and-configure-jenkins)
8. [Create the pipeline and GitHub webhook](#8-create-the-pipeline-and-github-webhook)
9. [Day-to-day operations](#9-day-to-day-operations)
10. [Clean up all AWS resources](#10-clean-up-all-aws-resources)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. AWS concepts in five minutes

| Term | What it means here |
| --- | --- |
| **Region** | The data-centre location, for example `ap-south-1` (Mumbai) or `us-east-1`. Pick one near you and always use the same one: resources in one region are invisible from the others. |
| **EC2 instance** | A virtual machine you rent by the second. |
| **AMI** (Amazon Machine Image) | The disk image the VM boots from. We use **Ubuntu Server 24.04 LTS**. |
| **Instance type** | The VM's size, CPU and RAM, for example `t3.micro` (2 vCPU, 1 GB) or `t3.small` (2 vCPU, 2 GB). |
| **Key pair** | An SSH key. AWS keeps the public half and you download the private half (`.pem`) **once**. Lose it and you can't log in. |
| **Public IP** | The internet address of the VM. It **changes** each time the instance is stopped and started, unless you attach an Elastic IP. |
| **Private IP** | The address inside your VPC (for example `172.31.x.x`). Only other AWS resources in the VPC can reach it. |
| **Security group** | A firewall around the instance. All inbound traffic is denied unless a rule allows it. |
| **EBS volume** | The instance's virtual hard disk. It is billed even while the instance is stopped. |

How the pieces fit:

```
 Your browser ──HTTP :80──►  Security group  ──►  EC2 (Ubuntu)
 Your laptop  ──SSH  :22──►  (firewall)            ├─ Docker: app container  (port 80 → 5000)
 GitHub       ──HTTP :8080─►                       ├─ Docker: mysql container (no public port)
                                                    └─ Jenkins (port 8080)
```

---

## 2. Costs and a budget alert (do this first)

**Which instance size to pick:** the app plus MySQL fit in 1 GB of RAM. Jenkins
needs about 1 GB on top of that. For this project, use an instance with **at
least 2 GB of RAM** (`t3.small`) and add a 2 GB swap file (step 5).

**Free tier:** AWS free-tier rules depend on when your account was created.
Newer accounts get credits and a list of eligible instance types. In the
launch wizard, the instance type list shows a **"Free tier eligible"** label:
use one of those with 2 GB or more if one is offered. Otherwise `t3.small`
costs roughly US$0.02/hour, about US$15/month if left running 24×7.

Other things that cost money:

| Item | Approx. cost | How to avoid surprise bills |
| --- | --- | --- |
| Running instance | per second while running | **Stop** it when you're not working on it |
| EBS disk (20 GB gp3) | ~US$1.60/month, even when stopped | Delete it at the end (step 10) |
| Public IPv4 address | ~US$0.005/hour while assigned | Stop/terminate when idle |
| Elastic IP | same as above, **plus** charged when not attached | Release it when you're done |
| Gemini API | free tier (rate limited) | Stay on the free tier; no card needed |

**Create a budget alert now:**

1. AWS Console → search **Budgets** → **Create budget**.
2. Choose **Use a template** → **Zero spend budget** (alerts at the first cent)
   or **Monthly cost budget** with, for example, US$5.
3. Enter your email and create it.

You'll get an email as soon as anything starts costing money.

---

## 3. Launch the EC2 instance

AWS Console → **EC2** → check the region (top-right) → **Launch instance**.

| Setting | Value |
| --- | --- |
| Name | `cloud-chatbot` |
| AMI | **Ubuntu Server 24.04 LTS**, 64-bit (x86) |
| Instance type | `t3.small`, or a free-tier-eligible type with ≥ 2 GB RAM |
| Key pair | **Create new key pair** → name `cloud-chatbot-key`, type ED25519, format **.pem** → it downloads automatically |
| Network → Security group | **Create security group**, rules below |
| Storage | **20 GiB gp3** (Docker images and Jenkins need space; 8 GB fills up fast) |

**Security group inbound rules:**

| Type | Port | Source | Why |
| --- | --- | --- | --- |
| SSH | 22 | **My IP** | Only your current IP can log in |
| HTTP | 80 | Anywhere (0.0.0.0/0) | The public chatbot |
| Custom TCP | 8080 | **My IP** | Jenkins UI (see section 8 for the webhook) |

Do **not** open 3306 (MySQL). The database is reachable only inside Docker's
private network.

Click **Launch instance**. When **Instance state** is *Running* and
**Status checks** show *2/2 passed*, copy the **Public IPv4 address**.

> **Your IP changes?** If SSH suddenly times out, your home IP probably
> changed. Edit the security group and select *My IP* again.

---

## 4. Connect with SSH from Windows

Windows 10 and 11 include OpenSSH. In **PowerShell**:

```powershell
# 1. Move the key somewhere safe (not OneDrive, not the project folder)
mkdir $HOME\.ssh -Force
Move-Item $HOME\Downloads\cloud-chatbot-key.pem $HOME\.ssh\

# 2. SSH refuses keys that other users can read: restrict it to you only
icacls $HOME\.ssh\cloud-chatbot-key.pem /inheritance:r
icacls $HOME\.ssh\cloud-chatbot-key.pem /grant:r "$($env:USERNAME):(R)"

# 3. Connect (the user name for Ubuntu AMIs is "ubuntu")
ssh -i $HOME\.ssh\cloud-chatbot-key.pem ubuntu@<PUBLIC_IP>
```

Type `yes` the first time to trust the host. You should see a prompt like
`ubuntu@ip-172-31-5-20:~$`. The number in it is your **private** IP.

---

## 5. Prepare the server and install Docker

All commands from here on run **on the EC2 instance**.

```bash
# Update the OS
sudo apt-get update && sudo apt-get upgrade -y

# Add a 2 GB swap file (stops out-of-memory crashes on small instances)
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h
```

Install Docker Engine and the Compose plugin from Docker's official repository:

```bash
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Let the ubuntu user run docker without sudo
sudo usermod -aG docker ubuntu
exit
```

SSH in again (group changes apply on a new login) and verify:

```bash
docker run --rm hello-world
docker compose version
```

---

## 6. Deploy the app manually

Do one manual deployment first. It proves the server works before Jenkins
gets involved.

```bash
cd ~
git clone https://github.com/sudharshan-05/cloudbot.git
cd cloudbot
cp .env.example .env

# Generate three random secrets and print them
for n in SECRET_KEY MYSQL_ROOT_PASSWORD MYSQL_PASSWORD; do
  echo "$n=$(openssl rand -hex 24)"
done

nano .env
```

In `nano`, paste the three generated values over the placeholders and set:

```
APP_PORT=80
APP_BIND=0.0.0.0
AI_PROVIDER=gemini
GEMINI_API_KEY=<your key>
```

(Keep `AI_PROVIDER=mock` if you don't have a key yet. `APP_BIND=0.0.0.0` publishes
the app on the server's network interface. Without it the app only answers
`curl` on the server itself.)

Save with **Ctrl+O, Enter**, exit with **Ctrl+X**. Then:

```bash
chmod 600 .env                     # only you can read the secrets
docker compose up -d --build       # first build takes 1-3 minutes
docker compose ps                  # both services should be "healthy"
curl http://localhost/api/health   # {"status":"ok","database":"up",...}
python3 scripts/smoke_test.py http://localhost   # 12 checks, expect "0 failed"
```

From your laptop you can also run `python scripts\smoke_test.py http://<PUBLIC_IP>`
to test through the security group. Add `--skip-chat` to save Gemini quota.

Open **http://\<PUBLIC_IP\>** in your browser. 🎉

> Use only letters and digits in passwords inside `.env`: Docker Compose
> treats `$` as the start of a variable.

### Get a free Gemini API key

1. Go to <https://aistudio.google.com/apikey> and sign in with a Google account.
2. Click **Create API key** and copy it.
3. Put it in `.env` as `GEMINI_API_KEY=...` and set `AI_PROVIDER=gemini`.
4. Apply the change: `docker compose up -d` (it recreates the app container).

The free tier is rate limited. If you see *"rate limit was reached"*, wait a
minute. To use a specific model, set `GEMINI_MODEL` (for example
`gemini-2.5-flash`). Model names are listed in AI Studio.

### Check that data persists

```bash
# Send a message in the browser, then:
docker compose restart          # restart both containers
docker compose down && docker compose up -d   # even remove and recreate them
```

Reload the page: your conversations are still there. They live in the
`cloud-chatbot_mysql-data` volume. Only `docker compose down -v` deletes it.

---

## 7. Install and configure Jenkins

Jenkins runs directly on the instance (not in a container) and uses the host's
Docker to build and deploy. These commands follow
<https://www.jenkins.io/doc/book/installing/linux/>; check that page if apt
reports a key error, because Jenkins rotates its signing key from time to time.

```bash
# Java 21 (Jenkins requires Java 21 or later)
sudo apt-get update
sudo apt-get install -y fontconfig openjdk-21-jre
java -version

# Jenkins LTS repository and package
sudo wget -O /etc/apt/keyrings/jenkins-keyring.asc \
  https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc]" \
  https://pkg.jenkins.io/debian-stable binary/ | sudo tee \
  /etc/apt/sources.list.d/jenkins.list > /dev/null
sudo apt-get update
sudo apt-get install -y jenkins

# Allow Jenkins to use Docker, then restart it
sudo usermod -aG docker jenkins
sudo systemctl restart jenkins
sudo systemctl status jenkins --no-pager

# The one-time admin password for the setup wizard
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
```

> **Security note:** membership of the `docker` group is effectively root
> access on this server. That is acceptable for a single-purpose learning
> server, but it is why Jenkins must be protected by a strong password and
> port 8080 must be limited to your IP.

**Setup wizard:** open **http://\<PUBLIC_IP\>:8080**:

1. Paste the admin password.
2. Click **Install suggested plugins**. This includes Git, Pipeline, Credentials
   and Timestamper.
3. Create your admin user with a strong password.
4. Keep the Jenkins URL as `http://<PUBLIC_IP>:8080/`.

**Store the production `.env` as a Jenkins credential.** Jenkins copies it
into place at deploy time, so secrets never go into Git:

1. On your **laptop**, create a file `prod.env` with the same contents as the
   server's `.env` (or run `cat ~/cloudbot/.env` over SSH and copy it).
   Keep this file **outside** the project folder.
2. Jenkins → **Manage Jenkins** → **Credentials** → **System** →
   **Global credentials** → **Add Credentials**.
3. Kind: **Secret file**. File: upload `prod.env`. **ID: `cloud-chatbot-env`**
   (it must match the Jenkinsfile).
4. Delete `prod.env` from your laptop afterwards.

---

## 8. Create the pipeline and GitHub webhook

**Create the job:**

1. Jenkins → **New Item** → name `cloud-chatbot` → **Pipeline** → OK.
2. Under **Triggers**, tick **GitHub hook trigger for GITScm polling**.
3. **Pipeline** section:
   - Definition: **Pipeline script from SCM**
   - SCM: **Git**
   - Repository URL: `https://github.com/sudharshan-05/cloudbot.git`
   - Credentials: none for a public repo. For a private repo, add a
     *Username with password* credential: your GitHub username plus a
     **fine-grained personal access token** with *Contents: Read-only*.
   - Branch: `*/main`
   - Script Path: `Jenkinsfile`
4. **Save** → **Build Now**.

Open the build → **Console Output**. You should see the five stages: Checkout →
Build image → Run tests → Deploy → Verify health, ending with
`Build N is live and healthy.`

> Jenkins deploys with the Compose project name `cloud-chatbot` (fixed in
> `compose.yaml`). It takes over the containers you started manually in
> step 6 and keeps the same database volume, so no data is lost.

**Add the GitHub webhook** (automatic build on every push):

1. GitHub repo → **Settings** → **Webhooks** → **Add webhook**.
2. Payload URL: `http://<PUBLIC_IP>:8080/github-webhook/` (the trailing `/` is required).
3. Content type: `application/json`. Events: **Just the push event**. Add.
4. GitHub can only reach port 8080 if the security group allows it. Add
   inbound rules for port 8080 from GitHub's webhook IP ranges. These are
   listed under `"hooks"` at <https://api.github.com/meta>. Open that URL and
   copy the IPv4 ranges from it, because GitHub changes them occasionally. Do
   **not** open 8080 to 0.0.0.0/0.
5. In GitHub, open the webhook's **Recent Deliveries**: a green tick means it
   worked.

Test the whole loop: change the welcome text in `templates/index.html`, then
commit and push. Jenkins starts a build within seconds, and after about a
minute the change is live.

**How failures are handled:**

| Fails in… | What happens |
| --- | --- |
| Checkout / Build / Tests | The pipeline stops. **Nothing is deployed**: the running version keeps serving users. |
| Deploy / Verify health | `post { failure }` re-tags the previously running image and restarts it (**automatic rollback**). |
| Any stage | `post { cleanup }` deletes the copied `.env` and old images. |

Rollback considerations:

- Only the **app image** is rolled back. Database changes are not reversed,
  so schema changes must stay backwards-compatible: add columns and never
  rename or drop them in the same release.
- Back up the database before risky releases (see section 9).
- `disableConcurrentBuilds()` stops two pushes from deploying at the same time.

---

## 9. Day-to-day operations

```bash
cd ~/cloudbot
docker compose ps                       # status and health
docker compose logs -f app              # live app logs (Ctrl+C to quit)
docker compose logs --tail=100 db       # recent database logs
docker stats --no-stream                # CPU / RAM per container
df -h /                                 # disk space

# Back up the database to a file
docker compose exec -T db sh -c 'mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' > backup-$(date +%F).sql

# Restore a backup
docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' < backup-2026-12-27.sql

# Inspect the database by hand
docker compose exec db sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE"'
```

**Stopping the instance to save money:** EC2 → Instances → select →
**Instance state → Stop**. Because every container has `restart: unless-stopped`,
the app comes back by itself when you **Start** the instance again. The public
IP will have changed, so update your bookmark, SSH command, security group
"My IP" rules, and the GitHub webhook URL.

**Next steps (optional):** a domain name plus HTTPS (Caddy or Nginx with
Let's Encrypt; then set `COOKIE_SECURE=true`), an Elastic IP for a fixed
address, and CloudWatch alarms.

---

## 10. Clean up all AWS resources

When the project is finished, delete everything so nothing keeps billing:

1. **EC2 → Instances** → select `cloud-chatbot` → **Instance state → Terminate**.
   The root EBS volume is deleted with it by default.
2. **EC2 → Elastic Block Store → Volumes**: delete any volume left in the
   *available* state.
3. **EC2 → Elastic IPs**: **Release** any you allocated.
4. **EC2 → Snapshots / AMIs**: delete any you created.
5. **EC2 → Security Groups**: delete `cloud-chatbot` (optional, free).
6. **EC2 → Key Pairs**: delete `cloud-chatbot-key` (optional, free) and the
   `.pem` file on your laptop.
7. **GitHub** → delete the webhook.
8. **Google AI Studio** → delete the API key.
9. Check **Billing → Bills** for the current month a day later.

Repeat steps 1–4 in **every region** you used.

---

## 11. Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `ssh: connect ... timed out` | Your IP changed (update the SSH rule), the instance is stopped, or you are using an old public IP. |
| `WARNING: UNPROTECTED PRIVATE KEY FILE` | Run the `icacls` commands in section 4. |
| `permission denied ... docker.sock` | You weren't added to the `docker` group, or you didn't log out and in again. For Jenkins: `sudo systemctl restart jenkins`. |
| Browser can't reach `http://IP` | No port 80 rule in the security group, `APP_PORT` is not 80, or the app is unhealthy (`docker compose ps`). Use `http://`, not `https://`. |
| `/api/health` says `"database":"down"` | MySQL is still starting (wait 30 s) or the passwords in `.env` changed after the volume was created. MySQL keeps the **first** passwords. |
| Changed `MYSQL_PASSWORD` and now it can't connect | Either put the old password back, or wipe the data with `docker compose down -v` (deletes all chats). |
| `required variable ... is missing a value` | `.env` is missing or a required value is empty. |
| Jenkins: `credentials ... cloud-chatbot-env not found` | The credential ID must be exactly `cloud-chatbot-env`. |
| Webhook shows a red ✗ in GitHub | Port 8080 is not open to GitHub's IP ranges, or the URL lacks the trailing `/github-webhook/`. |
| Chat says *"rejected the API key"* | Wrong `GEMINI_API_KEY`. Fix `.env` (and the Jenkins secret file), then redeploy. |
| Chat says *"rate limit was reached"* | Gemini free-tier limit: wait a minute. |
| Instance becomes very slow | Out of memory: check `free -h`, make sure swap exists, or use a bigger instance. |
| `no space left on device` | `docker system prune -a` (removes unused images), or grow the EBS volume. |
