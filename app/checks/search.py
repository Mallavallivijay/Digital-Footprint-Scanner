"""Web search for your identifiers.

Engines, in order of preference (all free):
  1. SearXNG, if SEARXNG_URL is set (self-hostable metasearch, no limits)
  2. Bing's public HTML results page
  3. DuckDuckGo's HTML endpoint (often CAPTCHA-blocks automated use)
Only results that really contain the identifier are kept. Manual search links for
Google/Bing/paste sites/images are always generated.
"""
from __future__ import annotations

import asyncio
import base64
import html
import os
import re
from urllib.parse import parse_qs, quote_plus, urlparse

from ..common import finding, links, log, make_client, progress
from .phone import formats as phone_formats

MODULE = "search"
MAX_RESULTS = 10

_TAG = re.compile(r"<[^>]+>")
_DDG_A = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_DDG_SNIP = re.compile(r'class="result__snippet"[^>]*>(.*?)</a>', re.S)
_BING_H2 = re.compile(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_BING_P = re.compile(r'<p[^>]*>(.*?)</p>', re.S)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub("", s))).strip()


# ---------------------------------------------------------------- engines
def _bing_url(href: str) -> str:
    href = html.unescape(href)
    if "bing.com/ck/a" in href:
        u = parse_qs(urlparse(href).query).get("u", [""])[0]
        if u.startswith("a1"):
            b = u[2:]
            try:
                return base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode()
            except Exception:
                pass
    return href


async def search_bing(client, query: str) -> list[dict] | None:
    r = await client.get("https://www.bing.com/search", params={"q": query, "count": "20"})
    if r.status_code != 200 or "captcha" in r.text.lower()[:20000]:
        return None
    out = []
    for block in r.text.split('class="b_algo"')[1:]:
        a = _BING_H2.search(block)
        if not a:
            continue
        p = _BING_P.search(block)
        out.append({"url": _bing_url(a.group(1)), "title": _clean(a.group(2)),
                    "snippet": _clean(p.group(1)) if p else ""})
    return out


async def search_ddg(client, query: str) -> list[dict] | None:
    r = await client.post("https://html.duckduckgo.com/html/", data={"q": query},
                          headers={"Referer": "https://html.duckduckgo.com/"})
    if r.status_code != 200 or "anomaly" in r.text[:20000].lower():
        return None
    snippets = _DDG_SNIP.findall(r.text)
    out = []
    for i, (href, title) in enumerate(_DDG_A.findall(r.text)):
        href = "https:" + href if href.startswith("//") else href
        url = parse_qs(urlparse(href).query).get("uddg", [href])[0]
        if "duckduckgo.com/y.js" not in url:
            out.append({"url": url, "title": _clean(title), "snippet": _clean(snippets[i]) if i < len(snippets) else ""})
    return out


async def search_searx(client, base: str, query: str) -> list[dict] | None:
    r = await client.get(base.rstrip("/") + "/search", params={"q": query, "format": "json"})
    if r.status_code != 200:
        return None
    return [{"url": x.get("url"), "title": x.get("title", ""), "snippet": x.get("content", "")}
            for x in r.json().get("results", [])]


# ---------------------------------------------------------------- queries
def build_queries(req) -> list[tuple[str, str, str, list[str]]]:
    """(kind, label, query, needles) — needles: strings a result must contain to count."""
    q = []
    if req.full_name:
        q.append(("name", req.full_name, f'"{req.full_name}"', [req.full_name.lower()]))
    for e in req.emails:
        q.append(("email", e, f'"{e}"', [e]))
    if req.phone:
        f = phone_formats(req)
        nat_digits = re.sub(r"\D", "", f[2]) if len(f) > 2 else re.sub(r"\D", "", f[0])
        q.append(("phone", f[0], " OR ".join(f'"{x}"' for x in f[:3]), ["#digits:" + nat_digits]))
    for u in req.usernames:
        q.append(("username", u, f'"{u}"', [u.lower()]))
    return q


def _relevant(result: dict, needles: list[str]) -> bool:
    text = f"{result['title']} {result['snippet']} {result['url']}".lower()
    for n in needles:
        if n.startswith("#digits:"):
            if n[8:] and n[8:] in re.sub(r"\D", "", text):
                return True
        elif n in text or n in re.sub(r"\s+", " ", text):
            return True
    return False


def manual_links(kind: str, value: str) -> list[tuple[str, str]]:
    v = f'"{value}"'
    g = "https://www.google.com/search?q="
    items = [
        (f"Google: {v}", g + quote_plus(v)),
        (f"Bing: {v}", "https://www.bing.com/search?q=" + quote_plus(v)),
        ("Google: paste sites", g + quote_plus(f"{v} (site:pastebin.com OR site:ghostbin.com OR site:justpaste.it OR site:controlc.com)")),
        ("Google: documents (pdf/doc/xls)", g + quote_plus(f"{v} (filetype:pdf OR filetype:doc OR filetype:docx OR filetype:xls OR filetype:xlsx)")),
    ]
    if kind == "name":
        items += [
            ("Google Images", "https://www.google.com/search?tbm=isch&q=" + quote_plus(v)),
            ("Google: social profiles", g + quote_plus(f"{v} (site:linkedin.com OR site:facebook.com OR site:instagram.com OR site:x.com)")),
            ("Reverse image search: Google Lens", "https://lens.google.com/"),
            ("Reverse image search: TinEye", "https://tineye.com/"),
            ("Reverse image search: Bing Visual", "https://www.bing.com/visualsearch"),
        ]
    return items


# ---------------------------------------------------------------- runner
async def run(req):
    queries = build_queries(req)
    if not queries:
        return
    searx = os.getenv("SEARXNG_URL")
    engines = ([("SearXNG", lambda c, q: search_searx(c, searx, q))] if searx else []) + [
        ("Bing", search_bing), ("DuckDuckGo", search_ddg)]
    contacts = [e.lower() for e in req.emails]
    phone_digits = re.sub(r"\D", "", phone_formats(req)[2]) if req.phone and len(phone_formats(req)) > 2 else ""

    async with make_client(timeout=20) as client:
        for i, (kind, label, query, needles) in enumerate(queries):
            yield progress(MODULE, i, len(queries), f"{kind}: {label}")
            yield links(f"Search — {kind}: {label}", manual_links(kind, label))

            res, used = None, None
            while engines and res is None:
                name, fn = engines[0]
                try:
                    res = await fn(client, query)
                except Exception as e:
                    yield log(MODULE, f"{name} search error: {e}")
                    res = None
                if res is None:
                    yield log(MODULE, f"{name} blocked automated searches — switching engine.")
                    engines.pop(0)
                else:
                    used = name
            if res is None:
                yield log(MODULE, "All search engines blocked; use the manual search links "
                                  "(or set SEARXNG_URL to a SearXNG instance).")
                break

            seen, kept = set(), []
            for r_ in res:
                if r_["url"] and r_["url"] not in seen and _relevant(r_, needles):
                    seen.add(r_["url"])
                    kept.append(r_)
            kept = kept[:MAX_RESULTS]
            if not kept:
                yield finding("search", "info", f"No {used} results that mention {kind} '{label}'", source=used)

            for r_ in kept:
                text = f"{r_['title']} {r_['snippet']}".lower()
                leaks_contact = any(c in text for c in contacts) or (
                    phone_digits and phone_digits in re.sub(r"\D", "", text))
                if kind in ("email", "phone"):
                    sev = "medium"
                    rec = (f"Your {kind} is published on this page. If unintended, ask the site owner to remove it, "
                           "then ask Google to drop it: https://support.google.com/websearch/answer/12719076")
                elif leaks_contact:
                    sev, rec = "medium", "This page shows your contact details next to your name; ask for removal."
                else:
                    sev, rec = "info", ""
                yield finding("search", sev, f"[{kind}: {label}] {r_['title'] or r_['url']}",
                              r_["snippet"], url=r_["url"], source=used, recommendation=rec)
            await asyncio.sleep(1.5)  # be polite, avoid blocks
    yield progress(MODULE, len(queries), len(queries), "done")
