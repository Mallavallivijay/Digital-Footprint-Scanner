# Digital Footprint Scanner

A local web app that shows how much information about **you** is publicly available,
using only free and open sources. It runs on your own computer (127.0.0.1); nothing is stored.

## Prerequisites

| Tool | Version | Check with |
|------|---------|------------|
| Python | 3.10 or newer | `python --version` |
| Node.js (includes npm) | 18 or newer | `node --version` |
| Git | any | `git --version` |

## Get the code

```bash
git clone https://github.com/Mallavallivijay/Digital-Footprint-Scanner.git
cd Digital-Footprint-Scanner
```

## Quick start (Windows, one command)

```powershell
.\run.ps1
```

This opens http://127.0.0.1:8000 in your browser. The first run creates a `.venv`, installs
`requirements.txt`, and builds the React frontend. Use `.\run.ps1 -Build` to rebuild the frontend
after you change it.

If PowerShell blocks the script ("running scripts is disabled"), allow it for this window only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run.ps1
```

## Manual start (Windows, macOS, Linux)

**1. Set up the backend (first time only)**

```bash
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

**2. Build the frontend (first time, and after frontend changes)**

```bash
cd frontend
npm install
npm run build
cd ..
```

**3. Start the app**

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Press `Ctrl+C` in the terminal to stop it.

Next time, only activate the virtual environment (step 1, `activate` line) and run step 3.

The username and email datasets download into `app/data/` on the first scan and refresh every 7 days.
That folder is not committed to git.

## Project layout

```
app/                 FastAPI backend (Python)
  main.py            API: POST /api/scan, POST /api/inbox (NDJSON streams); serves frontend/dist
  checks/            one module per check (username, email, registrations, stealer, phone, domain, search, inbox)
  scoring.py         exposure score + prioritised actions
frontend/            React UI (Vite)
  src/App.jsx        layout, tabs, export
  src/hooks/useScan.js   streams scan events into state
  src/components/    ScanForm, InboxForm, Sidebar (password check), Progress, Report
```

### Frontend development

```powershell
# terminal 1: backend
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
# terminal 2: React dev server with hot reload, proxies /api to :8000
cd frontend; npm run dev        # open http://127.0.0.1:5173
```

## What it checks

| Module   | Checks | Source (free) |
|----------|--------|---------------|
| username | Accounts with your handle on ~650 sites | WhatsMyName dataset (cached 7 days in `app/data/`) |
| email    | Data breaches + what leaked | XposedOrNot API |
|          | Public avatar / profile | Gravatar |
|          | Email in public profiles & commits | GitHub API |
|          | Which services the email is registered on, merged per service, with "couldn't check" listed | holehe (password-recovery modules disabled so no reset emails are sent) + Blackbird `email-data.json` + socialscan |
| stealer  | Whether your email/username appears in infostealer malware logs (logins stolen from an infected browser) | Hudson Rock free OSINT API |
| search   | Pages mentioning your name / email / phone / username | SearXNG (optional) → Bing → DuckDuckGo |
| phone    | Region, carrier, line type | libphonenumber (offline) |
|          | Registered on Instagram / Snapchat / Amazon | ignorant |
| domain   | WHOIS contact exposure, subdomains, archived files | RDAP, crt.sh, Wayback Machine |
| password | Whether a password appears in breaches | Pwned Passwords k-anonymity API, **run in the browser only** |

### Inbox account finder (any website)

A separate card scans **your own** mailbox for welcome / verify / password-reset / login-alert
emails and lists every website that sent one, e.g. W3Schools. It works for sites no scanner covers.

- Connects over IMAP with an **app password** (Gmail needs 2-Step Verification; Outlook.com no longer allows app passwords for IMAP).
- Opens the mailbox **read-only**, fetches only From / Subject / Date with `BODY.PEEK` (nothing marked read), never downloads bodies.
- The password is used for that one connection and never stored or logged. Revoke the app password afterwards.
- Only finds accounts whose emails are still in the mailbox (Gmail: searches "All Mail", including archived).

Each finding is rated info/low/medium/high (0/2/5/10 points, capped at 100). The report
lists actions in priority order and can be exported as JSON or printed / saved as PDF.

## Optional settings (environment variables)

- `GITHUB_TOKEN`: a free GitHub token with no scopes. Raises GitHub's search rate limit.
- `SEARXNG_URL`: e.g. `http://localhost:8080` for a self-hosted SearXNG instance with JSON output
  enabled. Gives the most reliable free web search.

Set them before starting the app:

```powershell
# Windows PowerShell
$env:GITHUB_TOKEN = "ghp_..."
```
```bash
# macOS / Linux
export GITHUB_TOKEN=ghp_...
```

Never commit tokens to the repository.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Blank page at :8000 | The frontend isn't built. Run `cd frontend && npm install && npm run build`, or `.\run.ps1 -Build`. |
| `Address already in use` / port 8000 busy | Stop the other process, or add `--port 8001` to the uvicorn command. |
| `python` not found (Windows) | Install Python from python.org and tick "Add Python to PATH". |
| `npm` not found | Install Node.js 18+ from nodejs.org, then open a new terminal. |

## Limitations

- "Registered to this email" only means an account exists for that address. A registration does not
  identify a profile or who owns the address.
- Many of holehe's site checks are outdated, and socialscan only reliably checks Twitter/X. Those services appear
  under "Couldn't check" rather than as "not registered".

- Results can include false positives (someone else with the same username or name). Always open a link to confirm.
- Search engines may rate-limit scraping. Manual search links are always provided.
- There's no free reverse-image or full HaveIBeenPwned email API. The app links to them for manual checks.

## Responsible use

For checking your own information, or someone else's with their permission. Don't host
this publicly without adding ownership verification (e.g. a one-time code sent to the email being scanned).
