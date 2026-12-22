"""Email service for OTP and password-reset emails (Brevo HTTPS API or SMTP)."""

import asyncio
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import httpx
from app.config import settings
import logging

logger = logging.getLogger(__name__)

SEND_TIMEOUT_SECONDS = 15


def _send_smtp(msg: MIMEMultipart) -> None:
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=SEND_TIMEOUT_SECONDS) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(settings.smtp_email, settings.smtp_password)
        server.send_message(msg)


async def _deliver(msg: MIMEMultipart, to: str, html: str) -> None:
    """Send via Brevo when configured, else SMTP. Raises on failure."""
    if not settings.brevo_api_key:
        # smtplib blocks, so run it off the event loop or every request stalls.
        await asyncio.to_thread(_send_smtp, msg)
        return
    async with httpx.AsyncClient(timeout=SEND_TIMEOUT_SECONDS) as client:
        resp = await client.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.brevo_api_key},
            json={
                "sender": {"name": "DataLens AI", "email": settings.smtp_email},
                "to": [{"email": to}],
                "subject": msg["Subject"],
                "htmlContent": html,
            },
        )
    if resp.is_error:
        raise RuntimeError(f"Brevo returned {resp.status_code}: {resp.text}")


def _build_otp_html(otp: str, name: str) -> str:
    """Build HTML email template for OTP verification."""
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="margin:0;padding:0;background-color:#f0fdf4;font-family:'Segoe UI',Tahoma,Geneva,Verdana,sans-serif;">
        <div style="max-width:480px;margin:40px auto;background:#ffffff;border-radius:16px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">
            <div style="background:linear-gradient(135deg,#059669,#10b981);padding:32px 24px;text-align:center;">
                <h1 style="margin:0;color:#ffffff;font-size:24px;font-weight:700;">DataLens AI</h1>
                <p style="margin:8px 0 0;color:#d1fae5;font-size:14px;">Email Verification</p>
            </div>
            <div style="padding:32px 24px;">
                <p style="color:#374151;font-size:16px;margin:0 0 8px;">Hi {name},</p>
                <p style="color:#6b7280;font-size:14px;margin:0 0 24px;">Use the code below to verify your email address. This code expires in <strong>5 minutes</strong>.</p>
                <div style="background:#f0fdf4;border:2px dashed #10b981;border-radius:12px;padding:20px;text-align:center;margin:0 0 24px;">
                    <span style="font-size:36px;font-weight:700;letter-spacing:12px;color:#059669;">{otp}</span>
                </div>
                <p style="color:#9ca3af;font-size:12px;margin:0;text-align:center;">If you didn't request this code, you can safely ignore this email.</p>
            </div>
            <div style="background:#f9fafb;padding:16px 24px;text-align:center;border-top:1px solid #e5e7eb;">
                <p style="color:#9ca3af;font-size:11px;margin:0;">&copy; DataLens AI &mdash; Your Intelligent Data Analyst</p>
            </div>
        </div>
    </body>
    </html>
    """


async def send_otp_email(email: str, otp: str, name: str) -> bool:
    """Send OTP verification email.

    Returns True on success, False on failure.
    """
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"DataLens AI — Your verification code is {otp}"
        msg["From"] = f"DataLens AI <{settings.smtp_email}>"
        msg["To"] = email

        plain_text = (
            f"Hi {name},\n\n"
            f"Your DataLens AI verification code is: {otp}\n\n"
            f"This code expires in 5 minutes.\n\n"
            f"If you didn't request this code, you can safely ignore this email."
        )
        msg.attach(MIMEText(plain_text, "plain"))
        html = _build_otp_html(otp, name)
        msg.attach(MIMEText(html, "html"))

        await _deliver(msg, email, html)

        logger.info(f"OTP email sent to {email}")
        return True

    except Exception as e:
        logger.error(f"Failed to send OTP email to {email}: {e}")
        return False


async def send_reset_email(email: str, link: str, name: str) -> bool:
    """Send password-reset link email. Returns True on success."""
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "DataLens AI — Reset your password"
        msg["From"] = f"DataLens AI <{settings.smtp_email}>"
        msg["To"] = email

        plain_text = (
            f"Hi {name},\n\n"
            f"Reset your DataLens AI password using this link (valid for 30 minutes):\n{link}\n\n"
            f"If you didn't request this, you can safely ignore this email."
        )
        html = f"""
        <div style="max-width:480px;margin:40px auto;background:#fff;border-radius:16px;overflow:hidden;font-family:'Segoe UI',Tahoma,sans-serif;box-shadow:0 4px 24px rgba(0,0,0,0.08);">
            <div style="background:linear-gradient(135deg,#059669,#10b981);padding:32px 24px;text-align:center;">
                <h1 style="margin:0;color:#fff;font-size:24px;">DataLens AI</h1>
                <p style="margin:8px 0 0;color:#d1fae5;font-size:14px;">Password Reset</p>
            </div>
            <div style="padding:32px 24px;">
                <p style="color:#374151;font-size:16px;margin:0 0 8px;">Hi {name},</p>
                <p style="color:#6b7280;font-size:14px;margin:0 0 24px;">Click the button below to choose a new password. This link expires in <strong>30 minutes</strong> and can be used once.</p>
                <p style="text-align:center;margin:0 0 24px;"><a href="{link}" style="display:inline-block;background:#059669;color:#fff;text-decoration:none;padding:12px 28px;border-radius:10px;font-weight:600;">Reset Password</a></p>
                <p style="color:#9ca3af;font-size:12px;margin:0;text-align:center;">If you didn't request this, you can safely ignore this email.</p>
            </div>
        </div>
        """
        msg.attach(MIMEText(plain_text, "plain"))
        msg.attach(MIMEText(html, "html"))

        await _deliver(msg, email, html)

        logger.info(f"Reset email sent to {email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send reset email to {email}: {e}")
        return False
