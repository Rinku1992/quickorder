terraform {
  backend "gcs" {
    bucket = "fbm-po-gcp-state-bucket"
    prefix = "terraform/dev-state"
  }
}

