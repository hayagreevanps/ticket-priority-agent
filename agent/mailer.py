"""Real email sending through SMTP (for example Gmail with an App Password).

Credentials are read from Streamlit secrets, never from code:
    SMTP_USER = "ziroticketpriority@gmail.com"
    SMTP_PASSWORD = "ziroticketpriority@1234"
    APP_URL       = "https://your-app.streamlit.app"
If they are missing, the app falls back to the simulated inbox only.
"""
import smtplib
import ssl
from email.message import EmailMessage


def email_configured(cfg: dict) -> bool:
    return bool(cfg.get("SMTP_USER") and cfg.get("SMTP_PASSWORD"))


def send_email(to: str, subject: str, text: str, html: str, cfg: dict):
    """Returns (sent: bool, info: str). Never raises, so email problems can't crash the agent."""
    if not email_configured(cfg):
        return False, "real email not set up (simulated inbox only)"
    user, password = cfg["SMTP_USER"], cfg["SMTP_PASSWORD"]
    host = cfg.get("SMTP_HOST", "smtp.gmail.com")
    port = int(cfg.get("SMTP_PORT", 465))

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"TriageAI Agent <{user}>"
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=20) as server:
            server.login(user, password)
            server.send_message(msg)
        return True, f"email sent to {to}"
    except smtplib.SMTPAuthenticationError:
        return False, "email login failed (check SMTP_USER / app password)"
    except Exception as e:  # network, DNS, timeout ...
        return False, f"email failed ({e.__class__.__name__})"
