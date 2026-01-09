# Provider Configuration

terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "4.61.0"
    }
  }
}
provider "google" {
  project = var.project_id
  region  = var.region
}

# Create a Service Account for the Workflow
  resource "google_service_account" "workflow_service_account" {
    account_id   = "workflow-invoker"
    display_name = "workflow-invoker"
    project      = var.project_id
    depends_on = [ module.enable_apis_dev ]
  }

#Workflow invoker Role
resource "google_project_iam_member" "workflow_service_account_role" {
  for_each = var.workflow_roles
  project = var.project_id
  role    = "roles/${each.key}"
  member  = "serviceAccount:${google_service_account.workflow_service_account.email}"
  depends_on = [ module.enable_apis_dev ]
  
}

# Cloud Storage Buckets

resource "google_storage_bucket" "ap_po_client_handoff" {
  name     = "st-fbm-us-ap-po-client-handoff-${var.deployment}"
  location = "us"
  depends_on = [ module.enable_apis_dev ]

}

resource "google_storage_bucket" "ap_po_client_processing" {
  name     = "st-fbm-us-ap-po-client-processing-${var.deployment}"
  location = "us"
  depends_on = [ module.enable_apis_dev ]

}

resource "google_storage_bucket" "ap_po_client_intake" {
  name     = "st-fbm-us-ap-po-client-intake-${var.deployment}"
  location = "us"
  depends_on = [ module.enable_apis_dev ]

}

resource "google_storage_bucket" "split_document" {
  name     = "split_document_${var.deployment}"
  location = "us"
  depends_on = [ module.enable_apis_dev ]

}

resource "google_storage_bucket" "cloudbuild_source_bucket" {
  name     = "proj-myfbm-quickorder-${var.deployment}_cloudbuild"
  location = "us"
  depends_on = [ module.enable_apis_dev ]

}

resource "google_storage_bucket" "po_client_training" {
  name     = "st-fbm-us-ap-po-client-training-${var.deployment}"
  location = "us"
  depends_on = [ module.enable_apis_dev ]

}

resource "google_storage_bucket" "po_processor_archive" {
  name     = "st-fbm-us-ap-po-processor-archive"
  location = "us"
  depends_on = [ module.enable_apis_dev ]

}


# Output the Service Account Email (Optional)
output "workflow_service_account_email" {
  value = google_service_account.workflow_service_account.email
}


# Cloud Tasks Queue Configuration
resource "google_cloud_tasks_queue" "processing_workflow_queue" {
  name     = "processing-workflow-queue"
  project  = var.project_id
  location = var.region

  rate_limits {
    max_concurrent_dispatches = 1000
    max_dispatches_per_second = 2.0
  }

  retry_config {
    max_attempts  = 100
    max_backoff   = "3600s"
    max_doublings = 16
    min_backoff   = "0.100s"
  }

  stackdriver_logging_config {
    sampling_ratio = 1.0
  }
  depends_on = [ module.enable_apis_dev ]


}


# #Logging sink for Dev

resource "google_logging_project_sink" "purchase_order_pipeline_errors" {
  name        = "purchase_order_pipeline_errors"
  destination = "bigquery.googleapis.com/projects/${var.project_id}/datasets/po_extractions_dev"
  filter      = "SEARCH(\"`error_type`\") severity>=ERROR"
  project     = var.project_id

  bigquery_options {
    use_partitioned_tables = true
  }
  unique_writer_identity = true
  depends_on = [ module.enable_apis_dev ]

}

resource "google_bigquery_dataset_iam_member" "sink_writer" {
  dataset_id = google_bigquery_dataset.po_extractions_dev.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_logging_project_sink.purchase_order_pipeline_errors.writer_identity
  depends_on = [ module.enable_apis_dev ]

}

resource "google_bigquery_dataset" "po_extractions_dev" {
  dataset_id = "po_extractions_dev"
  project    = var.project_id
  location   = "US"
  depends_on = [ module.enable_apis_dev ]

}

output "sink_writer_identity" {
  value = google_logging_project_sink.purchase_order_pipeline_errors.writer_identity
}


# Enabling APIs for the dev project
module "enable_apis_dev" {
  source  = "terraform-google-modules/project-factory/google//modules/project_services"
  version = "~> 16.0.1"

  project_id                  = var.project_id
  activate_apis               = local.apis_to_enable # Reference to the APIs defined in locals.tf
  disable_services_on_destroy = false                # Ensure APIs are not disabled on destroy
}

#firestore DB
resource "google_firestore_database" "database" {
  project                     = var.project_id
  name                        = "fbm-purchase-orders"
  location_id                 = "nam5"
  type                        = "FIRESTORE_NATIVE"
  app_engine_integration_mode = "DISABLED"
  depends_on                  = [ module.enable_apis_dev ]

}

resource "google_secret_manager_secret" "secrets_fbm_po" {
    for_each    =  var.secret_ids
    project     =  var.project_id
    secret_id   = "${each.key}"

    replication {
        automatic = true
    }
   
    depends_on = [ module.enable_apis_dev ]

}


data "google_compute_default_service_account" "default" {
}


resource "google_project_iam_member" "compute_service_account_role" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${data.google_compute_default_service_account.default.email}"
  depends_on = [ module.enable_apis_dev ]
}
