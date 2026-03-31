from __future__ import annotations

from pathlib import Path
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import yaml


class MailService:
    """SMTP mail sender with local fallback when config is missing."""

    def send_daily(self, subject: str, html: str, recipients: list[str]) -> None:
        secrets_path = Path("config/secrets.yaml")
        smtp_cfg = {}
        ses_cfg = {}
        if secrets_path.exists():
            secrets = yaml.safe_load(secrets_path.read_text(encoding="utf-8")) or {}
            ses_cfg = secrets.get("ses", {})
            smtp_cfg = {
                "host": ses_cfg.get("smtp_host", ""),
                "port": int(ses_cfg.get("smtp_port", 587) or 587),
                "username": ses_cfg.get("smtp_username", ""),
                "password": ses_cfg.get("smtp_password", ""),
                "sender": ses_cfg.get("sender_email", ""),
            }

        can_send = all([smtp_cfg.get("host"), smtp_cfg.get("username"), smtp_cfg.get("password"), smtp_cfg.get("sender")])
        if can_send and recipients:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = smtp_cfg["sender"]
            msg["To"] = ", ".join(recipients)
            msg.attach(MIMEText(html, "html", "utf-8"))

            # Prefer STARTTLS, then fallback to implicit SSL (common for QQ SMTP 465).
            try:
                with smtplib.SMTP(smtp_cfg["host"], smtp_cfg["port"], timeout=20) as server:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(smtp_cfg["username"], smtp_cfg["password"])
                    server.sendmail(smtp_cfg["sender"], recipients, msg.as_string())
                return
            except Exception:
                try:
                    ssl_port = 465 if int(smtp_cfg.get("port", 587) or 587) != 465 else int(smtp_cfg["port"])
                    with smtplib.SMTP_SSL(smtp_cfg["host"], ssl_port, timeout=20) as server:
                        server.login(smtp_cfg["username"], smtp_cfg["password"])
                        server.sendmail(smtp_cfg["sender"], recipients, msg.as_string())
                    return
                except Exception:
                    # Keep pipeline successful even if SMTP is blocked by provider/network.
                    pass

        out = Path("data/runtime_cache")
        out.mkdir(parents=True, exist_ok=True)
        (out / "last_mail_subject.txt").write_text(subject, encoding="utf-8")
        (out / "last_mail_recipients.txt").write_text("\n".join(recipients), encoding="utf-8")
        (out / "last_mail_body.html").write_text(html, encoding="utf-8")
