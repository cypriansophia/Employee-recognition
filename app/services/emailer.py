"""
Emails a generated flyer to a supervisor as an attachment, using
smtplib against whatever SMTP server is configured in .env (Gmail by
default - see MAIL_SERVER/MAIL_PORT).

To use Gmail: enable 2-factor authentication on the Google account,
then create an "App Password" (Google Account -> Security -> App
Passwords) and put that - not the regular account password - in
MAIL_PASSWORD.
"""
import os
import smtplib
from email.message import EmailMessage

from dotenv import load_dotenv

from app.models import Employee, GeneratedFlyer, Supervisor
from app.services.flyer_generator import GENERATED_DIR

load_dotenv()

MAIL_USERNAME = os.getenv("MAIL_USERNAME") or None
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD") or None
MAIL_FROM = os.getenv("MAIL_FROM") or MAIL_USERNAME
MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))


def is_email_configured() -> bool:
    return bool(MAIL_USERNAME and MAIL_PASSWORD and MAIL_FROM)


def send_flyer_email(supervisor: Supervisor, employee: Employee, flyer: GeneratedFlyer) -> None:
    """
    Email a generated flyer to the supervisor as an attachment.
    Raises RuntimeError if SMTP credentials aren't configured, or
    whatever smtplib raises if sending fails (e.g. bad credentials).
    """
    if not is_email_configured():
        raise RuntimeError(
            "Email is not configured - set MAIL_USERNAME, MAIL_PASSWORD, and MAIL_FROM in .env"
        )

    if flyer.flyer_type == "anniversary" and flyer.years is not None:
        occasion = f"{flyer.years}-year work anniversary"
    elif flyer.flyer_type == "anniversary":
        occasion = "work anniversary"
    else:
        occasion = "birthday"

    message = EmailMessage()
    message["Subject"] = f"It's {employee.full_name}'s {occasion} today!"
    message["From"] = MAIL_FROM
    message["To"] = supervisor.email
    message.set_content(f"It's {employee.full_name}'s {occasion} today - flyer attached.")

    flyer_path = os.path.join(GENERATED_DIR, flyer.image_filename)
    with open(flyer_path, "rb") as f:
        message.add_attachment(f.read(), maintype="image", subtype="png", filename=flyer.image_filename)

    with smtplib.SMTP(MAIL_SERVER, MAIL_PORT) as smtp:
        smtp.starttls()
        smtp.login(MAIL_USERNAME, MAIL_PASSWORD)
        smtp.send_message(message)
