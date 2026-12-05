"""Email login for Ajker Bazar: passwordless one-time links, server-side sessions, outgoing mail.

Sign-up and login are the same step. A person enters their email, we send a single-use link that
expires in 20 minutes, and opening it (and confirming with a button) logs them in. The account is
created the first time a link is used, so the address is verified by construction and nothing is
stored for unverified addresses. There are no passwords to hash, leak or reset.

Everything here takes an open sqlite3 connection; nothing reads request state.

Mail settings come from the environment (all optional in development):
    SMTP_HOST  SMTP_PORT (default 587)  SMTP_USER  SMTP_PASS  SMTP_FROM (default SMTP_USER)
    SMTP_SECURITY = starttls (default) | ssl | none
"""
import hashlib
import os
import re
import secrets
import smtplib
import sys
import threading
import time
from email.message import EmailMessage

TOKEN_MINUTES = 20
SESSION_DAYS = 30
MAX_LINKS_PER_EMAIL_HOUR = 5     # stops someone mail-bombing an inbox through us
MAX_LINKS_PER_IP_HOUR = 20

AUTH_SCHEMA = """
CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, created_at INTEGER, last_login INTEGER);
CREATE TABLE IF NOT EXISTS login_tokens(token_hash TEXT PRIMARY KEY, email TEXT, next TEXT,
    created_at INTEGER, expires_at INTEGER, used_at INTEGER, ip_hash TEXT);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, email TEXT, created_at INTEGER, expires_at INTEGER);
"""

# deliberately strict: no commas, quotes or angle brackets, so one input can never become several recipients
_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")


def _h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def clean_email(raw):
    """The address as typed (trimmed, lower-case) if it looks valid, else None. This is where mail is sent."""
    e = (raw or "").strip().lower()
    return e if len(e) <= 254 and _EMAIL.match(e) else None


def canon_email(raw):
    """The account key. Removes '+tag' (and dots at Gmail) so one mailbox can't open many accounts to dodge
    the one-price-per-day limit or the moderation queue."""
    e = clean_email(raw)
    if not e:
        return None
    local, domain = e.split("@")
    local = local.split("+")[0]
    if domain in ("gmail.com", "googlemail.com"):
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}" if local else None


def mask_email(e):
    """a***@gmail.com - for display; anything that isn't an address is returned unchanged."""
    if "@" not in (e or ""):
        return e or ""
    local, domain = e.split("@", 1)
    return f"{local[:1]}***@{domain}"


# ---------------------------------------------------------------- one-time links
def create_link(c, typed_email, next_path, ip_hash):
    """Returns ("ok", token) | ("invalid", None) | ("limited", None). Only a hash of the token is stored."""
    account = canon_email(typed_email)
    if not account:
        return "invalid", None
    now = int(time.time())
    n_email = c.execute("SELECT COUNT(*) FROM login_tokens WHERE email=? AND created_at>?", (account, now - 3600)).fetchone()[0]
    n_ip = c.execute("SELECT COUNT(*) FROM login_tokens WHERE ip_hash=? AND created_at>?", (ip_hash, now - 3600)).fetchone()[0]
    if n_email >= MAX_LINKS_PER_EMAIL_HOUR or n_ip >= MAX_LINKS_PER_IP_HOUR:
        return "limited", None
    token = secrets.token_urlsafe(32)
    c.execute("INSERT INTO login_tokens(token_hash,email,next,created_at,expires_at,ip_hash) VALUES(?,?,?,?,?,?)",
              (_h(token), account, next_path, now, now + TOKEN_MINUTES * 60, ip_hash))
    c.commit()
    return "ok", token


def peek_link(c, token):
    """(email, next) for a link that is still usable, without using it up (mail scanners open links)."""
    row = c.execute("SELECT email, next FROM login_tokens WHERE token_hash=? AND used_at IS NULL AND expires_at>?",
                    (_h(token or ""), int(time.time()))).fetchone()
    return (row[0], row[1]) if row else None


def use_link(c, token):
    """Spends the link. Returns (email, next) once, then None: the UPDATE is the single-use guard."""
    now = int(time.time())
    cur = c.execute("UPDATE login_tokens SET used_at=? WHERE token_hash=? AND used_at IS NULL AND expires_at>?",
                    (now, _h(token or ""), now))
    c.commit()
    if cur.rowcount != 1:
        return None
    return c.execute("SELECT email, next FROM login_tokens WHERE token_hash=?", (_h(token),)).fetchone()[:2]


# ---------------------------------------------------------------- sessions
def start_session(c, email):
    now = int(time.time())
    c.execute("INSERT OR IGNORE INTO users(email,created_at) VALUES(?,?)", (email, now))
    c.execute("UPDATE users SET last_login=? WHERE email=?", (now, email))
    c.execute("DELETE FROM login_tokens WHERE expires_at<?", (now - 86400,))
    c.execute("DELETE FROM sessions WHERE expires_at<?", (now,))
    token = secrets.token_urlsafe(32)
    c.execute("INSERT INTO sessions(token_hash,email,created_at,expires_at) VALUES(?,?,?,?)",
              (_h(token), email, now, now + SESSION_DAYS * 86400))
    c.commit()
    return token


def session_email(c, token):
    if not token:
        return None
    row = c.execute("SELECT email FROM sessions WHERE token_hash=? AND expires_at>?", (_h(token), int(time.time()))).fetchone()
    return row[0] if row else None


def end_session(c, token):
    c.execute("DELETE FROM sessions WHERE token_hash=?", (_h(token or ""),))
    c.commit()


# ---------------------------------------------------------------- mail
def smtp_configured():
    return bool(os.environ.get("SMTP_HOST"))


def _send(to, subject, body):
    try:
        host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587"))
        mode = os.environ.get("SMTP_SECURITY", "starttls").lower()
        sender = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or "noreply@localhost"
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender, to, subject
        msg.set_content(body)                       # UTF-8, so Bangla subjects and bodies are fine
        smtp = smtplib.SMTP_SSL(host, port, timeout=20) if mode == "ssl" else smtplib.SMTP(host, port, timeout=20)
        with smtp:
            if mode == "starttls":
                smtp.starttls()
            if os.environ.get("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
            smtp.send_message(msg)
    except Exception as e:                          # runs in a thread: report, never raise into the request
        print(f"[mail] could not send to {mask_email(to)}: {e}", file=sys.stderr)


def deliver(to, subject, body):
    """Sends in the background so a slow mail server doesn't hold up the page.
    Returns "sent" if SMTP is configured, otherwise prints the message to the server console and returns "console"."""
    if smtp_configured():
        threading.Thread(target=_send, args=(to, subject, body), daemon=True).start()
        return "sent"
    print(f"\n[mail not configured] would send to {to}\n  {subject}\n  {body}\n", file=sys.stderr)
    return "console"
