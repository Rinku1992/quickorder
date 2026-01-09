python deploy_api.py --image gcr.io/proj-myfbm-quickorder-prod/fbm_api \
--context ../../CloudRun/fbm_api \
--service fbm-api \
--env prod \
--project proj-myfbm-quickorder-prod
