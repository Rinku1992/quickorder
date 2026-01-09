terraform {
  backend "gcs" {
    bucket = "fbm-po-gcp-state-bucket-prod"
    prefix = "terraform/prod-state"
  }
}
