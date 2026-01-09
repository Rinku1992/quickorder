# terraform.tfvars

project_id      = "proj-myfbm-quickorder-dev"
region          = "us-west1"
deployment      = "dev"
github_owner    = "fbmsales"
github_app_repo = "fbmQuickOrder"
workflow_roles  = ["workflows.invoker","run.invoker","logging.logWriter"]
secret_ids      = ["BLOOMREACH_AUTH_KEY","MAILGUN_PASSWORD","MAILGUN_USER"]