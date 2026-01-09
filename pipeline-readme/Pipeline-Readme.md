## Pipelines Overview

The .github/workflows folder contains five key pipelines that manage various parts of the infrastructure and services. These pipelines exist in both the dev and main branches. Here's a brief overview of each:

#### bigquery-pipeline.yml:

This pipeline deploys and manages BigQuery datasets and associated with dev and prod configurations.

#### cloud-workflow.yml:

This pipeline deploys workflows for Google Cloud Workflows in dev and prod environments.

#### cloudfunction.yml:

This pipeline automates the deployment of Google Cloud Functions in dev and prod environments

#### cloudrun-pipeline.yml:

This pipeline is responsible for building, pushing, and deploying Docker images to Google Cloud Run.

#### terraform-infra-pipeline.yml:

This pipeline manages Terraform infrastructure deployment and updates for both dev and prod environments

![alt text](image-4.png)

## Manual Cloud Run Build and Deploy Pipeline Documentation

Disclaimer: The following documentation is based on the Cloud Run pipeline as an example. Other pipelines in this repository follow a similar structure and workflow.

This document provides an overview of how the GitHub Actions pipeline for building, pushing, and deploying a Docker image to Google Cloud Run works. It also explains the environment variable management, workflow configuration, and offers guidance to the approvals for steps and triggers.


## Overview of Cloud Run Pipeline

1. Build a Docker Image for a Google Cloud Run service.

2. Push the Docker Image to Google Container Registry (GCR).

3. Deploy the Docker Image to a Cloud Run service.

4. The pipeline supports two environments: dev and prod. A manual trigger is used to select the target environment.

## Environment Variables

The workflow depends on several environment variables, which are set within GitHub. Both dev and prod environmental variables have been updated accordingly. The variables include:

1. GCP_PROJECT_ID: The Google Cloud project ID.
2. IMAGE_NAME: The name of the Docker image.
3. CLOUD_RUN_SERVICE_NAME: The name of the Cloud Run service.
4. REGION: The Google Cloud region where the Cloud Run service is deployed.
5. GOOGLE_CREDENTIALS: Google Cloud credentials stored as a GitHub Secret.

You can find the list of variables added here - https://github.com/fbmsales/fbmQuickOrder/settings/environments

## How the Pipeline Works

1. Triggering the Workflow
The pipeline is triggered manually through the workflow_dispatch event. When starting the workflow, a user is prompted to choose between two environments: dev or prod. This choice sets up the environment-specific configurations.

2. Pipeline Steps
Checkout Code: The repository's code is checked out using the actions/checkout@v2 action, making the code available for building the Docker image.

Authenticate to Google Cloud: The pipeline authenticates to Google Cloud using the google-github-actions/auth@v2 action. This step uses the GOOGLE_CREDENTIALS secret to authenticate the pipeline with the correct Google Cloud project.

Set Up Google Cloud SDK: The Google Cloud SDK is set up, and the project ID is configured using google-github-actions/setup-gcloud@v2.

Build the Docker Image: The pipeline builds a Docker image for the Cloud Run service using a specific .env file based on the environment selected (.env.DEV or .env.PROD). This environment file is passed as a build argument to the Docker build process.

Docker Authentication with Artifact Registry: The pipeline authenticates Docker with Google Container Registry to push the Docker image to the project's GCR.

Push Docker Image to GCR: After building the image, the pipeline pushes the Docker image to GCR.

Deploy to Cloud Run: Finally, the Docker image is deployed to a Cloud Run service using the gcloud run deploy command. The service is configured with 2 CPUs and 4Gi of memory in the specified Google Cloud region.

## Manual Trigger and Approvals
The workflow is manually triggered using GitHub's workflow_dispatch event. During the manual trigger process, the user selects the environment (dev or prod), and this choice is used to set environment-specific variables in the pipeline.

Since the "dev" deployment needs to happen from the "dev" branch, please select the branch as dev and the environment as dev. Similarly, for production deployment, select the branch as "main" and the environment as "prod".

![alt text](image-3.png)

## Manual Approval for Deployments =:


For production manual approvals, go to the specific deployment in GitHub Actions. Then, click on the "Review deployments" button. From there, choose the production environment. Once you select the production environment, the people who are set as approvers in the environment’s protection rules will get notified. These approvers can then review the deployment details. Only those with approval rights can approve and complete the deployment to production. This adds an extra layer of security and checks before any changes go live in the production environment.

Approvers can be added here - https://github.com/fbmsales/fbmQuickOrder/settings/environments/5397155349/edit

![alt text](image-1.png)

![alt text](image-2.png)


## Alerting Setup 

For proactive monitoring and incident response, Alerting has been set up in prod environment in GCP. It helps you stay informed about system health, performance issues, and security threats.

Two main GCP resources that are crucial for successful execution of entire pipeline are Cloud Function and Workflow, so alerting has been setup around these two resources for different possible statuses.

Email Ids that should be notified about issues if any, have been added to such alerts. In order to add any new email id for alerts, you can follow the below procedure. 

1. Go to Alerting on GCP Console ( link for prod env - https://console.cloud.google.com/monitoring/alerting?authuser=1&project=proj-myfbm-quickorder-prod )
2.  Click on Edit notification channels -> Click on Email -> Add New email and add the email id there -> Save.
3. Now, click on the alert where you want to add this new email id -> Edit -> Go to Notifications and Name -> Click on the drop down of Notification Channels -> Click the check box of newly added email ( Email Id that you added previously will be visible there ) -> Save Policy.

<img width="879" alt="image" src="https://github.com/user-attachments/assets/5c064cbb-7f3b-46cc-879d-ca8a4908934b" />



