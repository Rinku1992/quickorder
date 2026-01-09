import traceback
import json
from config import get_settings
from fastapi import APIRouter, HTTPException
from logging_config import log_default, log_error
from models import SendEmailRequest, SendEmailResponse
from utils import get_json_from_gcs, get_secret, prepare_email_subject, send_email

settings = get_settings()

router = APIRouter()


@router.post("/send_email", response_model=SendEmailResponse)
def send_order_route(request: SendEmailRequest):

    # TEMPORARY: Disable "Attention Required" email sending in production after successful workflow execution
    if settings.DEPLOYMENT == "prod":
        log_default(
            log_message="Email sending temporarily disabled in production",
            json_payload=json.dumps({"firestore_id": request.firestore_id})
        )
        return {
            "success": True,
            "message": "Email sending disabled in production (temporary)"
        }

    try:
        # Fetch JSON data from GCS
        previous_job_status = request.status
        firestore_id = request.firestore_id

        # this covers the edge case where the input ZIP does not contain a header JSON
        if request.header_json_gcs_uri is None:
            raise HTTPException(
                status_code=400,
                detail="header_json_gcs_uri is missing from request.",
            )

        email_data = get_json_from_gcs(request.header_json_gcs_uri)
        subject, email_body = prepare_email_subject(email_data)

        # Extract email recipient
        if settings.DEPLOYMENT == "dev":
            to_email = settings.DEV_TEST_EMAIL

        else:
            to_email = f"{email_data.get('inside_sales_rep')}, {email_data.get('outside_sales_rep')}, {email_data.get('branch_contacts')}"

        if (
            previous_job_status == "success"
        ):  # this means send_email is triggered after write_to_bigquery
            log_message = f"Send Email triggered for processed document."
        elif (
            previous_job_status == "failure"
        ):  # this means send_email is triggered after workflow_failure
            log_message = f"Send Email triggered for exception document."
            # For failures, alert email is already sent by send_simple_alert()
            # Skip customer email to avoid confusion
            log_default(
                log_message="Skipping customer email for failed order - alert already sent to FBM team",
                json_payload=json.dumps({"firestore_id": firestore_id})
            )
            return {
                "success": True,
                "message": "Alert email sent instead of customer email for failed order"
            }

        log_default(
            log_message=log_message,
            json_payload=json.dumps(
                {
                    "firestore_id": firestore_id,
                    "to_email": to_email,
                    "subject": subject,
                    "email_body": email_body,
                }
            ),
        )

        # Fetch Mailgun SMTP credentials from Secret Manager
        mailgun_user = get_secret("MAILGUN_USER")
        mailgun_password = get_secret("MAILGUN_PASSWORD")

        response = send_email(
            to_email=to_email,
            subject=subject,
            body=email_body,
            mailgun_user=mailgun_user,
            mailgun_password=mailgun_password,
        )

        if response.get("success"):
            log_default(
                log_message="Email sent successfully!",
                json_payload=json.dumps(
                    {
                        "firestore_id": firestore_id,
                        "to_email": to_email,
                        "subject": subject,
                        "email_body": email_body,
                    }
                ),
            )
        else:
            log_error(
                function_name="send_order_route",
                endpoint="send_email",
                log_message=response.get("message"),
                error_type=response.get("error"),
                stack_trace=response.get("stack_trace"),
            )

        return response

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="send_order_route",
            endpoint="send_email",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=stack_trace,
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
        }
