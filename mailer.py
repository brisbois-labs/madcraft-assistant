"""Email alerts for MadCraft chat records.

Delivery options, in order:
1. Resend API (MADCRAFT_RESEND_API_KEY + MADCRAFT_EMAIL_FROM) - simplest hosted option.
2. SMTP (MADCRAFT_SMTP_HOST + MADCRAFT_SMTP_USER + MADCRAFT_SMTP_PASSWORD) -
   uses the shop's existing mailbox, for example sales@madcraftfab.com.
3. Outbox - when neither is set, the email is saved as a .eml file in
   data/outbox/ so no lead is lost, and the chat desk shows a setup warning.

Nothing here needs a third-party Python package.
"""

from __future__ import annotations

import json
import re
import smtplib
import ssl
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from bot import BUSINESS, EMAIL_RE

HELP_LABELS = {
    "hot": "HOT LEAD",
    "warm": "WARM LEAD",
    "sus": "SUS",
}


def _clean_header(value):
    return re.sub(r"[\r\n]+", " ", str(value or "")).strip()


def subject_for(kind, record_no):
    if kind == "sus":
        return f"SUS Chat Record Number -- {record_no}"
    if kind == "hot":
        return f"HOT LEAD Chat Record Number -- {record_no}"
    return f"WARM LEAD Chat Record Number -- {record_no}"


def _format_contact(state):
    s = state.get("slots", {})
    bits = []
    if s.get("contact_name"):
        bits.append(f"Name: {s['contact_name']}")
    if s.get("company"):
        bits.append(f"Company: {s['company']}")
    if s.get("phone"):
        bits.append(f"Phone: {s['phone']}")
    if s.get("email"):
        bits.append(f"Email: {s['email']}")
    if not bits:
        return "No contact details left."
    return " | ".join(bits)


def build_alert(chat, messages, state, kind):
    """Return (subject, body, reply_to) for a chat alert email."""
    record_no = chat.get("record_no", "")
    slots = state.get("slots", {})
    flags = state.get("flags", {})
    cls = state.get("lead_class") or kind
    label = HELP_LABELS.get(kind, kind.upper())
    subject = subject_for(kind, record_no)

    if kind == "sus":
        headline = (
            f"SUS Chat Record Number -- {record_no}\n"
            "This chat did not look like a serious MadCraft lead. No urgent action is needed.\n"
        )
    elif kind == "hot":
        headline = (
            f"HOT LEAD Chat Record Number -- {record_no}\n"
            "This chat looks like a live job. Call the visitor now for the fastest service.\n"
        )
    else:
        headline = (
            f"WARM LEAD Chat Record Number -- {record_no}\n"
            "This chat has real project details but is not a confirmed hot lead yet.\n"
        )

    lines = [
        headline,
        f"Class: {label}",
        f"Record: {record_no}",
        f"Score: {state.get('score', 0)}",
        f"Status: {'ended' if flags.get('ended') else 'active'}",
        f"Started: {chat.get('created_at', '')}",
        f"Last update: {chat.get('updated_at', '')}",
        f"Page: {chat.get('page_url', '') or '(not provided)'}",
        f"Lead source: {chat.get('lead_source', '') or '(not provided)'}",
        "",
        "CONTACT",
        _format_contact(state),
        "",
        "ORDER BRIEF",
        f"Service: {slots.get('service') or 'Not provided'}",
        f"Part: {slots.get('part') or 'Not provided'}",
        f"Material: {slots.get('material') or 'Not provided'}"
        + (f", {slots.get('thickness')}" if slots.get("thickness") and slots.get("thickness", "").lower() not in (slots.get("material") or "").lower() else ""),
        f"Quantity: {slots.get('quantity') or 'Not provided'}",
        f"Timeline: {slots.get('timeline') or 'Not provided'}",
        f"Finish: {slots.get('finish') or 'Not provided'}",
        f"File: {slots.get('file_status') or 'Not provided'}",
        f"Delivery: {slots.get('shipping') or 'Not provided'}",
        f"Notes: {slots.get('notes') or '(none)'}",
        "",
        "SIGNALS",
    ]
    if state.get("signals"):
        lines.extend(f"- {s}" for s in state["signals"])
    else:
        lines.append("- No strong buying signals.")
    if state.get("sus_flags"):
        lines.append("SUS flags: " + ", ".join(state.get("sus_flags", [])))
    if state.get("soft_flags"):
        lines.append("Soft flags: " + ", ".join(state.get("soft_flags", [])))
    if flags.get("bot_unsure") or state.get("unsure_fields"):
        fields = ", ".join(state.get("unsure_fields") or [])
        lines.append("Bot was not sure about: " + (fields or "an answer"))

    lines.extend([
        "",
        "NEXT STEP",
        f"Call or text: {BUSINESS['phone_display']}",
        f"Visitor email: {slots.get('email') or '(none)'}",
        f"Quote tool: {BUSINESS['quote_url']}",
        f"Admin: {chat.get('admin_url') or '(open /admin on the chat server)'}",
        "",
        "TRANSCRIPT",
        "----------",
    ])
    for m in messages:
        who = "Visitor" if m.get("role") == "visitor" else "MadCraft Assistant"
        stamp = m.get("created_at", "")
        lines.append(f"[{stamp}] {who}:")
        lines.append(m.get("text", ""))
        lines.append("")
    lines.append("----------")
    lines.append("END OF CHAT RECORD")
    body = "\n".join(lines)

    reply_to = slots.get("email") or ""
    if reply_to and not EMAIL_RE.fullmatch(reply_to):
        reply_to = ""
    return subject, body, reply_to


class Mailer:
    def __init__(self, data_dir, notify_email=None, provider=None, from_email=None,
                 resend_api_key=None, smtp_host=None, smtp_port=None, smtp_user=None,
                 smtp_password=None, smtp_starttls=None, smtp_ssl=None):
        self.data_dir = Path(data_dir)
        self.outbox_dir = self.data_dir / "outbox"
        self.notify_email = (notify_email or "sales@madcraftfab.com").strip()
        self.provider_setting = (provider or "auto").strip().lower()
        self.from_email = _clean_header(from_email or "")
        self.resend_api_key = (resend_api_key or "").strip()
        self.smtp_host = (smtp_host or "").strip()
        try:
            self.smtp_port = int(smtp_port or 587)
        except (TypeError, ValueError):
            self.smtp_port = 587
        self.smtp_user = (smtp_user or "").strip()
        self.smtp_password = smtp_password or ""
        self.smtp_starttls = smtp_starttls if smtp_starttls is not None else (self.smtp_port == 587)
        self.smtp_ssl = smtp_ssl if smtp_ssl is not None else (self.smtp_port == 465)

    def mode(self):
        if self.provider_setting == "outbox":
            return "outbox"
        if self.provider_setting in ("resend", "auto") and self.resend_api_key:
            return "resend"
        if self.provider_setting in ("smtp", "auto") and self.smtp_host and self.smtp_user:
            return "smtp"
        return "outbox"

    def config_status(self):
        mode = self.mode()
        if mode == "resend":
            label = "LIVE - Resend API"
        elif mode == "smtp":
            label = f"LIVE - SMTP {self.smtp_host}:{self.smtp_port}"
        else:
            label = "OUTBOX ONLY - email delivery is not configured"
        from_addr = self._from_address(mode)
        return {
            "mode": mode,
            "live": mode != "outbox",
            "label": label,
            "notify_email": self.notify_email,
            "from_email": from_addr,
            "outbox_dir": str(self.outbox_dir),
        }

    def _from_address(self, mode=None):
        mode = mode or self.mode()
        if self.from_email:
            return self.from_email
        if mode == "smtp":
            return self.smtp_user or f"MadCraft Chat <alerts@madcraftfab.com>"
        if mode == "resend":
            return "MadCraft Chat <onboarding@resend.dev>"
        return "MadCraft Chat <alerts@madcraftfab.com>"

    def _write_eml(self, to_addr, subject, body, reply_to=""):
        self.outbox_dir.mkdir(parents=True, exist_ok=True)
        msg = EmailMessage()
        msg["Subject"] = _clean_header(subject)
        msg["From"] = self._from_address()
        msg["To"] = _clean_header(to_addr)
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain="madcraftfab.com")
        if reply_to and EMAIL_RE.fullmatch(reply_to):
            msg["Reply-To"] = reply_to
        msg.set_content(body, charset="utf-8")
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", subject)[:80].strip("_")
        fname = f"{safe}_{datetime.now().strftime('%Y%m%d-%H%M%S')}_{uuid.uuid4().hex[:4]}.eml"
        path = self.outbox_dir / fname
        path.write_bytes(msg.as_bytes())
        return str(path)

    def _send_resend(self, to_addr, subject, body, reply_to=""):
        from_addr = self._from_address("resend")
        payload = {
            "from": from_addr,
            "to": [to_addr],
            "subject": _clean_header(subject),
            "text": body,
        }
        if reply_to:
            payload["reply_to"] = reply_to
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.resend_api_key}",
                "Content-Type": "application/json",
                "User-Agent": "MadCraftChat/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read().decode("utf-8", "replace")
                if 200 <= resp.status < 300:
                    return True, f"Resend accepted the message: {data[:300]}"
                return False, f"Resend HTTP {resp.status}: {data[:500]}"
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:500]
            except Exception:
                pass
            return False, f"Resend HTTP {e.code}: {detail or e.reason}"
        except Exception as e:
            return False, f"Resend error: {e}"

    def _send_smtp(self, to_addr, subject, body, reply_to=""):
        msg = EmailMessage()
        msg["Subject"] = _clean_header(subject)
        msg["From"] = self._from_address("smtp")
        msg["To"] = _clean_header(to_addr)
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain="madcraftfab.com")
        if reply_to and EMAIL_RE.fullmatch(reply_to):
            msg["Reply-To"] = reply_to
        msg.set_content(body, charset="utf-8")
        try:
            context = ssl.create_default_context()
            if self.smtp_ssl:
                server = smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, timeout=20, context=context)
            else:
                server = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=20)
            with server:
                server.ehlo()
                if self.smtp_starttls and not self.smtp_ssl:
                    server.starttls(context=context)
                    server.ehlo()
                if self.smtp_user:
                    server.login(self.smtp_user, self.smtp_password)
                server.send_message(msg)
            return True, "SMTP accepted the message."
        except Exception as e:
            return False, f"SMTP error: {e}"

    def send(self, subject, body, reply_to="", to_addr=None, write_backup=True):
        """Send one email. Returns a dict with provider, status, detail, file_path, to."""
        to_addr = (to_addr or self.notify_email or "").strip()
        if not to_addr or not EMAIL_RE.fullmatch(to_addr):
            return {
                "provider": "none", "status": "failed", "detail": f"Invalid notification email: {to_addr!r}",
                "file_path": "", "to": to_addr, "subject": _clean_header(subject),
            }
        if not write_backup:
            # Used for test sends; never create outbox files for a test.
            pass
        mode = self.mode()
        subject = _clean_header(subject)
        if mode == "resend":
            ok, detail = self._send_resend(to_addr, subject, body, reply_to)
            provider = "resend"
        elif mode == "smtp":
            ok, detail = self._send_smtp(to_addr, subject, body, reply_to)
            provider = "smtp"
        else:
            ok, detail = False, "Email delivery is not configured. Set Resend or SMTP in .env."
            provider = "outbox"

        file_path = ""
        if ok:
            status = "sent"
        elif provider == "outbox":
            file_path = self._write_eml(to_addr, subject, body, reply_to)
            status = "outbox"
            detail = f"{detail} Saved to outbox."
        else:
            status = "failed"
            if write_backup:
                try:
                    file_path = self._write_eml(to_addr, subject, body, reply_to)
                    detail = f"{detail} A backup copy was saved to the outbox."
                except Exception as e:
                    detail = f"{detail} Could not save backup: {e}"
        return {
            "provider": provider,
            "status": status,
            "detail": detail,
            "file_path": file_path,
            "to": to_addr,
            "subject": subject,
        }
