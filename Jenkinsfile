// Declarative CI/CD pipeline for Cloud Chatbot.
//
// Works in two places with the same file:
//   local - Jenkins in Ubuntu (WSL 2) using Docker Desktop. App on 127.0.0.1:5000.
//           See docs/local-deployment.md.
//   aws   - Jenkins on an EC2 instance. App on 0.0.0.0:80 (security group filters).
//           See docs/deployment.md.
//
// Requirements: the jenkins user is in the "docker" group, and a Jenkins
// credential with ID "cloud-chatbot-env" (kind "Secret file") holds the .env file.

pipeline {
    agent any

    parameters {
        choice(name: 'DEPLOY_TARGET', choices: ['default', 'local', 'aws'],
               description: 'default = the CHATBOT_TARGET Jenkins setting, or "local" if unset.')
        choice(name: 'SIMULATE_FAILURE', choices: ['none', 'tests', 'deploy'],
               description: 'Practice failure handling: "tests" fails the test stage (nothing deployed); ' +
                            '"deploy" ships a broken config so the health check fails and rollback runs.')
    }

    triggers {
        // No public webhook needed: Jenkins asks GitHub for new commits every ~2 minutes.
        pollSCM('H/2 * * * *')
    }

    options {
        timestamps()
        disableConcurrentBuilds()          // never run two deployments at once
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 30, unit: 'MINUTES')
    }

    environment {
        IMAGE_NAME = 'cloud-chatbot-app'
        IMAGE_TAG  = "${env.BUILD_NUMBER}"
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                sh 'git log -1 --oneline'
                script {
                    def target = (params.DEPLOY_TARGET ?: 'default')
                    if (target == 'default') { target = env.CHATBOT_TARGET ?: 'local' }
                    // These override APP_BIND / APP_PORT from .env (shell env wins in Compose).
                    env.APP_BIND   = (target == 'aws') ? '0.0.0.0' : '127.0.0.1'
                    env.APP_PORT   = (target == 'aws') ? '80' : '5000'
                    env.HEALTH_URL = "http://localhost:${env.APP_PORT}/api/health"
                    echo "Deploy target: ${target} (app on ${env.APP_BIND}:${env.APP_PORT})"
                }
            }
        }

        stage('Build image') {
            steps {
                sh 'docker build --target runtime -t "$IMAGE_NAME:$IMAGE_TAG" .'
            }
        }

        stage('Run tests') {
            steps {
                // Same Dockerfile, "test" stage: app code + pytest + tests.
                sh 'docker build --target test -t "$IMAGE_NAME:test-$IMAGE_TAG" .'
                script {
                    if (params.SIMULATE_FAILURE == 'tests') {
                        echo 'SIMULATE_FAILURE=tests: running a test file that does not exist.'
                        sh 'docker run --rm "$IMAGE_NAME:test-$IMAGE_TAG" python -m pytest tests/simulated_missing_test.py'
                    } else {
                        sh 'docker run --rm "$IMAGE_NAME:test-$IMAGE_TAG"'
                    }
                }
            }
        }

        stage('Deploy') {
            steps {
                script {
                    env.DEPLOY_STARTED = 'true'
                    // An invalid AI_PROVIDER makes the app refuse to start: a realistic "bad config" release.
                    env.DEPLOY_AI_OVERRIDE = (params.SIMULATE_FAILURE == 'deploy') ? 'simulated-broken-provider' : ''
                }
                withCredentials([file(credentialsId: 'cloud-chatbot-env', variable: 'ENV_FILE')]) {
                    sh '''
                        set -eu
                        cp "$ENV_FILE" .env
                        chmod 600 .env
                        # ${VAR:-} = empty if unset (Jenkins drops env vars set to '').
                        if [ -n "${DEPLOY_AI_OVERRIDE:-}" ]; then export AI_PROVIDER="$DEPLOY_AI_OVERRIDE"; fi

                        # Remember what is running now, so we can roll back to it.
                        if docker image inspect "$IMAGE_NAME:latest" >/dev/null 2>&1; then
                            docker tag "$IMAGE_NAME:latest" "$IMAGE_NAME:previous"
                        fi
                        docker tag "$IMAGE_NAME:$IMAGE_TAG" "$IMAGE_NAME:latest"

                        DB_ID=$(docker compose ps -q db)
                        if [ -n "$DB_ID" ] && [ "$(docker inspect -f '{{.State.Health.Status}}' "$DB_ID")" = healthy ]; then
                            echo "MySQL is healthy: replacing ONLY the app container (database untouched)."
                            APP_IMAGE_TAG="$IMAGE_TAG" APP_VERSION="$IMAGE_TAG" \
                                docker compose up -d --no-build --no-deps app
                        else
                            echo "MySQL is not running: starting the whole stack."
                            APP_IMAGE_TAG="$IMAGE_TAG" APP_VERSION="$IMAGE_TAG" \
                                docker compose up -d --no-build
                        fi
                    '''
                }
            }
        }

        stage('Verify health') {
            steps {
                sh '''
                    for i in $(seq 1 20); do
                        if BODY=$(curl -fsS "$HEALTH_URL" 2>/dev/null); then
                            echo "$BODY"
                            if echo "$BODY" | grep -q "\\"version\\":\\"$IMAGE_TAG\\""; then
                                echo "Build $IMAGE_TAG is live and healthy."
                                exit 0
                            fi
                            echo "Health OK but an older version is still answering..."
                        fi
                        echo "Waiting for the app ($i/20)..."
                        sleep 5
                    done
                    echo "Health check failed. Recent app logs:"
                    docker compose logs --tail=30 app || true
                    exit 1
                '''
            }
        }
    }

    post {
        failure {
            script {
                if (env.DEPLOY_STARTED == 'true') {
                    echo 'Deployment failed: rolling back to the previous image.'
                    sh '''
                        if docker image inspect "$IMAGE_NAME:previous" >/dev/null 2>&1; then
                            docker tag "$IMAGE_NAME:previous" "$IMAGE_NAME:latest"
                            APP_IMAGE_TAG=previous APP_VERSION="rollback-from-$IMAGE_TAG" \
                                docker compose up -d --no-build --no-deps app
                            for i in $(seq 1 20); do
                                curl -fsS "$HEALTH_URL" && echo && echo "Rollback is healthy." && exit 0
                                sleep 3
                            done
                            echo "WARNING: rollback did not become healthy."
                        else
                            echo "No previous image exists (first deployment): nothing to roll back to."
                        fi
                    '''
                } else {
                    echo 'Failed before deployment: the running version was not touched.'
                }
            }
        }
        success {
            echo "Deployed build ${env.IMAGE_TAG}."
        }
        cleanup {
            sh '''
                rm -f .env
                docker rmi "$IMAGE_NAME:test-$IMAGE_TAG" >/dev/null 2>&1 || true
                # Keep only the 3 newest numbered images to save disk space.
                docker images "$IMAGE_NAME" --format '{{.Tag}}' | grep -E '^[0-9]+$' | sort -n | head -n -3 \
                    | xargs -r -I{} docker rmi "$IMAGE_NAME:{}" >/dev/null 2>&1 || true
                docker image prune -f >/dev/null 2>&1 || true
            '''
        }
    }
}
