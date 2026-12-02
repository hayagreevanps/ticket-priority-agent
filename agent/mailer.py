"""Real email sending through SMTP (for example Gmail with an App Password).

Credentials are read from Streamlit secrets (.streamlit/secrets.toml), never from code.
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
    user, password = cfg["SMTP_USER"], str(cfg["SMTP_PASSWORD"]).replace(" ", "")
    host = cfg.get("SMTP_HOST", "smtp.gmail.com")
    port = int(cfg.get("SMTP_PORT", 465))

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"TriageAI Agent <{user}>"
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    try:
        _send_ssl(host, port, user, password, msg)
        return True, f"email sent to {to}"
    except smtplib.SMTPAuthenticationError:
        return False, "email login failed (use a Gmail App Password, not your normal password)"
    except Exception as first_error:  # port 465 blocked? try STARTTLS on 587
        try:
            _send_starttls(host, 587, user, password, msg)
            return True, f"email sent to {to} (port 587)"
        except smtplib.SMTPAuthenticationError:
            return False, "email login failed (use a Gmail App Password, not your normal password)"
        except Exception as e:
            return False, (f"email failed ({first_error.__class__.__name__} on {port}, "
                           f"{e.__class__.__name__} on 587)")


def _send_ssl(host, port, user, password, msg) -> None:
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=20) as server:
        server.login(user, password)
        server.send_message(msg)


def _send_starttls(host, port, user, password, msg) -> None:
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.starttls(context=ssl.create_default_context())
        server.login(user, password)
        server.send_message(msg)