Setup and Installation
-----------------------------

### Getting Started

1. You should [clone this repo](https://docs.github.com/en/repositories/creating-and-managing-repositories/cloning-a-repository)
2. You will need to [install Python](https://www.python.org/downloads/) before you can setup an environment.
3. Build a python environment to run the provided code by navigating to `CloudFunctions/ingest_documents` or `CloudRun/fbm_api` and running `poetry install`.

### Testing the Pipeline

To test the Excel processing pipeline before deployment:

```bash
# Test the Excel ingestion pipeline (environment, imports, files)
cd fbmQuickOrder/CloudFunctions/ingest_documents/tests
python3 test_excel_ingestion.py
```

Deployment
-----------------------------

This project automates the deployment of its components using GitHub Actions. Each service—Cloud Functions, Cloud Run, and BigQuery—has specific workflows defined in the `.github/workflows/` folder, streamlining deployments to development and production environments. See 

Architecture Overview
-----------------------------
The fbmQuickOrder project is designed to automate the ingestion, processing, and storage of documents using Google Cloud services. The architecture consists of the following main components:
* Cloud Functions: Handles the ingestion of documents.
* Cloud Run: Hosts the API services for document processing.
* BigQuery: Stores metadata and results of document processing.
* Firestore: Tracks the status and metadata of documents.
* Google Cloud Storage (GCS): Stores the documents and intermediate files.
* Google Cloud Tasks: Manages asynchronous task execution.
* Document AI: Processes and extracts information from documents.
* GCP Workflows: Orchestrates the processing of documents by connecting the output of the Cloud Function to the API endpoints, ensuring each step in the document processing pipeline is executed in sequence and handling retries and error management.


### Cloud Function Overview: Firestore and Cloud Tasks

The Cloud Function in `CloudFunctions/ingest_documents/main.py` ingests documents from Google Cloud Storage, processes them for uniqueness, and dispatches tasks to a workflow using Google Cloud Tasks. Key components and steps are described below.

#### Key Components

- **Firestore**: Used to store metadata about each document, track processing status, and check for duplicates.
- **Cloud Tasks**: Manages asynchronous tasks, allowing the Cloud Function to trigger further processing workflows via HTTP requests.
- **Google Cloud Storage**: Used to read, copy, and organize documents by transferring them to a processing bucket.

#### Step-by-Step Processing Logic

1. **Cloud Event Trigger**  
   - The function is triggered by changes to a designated Cloud Storage bucket. Upon receiving a new file, it extracts relevant metadata such as the file path, bucket name, and creation time.

2. **Document Read and Checksum Calculation**  
   - The file is read from GCS as a byte string, and a checksum (SHA-256) is calculated to uniquely identify the document. This checksum is later used to detect duplicates.

3. **Duplicate Detection with Firestore**  
   - A query to Firestore checks if any existing document matches the checksum and has a status of “In Progress” or “Complete.” All inputs identfied as duplicates are processed through the pipeline, with a duplicate flag identifying them in BigQuery and the handoff bucket. 

4. **Page Limit Check**  
   - The function calculates the number of pages in the document. If it exceeds the limit (as of 3/3/25) of 15 pages then it leverages batch processing rather than online processing. 

5. **Firestore Record Creation**  
   - If the document passes all checks, a new record is created in Firestore, storing document metadata such as `file_checksum`, `file_name`, `bucket`, and `status` ("In Progress").

6. **Copy to Processing Bucket**  
   - The document is copied to a designated processing bucket in Cloud Storage, stored in a directory named after its Firestore ID.

7. **Task Creation with Cloud Tasks**  
   - The function creates a base64-encoded JSON message containing the Firestore ID, checksum, GCS URI, and other metadata. This message is sent to Cloud Tasks, which initiates further workflow processing through the `WORKFLOW_INVOCATION_URL`.

8. **Write to BigQuery**
   - An insert with the received inputs metadata are made to parent_pdf_metadata_cf table to track the documents path through the pipeline. 

9. **Error Handling**  
   - If any step fails, the error is logged, and an exception is raised, allowing for monitoring and debugging. Exceptions are still sent to the workflow and handled there. 
   - This step makes a similar insert to the parent_pdf_metadata_cf in the case of an exception. 


### Workflow Logic

The `workflow.yml` file orchestrates document processing across several services in a sequence, handling errors and retry logic as necessary. This workflow ensures that each processing step—splitting documents, extracting text, and writing results to BigQuery—executes smoothly, with built-in mechanisms for error handling and retries.

#### Workflow Steps

1. **Initialization and Decoding**  
   - **initialize_retry_counter**: Sets up retry counters and parameters, including `splitter_retry_counter`, `text_extraction_retry_counter`, and `bigquery_retry_counter`, to track retries for each processing stage. A maximum retry limit (`max_retries`) is also defined.
   - **task_decoded_message**: Decodes the incoming message from base64, converting it into JSON for subsequent steps.
   - **Check message status**: If an exception due to missing components send to workflow failure, otherwise send through pipeline. 

2. **Splitter Processor Execution**  
   - **call_splitter_processor**: Calls the `split_document` endpoint to initiate document splitting.
   - **check_splitter_result**: Checks the response from the `split_document` call:
     - On success, it proceeds to the next step.
     - On failure, it retries up to `max_retries` with a simulated exponential backoff (`sys.sleep`).
     - If retries are exhausted, it logs the error and moves to the failure handling step.

3. **Text Extraction Execution**  
   - **call_text_extraction**: Calls the `text_extraction` endpoint using the results from the `split_document` step.
   - **check_text_extraction_result**: Similar to the splitter step, it checks for success or failure, retries on failure, and tracks the failure point if maximum retries are reached.

4. **Write to BigQuery Execution**  
   - **call_write_to_bigquery**: Calls the `write_results` endpoint to store the extracted data in BigQuery.
   - **check_write_to_bigquery_result**: Checks if the BigQuery write was successful, implementing retries with exponential backoff if needed. If the write fails after retries, it sets the failure point and moves to error handling.

5. **Send Email**
   - **call_send_email**: Finally, the workflow calls the send_email API endpoint to notify stakeholders of the processing results if the header JSON URI exists. 

6. **Failure Handling**  
   - **determine_error_message**: Identifies and assigns the error message from the failed step (`splitter_processor`, `text_extraction`, or `write_to_bigquery`).
   - **fail_workflow**: Calls the `workflow_failure` endpoint to log the failure and updates external systems, such as Google Cloud Storage and Firestore, with failure details. Logs the error message and returns a failure response.

7. **Success Handling**  
   - If all steps succeed, the workflow returns a success message with the final output from `text_extraction`.

#### Key Features

- **Retry Mechanism**:  
  Each major step in the workflow has retry logic with exponential backoff, defined by the retry counter and a `sys.sleep` delay. This allows the workflow to handle transient errors and avoid unnecessary failures.

- **Failure Endpoint Call**:  
  On reaching the retry limit, the workflow sends a failure message to the `workflow_failure` endpoint, which logs and updates relevant records to maintain data integrity and facilitate error tracking.

This workflow structure provides a robust approach to managing document processing in a sequence, ensuring data integrity and effective error management across services.


### API Endpoints Overview

This repository provides four main API endpoints under `CloudRun/fbm_api/routes`, each handling specific document processing tasks, error handling, and result management. The following outlines the purpose, key inputs, and outputs for each endpoint.

#### 1. Split Document Endpoint

- **Path:** `/split_document`
- **Method:** `POST`
- **Purpose:** Splits a PDF document based on document structure identified by Document AI and uploads the resulting split documents to Google Cloud Storage.
- **Inputs:**  
  - `firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `gcs_uri` (str): URI of the document in Google Cloud Storage.
  - `num_pages` (int): Number of pages of the original PDF.
  - `retry` (bool): Indicates if this is a retry attempt.

- **Outputs:**  
  - `status` (str): Status of the text extraction process (expected to be "success").
  - `firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `parent_gcs_uri` (str): URI of the parent document.
  - `num_pages` (int): Number of pages of the original PDF.
  - `duplicate` (bool): Duplicate flag based on if parent PDF checksum exits in Firestore already.
  - `children` (list): List of SplitterChildMetadata objects - fields described below
      - `split` (dict): Dictionary containing document type, start page, end page and prediction confidence.
      - `firestore_id` (str): Split PDF firestore identifier (child_firestore_id in BigQuery).
      - `duplicate` (bool): Duplicate flag.
      - `split_gcs_uri` (str): URI of JSON of split details.
      - `pdf_gcs_uri` (str): URI of PDF that contains pages as described by split field.  

- **Error Handling:** Logs errors such as missing GCS URI or issues in the Document AI processing, with detailed stack traces.

#### 2. Text Extraction Endpoint

- **Path:** `/text_extraction`
- **Method:** `POST`
- **Purpose:** Handles the extraction of text data from the processed document sections.
- **Inputs:**  
  - `parent_firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `status` (str): The status of the extraction job, expected to be "success".
  - `parent_gcs_uri` (str): URI of the parent document.
  - `json_gcs_uri` (str): URI of the JSON accompanying the parent PDF. 
  - `children` (list): List of SplitterChildMetadata objects - fields described below
      - `split` (dict): Dictionary containing document type, start page, end page and prediction confidence.
      - `firestore_id` (str): Unique identifier in Firestore for the child PDF. (child_firestore_id in BigQuery).
      - `duplicate` (bool): Duplicate flag.
      - `split_gcs_uri` (str): GCS URI of JSON of split details.
      - `pdf_gcs_uri` (str): GCS URI of PDF that contains pages as described by split field.  

- **Outputs:**  
  - `status` (str): Status of the text extraction process (expected to be "success").
  - `firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `parent_gcs_uri` (str): URI of the parent document.
  - `children` (list): List of ChildDocumentMetadata objects - fields described below
      - `bucket` (str): GCS bucket where outputs are written to. 
      - `doc_obj_path` (str): GCS path of the raw text extraction document object. 
      - `parsed_output_path` (str): GCS path of the parsed values of the text extraction document object.
      - `firestore_id` (str): Unique identifier in Firestore for the child PDF. (child_firestore_id in BigQuery).

- **Error Handling:** Logs errors with relevant Firestore document statuses updated to "Failed" if extraction fails.

#### 3. Workflow Failure Endpoint

- **Path:** `/workflow_failure`
- **Method:** `POST`
- **Purpose:** Handles cases where the document processing workflow encounters an error, updating BigQuery and Firestore with failure status and details.
- **Inputs:**  
  - `firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `gcs_uri` (str): URI of the parent PDF document.
  - `json_gcs_uri` (str): URI of the JSON accompanying the parent PDF. 
  - `num_pages` (int): Number of pages of the original PDF.
  - `retry` (bool): Indicates if this is a retry attempt.
  - `error` (dict): Error dictionary describes error message and full stack trace. 
  - `failure_point` (str): What stage of the workflow failed. 

- **Outputs:**  
  - `status` (str): Status of the text extraction process (expected to be "success").
  - `firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `parent_pdf_metadata_insert` (dict): Details the number of rows inserted into each table. 

- **Error Handling:** Logs detailed failure information, moves the failed document to an exceptions folder in GCS, and updates Firestore records to indicate the failure.

#### 4. Write Results Endpoint

- **Path:** `/write_results`
- **Method:** `POST`
- **Purpose:** Writes the final processing results to BigQuery and logs the outcome in Firestore.
- **Inputs:**  
  - `status` (str): Status of the text extraction process (expected to be "success").
  - `parent_firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `parent_gcs_uri` (str): URI of the parent document in GCS.
  - `retry` (bool): Indicates if this is a retry attempt.
  - `is_duplicate` (bool): Duplicate flag based on if parent PDF checksum exits in Firestore already.
  - `header_json_gcs_uri` (str): URI of the JSON accompanying the parent PDF. 
  - `workflow_to_splitter_response` (dict): Dictionary version of the response object from the splitter endpoint. 
  - `workflow_to_text_extraction_response` (dict): Dictionary version of the response object from the text extraction endpoint. 

- **Outputs:**  
  - `status` (str): "success" if data is written to BigQuery and Firestore successfully.
  - `firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `lines` (int): Number of rows inserted successfully to the lines table. 
  - `header` (int): Number of rows inserted successfully to the header table. 
  - `parent_pdf_metadata` (int): Number of rows inserted successfully to the parent_pdf_metadata table. 
  - `child_pdf_metadata` (int): Number of rows inserted successfully to the child_pdf_metadata table. 

- **Error Handling:** If any document fails to write, updates the status in Firestore to "Failed" and logs the error details.


#### 5. Send Email Endpoint

- **Path:** `/send_email`
- **Method:** `POST`
- **Purpose:** Sends email via Bloomreach with PO header data.
- **Inputs:**  
  - `status` (str): Status of the text extraction process (expected to be "success").
  - `firestore_id` (str): Unique identifier in Firestore for the parent PDF.
  - `header_json_gcs_uri` (str): URI of the JSON accompanying the parent PDF. 

- **Outputs:**  
  - `status` (str): "success" if data is written to BigQuery and Firestore successfully.
  - `message`(str): ""Email sent successfully!" if email sent successfully or a detailed error message. 
- **Error Handling:** If any document fails to write, updates the status in Firestore to "Failed" and logs the error details.

These endpoints work in coordination within the document processing workflow, managing each stage from document splitting to result storage, with structured error logging to facilitate debugging.


### Text Extraction Logic for Key Fields

The file `text_extraction_utils.py` in `cloudrun/fbm_api/utils` handles granular field extraction from documents, with an emphasis on addressing structured fields and identifying missing critical fields. The logic leverages configurations for recognizing if customer delivery instructions or notes exist on the purchase order, utilizing Document AI and Gemini clients to standardize field extraction.


#### Delivery Notes (true/false)

The delivery notes and instructions are extracted from a PDF using a multi-modal LLM. Then depending on if at least one delivery note/address is identfied it returns true otherwise it returns false. 

- **Configuration Details**:  
  The `DELIVERY_INSTRUCTIONS_EXTRACTION` dictionary contains specific instructions, examples, and a JSON schema that guides the extraction of addresses from unstructured text.


### Logging and Formatting in CloudRun API

The `logging_config.py` file in `CloudRun/fbm_api` provides structured logging capabilities using custom log formatting and Google Cloud Logging integration. This setup includes specific loggers for different logging needs (default, error, and exception logs) and formats logs to be easily ingested by BigQuery and other structured log analysis tools.

#### Key Components

1. **Custom BigQueryFormatter**  
   - The `BigQueryFormatter` class allows log messages to be formatted as JSON, structured to match the schema of predefined Pydantic models (`DefaultLog`, `ErrorLog`, `ExceptionLog`), making them compatible with BigQuery’s structured logging requirements.
   - The formatter supports both production-style JSON logging and pretty-printing for local development, controlled by the `pretty` parameter.

2. **Setup Logger Function**  
   - The `setup_logger` function initializes a logger, configures the `BigQueryFormatter`, and attaches it to a `CloudLoggingHandler` for integration with Google Cloud Logging. This function takes in a Pydantic model as an argument to structure log entries.
   - The logging level can be set dynamically, and the formatter is adapted based on the `DEPLOYMENT` environment variable, which toggles between development and production settings.

3. **Logging Functions for Error, Exception, and Default Logs**  
   - The file includes three main logging functions—`log_error`, `log_exception`, and `log_default`—to handle various log types:
     - **log_error** captures error-level logs, including stack traces and additional JSON payloads.
     - **log_exception** records exceptions with details like document ID, file name, GCS location, failed fields, and confidence scores.
     - **log_default** handles general log messages, allowing additional context through optional parameters like `resource_type`, `resource_labels`, and `json_payload`.

This structured logging approach ensures that all logs are well-formatted and accessible in Google Cloud Logging, allowing for easy search and analysis. As new error cases or specific logging needs arise, the models (`DefaultLog`, `ErrorLog`, `ExceptionLog`) can be extended to capture additional details.


### BigQuery Views: Headers and Lines

This repository includes functionality to create and manage BigQuery views for processing header and line data. These views are essential for data organization and analysis, and the process of creating and updating them is managed through specific scripts and GitHub Actions workflows.

#### View Creation and Deployment

The views for headers and lines are created and updated using pre-defined SQL queries in `queries.py`. Here’s an overview of the setup and update process:

1. **Query Definitions**  
   - Queries for headers, lines, and other necessary tables are defined in `deploy/bigquery/queries.py`.
   - To modify a specific view, such as the header view, locate and edit the corresponding SQL query within `queries.py`. Each query corresponds to a view or table, making it easy to identify and update the required query.

2. **Execution via Shell Scripts**  
   - Deployment scripts (`prod.sh` and `dev.sh`) in `deploy/cloud_function` handle the setup for development and production environments. Running these scripts triggers the view creation process and applies any updates to BigQuery views based on the modified queries.

3. **Deployment Automation with GitHub Actions**  
   - GitHub Actions workflows in `.github/workflows/` handle the automated deployment of BigQuery views to the target environment.
   - These workflows use the shell scripts (`prod.sh` or `dev.sh`) to apply updates, ensuring that any modified queries in `queries.py` are executed and reflected in the BigQuery views.
   - **Updating Views**: After updating `queries.py`, push your changes to the appropriate branch. GitHub Actions will run the workflow and deploy the changes to BigQuery, either in the development or production environment, based on the branch.

> **Note:** For updating a specific view, make the necessary changes in `queries.py`, commit the updates, and push to the correct branch (dev or main). GitHub Actions will handle the deployment, ensuring your changes are applied in BigQuery.


### Error Handling for Headers and Lines Models

The `header.py` and `lines.py` files, located in `CloudRun/fbm_api/models/`, define Pydantic models essential for processing header and line data within the Cloud Run `fbm_api` service. These models incorporate error handling to manage irregular data inputs and edge cases encountered during document processing.

#### Edge Case Management

As data is processed through the `header.py` and `lines.py` models, the following mechanisms are in place to address unexpected values:

- **Pydantic Validation**  
  Each model leverages Pydantic's validation capabilities to enforce data types and handle incorrect or unexpected input values. This helps maintain data integrity and prevents common processing errors.
  
- **Custom Error Handling**  
  Specific error handling logic is applied to catch and manage unusual edge cases. As more scenarios are identified in production, additional error handling can be incorporated to improve model robustness and error reporting.

> **Note:** This error handling structure is designed to be built upon as more edge cases are encountered. If an error scenario consistently arises, consider adding additional validation or custom error messages to these models to streamline troubleshooting.

By managing these edge cases directly within the Pydantic models, the `fbm_api` service can maintain stable performance and improve reliability across diverse document types.


Configuration
-----------------------------

### Updating Global and Environment Variables

This repository utilizes environment variables to manage configuration settings across different environments (development and production). Environment variables are primarily stored in `.env.DEV` and `.env.PROD` files located in `CloudRun/fbm_api`. Follow these steps to add or update environment variables in the Cloud Run and Cloud Function components.

#### Adding New Environment Variables

1. **Cloud Run Environment Variables**  
   - For Cloud Run services (`fbm_api`), if you need to add a new environment variable, update both the `.env` file and `config.py`:
     - **.env Files**: Add the new variable to either `.env.DEV` or `.env.PROD`, depending on your target environment.
     - **config.py**: Update `config.py` in `cloudrun/fbm_api` to reference the new variable. This ensures it’s properly loaded into the application’s configuration.

2. **Cloud Function Environment Variables**  
   - In the Cloud Function, environment variables are managed separately with the `VariableConfig` file in `CloudFunctions/ingest_documents`. This file contains any global or environment-specific variables needed solely within the Cloud Function.

#### Environment File Structure

Each `.env` file contains key-value pairs representing environment-specific configurations. Example:

```plaintext
# Example .envDEV or .envPROD
API_KEY="your_api_key_here"
DATABASE_URL="your_database_url_here"
```

### Changing the Processor and Processor Version

The pipeline relies on a specified Document AI processor for processing documents. If you need to change the processor or version being used, follow these steps:

0. **Ensure the processor version is deployed**
   - This is done in the DEPLOY tab in the respective processor. 

1. **Update the Text Extractor Processor ID and Version ID**  
   - The processor ID is defined by the `EXTRACTOR_PROCESSOR_ID` variable and the processor version ID is defined by the `EXTRACTOR_PROCESSOR_VERSION_ID` variable, located in the environment-specific configuration files (`.env.<deployment>`).
   - To change the processor, update the `EXTRACTOR_PROCESSOR_ID` and `EXTRACTOR_PROCESSOR_VERSION_ID` variables in the relevant `.env.<deployment>` file (e.g., `.env.dev` or `.env.prod`) with the desired processor name.

2. **Update the Splitter Processor ID and Version ID**
   - The processor name is defined by the `SPLITTER_PROCESSOR_ID` variable and the processor version ID is defined by the `SPLITTER_PROCESSOR_VERSION_ID`, located in the environment-specific configuration files (`.env.<deployment>`).
   - To change the processor, update the `SPLITTER_PROCESSOR_ID` and `SPLITTER_PROCESSOR_VERSION_ID` variables in the relevant `.env.<deployment>` file (e.g., `.env.dev` or `.env.prod`) with the desired processor name.

> **Note**: After updating the `.env.<deployment>` file, redeploy the pipeline or services to apply the changes. This ensures the pipeline will use the updated processor and version in subsequent document processing tasks.


### Update Gemini Version
Whether due to deprecation or to try a different gemini model, this pull request change that update gemini 1.5 to gemini 1.5 shows how to implement that: https://github.com/fbmsales/fbmQuickOrder/pull/73
