python deploy_api.py --image gcr.io/proj-myfbm-quickorder-dev/fbm_api \
--context ../../CloudRun/fbm_api \
--service fbm-po-api \
--env dev \
--project proj-myfbm-quickorder-dev
