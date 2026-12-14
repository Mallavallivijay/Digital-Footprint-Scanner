"""Find the websites you have accounts on from your own mailbox (works for any site).

Almost every site sends a "Welcome", "Verify your email", "Confirm your account" or
"Reset your password" message. This connects to YOUR mailbox over IMAP with an app
password, in read-only mode, fetches only From / Subject / Date headers of matching
messages, and groups them by sender domain.

Privacy: runs locally; the password is used for this one connection and never stored
or logged; message bodies are never downloaded; the mailbox is opened read-only and
headers are fetched with BODY.PEEK so nothing is marked as read.
"""
from __future__ import annotations

import asyncio
import email.utils
import imaplib
import re
from email.header import decode_header, make_header

from ..common import finding
from .registrations import site_key

MODULE = "inbox"

IMAP_HOSTS = {
    "gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com",
    "yahoo.com": "imap.mail.yahoo.com", "yahoo.co.in": "imap.mail.yahoo.com", "ymail.com": "imap.mail.yahoo.com",
    "outlook.com": "outlook.office365.com", "hotmail.com": "outlook.office365.com", "live.com": "outlook.office365.com",
    "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com",
    "zoho.com": "imap.zoho.com", "zohomail.in": "imap.zoho.in", "aol.com": "imap.aol.com",
    "gmx.com": "imap.gmx.com", "yandex.com": "imap.yandex.com", 
}

# Subject keywords -> what kind of account email it is
KINDS = {
    "sign-up": ["welcome", "thanks for signing up", "thank you for signing up", "thanks for joining",
                "thank you for registering", "registration", "account created", "your new account",
                "account has been created", "get started"],
    "verification": ["verify", "verification", "confirm your", "activate", "activation", "one-time", "otp"],
    "password reset": ["reset your password", "password reset", "forgot password", "reset password", "change your password"],
    "login alert": ["new sign-in", "new login", "sign-in attempt", "login attempt", "new device", "security alert"],
}
SEARCH_TERMS = ["welcome", "verify", "verification", "confirm", "activate", "registration", "signing up",
                "password", "sign-in", "login", "account"]
# Mail providers / generic senders that are not "a site you signed up to"
IGNORE = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com"}


def imap_host_for(addr: str) -> str | None:
    return IMAP_HOSTS.get(addr.rsplit("@", 1)[-1].lower())


def _or_query(terms: list[str]) -> str:
    """IMAP: OR SUBJECT a OR SUBJECT b SUBJECT c ..."""
    q = f'SUBJECT "{terms[-1]}"'
    for t in reversed(terms[:-1]):
        q = f'OR SUBJECT "{t}" {q}'
    return q


def _decode(s: str | None) -> str:
    if not s:
        return ""
    try:
        return str(make_header(decode_header(s))).strip()
    except Exception:
        return s.strip()


def _kind(subject: str) -> str | None:
    low = subject.lower()
    for kind, words in KINDS.items():
        if any(w in low for w in words):
            return kind
    return None


def _pick_folder(M: imaplib.IMAP4_SSL) -> str:
    """Prefer Gmail's 'All Mail' (includes archived mail), else INBOX."""
    typ, data = M.list()
    if typ == "OK":
        for raw in data or []:
            line = raw.decode(errors="ignore") if isinstance(raw, bytes) else str(raw)
            if "\\All" in line:
                m = re.search(r'"([^"]+)"\s*$', line) or re.search(r"(\S+)\s*$", line)
                if m:
                    return m.group(1)
    return "INBOX"


def scan_mailbox(address: str, app_password: str, host: str, limit: int) -> dict:
    """Blocking IMAP work (run in a thread). Returns {domain: info}."""
    M = imaplib.IMAP4_SSL(host, 993, timeout=30)
    try:
        M.login(address, app_password)
        folder = _pick_folder(M)
        typ, _ = M.select(f'"{folder}"', readonly=True)
        if typ != "OK":
            M.select("INBOX", readonly=True)
            folder = "INBOX"

        if "gmail" in host:  # Gmail supports its own search syntax: faster and more precise
            raw = "subject:(" + " OR ".join(f'"{t}"' for t in SEARCH_TERMS) + ")"
            typ, data = M.uid("SEARCH", "X-GM-RAW", f'"{raw.replace(chr(34), chr(92) + chr(34))}"')
        else:
            typ, data = M.uid("SEARCH", None, _or_query(SEARCH_TERMS))
        uids = data[0].split() if typ == "OK" and data and data[0] else []
        uids = uids[-limit:]  # newest N matches

        sites: dict[str, dict] = {}
        for i in range(0, len(uids), 200):
            batch = b",".join(uids[i:i + 200]).decode()
            typ, rows = M.uid("FETCH", batch, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            if typ != "OK":
                continue
            for row in rows:
                if not isinstance(row, tuple):
                    continue
                msg = email.message_from_bytes(row[1])
                subject = _decode(msg.get("Subject"))
                kind = _kind(subject)
                if not kind:
                    continue
                name, sender = email.utils.parseaddr(_decode(msg.get("From")))
                if "@" not in sender:
                    continue
                dom = site_key(sender.rsplit("@", 1)[1])
                if not dom or dom in IGNORE or dom == site_key(address.rsplit("@", 1)[1]):
                    continue
                try:
                    when = email.utils.parsedate_to_datetime(msg.get("Date"))
                except Exception:
                    when = None
                s = sites.setdefault(dom, {"domain": dom, "names": set(), "kinds": set(), "count": 0,
                                           "first": None, "last": None, "subjects": []})
                s["count"] += 1
                s["kinds"].add(kind)
                if name:
                    s["names"].add(_decode(name))
                if when:
                    when = when.replace(tzinfo=None)
                    s["first"] = min(filter(None, [s["first"], when]))
                    s["last"] = max(filter(None, [s["last"], when]))
                if len(s["subjects"]) < 3 and subject not in s["subjects"]:
                    s["subjects"].append(subject[:120])
        return {"folder": folder, "matched": len(uids), "sites": sites}
    finally:
        try:
            M.logout()
        except Exception:
            pass


async def run(address: str, app_password: str, host: str, limit: int):
    yield {"event": "start", "modules": [MODULE]}
    yield {"event": "progress", "module": MODULE, "done": 0, "total": 1, "label": f"connecting to {host}…"}
    try:
        res = await asyncio.to_thread(scan_mailbox, address, app_password, host, limit)
    except imaplib.IMAP4.error as e:
        msg = e.args[0].decode(errors="ignore") if e.args and isinstance(e.args[0], bytes) else str(e)
        hint = (" Use an *app password* (not your normal password): Google → Security → 2-Step Verification → "
                "App passwords. Some providers (e.g. Outlook.com) no longer allow app passwords for IMAP.")
        yield {"event": "error", "module": MODULE, "message": f"Login failed: {msg}.{hint}"}
        yield {"event": "module_done", "module": MODULE}
        return
    except Exception as e:
        yield {"event": "error", "module": MODULE, "message": f"{type(e).__name__}: {e}"}
        yield {"event": "module_done", "module": MODULE}
        return

    sites = sorted(res["sites"].values(), key=lambda s: (s["first"] is None, s["first"]))
    yield {"event": "log", "module": MODULE,
           "message": f"Searched '{res['folder']}': {res['matched']} matching emails, {len(sites)} websites."}
    for s in sites:
        span = ""
        if s["first"]:
            span = f"First email: {s['first']:%d %b %Y}" + (
                f", latest: {s['last']:%d %b %Y}" if s["last"] and s["last"] != s["first"] else "") + ". "
        yield finding(
            "inbox", "low" if "sign-up" in s["kinds"] or "verification" in s["kinds"] else "info",
            f"Account email from {s['domain']}" + (f" ({', '.join(sorted(s['names']))[:60]})" if s["names"] else ""),
            span + f"{s['count']} email(s): {', '.join(sorted(s['kinds']))}.\nExamples: " + " | ".join(s["subjects"]),
            url=f"https://{s['domain']}", source="your inbox",
            recommendation="If you no longer use this account, delete it (see justdeleteme.xyz); "
                           "otherwise make sure it has a unique password and 2FA.",
        )
    yield finding("inbox", "info", f"{len(sites)} websites have sent account emails to {address}",
                  "Based on welcome / verification / password-reset / login-alert emails still in your mailbox. "
                  "Accounts whose emails you deleted won't appear.", source="your inbox")
    yield {"event": "progress", "module": MODULE, "done": 1, "total": 1, "label": "done"}
    yield {"event": "module_done", "module": MODULE}
