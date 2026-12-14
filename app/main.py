"""Digital Footprint Scanner — local web app.

Run:  .venv\\Scripts\\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .checks import domain, email, inbox, phone, search, stealer, username
from .scoring import summarize

FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "dist"
MODULES = {"username": username, "email": email, "stealer": stealer, "phone": phone, "domain": domain,
           "search": search}

USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}$")
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,63}$")

app = FastAPI(title="Digital Footprint Scanner")


def _split(v):
    if isinstance(v, str):
        v = re.split(r"[,\s;]+", v)
    return list(dict.fromkeys(x.strip() for x in (v or []) if x and x.strip()))


class ScanRequest(BaseModel):
    full_name: str = Field("", max_length=100)
    usernames: list[str] = []
    emails: list[str] = []
    phone: str = Field("", max_length=30)
    phone_region: str = Field("", max_length=2)
    domain: str = Field("", max_length=253)
    include_nsfw: bool = False
    modules: list[str] = list(MODULES)
    consent: bool = False

    @field_validator("full_name", "phone", "phone_region")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("usernames", mode="before")
    @classmethod
    def _users(cls, v):
        v = [u.lstrip("@") for u in _split(v)]
        bad = [u for u in v if not USERNAME_RE.match(u)]
        if bad:
            raise ValueError(f"invalid username(s): {bad}")
        if len(v) > 5:
            raise ValueError("at most 5 usernames")
        return v

    @field_validator("emails", mode="before")
    @classmethod
    def _emails(cls, v):
        v = [e.lower() for e in _split(v)]
        bad = [e for e in v if not EMAIL_RE.match(e)]
        if bad:
            raise ValueError(f"invalid email(s): {bad}")
        if len(v) > 3:
            raise ValueError("at most 3 emails")
        return v

    @field_validator("domain")
    @classmethod
    def _domain(cls, v: str) -> str:
        v = re.sub(r"^https?://", "", v.strip().lower()).split("/")[0].removeprefix("www.")
        if v and not DOMAIN_RE.match(v):
            raise ValueError("invalid domain")
        return v


@app.post("/api/scan")
async def scan(req: ScanRequest):
    if not req.consent:
        raise HTTPException(400, "Please confirm that you are scanning your own information.")
    if not any([req.full_name, req.usernames, req.emails, req.phone, req.domain]):
        raise HTTPException(400, "Enter at least one identifier.")
    selected = [m for m in req.modules if m in MODULES]

    async def stream():
        queue: asyncio.Queue = asyncio.Queue()
        findings: list[dict] = []

        async def pump(name: str):
            try:
                async for ev in MODULES[name].run(req):
                    await queue.put(ev)
            except Exception as e:  # never let one module kill the scan
                await queue.put({"event": "error", "module": name, "message": f"{type(e).__name__}: {e}"})
            finally:
                await queue.put({"event": "module_done", "module": name})

        tasks = [asyncio.create_task(pump(m)) for m in selected]
        try:
            yield json.dumps({"event": "start", "modules": selected}) + "\n"
            remaining = len(tasks)
            while remaining:
                ev = await queue.get()
                if ev["event"] == "module_done":
                    remaining -= 1
                elif ev["event"] == "finding":
                    findings.append(ev["finding"])
                yield json.dumps(ev) + "\n"
            yield json.dumps(summarize(findings)) + "\n"
        finally:
            for t in tasks:
                t.cancel()

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


class InboxRequest(BaseModel):
    address: str = Field(..., max_length=254)
    app_password: str = Field(..., min_length=4, max_length=200)
    imap_host: str = Field("", max_length=253)
    limit: int = Field(3000, ge=50, le=20000)
    consent: bool = False

    @field_validator("address")
    @classmethod
    def _addr(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("invalid email address")
        return v

    @field_validator("imap_host")
    @classmethod
    def _host(cls, v: str) -> str:
        v = v.strip().lower()
        if v and not DOMAIN_RE.match(v):
            raise ValueError("invalid IMAP server name")
        return v


@app.post("/api/inbox")
async def inbox_scan(req: InboxRequest):
    """Read-only scan of the user's own mailbox headers. The password is never stored or logged."""
    if not req.consent:
        raise HTTPException(400, "Please confirm this is your own mailbox.")
    host = req.imap_host or inbox.imap_host_for(req.address)
    if not host:
        raise HTTPException(400, "Unknown email provider: enter your IMAP server (e.g. imap.yourprovider.com).")

    async def stream():
        findings = []
        async for ev in inbox.run(req.address, req.app_password, host, req.limit):
            if ev["event"] == "finding":
                findings.append(ev["finding"])
            yield json.dumps(ev, default=str) + "\n"
        yield json.dumps(summarize(findings)) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


if (FRONTEND / "index.html").exists():
    # React build (frontend/dist). Mounted last so /api/* routes take priority.
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
else:
    @app.get("/")
    async def index():
        return PlainTextResponse(
            "Frontend not built yet. Run:  cd frontend; npm install; npm run build   (or use run.ps1)", status_code=503)
