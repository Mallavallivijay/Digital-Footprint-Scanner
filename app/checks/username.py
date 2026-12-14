"""Username enumeration across ~700 sites using the open WhatsMyName dataset."""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from ..common import finding, log, make_client, progress

MODULE = "username"
WMN_URL = "https://raw.githubusercontent.com/WebBreacher/WhatsMyName/main/wmn-data.json"
CACHE = Path(__file__).resolve().parent.parent / "data" / "wmn-data.json"
MAX_AGE = 7 * 86400
CONCURRENCY = 40


async def load_sites() -> list[dict]:
    if CACHE.exists() and time.time() - CACHE.stat().st_mtime < MAX_AGE:
        return json.loads(CACHE.read_text("utf-8"))["sites"]
    try:
        async with make_client(timeout=30) as c:
            r = await c.get(WMN_URL)
            r.raise_for_status()
            data = r.json()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(data), "utf-8")
        return data["sites"]
    except Exception:
        if CACHE.exists():  # stale cache is better than nothing
            return json.loads(CACHE.read_text("utf-8"))["sites"]
        raise


def _account(site: dict, username: str) -> str:
    for ch in site.get("strip_bad_char", "") or "":
        username = username.replace(ch, "")
    return username


async def check_site(client: httpx.AsyncClient, site: dict, username: str, sem: asyncio.Semaphore):
    acct = _account(site, username)
    url = site["uri_check"].replace("{account}", quote(acct))
    headers = site.get("headers") or {}
    async with sem:
        try:
            if site.get("post_body"):
                r = await client.post(url, content=site["post_body"].replace("{account}", acct), headers=headers)
            else:
                r = await client.get(url, headers=headers)
            text = r.text
        except Exception:
            return None
    e_ok = r.status_code == site.get("e_code") and (site.get("e_string") or "") in text
    m_str = site.get("m_string") or ""
    missing = bool(m_str) and m_str in text and r.status_code == site.get("m_code")
    if e_ok and not missing:
        pretty = (site.get("uri_pretty") or site["uri_check"]).replace("{account}", quote(acct))
        return {"site": site["name"], "url": pretty, "cat": site.get("cat", "misc")}
    return None


async def run(req) -> "AsyncIterator[dict]":
    if not req.usernames:
        return
    sites = await load_sites()
    sites = [s for s in sites if s.get("valid", True) is not False]
    if not req.include_nsfw:
        sites = [s for s in sites if s.get("cat") != "xx NSFW xx"]

    sem = asyncio.Semaphore(CONCURRENCY)
    async with make_client(timeout=12, follow_redirects=False) as client:
        for username in req.usernames:
            yield log(MODULE, f"Checking '{username}' on {len(sites)} sites…")
            tasks = [asyncio.create_task(check_site(client, s, username, sem)) for s in sites]
            hits: list[dict] = []
            done = 0
            try:
                for fut in asyncio.as_completed(tasks):
                    res = await fut
                    done += 1
                    if res:
                        hits.append(res)
                        yield finding(
                            "accounts", "info",
                            f"Profile found: {res['site']} — '{username}'",
                            f"Category: {res['cat']}. A public profile uses this username. It may belong to "
                            "someone else with the same handle, so open it to confirm it is yours.",
                            url=res["url"], source="WhatsMyName",
                        )
                    if done % 15 == 0 or done == len(tasks):
                        yield progress(MODULE, done, len(tasks), f"'{username}': {len(hits)} found")
            finally:
                for t in tasks:
                    t.cancel()

            n = len(hits)
            if n == 0:
                yield finding("accounts", "info", f"Username '{username}' not found on checked sites",
                              source="WhatsMyName")
                continue
            sev = "low" if n <= 5 else "medium" if n <= 20 else "high"
            cats = sorted({h["cat"] for h in hits})
            yield finding(
                "accounts", sev,
                f"Username '{username}' is reused on {n} sites",
                "Categories: " + ", ".join(cats) + ". Reusing one handle lets anyone link these profiles "
                "together and build a picture of your interests, location and contacts.",
                source="WhatsMyName",
                recommendation="Review each account: delete ones you no longer use, make the rest private, "
                               "and use different usernames for sensitive services (dating, finance, health).",
            )
