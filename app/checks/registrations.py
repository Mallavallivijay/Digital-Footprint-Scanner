"""Which services an email address / phone number is registered on.

Combines several open-source tools and merges their answers per service:
  * holehe     (megadose/holehe)       ~110 sites, email
  * Blackbird  (p1ngul1n0/blackbird)   open email-data.json dataset, email
  * socialscan (iojw/socialscan)       a few major platforms, email
  * ignorant   (megadose/ignorant)     Instagram / Snapchat / Amazon, phone

A registration only means *an account exists* for that identifier. It does not reveal a
profile, username, or who created the account.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..common import finding, log, make_client

DISCLAIMER = "Registered to this {kind}. A registration does not identify a profile or who owns the address."

# holehe modules that work via password recovery and could send the owner an email.
HOLEHE_SKIP = ("adobe", "mail_ru", "odnoklassniki", "samsung")

BLACKBIRD_URL = "https://raw.githubusercontent.com/p1ngul1n0/blackbird/main/data/email-data.json"
BLACKBIRD_CACHE = Path(__file__).resolve().parent.parent / "data" / "blackbird-email-data.json"
CACHE_AGE = 7 * 86400

REGISTERED, NOT_REGISTERED, UNKNOWN = "registered", "not_registered", "unknown"


def site_key(domain_or_url: str) -> str:
    """Rough registrable domain, used to merge answers from different tools."""
    host = urlparse(domain_or_url).hostname if "://" in domain_or_url else domain_or_url
    parts = (host or "").lower().removeprefix("www.").split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net", "ac", "gov"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def result(source, domain, status, hints=None, name=None):
    return {"source": source, "domain": domain, "name": name or domain, "status": status, "hints": hints or []}


# ---------------------------------------------------------------- holehe
async def from_holehe(email: str) -> list[dict]:
    from holehe.core import get_functions, import_submodules

    funcs = [f for f in get_functions(import_submodules("holehe.modules")) if f.__name__ not in HOLEHE_SKIP]
    out: list[dict] = []

    async def one(fn, client):
        try:
            await asyncio.wait_for(fn(email, client, out), 20)
        except Exception:
            out.append({"name": fn.__name__, "domain": None, "rateLimit": True, "exists": False})

    async with httpx.AsyncClient(timeout=12) as client:
        await asyncio.gather(*(one(f, client) for f in funcs))

    res = []
    for o in out:
        domain = o.get("domain") or f"{o.get('name')}.com"
        if o.get("exists"):
            hints = []
            if o.get("emailrecovery"):
                hints.append(f"recovery email: {o['emailrecovery']}")
            if o.get("phoneNumber"):
                hints.append(f"recovery phone: {o['phoneNumber']}")
            res.append(result("holehe", domain, REGISTERED, hints))
        elif o.get("rateLimit"):
            res.append(result("holehe", domain, UNKNOWN))
        else:
            res.append(result("holehe", domain, NOT_REGISTERED))
    return res


# ---------------------------------------------------------------- Blackbird dataset
async def _blackbird_sites() -> list[dict]:
    if BLACKBIRD_CACHE.exists() and time.time() - BLACKBIRD_CACHE.stat().st_mtime < CACHE_AGE:
        return json.loads(BLACKBIRD_CACHE.read_text("utf-8"))["sites"]
    try:
        async with make_client(timeout=30) as c:
            r = await c.get(BLACKBIRD_URL)
            r.raise_for_status()
            data = r.json()
        BLACKBIRD_CACHE.parent.mkdir(parents=True, exist_ok=True)
        BLACKBIRD_CACHE.write_text(json.dumps(data), "utf-8")
        return data["sites"]
    except Exception:
        if BLACKBIRD_CACHE.exists():
            return json.loads(BLACKBIRD_CACHE.read_text("utf-8"))["sites"]
        raise


def _transform(email: str, op: str | None) -> str:
    if op == "hash-sha256":
        return hashlib.sha256(email.encode()).hexdigest()
    if op == "hash-md5":
        return hashlib.md5(email.encode()).hexdigest()
    return email


async def _blackbird_one(site: dict, email: str) -> dict:
    domain = site_key(site["uri_check"])
    acct = _transform(email, site.get("input_operation"))
    try:
        async with make_client(timeout=15) as c:  # own client: cookies from pre_check stay isolated
            headers = dict(site.get("headers") or {})
            pre = site.get("pre_check")
            if pre and pre.get("type") == "cookie":
                await c.request(pre.get("method", "GET"), pre["endpoint"])
                token = c.cookies.get(pre["cookie_name"])
                if token:
                    headers.setdefault("X-CSRFToken", token)
            body = site.get("data")
            r = await c.request(site.get("method", "GET"), site["uri_check"].replace("{account}", acct),
                                headers=headers, content=body.replace("{account}", acct) if body else None)
            text = r.text
    except Exception:
        return result("Blackbird", domain, UNKNOWN, name=site["name"])
    if r.status_code == site.get("e_code") and site.get("e_string", "") in text:
        return result("Blackbird", domain, REGISTERED, name=site["name"])
    if r.status_code == site.get("m_code") and site.get("m_string", "") in text:
        return result("Blackbird", domain, NOT_REGISTERED, name=site["name"])
    return result("Blackbird", domain, UNKNOWN, name=site["name"])


async def from_blackbird(email: str, include_nsfw: bool) -> list[dict]:
    sites = await _blackbird_sites()
    if not include_nsfw:
        sites = [s for s in sites if "nsfw" not in str(s.get("cat", "")).lower()]
    return list(await asyncio.gather(*(_blackbird_one(s, email) for s in sites)))


# ---------------------------------------------------------------- socialscan
async def from_socialscan(email: str) -> list[dict]:
    from socialscan.platforms import EmailQueryable, Platforms
    from socialscan.util import execute_queries

    platforms = [p for p in Platforms if issubclass(p.value, EmailQueryable)]
    responses = await asyncio.wait_for(execute_queries([email], platforms), 60)
    res = []
    for r in responses:
        domain = site_key(r.platform.value.URL)
        if not r.success:
            res.append(result("socialscan", domain, UNKNOWN))
        elif r.valid and not r.available:
            res.append(result("socialscan", domain, REGISTERED))
        else:
            res.append(result("socialscan", domain, NOT_REGISTERED))
    return res


# ---------------------------------------------------------------- ignorant (phone)
async def from_ignorant(country_code: int, national: str) -> list[dict]:
    from ignorant.core import get_functions, import_submodules

    funcs = get_functions(import_submodules("ignorant.modules"))
    out: list[dict] = []
    async with httpx.AsyncClient(timeout=12) as client:
        async def one(fn):
            try:
                await asyncio.wait_for(fn(national, str(country_code), client, out), 20)
            except Exception:
                out.append({"domain": f"{fn.__name__}.com", "rateLimit": True, "exists": False})
        await asyncio.gather(*(one(f) for f in funcs))
    return [result("ignorant", o.get("domain"),
                   REGISTERED if o.get("exists") else UNKNOWN if o.get("rateLimit") else NOT_REGISTERED)
            for o in out]


# ---------------------------------------------------------------- merge + report
def merge(results: list[dict]) -> dict[str, dict]:
    sites: dict[str, dict] = {}
    for r in results:
        key = site_key(r["domain"])
        s = sites.setdefault(key, {"domain": key, "names": set(), "yes": set(), "no": set(), "unknown": set(), "hints": []})
        s["names"].add(r["name"])
        {"registered": s["yes"], "not_registered": s["no"], "unknown": s["unknown"]}[r["status"]].add(r["source"])
        s["hints"] += [h for h in r["hints"] if h not in s["hints"]]
    for s in sites.values():
        s["status"] = REGISTERED if s["yes"] else NOT_REGISTERED if s["no"] else UNKNOWN
    return sites


def report(identifier: str, kind: str, sites: dict[str, dict], sources_used: list[str]):
    """Yield findings for a merged result set."""
    registered = sorted((s for s in sites.values() if s["status"] == REGISTERED), key=lambda s: s["domain"])
    unknown = sorted(s["domain"] for s in sites.values() if s["status"] == UNKNOWN)

    for s in registered:
        detail = DISCLAIMER.format(kind=kind) + f"\nDetected by: {', '.join(sorted(s['yes']))}."
        if s["no"]:
            detail += f" (Not detected by: {', '.join(sorted(s['no']))}; tools can disagree.)"
        if s["hints"]:
            detail += "\nPartial details this site reveals to anyone: " + "; ".join(s["hints"])
        yield finding(
            "accounts", "low" if s["hints"] else "info",
            f"Registered to this {kind}: {s['domain']}",
            detail, url=f"https://{s['domain']}", source=" + ".join(sorted(s["yes"])),
            recommendation=("This site leaks partial recovery details; review the account's recovery info or delete it."
                            if s["hints"] else "If you don't recognise or use this account, delete it or reset its password."),
        )

    checked = len(sites) - len(unknown)
    yield finding(
        "accounts",
        "info" if not registered else "low" if len(registered) < 10 else "medium",
        f"{identifier} is registered on {len(registered)} of {checked} services checked",
        DISCLAIMER.format(kind=kind) + f"\nSources: {', '.join(sources_used)}."
        + (f"\nCouldn't check {len(unknown)} services (blocked, rate-limited or changed): "
           + ", ".join(unknown[:40]) + (f" and {len(unknown) - 40} more" if len(unknown) > 40 else "")
           + ". Check these manually or try again later." if unknown else ""),
        source=" + ".join(sources_used),
        recommendation="Close accounts you no longer use. justdeleteme.xyz has deletion links." if registered else "",
    )


async def check_email(module: str, email: str, include_nsfw: bool):
    sources = {"holehe": from_holehe(email), "Blackbird": from_blackbird(email, include_nsfw),
               "socialscan": from_socialscan(email)}
    yield log(module, f"Checking which services {email} is registered on ({', '.join(sources)})…")
    results, used = [], []
    outcomes = await asyncio.gather(*sources.values(), return_exceptions=True)
    for name, out in zip(sources, outcomes):
        if isinstance(out, BaseException):
            yield log(module, f"{name} failed: {type(out).__name__}: {out}")
        else:
            used.append(name)
            results += out
    if results:
        for ev in report(email, "email", merge(results), used):
            yield ev


async def check_phone(module: str, country_code: int, national: str, display: str):
    yield log(module, f"Checking which services {display} is registered on (ignorant)…")
    try:
        results = await from_ignorant(country_code, national)
    except Exception as e:
        yield log(module, f"ignorant failed: {type(e).__name__}: {e}")
        return
    for ev in report(display, "phone number", merge(results), ["ignorant"]):
        yield ev
