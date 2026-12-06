pipeline {
    agent any

    environment {
        IMAGE_NAME = 'webwatch'
        CONTAINER_NAME = 'webwatch'
        VOLUME_NAME = 'webwatch_data'
        APP_PORT = '5000'
    }

    stages {
        stage('1. Checkout Source Code') {
            steps {
                checkout scm
            }
        }

        stage('2. Install Dependencies') {
            steps {
                sh '''
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements.txt
                '''
            }
        }

        stage('3. Run Automated Tests') {
            steps {
                sh '''
                    . .venv/bin/activate
                    pytest -v
                '''
            }
        }

        stage('4. Build Docker Image') {
            steps {
                sh "docker build -t ${IMAGE_NAME}:${BUILD_NUMBER} -t ${IMAGE_NAME}:latest ."
            }
        }

        stage('5. Deploy Docker Container') {
            steps {
                sh """
                    docker volume create ${VOLUME_NAME}
                    docker rm -f ${CONTAINER_NAME} || true
                    docker run -d \
                        --name ${CONTAINER_NAME} \
                        --restart unless-stopped \
                        -p ${APP_PORT}:5000 \
                        -v ${VOLUME_NAME}:/app/data \
                        ${IMAGE_NAME}:latest
                """
            }
        }

        stage('6. Verify Application Health') {
            steps {
                sh """
                    sleep 5
                    curl -sf http://localhost:${APP_PORT}/health || curl -sf http://host.docker.internal:${APP_PORT}/health
                """
            }
        }
    }

    post {
        success {
            echo 'WebWatch CI/CD pipeline completed successfully. App is running at http://localhost:5000'
        }
        failure {
            echo 'WebWatch CI/CD pipeline failed. Deployment was halted or health verification failed.'
        }
        always {
            sh 'rm -rf .venv'
        }
    }
}
