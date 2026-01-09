import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from config import get_settings
import traceback

# Load settings
settings = get_settings()


def prepare_email_subject(email_data: dict) -> tuple:

    url = f"{settings.QUICK_ORDERS_URL}/{email_data.get('myfbm_number')}"

    email_body = f"""
   
        **Do Not Reply to this email. This email address is not monitored.**

        A Quick Order Entry PO for {email_data.get("customer_name")} is ready for your review at: {url}.

        You are receiving this notification because you are a Sales Representative or Branch Operations Team member associated with this PO.

        If you have questions or feedback, contact myfbmsupport@fbmsales.com.

        """

    subject = f"Action Required: {email_data.get("customer_name")} PO Ready for Review, MyFBM Number: {email_data.get('myfbm_number')}"

    return subject, email_body


def send_email(
    to_email: str, subject: str, body: str, mailgun_user: str, mailgun_password: str
) -> dict:
    """
    Sends an email using Mailgun SMTP with credentials fetched from Google Cloud Secret Manager.
    The sender email (from_email) will be the Mailgun username retrieved from the secret manager.

    Args:
        to_email (str): Recipient's email address.
        subject (str): Email subject.
        body (str): Email body.

    Returns:
        dict: Success or failure message.
    """
    try:
        smtp_server = "smtp.mailgun.org"
        smtp_port = 587

        from_email = "ecommerce.support@fbmsales.com"  # Set the sender email as the Mailgun username

        msg = MIMEMultipart()
        msg["From"] = from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(mailgun_user, mailgun_password)
        server.sendmail(from_email, to_email.split(","), msg.as_string())
        server.quit()
        return {"message": "Email sent successfully!", "success": True}
    except Exception as e:
        traceback_str = traceback.format_exc()
        print(traceback_str)
        return {
            "message": f"An error occurred: {str(e)}",
            "success": False,
            "error": e,
            "traceback": traceback_str,
        }
