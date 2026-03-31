from __future__ import annotations

from datetime import datetime
from email import message_from_bytes
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
import html
import imaplib
from pathlib import Path
import re

import httpx
import msal

from app.adapters.web_common import parse_datetime_maybe
from app.services.types import RawItem


class OutlookGraphAdapter:
    source_name = "outlook"

    def _decode_text(self, val: str | bytes | None) -> str:
        if val is None:
            return ""
        if isinstance(val, bytes):
            try:
                return val.decode("utf-8", errors="ignore")
            except Exception:
                return ""
        return str(val)

    def _extract_body_text(self, msg) -> str:
        plain_parts: list[str] = []
        html_parts: list[str] = []
        if msg.is_multipart():
            for part in msg.walk():
                ctype = (part.get_content_type() or "").lower()
                disp = (part.get("Content-Disposition") or "").lower()
                if "attachment" in disp:
                    continue
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or "utf-8"
                text = ""
                if payload is not None:
                    try:
                        text = payload.decode(charset, errors="ignore")
                    except Exception:
                        text = payload.decode("utf-8", errors="ignore")
                if ctype == "text/plain" and text.strip():
                    plain_parts.append(text)
                elif ctype == "text/html" and text.strip():
                    html_parts.append(text)
        else:
            payload = msg.get_payload(decode=True)
            ctype = (msg.get_content_type() or "").lower()
            charset = msg.get_content_charset() or "utf-8"
            if payload is not None:
                try:
                    text = payload.decode(charset, errors="ignore")
                except Exception:
                    text = payload.decode("utf-8", errors="ignore")
                if ctype == "text/plain":
                    plain_parts.append(text)
                elif ctype == "text/html":
                    html_parts.append(text)

        if plain_parts:
            return "\n".join(plain_parts).strip()

        if html_parts:
            merged = "\n".join(html_parts)
            # Keep simple and dependency-free HTML to text conversion.
            merged = re.sub(r"<[^>]+>", " ", merged)
            merged = html.unescape(merged)
            merged = re.sub(r"\s+", " ", merged)
            return merged.strip()

        return ""

    def _fetch_from_imap(self, window_start: datetime, window_end: datetime, imap_cfg: dict) -> list[RawItem]:
        if not imap_cfg.get("enabled", False):
            return []

        email_addr = str(imap_cfg.get("email") or "").strip()
        app_password = str(imap_cfg.get("app_password") or "").strip()
        host = str(imap_cfg.get("host") or "outlook.office365.com").strip()
        port = int(imap_cfg.get("port") or 993)
        folder = str(imap_cfg.get("folder") or "INBOX").strip()
        if not email_addr or not app_password:
            return []

        out: list[RawItem] = []
        conn = None
        try:
            conn = imaplib.IMAP4_SSL(host, port)
            conn.login(email_addr, app_password)
            conn.select(folder)
            since_date = window_start.strftime("%d-%b-%Y")
            status, data = conn.search(None, "SINCE", since_date)
            if status != "OK":
                return out

            ids = [x for x in (data[0] or b"").split() if x]
            for msg_id in ids[-80:]:
                st, msg_data = conn.fetch(msg_id, "(RFC822)")
                if st != "OK" or not msg_data:
                    continue
                raw = msg_data[0][1] if isinstance(msg_data[0], tuple) and len(msg_data[0]) > 1 else b""
                if not raw:
                    continue

                msg = message_from_bytes(raw)
                subject = str(make_header(decode_header(msg.get("Subject", ""))))
                dt = None
                try:
                    dt_raw = msg.get("Date")
                    if dt_raw:
                        dt = parsedate_to_datetime(dt_raw)
                        if dt.tzinfo is not None:
                            dt = dt.astimezone().replace(tzinfo=None)
                except Exception:
                    dt = None
                if dt and (dt < window_start or dt >= window_end):
                    continue

                body = self._extract_body_text(msg)
                message_id = self._decode_text(msg.get("Message-ID")) or self._decode_text(msg_id)
                out.append(
                    RawItem(
                        source_name=self.source_name,
                        source_doc_id=message_id,
                        source_url="",
                        title_original=subject.strip(),
                        body_original=body,
                        summary_original=body[:180],
                        publish_time=dt,
                        language_code="unknown",
                        raw_html=body,
                    )
                )
        except Exception:
            return []
        finally:
            if conn is not None:
                try:
                    conn.logout()
                except Exception:
                    pass
        return out

    def fetch(self, window_start: datetime, window_end: datetime, sources: dict) -> list[RawItem]:
        out: list[RawItem] = []
        secrets_path = Path("config/secrets.yaml")
        if not secrets_path.exists():
            return out

        # Lazy parse to avoid hard coupling in dry-run mode.
        import yaml

        secrets = yaml.safe_load(secrets_path.read_text(encoding="utf-8")) or {}

        # Prefer IMAP route when configured, so Azure Graph setup is optional.
        imap_out = self._fetch_from_imap(window_start, window_end, secrets.get("outlook_imap", {}))
        if imap_out:
            return imap_out

        graph_cfg = secrets.get("microsoft_graph", {})
        client_id = graph_cfg.get("client_id")
        tenant_id = graph_cfg.get("tenant_id")
        if not client_id or not tenant_id:
            return out

        authority = f"https://login.microsoftonline.com/{tenant_id}"
        app = msal.PublicClientApplication(client_id=client_id, authority=authority)
        scope = ["Mail.Read"]
        accounts = app.get_accounts()
        token_result = None
        if accounts:
            token_result = app.acquire_token_silent(scope, account=accounts[0])
        if not token_result:
            flow = app.initiate_device_flow(scopes=scope)
            if "user_code" not in flow:
                return out
            print(flow.get("message", "Please complete device login for Microsoft Graph."))
            token_result = app.acquire_token_by_device_flow(flow)
        access_token = (token_result or {}).get("access_token")
        if not access_token:
            return out

        delta_file = Path("data/runtime_cache/outlook_delta_link.txt")
        if delta_file.exists():
            url = delta_file.read_text(encoding="utf-8").strip()
        else:
            url = "https://graph.microsoft.com/v1.0/me/messages/delta?$top=50&$select=id,subject,receivedDateTime,body,webLink"
        headers = {"Authorization": f"Bearer {access_token}"}
        try:
            resp = httpx.get(url, headers=headers, timeout=20)
            resp.raise_for_status()
        except Exception:
            return out

        data = resp.json()
        next_delta = data.get("@odata.deltaLink") or data.get("@odata.nextLink")
        if next_delta:
            delta_file.parent.mkdir(parents=True, exist_ok=True)
            delta_file.write_text(str(next_delta), encoding="utf-8")
        rows = data.get("value", [])
        for row in rows:
            received = parse_datetime_maybe(row.get("receivedDateTime"))
            if received and (received < window_start or received >= window_end):
                continue
            body = ((row.get("body") or {}).get("content") or "").strip()
            out.append(
                RawItem(
                    source_name=self.source_name,
                    source_doc_id=row.get("id", ""),
                    source_url=row.get("webLink", ""),
                    title_original=(row.get("subject") or "").strip(),
                    body_original=body,
                    summary_original=body[:180],
                    publish_time=received,
                    language_code="unknown",
                    raw_html=body,
                )
            )
        return out
