import logging

import httpx
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pathlib import Path

from ..core.config import Config


BASE_DIR = Path(__file__).resolve().parent.parent.parent
MESSAGE_TEMPLATE_PATH = Path(BASE_DIR, 'templates')


mail_config = ConnectionConfig(
    MAIL_USERNAME = Config.MAIL_USERNAME,
    MAIL_PASSWORD = Config.MAIL_PASSWORD,
    MAIL_FROM = Config.MAIL_FROM,
    MAIL_PORT = Config.MAIL_PORT,
    MAIL_SERVER = Config.MAIL_SERVER,
    MAIL_FROM_NAME = Config.MAIL_FROM_NAME,
    MAIL_STARTTLS = Config.MAIL_STARTTLS,
    MAIL_SSL_TLS = Config.MAIL_SSL_TLS,
    USE_CREDENTIALS = Config.USE_CREDENTIALS,
    VALIDATE_CERTS = Config.VALIDATE_CERTS,
    TEMPLATE_FOLDER=MESSAGE_TEMPLATE_PATH,
)

smtp = FastMail(mail_config)
templates = Environment(
    loader=FileSystemLoader(str(MESSAGE_TEMPLATE_PATH)),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
)


class AccountMail:
    async def send_message(self, message, template_name):
        if Config.MAIL_SERVER == "smtp.invalid" and not Config.BREVO_API_KEY:
            raise RuntimeError("Account email is not configured")
        if not Config.BREVO_API_KEY:
            return await smtp.send_message(message, template_name=template_name)

        html = templates.get_template(template_name).render(**message.template_body)
        payload = {
            "sender": {"name": Config.MAIL_FROM_NAME, "email": Config.MAIL_FROM},
            "to": [{"email": str(address)} for address in message.recipients],
            "subject": message.subject,
            "htmlContent": html,
        }
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={"api-key": Config.BREVO_API_KEY.get_secret_value()},
                json=payload,
            )
        if response.status_code != 201 or not response.json().get("messageId"):
            raise RuntimeError("Email provider did not accept message")


mail = AccountMail()


async def deliver_account_email(message, template_name):
    try:
        await mail.send_message(message, template_name=template_name)
    except Exception as exc:
        # Provider details may include personal data or a reset URL.
        logging.getLogger(__name__).error("Account email failed: %s", type(exc).__name__)
        return False
    return True


def create_message(recipients: list[str], subject: str, template_body: dict):
    """
    Creates an email message schema with the specified recipients, subject, and template body.

    Args:
        recipients (list[str]): A list of recipient email addresses.
        subject (str): The subject line of the email.
        template_body (dict): A dictionary containing dynamic values for the email template.

    Returns:
        MessageSchema: An instance of MessageSchema configured with the provided subject, recipients, and template body.
    """

    return MessageSchema(
        subject=subject,
        recipients=recipients,
        template_body=template_body,
        subtype=MessageType.html,
    )
