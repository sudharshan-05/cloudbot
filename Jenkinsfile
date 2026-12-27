// Declarative CI/CD pipeline for Cloud Chatbot.
//
// Assumes Jenkins runs on the same EC2 instance as the app, and the jenkins
// user is in the "docker" group (see docs/deployment.md).
//
// Required Jenkins credential:
//   ID "cloud-chatbot-env", kind "Secret file": the production .env file.

pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()          // never run two deployments at once
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 30, unit: 'MINUTES')
    }

    environment {
        IMAGE_NAME = 'cloud-chatbot-app'
        IMAGE_TAG  = "${env.BUILD_NUMBER}"
        APP_PORT   = '80'                  // overrides APP_PORT from .env
        APP_BIND   = '0.0.0.0'             // publish on all interfaces (the security group filters)
        HEALTH_URL = 'http://localhost:80/api/health'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                sh 'git log -1 --oneline'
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
                sh 'docker run --rm "$IMAGE_NAME:test-$IMAGE_TAG"'
            }
        }

        stage('Deploy') {
            steps {
                script { env.DEPLOY_STARTED = 'true' }
                withCredentials([file(credentialsId: 'cloud-chatbot-env', variable: 'ENV_FILE')]) {
                    sh '''
                        set -eu
                        cp "$ENV_FILE" .env
                        chmod 600 .env

                        # Remember what is running now, so we can roll back to it.
                        if docker image inspect "$IMAGE_NAME:latest" >/dev/null 2>&1; then
                            docker tag "$IMAGE_NAME:latest" "$IMAGE_NAME:previous"
                        fi
                        docker tag "$IMAGE_NAME:$IMAGE_TAG" "$IMAGE_NAME:latest"

                        # Replace the app container with the new image. MySQL and its
                        # volume are left as they are, so no chat history is lost.
                        APP_IMAGE_TAG="$IMAGE_TAG" APP_VERSION="$IMAGE_TAG" \
                            docker compose up -d --no-build --remove-orphans
                    '''
                }
            }
        }

        stage('Verify health') {
            steps {
                sh '''
                    for i in $(seq 1 20); do
                        if curl -fsS "$HEALTH_URL"; then
                            echo
                            curl -fsS "$HEALTH_URL" | grep -q "\\"version\\":\\"$IMAGE_TAG\\"" \
                                && echo "Build $IMAGE_TAG is live and healthy." && exit 0
                            echo "Health OK but an older version is still answering..."
                        fi
                        echo "Waiting for the app ($i/20)..."
                        sleep 5
                    done
                    echo "Health check failed. Recent app logs:"
                    docker compose logs --tail=50 app || true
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
                                docker compose up -d --no-build app
                        else
                            echo "No previous image exists (first deployment): nothing to roll back to."
                        fi
                    '''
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
