import smtplib
import ssl
from email.message import EmailMessage

from flask import current_app


class DeliveryError(RuntimeError):
    pass


def send_verification(address, code):
    send_message(address, "Your RuneMind verification code",
                 f"Your RuneMind verification code is {code}. It expires in five minutes.",
                 {"email": address, "code": code})


def send_reset(address, link, expires_in):
    send_message(address, "Reset your RuneMind password",
                 f"Open this link within {expires_in} seconds to reset your password:\n\n{link}\n"
                 "If you did not request this, you can disregard this email.",
                 {"email": address, "reset_link": link})


def send_email_changed(old_address):
    send_message(old_address, "Your RuneMind email address was changed",
                 "Your RuneMind account now uses a different email address, and this one no longer works for it.\n"
                 "If you did not do this, someone knows your password. Tell the RuneMind administrator.",
                 {"email": old_address, "notice": "email_changed"})


def delivery_ready():
    config = current_app.config
    return config["MAIL_MODE"] == "mock" or (
        config["MAIL_MODE"] == "smtp" and config["SMTP_HOST"] and config["SMTP_FROM"]
    )


def send_message(address, subject, content, test_message):
    app = current_app
    config = app.config
    if config["MAIL_MODE"] == "mock":
        app.extensions.setdefault("mail_outbox", []).append(test_message)
        return
    if not delivery_ready():
        raise DeliveryError("Email delivery is unavailable.")

    try:
        message = EmailMessage()
        message["From"] = config["SMTP_FROM"]
        message["To"] = address
        message["Subject"] = subject
        message.set_content(content)
        security = config["SMTP_SECURITY"]
        if security not in {"starttls", "tls", "local"}:
            raise DeliveryError("Invalid email transport settings.")
        if security == "local" and (
            config["SMTP_HOST"] not in {"localhost", "127.0.0.1", "::1"}
            or config["SMTP_USERNAME"] or config["SMTP_PASSWORD"]
        ):
            raise DeliveryError("Plain SMTP requires an unauthenticated local mail sink.")
        context = ssl.create_default_context()
        if security == "tls":
            client = smtplib.SMTP_SSL(config["SMTP_HOST"], config["SMTP_PORT"], timeout=5,
                                      context=context)
        else:
            client = smtplib.SMTP(config["SMTP_HOST"], config["SMTP_PORT"], timeout=5)
        with client:
            if security == "starttls":
                client.starttls(context=context)
            if config["SMTP_USERNAME"]:
                client.login(config["SMTP_USERNAME"], config["SMTP_PASSWORD"])
            client.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError):
        raise DeliveryError("Email delivery is unavailable.") from None
