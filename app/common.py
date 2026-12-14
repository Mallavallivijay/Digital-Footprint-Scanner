"""Shared helpers: HTTP client factory and event/finding builders."""
from __future__ import annotations

import httpx

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

SEVERITIES = ("info", "low", "medium", "high")


def make_client(timeout: float = 15.0, follow_redirects: bool = True, **kw) -> httpx.AsyncClient:
    headers = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    headers.update(kw.pop("headers", {}))
    return httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=follow_redirects,
        headers=headers,
        limits=httpx.Limits(max_connections=60, max_keepalive_connections=20),
        **kw,
    )


def finding(
    category: str,
    severity: str,
    title: str,
    detail: str = "",
    url: str | None = None,
    source: str = "",
    recommendation: str = "",
) -> dict:
    """Build one finding event.

    category: accounts | breaches | personal | search | domain | phone
    severity: info | low | medium | high
    """
    assert severity in SEVERITIES, severity
    return {
        "event": "finding",
        "finding": {
            "category": category,
            "severity": severity,
            "title": title,
            "detail": detail,
            "url": url,
            "source": source,
            "recommendation": recommendation,
        },
    }


def progress(module: str, done: int, total: int, label: str = "") -> dict:
    return {"event": "progress", "module": module, "done": done, "total": total, "label": label}


def log(module: str, message: str) -> dict:
    return {"event": "log", "module": module, "message": message}


def links(group: str, items: list[tuple[str, str]]) -> dict:
    return {"event": "links", "group": group, "items": [{"label": l, "url": u} for l, u in items]}
