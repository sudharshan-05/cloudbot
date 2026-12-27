#!/usr/bin/env bash
# Phase 6: configure Jenkins from the command line (plugins, credential, pipeline job).
# Run as root:
#   wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/04-jenkins-configure.sh <path-to-.env> [repo-url]
#
# Authentication: uses the initial "admin" account (password read from Jenkins'
# secrets folder, never printed). After the setup wizard is finished, run it with
# JENKINS_USER and JENKINS_TOKEN (an API token) in the environment instead.
set -euo pipefail

ENV_FILE="${1:?usage: 04-jenkins-configure.sh <path-to-.env> [repo-url]}"
REPO_URL="${2:-https://github.com/sudharshan-05/cloudbot.git}"
URL=http://127.0.0.1:8080
JOB=cloud-chatbot
PLUGINS="git workflow-aggregator credentials-binding timestamper pipeline-stage-view"
JAR=$(mktemp); CFG=$(mktemp)
trap 'rm -f "$JAR" "$CFG"' EXIT
chmod 600 "$CFG"

if [ -n "${JENKINS_TOKEN:-}" ]; then
    printf 'user = "%s:%s"\n' "${JENKINS_USER:?set JENKINS_USER}" "$JENKINS_TOKEN" > "$CFG"
else
    printf 'user = "admin:%s"\n' "$(cat /var/lib/jenkins/secrets/initialAdminPassword)" > "$CFG"
fi

wait_for_jenkins() {
    for _ in $(seq 1 100); do
        [ "$(curl -s -o /dev/null -w '%{http_code}' -K "$CFG" "$URL/api/json")" = 200 ] && return 0
        sleep 3
    done
    echo "Jenkins did not come back"; exit 1
}

crumb() {  # a CSRF token tied to this cookie session
    curl -sf -K "$CFG" -c "$JAR" -b "$JAR" "$URL/crumbIssuer/api/json" \
        | python3 -c 'import sys, json; d = json.load(sys.stdin); print(d["crumbRequestField"] + ":" + d["crumb"])'
}

groovy() {  # run a Groovy script in Jenkins' script console and print its output
    curl -sf -m 900 -K "$CFG" -c "$JAR" -b "$JAR" -H "$(crumb)" \
        --data-urlencode "script=$1" "$URL/scriptText"
}

wait_for_jenkins

echo "==> Installing plugins: $PLUGINS"
INSTALL_OUT=$(groovy "
def j = jenkins.model.Jenkins.get()
def uc = j.updateCenter
def r = uc.updateAllSites(); if (r instanceof List) { r.each { it.get() } }
def futures = []
'$PLUGINS'.split(' ').each { name ->
    if (j.pluginManager.getPlugin(name) == null) {
        def p = uc.getPlugin(name)
        if (p == null) { println 'NOT FOUND: ' + name } else { futures << p.deploy(true) }
    }
}
futures.each { it.get() }
println 'install jobs finished: ' + futures.size() + ' (dependencies are installed automatically)'
")
echo "$INSTALL_OUT"

# Restart only if something was installed (re-runs, e.g. to update the .env, don't restart).
if echo "$INSTALL_OUT" | grep -q 'install jobs finished: 0 '; then
    echo "==> All plugins already installed: no restart needed"
else
    echo "==> Restarting Jenkins so every plugin is fully loaded"
    curl -s -o /dev/null -K "$CFG" -c "$JAR" -b "$JAR" -H "$(crumb)" -X POST "$URL/safeRestart" || true
    sleep 10
    wait_for_jenkins
fi

echo "==> Storing $ENV_FILE as Secret file credential 'cloud-chatbot-env'"
TMP=/var/lib/jenkins/.cloud-chatbot-env.tmp
install -m 600 -o jenkins -g jenkins /dev/null "$TMP"
tr -d '\r' < "$ENV_FILE" > "$TMP"
groovy "
import com.cloudbees.plugins.credentials.*
import com.cloudbees.plugins.credentials.domains.Domain
import org.jenkinsci.plugins.plaincredentials.impl.FileCredentialsImpl
def f = new File('$TMP')
def cred = new FileCredentialsImpl(CredentialsScope.GLOBAL, 'cloud-chatbot-env',
    'Chatbot .env (secrets for docker compose)', 'cloud-chatbot.env', SecretBytes.fromBytes(f.bytes))
def store = SystemCredentialsProvider.getInstance().getStore()
def old = store.getCredentials(Domain.global()).find { it.id == 'cloud-chatbot-env' }
if (old) { store.updateCredentials(Domain.global(), old, cred) } else { store.addCredentials(Domain.global(), cred) }
f.delete()
println 'credential cloud-chatbot-env stored (' + cred.secretBytes.plainData.length + ' bytes)'
"
rm -f "$TMP"

echo "==> Creating/updating pipeline job '$JOB' from $REPO_URL"
JOB_XML=$(cat <<EOF
<?xml version='1.1' encoding='UTF-8'?>
<flow-definition plugin="workflow-job">
  <description>Cloud Chatbot: checkout, build, test, deploy, verify. Jenkinsfile in the repo.</description>
  <keepDependencies>false</keepDependencies>
  <properties/>
  <definition class="org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition" plugin="workflow-cps">
    <scm class="hudson.plugins.git.GitSCM" plugin="git">
      <configVersion>2</configVersion>
      <userRemoteConfigs>
        <hudson.plugins.git.UserRemoteConfig><url>$REPO_URL</url></hudson.plugins.git.UserRemoteConfig>
      </userRemoteConfigs>
      <branches><hudson.plugins.git.BranchSpec><name>*/main</name></hudson.plugins.git.BranchSpec></branches>
      <doGenerateSubmoduleConfigurations>false</doGenerateSubmoduleConfigurations>
      <submoduleCfg class="empty-list"/>
      <extensions/>
    </scm>
    <scriptPath>Jenkinsfile</scriptPath>
    <lightweight>true</lightweight>
  </definition>
  <triggers/>
  <disabled>false</disabled>
</flow-definition>
EOF
)
if [ "$(curl -s -o /dev/null -w '%{http_code}' -K "$CFG" "$URL/job/$JOB/api/json")" = 200 ]; then
    curl -sf -K "$CFG" -c "$JAR" -b "$JAR" -H "$(crumb)" -H 'Content-Type: application/xml' \
        --data-binary "$JOB_XML" "$URL/job/$JOB/config.xml" && echo "    job updated"
else
    curl -sf -K "$CFG" -c "$JAR" -b "$JAR" -H "$(crumb)" -H 'Content-Type: application/xml' \
        --data-binary "$JOB_XML" "$URL/createItem?name=$JOB" && echo "    job created"
fi

echo "==> Plugins now active:"
groovy "
def pm = jenkins.model.Jenkins.get().pluginManager
'$PLUGINS'.split(' ').each { println '    ' + it + ' ' + (pm.getPlugin(it)?.version ?: 'MISSING') }
"
echo "==> Done. Open $URL/job/$JOB/"
