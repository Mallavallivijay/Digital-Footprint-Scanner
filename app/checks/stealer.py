"""Infostealer exposure via Hudson Rock's free public OSINT API.

Infostealer malware copies every login saved in an infected computer's browser
(site URL + username/email + password). Hudson Rock (a threat-intel company) offers a
free lookup that tells whether an email/username appears in such logs. The free API
returns counts and masked details, not the list of sites.
"""
from __future__ import annotations

from ..common import finding, links, log, make_client, progress

MODULE = "stealer"
API = "https://cavalier.hudsonrock.com/api/json/v2/osint-tools"
REC = ("Run a full antivirus scan on every device you use (e.g. Windows Defender offline scan) or reinstall the OS, "
       "then change the passwords for ALL accounts saved in your browser (starting with email, banking and social "
       "media), log out of all sessions, and enable 2-factor authentication. Avoid saving passwords in the browser. "
       "Use a password manager instead.")


def _fmt_stealer(s: dict) -> str:
    parts = []
    for key, label in (("date_compromised", "infected on"), ("stealer_family", "malware"),
                       ("computer_name", "computer"), ("operating_system", "OS"), ("ip", "IP"),
                       ("malware_path", "malware path")):
        if s.get(key):
            parts.append(f"{label}: {s[key]}")
    if s.get("antiviruses"):
        av = s["antiviruses"]
        parts.append("antivirus: " + (", ".join(av) if isinstance(av, list) else str(av)))
    if s.get("top_logins"):
        parts.append("example logins (masked): " + ", ".join(map(str, s["top_logins"][:5])))
    if s.get("top_passwords"):
        parts.append(f"{len(s['top_passwords'])} example passwords (masked by Hudson Rock)")
    return "; ".join(parts)


async def _lookup(client, kind: str, value: str):
    endpoint = "search-by-email" if kind == "email" else "search-by-username"
    try:
        r = await client.get(f"{API}/{endpoint}", params={kind: value})
    except Exception as e:
        yield log(MODULE, f"Hudson Rock lookup failed for {value}: {e}")
        return
    if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
        yield log(MODULE, f"Hudson Rock: HTTP {r.status_code} for {value}: {r.text[:120]}")
        return
    data = r.json()
    stealers = data.get("stealers") or []
    if not stealers:
        yield finding("breaches", "info", f"{kind.title()} {value} not found in infostealer logs",
                      "Hudson Rock reports no infected computer associated with it.", source="Hudson Rock")
        return
    corp, user = data.get("total_corporate_services", 0), data.get("total_user_services", 0)
    yield finding(
        "breaches", "high",
        f"{kind.title()} {value} found in infostealer logs ({len(stealers)} infected computer(s))",
        f"Malware on a computer captured saved logins that use this {kind}. "
        f"Exposed logins: {user} personal services, {corp} corporate services. "
        "Every site whose password was saved in that browser should be considered compromised.",
        url="https://www.hudsonrock.com/free-tools", source="Hudson Rock", recommendation=REC)
    for i, s in enumerate(stealers[:5], 1):
        yield finding("breaches", "high", f"Infection #{i} linked to {value}", _fmt_stealer(s) or str(s)[:400],
                      source="Hudson Rock", recommendation=REC)


async def run(req):
    targets = [("email", e) for e in req.emails] + [("username", u) for u in req.usernames]
    if not targets:
        return
    async with make_client(timeout=30) as client:
        for i, (kind, value) in enumerate(targets):
            yield progress(MODULE, i, len(targets), f"{kind}: {value}")
            async for ev in _lookup(client, kind, value):
                yield ev
    yield progress(MODULE, len(targets), len(targets), "done")
    yield links("Stealer logs: manual checks", [
        ("Have I Been Pwned: verify your email to see stealer-log websites", "https://haveibeenpwned.com/NotifyMe"),
        ("Hudson Rock free tools", "https://www.hudsonrock.com/free-tools"),
    ])
