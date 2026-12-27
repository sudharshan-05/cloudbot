#!/usr/bin/env bash
# Small helper for Jenkins' REST API (run inside Ubuntu).
#
#   jenkins-api.sh lint <Jenkinsfile>             validate syntax with Jenkins' linter
#   jenkins-api.sh build [NAME=value ...]         start a build of job cloud-chatbot
#   jenkins-api.sh wait <build-number>            wait for a build, print result
#   jenkins-api.sh log <build-number>             print a build's console log
#   jenkins-api.sh last                           number/result of the last build
#   jenkins-api.sh creds                          list credential IDs (no secret values)
#
# Auth: JENKINS_USER + JENKINS_TOKEN (API token, from your user page in Jenkins),
# or, before the setup wizard is finished, the initial admin password (needs root).
set -euo pipefail

URL=http://127.0.0.1:8080
JOB=cloud-chatbot
CFG=$(mktemp); JAR=$(mktemp)
trap 'rm -f "$CFG" "$JAR"' EXIT
chmod 600 "$CFG"
if [ -n "${JENKINS_TOKEN:-}" ]; then
    printf 'user = "%s:%s"\n' "${JENKINS_USER:?set JENKINS_USER}" "$JENKINS_TOKEN" > "$CFG"
else
    printf 'user = "admin:%s"\n' "$(cat /var/lib/jenkins/secrets/initialAdminPassword)" > "$CFG"
fi

api()   { curl -sS -K "$CFG" -c "$JAR" -b "$JAR" "$@"; }
crumb() { api "$URL/crumbIssuer/api/json" | python3 -c 'import sys, json; d = json.load(sys.stdin); print(d["crumbRequestField"] + ":" + d["crumb"])'; }
field() { python3 -c "import sys, json; d = json.load(sys.stdin); print($1)"; }

case "${1:-}" in
    lint)
        api -H "$(crumb)" -X POST -F "jenkinsfile=<${2:?file}" "$URL/pipeline-model-converter/validate"
        ;;
    build)
        shift
        ARGS=()
        for kv in "$@"; do ARGS+=(--data-urlencode "$kv"); done
        NEXT=$(api "$URL/job/$JOB/api/json" | field "d['nextBuildNumber']")
        # A job only "has" parameters after its first run; before that use /build.
        api -f -H "$(crumb)" -X POST "${ARGS[@]}" "$URL/job/$JOB/buildWithParameters" -o /dev/null 2>/dev/null \
            || api -f -H "$(crumb)" -X POST "$URL/job/$JOB/build" -o /dev/null
        echo "queued build #$NEXT"
        ;;
    wait)
        N=${2:?build number}
        for _ in $(seq 1 240); do
            R=$(api -f "$URL/job/$JOB/$N/api/json" 2>/dev/null | field "d['result'] or 'RUNNING'" 2>/dev/null || echo QUEUED)
            [ "$R" != RUNNING ] && [ "$R" != QUEUED ] && { echo "build #$N: $R"; exit 0; }
            sleep 5
        done
        echo "build #$N: still running after 20 minutes"; exit 1
        ;;
    log)
        api "$URL/job/$JOB/${2:?build number}/consoleText"
        ;;
    creds)  # IDs and types only, never secret values
        api -g "$URL/credentials/store/system/domain/_/api/json?tree=credentials[id,typeName,description]" \
            | field "'\n'.join('%s | %s | %s' % (c['id'], c['typeName'], c['description']) for c in d['credentials'])"
        ;;
    last)
        api "$URL/job/$JOB/lastBuild/api/json" | field "'#%s %s (%s)' % (d['number'], d['result'] or 'RUNNING', [c.get('shortDescription') for a in d['actions'] if a for c in a.get('causes', [])])"
        ;;
    *)
        sed -n '2,12p' "$0"; exit 1
        ;;
esac
