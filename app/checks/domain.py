"""Personal domain/website exposure: WHOIS (RDAP), certificate transparency, Wayback Machine."""
from __future__ import annotations

from urllib.parse import quote

from ..common import finding, links, log, make_client, progress

MODULE = "domain"
PRIVACY_WORDS = ("redacted", "privacy", "private", "proxy", "withheld", "protect", "not disclosed",
                 "data protected", "contact privacy", "domains by proxy", "whoisguard", "gdpr")
DOC_EXT = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".txt", ".sql",
           ".bak", ".zip", ".env", ".json", ".xml", ".log")


def _vcard_items(entity: dict, out: list):
    roles = entity.get("roles", [])
    vc = entity.get("vcardArray")
    if vc and len(vc) > 1 and any(r in roles for r in ("registrant", "administrative", "technical")):
        for prop in vc[1]:
            name, val = prop[0], prop[-1]
            if name in ("fn", "org", "adr", "email", "tel"):
                if isinstance(val, list):
                    val = " ".join(str(x) for x in val if x)
                if str(val).strip():
                    out.append((roles[0], name, str(val).strip()))
    for sub in entity.get("entities", []) or []:
        _vcard_items(sub, out)


async def run(req):
    if not req.domain:
        return
    d = req.domain
    async with make_client(timeout=30) as client:
        # --- RDAP / WHOIS
        yield progress(MODULE, 0, 3, "WHOIS")
        try:
            r = await client.get(f"https://rdap.org/domain/{d}")
            if r.status_code == 200:
                data = r.json()
                items: list = []
                for e in data.get("entities", []) or []:
                    _vcard_items(e, items)
                personal = [i for i in items if not any(w in i[2].lower() for w in PRIVACY_WORDS)]
                labels = {"fn": "name", "org": "organisation", "adr": "address", "email": "email", "tel": "phone"}
                if any(i[1] in ("fn", "adr", "tel", "email") for i in personal):
                    yield finding("domain", "high", f"WHOIS for {d} shows contact details",
                                  "; ".join(f"{r_}/{labels[k]}: {v}" for r_, k, v in personal[:8]),
                                  url=f"https://lookup.icann.org/en/lookup?name={quote(d)}", source="RDAP",
                                  recommendation="Turn on WHOIS privacy / redaction at your registrar (usually free).")
                else:
                    yield finding("domain", "info", f"WHOIS privacy appears active for {d}",
                                  url=f"https://lookup.icann.org/en/lookup?name={quote(d)}", source="RDAP")
            else:
                yield log(MODULE, f"RDAP returned HTTP {r.status_code} for {d}")
        except Exception as e:
            yield log(MODULE, f"RDAP lookup failed: {e}")

        # --- Certificate transparency
        yield progress(MODULE, 1, 3, "certificates")
        try:
            r = await client.get("https://crt.sh/", params={"q": f"%.{d}", "output": "json"}, timeout=45)
            if r.status_code == 200:
                names = set()
                for row in r.json():
                    for nm in str(row.get("name_value", "")).splitlines():
                        nm = nm.strip().lower().lstrip("*.")
                        if nm.endswith(d):
                            names.add(nm)
                if names:
                    yield finding("domain", "info", f"{len(names)} hostnames under {d} are publicly logged",
                                  ", ".join(sorted(names)[:40]) + (" …" if len(names) > 40 else ""),
                                  url=f"https://crt.sh/?q=%25.{quote(d)}", source="crt.sh",
                                  recommendation="Make sure test/admin subdomains listed here aren't left open.")
            else:
                yield log(MODULE, f"crt.sh returned HTTP {r.status_code} (it is often overloaded; retry later)")
        except Exception as e:
            yield log(MODULE, f"crt.sh lookup failed: {e}")

        # --- Wayback Machine
        yield progress(MODULE, 2, 3, "web archive")
        try:
            r = await client.get("https://web.archive.org/cdx/search/cdx", timeout=45, params={
                "url": f"{d}/*", "output": "json", "fl": "original", "collapse": "urlkey", "limit": "5000"})
            if r.status_code == 200:
                rows = [row[0] for row in (r.json() or [])[1:]]
                docs = [u for u in rows if u.lower().split("?")[0].endswith(DOC_EXT)]
                if rows:
                    yield finding("domain", "info", f"{len(rows)} archived URLs of {d} on the Wayback Machine",
                                  "Old versions of your site stay public even after you delete pages.",
                                  url=f"https://web.archive.org/web/*/{d}/*", source="Wayback Machine")
                if docs:
                    yield finding("domain", "medium" if len(docs) > 5 else "low",
                                  f"{len(docs)} archived documents/files from {d}",
                                  "\n".join(docs[:20]) + ("\n…" if len(docs) > 20 else ""),
                                  url=f"https://web.archive.org/web/*/{d}/*", source="Wayback Machine",
                                  recommendation="Review these files (CVs, invoices, exports). The Internet Archive "
                                                 "accepts removal requests from site owners: info@archive.org.")
        except Exception as e:
            yield log(MODULE, f"Wayback lookup failed: {e}")
        yield progress(MODULE, 3, 3, "done")

    yield links(f"Domain — manual checks for {d}", [
        ("ICANN lookup", f"https://lookup.icann.org/en/lookup?name={quote(d)}"),
        ("Google: site search", f"https://www.google.com/search?q=site%3A{quote(d)}"),
        ("Google: exposed files", "https://www.google.com/search?q=" +
         quote(f"site:{d} (filetype:pdf OR filetype:doc OR filetype:xls OR filetype:csv)")),
    ])
