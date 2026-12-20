"""MadCraft Assistant - Flask app, API, email alerts, and operator desk.

Run locally:      python app.py
Production:       gunicorn app:app --bind 0.0.0.0:$PORT
Operator desk:    /admin
Embed script:     /widget.js
"""

from __future__ import annotations

import csv
import hmac
import io
import json
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, time as dtime, timedelta, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from flask import (
    Flask, Response, abort, has_request_context, jsonify, redirect,
    render_template, request, send_from_directory, session, url_for,
)

from bot import BUSINESS, MadCraftBot, normalize_text
from mailer import Mailer, build_alert, subject_for
from store import Store, utc_now

BASE_DIR = Path(__file__).resolve().parent
SESSION_RE = re.compile(r"^[0-9a-f]{32}$")

try:
    DENVER_TZ = ZoneInfo("America/Denver")
except Exception:  # pragma: no cover - fallback when tzdata is missing
    DENVER_TZ = timezone(timedelta(hours=-7))


def _load_env_file(path: Path):
    """Load simple KEY=VALUE lines from .env without extra packages."""
    if not path.exists():
        return
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if not key:
                continue
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            os.environ.setdefault(key, value)
    except OSError:
        pass


def _env_bool(name: str, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _get_secret(path: Path):
    env = os.environ.get("MADCRAFT_SECRET_KEY")
    if env:
        return env
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = secrets.token_hex(32)
    path.write_text(value, encoding="utf-8")
    return value


def _get_admin_password(path: Path):
    env = os.environ.get("MADCRAFT_ADMIN_PASSWORD")
    if env:
        return env, False
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value, True
    value = secrets.token_urlsafe(9)
    path.write_text(value, encoding="utf-8")
    return value, True


_load_env_file(BASE_DIR / ".env")

DATA_DIR = Path(os.environ.get("MADCRAFT_DATA_DIR") or (BASE_DIR / "data")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

SECRET_KEY = _get_secret(DATA_DIR / "secret.key")
ADMIN_PASSWORD, ADMIN_PASSWORD_FROM_FILE = _get_admin_password(DATA_DIR / "admin_password.txt")
PUBLIC_URL = os.environ.get("MADCRAFT_PUBLIC_URL", "").rstrip("/")
ALLOWED_ORIGINS = [
    o.strip().rstrip("/") for o in os.environ.get(
        "MADCRAFT_ALLOWED_ORIGINS",
        "https://madcraftfab.com,https://www.madcraftfab.com",
    ).split(",") if o.strip()
]
ALLOW_ANY_ORIGIN = _env_bool("MADCRAFT_ALLOW_ANY_ORIGIN", False)
TRUST_PROXY = _env_bool("MADCRAFT_TRUST_PROXY", False)
IDLE_MINUTES = max(3, int(os.environ.get("MADCRAFT_IDLE_MINUTES", "15") or 15))
DISABLE_SWEEPER = _env_bool("MADCRAFT_DISABLE_SWEEPER", False)
CHAT_RATE_LIMIT = int(os.environ.get("MADCRAFT_CHAT_RATE_LIMIT", "30") or 30)
LOGIN_RATE_LIMIT = 8

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=_env_bool("MADCRAFT_SECURE_COOKIES", False),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    MAX_CONTENT_LENGTH=64 * 1024,
    JSON_AS_ASCII=False,
)

bot = MadCraftBot()
store = Store(DATA_DIR / "chats.db")
mailer = Mailer(
    data_dir=DATA_DIR,
    notify_email=os.environ.get("MADCRAFT_NOTIFY_EMAIL") or BUSINESS["email"],
    provider=os.environ.get("MADCRAFT_EMAIL_PROVIDER") or "auto",
    from_email=os.environ.get("MADCRAFT_EMAIL_FROM") or "",
    resend_api_key=os.environ.get("MADCRAFT_RESEND_API_KEY") or "",
    smtp_host=os.environ.get("MADCRAFT_SMTP_HOST") or "",
    smtp_port=os.environ.get("MADCRAFT_SMTP_PORT") or 587,
    smtp_user=os.environ.get("MADCRAFT_SMTP_USER") or "",
    smtp_password=os.environ.get("MADCRAFT_SMTP_PASSWORD") or "",
    smtp_starttls=_env_bool("MADCRAFT_SMTP_STARTTLS", True) if os.environ.get("MADCRAFT_SMTP_STARTTLS") is not None else None,
    smtp_ssl=_env_bool("MADCRAFT_SMTP_SSL", False) if os.environ.get("MADCRAFT_SMTP_SSL") is not None else None,
)


# --------------------------------------------------------------------- helpers
class RateLimiter:
    def __init__(self):
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key, limit, window_seconds):
        now = time.time()
        with self._lock:
            q = self._hits[key]
            while q and q[0] < now - window_seconds:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            if len(self._hits) > 5000:
                # Drop empty buckets to keep memory small.
                for k in list(self._hits.keys()):
                    if not self._hits[k]:
                        self._hits.pop(k, None)
            return True


limiter = RateLimiter()


def client_ip():
    if TRUST_PROXY:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


def valid_session_id(value):
    return bool(value and SESSION_RE.fullmatch(str(value)))


def _origin_allowed(origin):
    if not origin:
        return False
    if ALLOW_ANY_ORIGIN:
        return True
    origin = origin.strip().rstrip("/")
    if origin in ALLOWED_ORIGINS:
        return True
    try:
        parsed = urlparse(origin)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1")


def admin_link():
    if PUBLIC_URL:
        return f"{PUBLIC_URL}/admin"
    if has_request_context():
        return request.host_url.rstrip("/") + "/admin"
    return "http://localhost:5000/admin"


def _clean_str(value, max_len=2000):
    return value.strip()[:max_len] if isinstance(value, str) else ""


def business_status(now=None):
    """Return Denver open/closed status for Monday-Friday, 7 AM-4 PM MT."""
    if now is None:
        now = datetime.now(DENVER_TZ)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=DENVER_TZ)
    else:
        now = now.astimezone(DENVER_TZ)
    open_now = now.weekday() < 5 and 7 <= now.hour < 16

    next_open = ""
    if open_now:
        next_close = "today at 4 PM MT"
    else:
        next_close = ""
        for offset in range(8):
            day = (now + timedelta(days=offset)).date()
            if day.weekday() >= 5:
                continue
            candidate = datetime.combine(day, dtime(7, 0), tzinfo=DENVER_TZ)
            if candidate > now:
                delta = (day - now.date()).days
                day_label = "today" if delta == 0 else ("tomorrow" if delta == 1 else day.strftime("%A"))
                next_open = f"{day_label} at 7 AM MT"
                break

    label = "Open now" if open_now else "Closed now"
    note = "" if open_now else (
        f"Closed now. The team returns {next_open}. Leave your details and MadCraft will follow up."
    )
    return {
        "open": open_now,
        "label": label,
        "hours": "Mon-Fri, 7 AM-4 PM MT",
        "hours_note": note,
        "next_open": next_open,
        "next_close": next_close,
        "denver_time": now.isoformat(timespec="seconds"),
    }


@app.after_request
def add_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path.startswith("/api/"):
        origin = request.headers.get("Origin", "")
        if _origin_allowed(origin):
            resp.headers["Access-Control-Allow-Origin"] = origin.rstrip("/")
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            resp.headers["Access-Control-Max-Age"] = "600"
    if request.path.startswith("/admin"):
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


@app.before_request
def handle_preflight():
    if request.method == "OPTIONS" and request.path.startswith("/api/"):
        return Response(status=204)
    return None


# ----------------------------------------------------------------- chat mailer
def send_alert(chat, state, kind, force=False):
    """Build and send one alert. Returns the mailer result dict, or None."""
    if kind not in ("hot", "warm", "sus"):
        return None
    record_no = chat.get("record_no", "")
    messages = store.get_messages(chat["id"])
    chat_ctx = dict(chat)
    chat_ctx["admin_url"] = admin_link()
    subject, body, reply_to = build_alert(chat_ctx, messages, state, kind)
    result = mailer.send(subject, body, reply_to=reply_to)
    store.log_email(
        chat["id"], record_no, kind, subject, result.get("to", ""),
        result.get("provider", ""), result.get("status", ""),
        result.get("detail", ""), result.get("file_path", ""),
    )
    # Keep the last emailed class at the chat's current class so a manual
    # resend never causes a duplicate automatic email on the next message.
    current = state.get("lead_class") or ""
    if current in ("hot", "warm", "sus"):
        store.set_last_emailed(chat["id"], current)
    return result


def maybe_send_alert(chat, state):
    """Send an alert when a chat becomes HOT, WARM, or SUS."""
    cls = state.get("lead_class") or ""
    last = chat.get("last_emailed_class") or ""
    flags = state.get("flags", {})
    if cls == "hot" and last != "hot":
        return send_alert(chat, state, "hot")
    if cls == "sus" and last != "sus":
        return send_alert(chat, state, "sus")
    if cls == "warm" and (flags.get("summary_done") or flags.get("ended")) and last not in ("hot", "warm"):
        return send_alert(chat, state, "warm")
    return None


def sweep_idle_chats():
    """Close chats idle longer than IDLE_MINUTES and email their records."""
    for chat in store.stale_chats(IDLE_MINUTES):
        fresh = store.get_chat(chat["id"])
        if not fresh or fresh["state"].get("flags", {}).get("ended"):
            continue
        state = bot.finalize(fresh["state"])
        store.save_state(fresh["id"], state)
        maybe_send_alert(fresh, state)


def _sweeper_loop():
    while True:
        time.sleep(60)
        try:
            sweep_idle_chats()
        except Exception as exc:  # keep the worker alive
            app.logger.warning("Idle chat sweep failed: %s", exc)


if not DISABLE_SWEEPER:
    threading.Thread(target=_sweeper_loop, name="madcraft-chat-sweeper", daemon=True).start()


# ---------------------------------------------------------------- public pages
@app.route("/")
def index():
    return render_template("index.html", business=BUSINESS)


@app.route("/widget.js")
def widget_js():
    resp = send_from_directory(str(BASE_DIR / "static"), "widget.js", mimetype="application/javascript")
    resp.headers["Cache-Control"] = "public, max-age=300"
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/healthz")
def healthz():
    cfg = mailer.config_status()
    return jsonify({
        "ok": True,
        "service": "madcraft-assistant",
        "email_mode": "live" if cfg.get("live") else "outbox",
    })


@app.route("/api/status")
def api_status():
    resp = jsonify(business_status())
    resp.headers["Cache-Control"] = "public, max-age=30"
    return resp


# --------------------------------------------------------------------- chat API
@app.route("/api/chat", methods=["POST"])
def api_chat():
    ip = client_ip()
    if not limiter.allow(f"chat:{ip}", CHAT_RATE_LIMIT, 60):
        return jsonify({"error": "Too many messages. Please wait a minute or call (720) 573-6983."}), 429

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400
    message = data.get("message")
    if not isinstance(message, str):
        return jsonify({"error": "Message is required."}), 400
    message = normalize_text(message)
    if not message:
        return jsonify({"error": "Message is required."}), 400
    if len(message) > 2000:
        message = message[:2000]

    sid = data.get("session_id") if isinstance(data.get("session_id"), str) else ""
    chat = store.get_chat(sid) if valid_session_id(sid) else None
    if chat and chat["state"].get("flags", {}).get("ended"):
        chat = None
    if chat and int(chat["state"].get("turns", 0)) >= 80:
        # Start a fresh record instead of an endless transcript.
        chat = None
    if chat is None:
        state = bot.new_state()
        chat = store.create_chat(
            page_url=_clean_str(data.get("page_url"), 500),
            referrer=_clean_str(data.get("referrer"), 500),
            lead_source=_clean_str(data.get("lead_source"), 500),
            user_agent=_clean_str(request.headers.get("User-Agent"), 400),
            state=state,
        )
        store.save_state(chat["id"], state, last_emailed_class="")
        chat = store.get_chat(chat["id"])

    state = chat["state"]
    store.add_message(chat["id"], "visitor", message)
    result = bot.respond(message, state)
    new_state = result["state"]
    store.add_message(chat["id"], "assistant", result["reply"], {"hot": new_state.get("lead_class") == "hot"})
    store.save_state(chat["id"], new_state)
    email_result = maybe_send_alert(chat, new_state)

    response = {
        "session_id": chat["id"],
        "record_no": chat.get("record_no", ""),
        "reply": result["reply"],
        "quick_replies": result["quick_replies"],
        "action": result["action"],
        "hot": new_state.get("lead_class") == "hot",
        "ended": bool(new_state.get("flags", {}).get("ended")),
    }
    if email_result and _env_bool("MADCRAFT_DEBUG", False):
        response["email"] = email_result
    return jsonify(response)


@app.route("/api/chat/<session_id>", methods=["GET"])
def api_chat_history(session_id):
    ip = client_ip()
    if not limiter.allow(f"history:{ip}", 90, 60):
        return jsonify({"error": "Too many requests."}), 429
    if not valid_session_id(session_id):
        return jsonify({"error": "Not found."}), 404
    chat = store.get_chat(session_id)
    if not chat:
        return jsonify({"error": "Not found."}), 404
    state = chat["state"]
    hot = state.get("lead_class") == "hot"
    messages = []
    for m in store.get_messages(session_id):
        if m["role"] not in ("visitor", "assistant"):
            continue
        item = {"role": m["role"], "text": m["text"], "created_at": m["created_at"]}
        if m["role"] == "assistant":
            item["quick_replies"] = (m.get("meta") or {}).get("quick_replies", [])
        messages.append(item)
    return jsonify({
        "session_id": session_id,
        "record_no": chat.get("record_no", ""),
        "messages": messages,
        "hot": hot,
        "ended": bool(state.get("flags", {}).get("ended")),
        "action": bot.hot_action_for(state) if hot else None,
    })


@app.route("/api/chat/end", methods=["POST"])
def api_chat_end():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400
    sid = data.get("session_id") if isinstance(data.get("session_id"), str) else ""
    if not valid_session_id(sid):
        return jsonify({"error": "Not found."}), 404
    chat = store.get_chat(sid)
    if not chat:
        return jsonify({"error": "Not found."}), 404
    if not chat["state"].get("flags", {}).get("ended"):
        state = bot.finalize(chat["state"])
        store.save_state(chat["id"], state)
        maybe_send_alert(chat, state)
    return jsonify({"ok": True})


# ------------------------------------------------------------------ admin auth
def is_admin():
    return bool(session.get("admin"))


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not is_admin():
            if request.path.startswith("/admin/api/"):
                return jsonify({"error": "Login required."}), 401
            return redirect(url_for("admin_login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def check_csrf():
    token = request.headers.get("X-CSRF-Token", "")
    expected = session.get("csrf", "")
    return bool(token and expected and hmac.compare_digest(token, expected))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if is_admin():
        return redirect(url_for("admin_home"))
    error = ""
    if request.method == "POST":
        ip = client_ip()
        if not limiter.allow(f"login:{ip}", LOGIN_RATE_LIMIT, 600):
            error = "Too many attempts. Wait 10 minutes and try again."
            return render_template("admin_login.html", error=error), 429
        password = request.form.get("password", "")
        if hmac.compare_digest(password.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")):
            session.clear()
            session["admin"] = True
            session["csrf"] = secrets.token_urlsafe(24)
            session.permanent = True
            nxt = request.args.get("next", "")
            if nxt.startswith("/admin") and "//" not in nxt:
                return redirect(nxt)
            return redirect(url_for("admin_home"))
        error = "Wrong password. Check data/admin_password.txt or MADCRAFT_ADMIN_PASSWORD."
        return render_template("admin_login.html", error=error), 401
    return render_template("admin_login.html", error=error)


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    token = request.form.get("csrf", "")
    if token and session.get("csrf") and hmac.compare_digest(token, session.get("csrf", "")):
        session.clear()
    return redirect(url_for("admin_login"))


# --------------------------------------------------------------- admin pages
@app.route("/admin")
@admin_required
def admin_home():
    return render_template(
        "admin.html",
        csrf=session.get("csrf", ""),
        email_status=mailer.config_status(),
        business=BUSINESS,
        password_from_file=ADMIN_PASSWORD_FROM_FILE,
    )


def _chat_list_item(chat):
    state = chat.get("state", {})
    slots = state.get("slots", {})
    last = store.last_message(chat["id"]) or {}
    preview = re.sub(r"\s+", " ", last.get("text", "") or "")[:120]
    return {
        "id": chat["id"],
        "record_no": chat["record_no"],
        "status": chat["status"],
        "lead_class": chat["lead_class"],
        "score": chat["score"],
        "created_at": chat["created_at"],
        "updated_at": chat["updated_at"],
        "ended": bool(state.get("flags", {}).get("ended")),
        "bot_unsure": bool(state.get("flags", {}).get("bot_unsure")),
        "unsure_fields": state.get("unsure_fields", []),
        "contacted_at": chat.get("contacted_at", ""),
        "name": slots.get("contact_name", ""),
        "company": slots.get("company", ""),
        "phone": slots.get("phone", ""),
        "email": slots.get("email", ""),
        "service": slots.get("service", ""),
        "material": slots.get("material", ""),
        "quantity": slots.get("quantity", ""),
        "timeline": slots.get("timeline", ""),
        "page_url": chat.get("page_url", ""),
        "preview": preview,
    }


@app.route("/admin/api/chats", methods=["GET"])
@admin_required
def admin_api_chats():
    status = request.args.get("status", "all")
    q = request.args.get("q", "")
    chats = store.list_chats(status=status if status in ("all", "open", "hot", "warm", "sus", "closed", "review") else "all", q=q)
    return jsonify({"chats": [_chat_list_item(c) for c in chats], "counts": store.counts()})


@app.route("/admin/api/chats/<chat_id>", methods=["GET"])
@admin_required
def admin_api_chat_detail(chat_id):
    if not valid_session_id(chat_id):
        return jsonify({"error": "Not found."}), 404
    chat = store.get_chat(chat_id)
    if not chat:
        return jsonify({"error": "Not found."}), 404
    state = chat["state"]
    slots = state.get("slots", {})
    messages = store.get_messages(chat_id)
    return jsonify({
        "chat": {
            "id": chat["id"],
            "record_no": chat["record_no"],
            "created_at": chat["created_at"],
            "updated_at": chat["updated_at"],
            "status": chat["status"],
            "lead_class": chat["lead_class"],
            "score": chat["score"],
            "ended": bool(state.get("flags", {}).get("ended")),
            "contacted_at": chat.get("contacted_at", ""),
            "admin_note": chat.get("admin_note", ""),
            "page_url": chat.get("page_url", ""),
            "referrer": chat.get("referrer", ""),
            "lead_source": chat.get("lead_source", ""),
            "user_agent": chat.get("user_agent", ""),
            "last_emailed_class": chat.get("last_emailed_class", ""),
            "bot_unsure": bool(state.get("flags", {}).get("bot_unsure")),
        },
        "slots": slots,
        "flags": state.get("flags", {}),
        "signals": state.get("signals", []),
        "sus_flags": state.get("sus_flags", []),
        "soft_flags": state.get("soft_flags", []),
        "unsure_fields": state.get("unsure_fields", []),
        "messages": messages,
        "emails": store.get_emails(chat_id),
    })


@app.route("/admin/api/chats/<chat_id>/note", methods=["POST"])
@admin_required
def admin_api_note(chat_id):
    if not check_csrf():
        return jsonify({"error": "Bad security token. Reload the page."}), 403
    if not valid_session_id(chat_id) or not store.get_chat(chat_id):
        return jsonify({"error": "Not found."}), 404
    data = request.get_json(silent=True) or {}
    store.set_note(chat_id, _clean_str(data.get("note"), 2000))
    return jsonify({"ok": True})


@app.route("/admin/api/chats/<chat_id>/contacted", methods=["POST"])
@admin_required
def admin_api_contacted(chat_id):
    if not check_csrf():
        return jsonify({"error": "Bad security token. Reload the page."}), 403
    if not valid_session_id(chat_id) or not store.get_chat(chat_id):
        return jsonify({"error": "Not found."}), 404
    data = request.get_json(silent=True) or {}
    if data.get("contacted", True):
        store.mark_contacted(chat_id)
    else:
        store.unmark_contacted(chat_id)
    chat = store.get_chat(chat_id)
    return jsonify({"ok": True, "contacted_at": chat.get("contacted_at", "")})


@app.route("/admin/api/chats/<chat_id>/reclassify", methods=["POST"])
@admin_required
def admin_api_reclassify(chat_id):
    if not check_csrf():
        return jsonify({"error": "Bad security token. Reload the page."}), 403
    if not valid_session_id(chat_id) or not store.get_chat(chat_id):
        return jsonify({"error": "Not found."}), 404
    data = request.get_json(silent=True) or {}
    new_class = data.get("lead_class")
    if new_class not in ("hot", "warm", "sus"):
        return jsonify({"error": "lead_class must be hot, warm, or sus."}), 400
    chat = store.get_chat(chat_id)
    state = chat["state"]
    state = bot.finalize(state) if state.get("flags", {}).get("ended") else state
    chat = store.set_lead_class(chat_id, new_class, state)
    result = send_alert(chat, chat["state"], new_class, force=True)
    return jsonify({"ok": True, "email": result, "chat": _chat_list_item(store.get_chat(chat_id))})


@app.route("/admin/api/chats/<chat_id>/resend", methods=["POST"])
@admin_required
def admin_api_resend(chat_id):
    if not check_csrf():
        return jsonify({"error": "Bad security token. Reload the page."}), 403
    if not valid_session_id(chat_id) or not store.get_chat(chat_id):
        return jsonify({"error": "Not found."}), 404
    data = request.get_json(silent=True) or {}
    chat = store.get_chat(chat_id)
    state = chat["state"]
    cls = state.get("lead_class") or ""
    kind = data.get("kind") if data.get("kind") in ("hot", "warm", "sus") else (cls if cls in ("hot", "warm", "sus") else "warm")
    result = send_alert(chat, state, kind, force=True)
    return jsonify({"ok": True, "email": result, "emails": store.get_emails(chat_id)})


@app.route("/admin/api/test-email", methods=["POST"])
@admin_required
def admin_api_test_email():
    if not check_csrf():
        return jsonify({"error": "Bad security token. Reload the page."}), 403
    ip = client_ip()
    if not limiter.allow(f"test-email:{ip}", 5, 300):
        return jsonify({"error": "Too many test emails. Wait a few minutes."}), 429
    body = (
        "This is a test from the MadCraft chat desk.\n\n"
        f"If you received this, lead alerts will go to: {mailer.notify_email}\n"
        f"Delivery mode: {mailer.config_status()['label']}\n\n"
        "HOT leads use the subject: HOT LEAD Chat Record Number -- MCF-YYYYMMDD-0001\n"
        "Warm leads use: WARM LEAD Chat Record Number -- ...\n"
        "Non-serious chats use: SUS Chat Record Number -- ...\n"
    )
    result = mailer.send("MadCraft Chat - test email", body, write_backup=False)
    return jsonify({"ok": result.get("status") == "sent", "email": result})


@app.route("/admin/export.csv")
@admin_required
def admin_export_csv():
    chats = store.list_chats(status="all", q="")
    buf = io.StringIO()
    buf.write("\ufeff")  # Excel-friendly UTF-8
    writer = csv.writer(buf)
    header = [
        "record_no", "created_at", "updated_at", "status", "lead_class", "score", "ended",
        "contacted_at", "name", "company", "phone", "email", "service", "material",
        "thickness", "quantity", "timeline", "finish", "file", "delivery", "notes",
        "admin_note", "page_url", "lead_source", "sus_flags",
    ]
    writer.writerow(header)
    for c in chats:
        s = c["state"].get("slots", {})
        flags = c["state"].get("flags", {})
        writer.writerow([
            c["record_no"], c["created_at"], c["updated_at"], c["status"], c["lead_class"],
            c["score"], "yes" if flags.get("ended") else "no", c.get("contacted_at", ""),
            s.get("contact_name", ""), s.get("company", ""), s.get("phone", ""), s.get("email", ""),
            s.get("service", ""), s.get("material", ""), s.get("thickness", ""),
            s.get("quantity", ""), s.get("timeline", ""), s.get("finish", ""),
            s.get("file_status", ""), s.get("shipping", ""), s.get("notes", ""),
            c.get("admin_note", ""), c.get("page_url", ""), c.get("lead_source", ""),
            ", ".join(c["state"].get("sus_flags", [])),
        ])
    filename = f"madcraft-chats-{datetime.now().strftime('%Y%m%d')}.csv"
    return Response(
        buf.getvalue(), mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.errorhandler(413)
def too_large(_error):
    if request.path.startswith("/api/") or request.path.startswith("/admin/api/"):
        return jsonify({"error": "Request is too large."}), 413
    return "Request is too large.", 413


@app.errorhandler(500)
def server_error(_error):
    if request.path.startswith("/api/") or request.path.startswith("/admin/api/"):
        return jsonify({"error": "Server error. Please try again or call MadCraft."}), 500
    return "Server error.", 500


def _startup_banner(host, port):
    cfg = mailer.config_status()
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print("")
    print("MadCraft Assistant")
    print(f"  Chat page : http://{shown_host}:{port}/")
    print(f"  Admin desk: http://{shown_host}:{port}/admin")
    if ADMIN_PASSWORD_FROM_FILE:
        print(f"  Admin password: {ADMIN_PASSWORD}  (saved in {DATA_DIR / 'admin_password.txt'})")
    else:
        print("  Admin password: from MADCRAFT_ADMIN_PASSWORD")
    print(f"  Email     : {cfg['label']}")
    print(f"  Alerts to : {cfg['notify_email']}")
    if not cfg["live"]:
        print("  Set SMTP or Resend in .env to send live emails. For now alerts are saved in data/outbox/.")
    print("")


if __name__ == "__main__":
    host = os.environ.get("MADCRAFT_HOST", "127.0.0.1")
    port = int(os.environ.get("PORT") or os.environ.get("MADCRAFT_PORT") or 5000)
    _startup_banner(host, port)
    app.run(host=host, port=port, debug=_env_bool("MADCRAFT_DEBUG", False), use_reloader=False)
