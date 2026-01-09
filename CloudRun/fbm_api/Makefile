GCP_CREDENTIALS_PATH=./service-account.json

run: 
	VERSION=local GOOGLE_APPLICATION_CREDENTIALS=$(GCP_CREDENTIALS_PATH) poetry run uvicorn app:app --host 0.0.0.0 --port 8080 --reload

new_commit:
	git add .
	git commit
	