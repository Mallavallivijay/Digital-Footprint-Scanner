"""Email exposure: breaches (XposedOrNot), Gravatar, GitHub, and registered services (holehe + Blackbird + socialscan)."""
from __future__ import annotations


import hashlib
import os
from urllib.parse import quote, quote_plus

import httpx

from ..common import finding, links, log, make_client, progress
from . import registrations

MODULE = "email"



# ---------------------------------------------------------------- breaches
async def breaches(client: httpx.AsyncClient, email: str):
    details: list[dict] = []
    names: list[str] = []
    try:
        r = await client.get("https://api.xposedornot.com/v1/breach-analytics", params={"email": email})
        if r.status_code == 200:
            data = r.json()
            details = ((data.get("ExposedBreaches") or {}).get("breaches_details")) or []
        elif r.status_code not in (404,):
            raise httpx.HTTPStatusError("analytics failed", request=r.request, response=r)
    except Exception:
        # Fallback: simple check endpoint
        try:
            r = await client.get(f"https://api.xposedornot.com/v1/check-email/{email}")
            if r.status_code == 200:
                b = r.json().get("breaches") or []
                names = b[0] if b and isinstance(b[0], list) else b
        except Exception as e:
            yield log(MODULE, f"Breach lookup failed for {email}: {e}")
            return

    if not details and not names:
        yield finding("breaches", "info", f"No known breaches for {email}",
                      "Not found in the XposedOrNot breach database. Also check haveibeenpwned.com manually.",
                      url="https://haveibeenpwned.com/", source="XposedOrNot")
        return

    seen: set[str] = set()
    for b in details:
        key = str(b.get("breach", "")).lower()
        if key in seen:
            continue
        seen.add(key)
        data_types = [x.strip() for x in str(b.get("xposed_data", "")).split(";") if x.strip()]
        pw_risk = str(b.get("password_risk", "")).lower()
        has_pw = any("password" in d.lower() for d in data_types)
        sev = "high" if has_pw or pw_risk in ("plaintext", "easytocrack") else "medium"
        detail = f"Year: {b.get('xposed_date', '?')}. Exposed: {', '.join(data_types) or 'unknown'}."
        if pw_risk:
            detail += f" Password storage: {pw_risk}."
        rec = "Change the password on this site and anywhere you reused it; enable 2-factor authentication."
        if any("phone" in d.lower() for d in data_types):
            rec += " Expect phishing / scam calls to your number."
        yield finding("breaches", sev, f"{email} found in breach: {b.get('breach', 'Unknown')}",
                      detail, url=(f"https://{b['domain']}" if b.get("domain") else None),
                      source="XposedOrNot", recommendation=rec)
    for n in dict.fromkeys(names):
        yield finding("breaches", "medium", f"{email} found in breach: {n}",
                      source="XposedOrNot",
                      recommendation="Change the password used there and anywhere it was reused; enable 2FA.")


# ---------------------------------------------------------------- gravatar
async def gravatar(client: httpx.AsyncClient, email: str):
    md5 = hashlib.md5(email.strip().lower().encode()).hexdigest()
    try:
        r = await client.get(f"https://gravatar.com/{md5}.json")
        if r.status_code == 200:
            entry = (r.json().get("entry") or [{}])[0]
            fields = []
            for key, label in (("displayName", "name"), ("preferredUsername", "username"),
                               ("currentLocation", "location"), ("aboutMe", "bio"), ("job_title", "job")):
                if entry.get(key):
                    fields.append(f"{label}: {entry[key]}")
            accts = [a.get("shortname") or a.get("domain") for a in entry.get("accounts", []) if a]
            if accts:
                fields.append("linked accounts: " + ", ".join(filter(None, accts)))
            yield finding("personal", "low" if len(fields) < 3 else "medium",
                          f"Public Gravatar profile for {email}",
                          "Anyone who knows your email can see: " + ("; ".join(fields) or "your avatar"),
                          url=entry.get("profileUrl") or f"https://gravatar.com/{md5}", source="Gravatar",
                          recommendation="Edit or hide your profile at gravatar.com if you don't want it public.")
            return
        r = await client.get(f"https://gravatar.com/avatar/{md5}", params={"d": "404"})
        if r.status_code == 200:
            yield finding("personal", "low", f"Gravatar avatar exists for {email}",
                          "Your profile picture is shown on any site using Gravatar and can be fetched by anyone "
                          "who knows your email — useful for reverse-image searches.",
                          url=f"https://gravatar.com/avatar/{md5}?s=200", source="Gravatar",
                          recommendation="Remove or change the image at gravatar.com if it shows your face.")
    except Exception as e:
        yield log(MODULE, f"Gravatar check failed: {e}")


# ---------------------------------------------------------------- github
async def github(client: httpx.AsyncClient, email: str):
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    try:
        r = await client.get("https://api.github.com/search/users", params={"q": f"{email} in:email"}, headers=headers)
        if r.status_code == 200 and r.json().get("total_count"):
            for u in r.json()["items"][:3]:
                yield finding("personal", "medium", f"GitHub profile publicly shows {email}: {u['login']}",
                              url=u["html_url"], source="GitHub",
                              recommendation="GitHub → Settings → Profile: remove the public email.")
        r = await client.get("https://api.github.com/search/commits",
                             params={"q": f"author-email:{email}", "per_page": 5}, headers=headers)
        if r.status_code == 200:
            data = r.json()
            total = data.get("total_count", 0)
            if total:
                repos = sorted({i["repository"]["full_name"] for i in data.get("items", [])})
                yield finding("personal", "medium", f"{email} is visible in {total} public git commit(s)",
                              "Example repositories: " + ", ".join(repos) +
                              ". Commit metadata is public and is commonly harvested by spammers.",
                              url="https://github.com/search?type=commits&q=" + quote(f"author-email:{email}"),
                              source="GitHub",
                              recommendation="GitHub → Settings → Emails: enable 'Keep my email addresses private' "
                                             "and 'Block command line pushes that expose my email'; use the "
                                             "@users.noreply.github.com address in git config.")
        elif r.status_code in (403, 429):
            yield log(MODULE, "GitHub rate limit hit (set GITHUB_TOKEN for more requests).")
    except Exception as e:
        yield log(MODULE, f"GitHub check failed: {e}")


# ---------------------------------------------------------------- runner
async def run(req):
    if not req.emails:
        return
    steps = len(req.emails) * 4
    done = 0
    async with make_client() as client:
        for email in req.emails:
            for name, gen in (("breaches", breaches(client, email)), ("gravatar", gravatar(client, email)),
                              ("github", github(client, email)),
                              ("registrations", registrations.check_email(MODULE, email, req.include_nsfw))):
                yield progress(MODULE, done, steps, f"{email}: {name}")
                async for ev in gen:
                    yield ev
                done += 1
            yield links(f"Manual checks for {email}", [
                ("Have I Been Pwned (free web check)", "https://haveibeenpwned.com/"),
                ("Mozilla Monitor", "https://monitor.mozilla.org/"),
                ("Google: exact email", "https://www.google.com/search?q=" + quote_plus(f'"{email}"')),
                ("Delete old accounts (JustDeleteMe)", "https://justdeleteme.xyz/"),
                ("Inbox search tip: \"welcome to\" OR \"verify your email\"", "https://mail.google.com/mail/u/0/#search/%22welcome+to%22+OR+%22verify+your+email%22+OR+%22confirm+your+account%22"),
            ])
            yield links("Apps signed in with your accounts (most complete list)", [
                ("Google: third-party connections", "https://myaccount.google.com/connections"),
                ("Microsoft: apps with access", "https://account.live.com/consent/Manage"),
                ("Facebook: apps and websites", "https://www.facebook.com/settings?tab=applications"),
                ("Apple: Sign in with Apple (Settings → your name)", "https://support.apple.com/en-us/102571"),
                ("GitHub: authorized OAuth apps", "https://github.com/settings/applications"),
            ])
    yield progress(MODULE, steps, steps, "done")
