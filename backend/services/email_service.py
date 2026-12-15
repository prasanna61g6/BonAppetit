
import os
import smtplib
from email.message import EmailMessage


def send_otp_email(recipient_email: str, otp: str):
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_email = os.getenv("SMTP_EMAIL")
    smtp_password = os.getenv("SMTP_PASSWORD")

    if not all([smtp_host, smtp_email, smtp_password]):
        raise RuntimeError("SMTP configuration is incomplete.")

    message = EmailMessage()
    message["Subject"] = "Bon Apetite - Owner Login Verification"
    message["From"] = f"Bon Apetite <{smtp_email}>"
    message["To"] = recipient_email

    message.set_content(
        f"""
Hello,

Your Bon Apetite owner login verification code is:

{otp}

This OTP is valid for 5 minutes.

Please do not share this code with anyone.

If you did not request this code, you can safely ignore this email.

Regards,
Bon Apetite Team
For the Hands That Create, and the Hearts They Serve.
"""
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_email, smtp_password)
            server.send_message(message)

    except (smtplib.SMTPException, OSError) as error:
        raise RuntimeError("Unable to send OTP email.") from error
