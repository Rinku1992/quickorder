# gcloud command to deploy CF (must be in the same directory as main.py): 

gcloud functions deploy ingest_document_dev \
--gen2 \
--runtime=python312 \
--region=us-west1 \
--source=. \
--entry-point=ingest_document \
--trigger-bucket=st-fbm-us-ap-po-client-intake-dev \
--memory=1Gi