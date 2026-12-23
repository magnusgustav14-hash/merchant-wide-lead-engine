# Merchant Wide Lead Engine — Local Deployment

The dashboard runs **entirely on his laptop**. No cloud, no Google account required for the core system. He only plugs in API keys for the parts he wants live.

## What's here

```
local/
├── server.py              ← stdlib-only Python server (no pip installs)
├── start.bat              ← double-click launcher (Windows)
├── config.json.example    ← copy to config.json and fill in keys
└── public/                ← dashboard files served at http://localhost:8080
```

## Requirements

- **Python 3.8+** (free from python.org — tick "Add to PATH" during install)
- That's it. No dependencies, no Docker, no cloud account.

## First run

1. Copy `config.json.example` → `config.json`
2. Paste his Gemini API key into `"gemini_api_key"` (free at aistudio.google.com). Leave blank to run without AI drafting — everything else still works.
3. Optional: fill in `smtp_user` + `smtp_app_password` for Gmail sending (see below).
4. Double-click **start.bat** → browser opens at http://localhost:8080

## Email sending via Gmail (optional)

The server sends personalized emails through his own Gmail account using **SMTP with an app password** — no Google Cloud project or OAuth consent screen needed.

1. Enable 2-Step Verification on his Google account (required for app passwords)
2. Go to https://myaccount.google.com/apppasswords → generate a 16-character app password (label it "Lead Engine")
3. Put the Gmail address in `smtp_user` and the 16-char code in `smtp_app_password`
4. Emails send as `Merchant Wide <his@gmail.com>`; each lead's email is stored with a `email_sent_at` timestamp

**Why SMTP instead of the Gmail API?** It's ~20 lines of stdlib code vs. a full OAuth consent flow, and functionally identical for *sending*. Upgrade path later: Gmail API OAuth when he wants inbox reading or auto-replies.

### Security note

`config.json` stores the Gemini API key and Gmail app password **in plaintext on disk**. That's acceptable for a single-user laptop, but: never commit `config.json` to git (it's not in the zip), keep the folder off shared machines, and rotate the app password if the laptop is ever lost. The `/api/ingest` endpoint has no auth — it's localhost-only by design; don't port-forward it.

The database (`data/leads.db`, SQLite) is created automatically on first run and seeded with sample leads so the dashboard is never empty.

## How data flows

| Layer | Where it lives | Notes |
|---|---|---|
| Dashboard UI | `public/index.html` | Auto-detects server: shows "Local server · live data" badge when connected, falls back to offline demo mode otherwise |
| Leads / CRM | `data/leads.db` (SQLite) | Single file. Back it up by copying the folder |
| AI drafting | Gemini API (his key) | Server calls Google directly; key never leaves his machine |
| Email sending | Gmail SMTP (app password) | Sends as his address; per-lead `email_sent_at` tracked in DB |
| Public sources | Scraped server-side later | PhilGEPS & PCAB need **no keys** — they're public websites |

## API endpoints

- `GET /api/leads` → all leads as JSON
- `PATCH /api/leads/<id>` → update status / draft / edited flag
- `POST /api/leads/<id>/draft` → generate AI Viber message via Gemini, save to DB
- `POST /api/leads/<id>/email-draft` → generate personalized email (subject + body) via Gemini
- `POST /api/leads/<id>/email-send` → send the email via Gmail SMTP
- `POST /api/ingest` → batch-insert scored leads (dedup by company+location); **this is the contract a future n8n pipeline posts to**
- `GET /api/health` → server + Gemini + SMTP config status

## Automatic lead ingestion

With `ingest_enabled: true` (default), the server fetches the configured `ingest_url` (PhilGEPS Luzon award listings) every `ingest_interval_hours` (default 24), parses the results, scores them with the same weights as the dashboard Guide tab, dedups against existing leads, and inserts the new ones. Run it manually anytime with:

```
python server.py --ingest
```

The parser is regex-based and resilient, but PhilGEPS markup can change — if a scheduled run reports `parsed 0 rows`, check the source page and adjust `parse_philgeps()` in server.py.

## Self-healing & resilience

The system degrades gracefully instead of dying when a component breaks:

| Failure | What happens |
|---|---|
| Gemini returns 5xx / timeout / network error | Retries up to 3× with exponential backoff (1s → 2s → 4s) |
| Gemini model deprecated (404 "no longer available") | Falls through a fallback chain of known-good models automatically |
| Lead source fails 3× in a row | Auto-pauses for 24h instead of hammering a broken site; dashboard shows "paused" status |
| Lead source recovers | Failure counter resets on the next successful run |
| Gemini fully unavailable | Lead stays in the queue without a draft — you can write it manually |
| Gmail send fails | Lead stays "Ready to send"; error shown; nothing is lost |
| Duplicate leads | Dedup by company+location hash on every insert |
| Schema drift (new/missing DB columns) | Auto-migrated on startup |
| Server crash / reboot | Docker restart policy (`--restart unless-stopped`) brings it back automatically |

The **ingest health indicator** on the Overview tab is the proof-of-life: it shows the last check's result, counts, and — when things break — the exact error and pause state.

## Offline behavior

If the server isn't running and he opens `index.html` directly (file://), the dashboard detects the missing API and switches to **offline demo mode** with sample data — useful for demos when his laptop isn't set up. The badge in the top bar tells him which mode he's in.

## Next steps (when ready)

1. **Ingestion job**: add a scheduled PhilGEPS/PCAB scrape inside server.py (or via Windows Task Scheduler calling `python server.py --ingest`) writing new leads into SQLite
2. **Google Places API key** for city sweeps (optional; needs billing setup but has free tier)
3. **Viber Business Messages API** when volume justifies paid sending

## Future: n8n on Docker (Phase 2)

Step-by-step when you're ready (validated plan, not yet executed):

1. **Enable WSL2** (admin PowerShell): `wsl --install` → reboot. (Virtualization is already enabled on this PC.)
2. **Install Docker Desktop** from docker.com (free for personal/small business). Sign in on first run.
3. **Run n8n Community Edition:**
   ```powershell
   docker run -d --name n8n -p 5678:5678 `
     -v n8n_data:/home/node/.n8n `
     --restart unless-stopped `
     docker.n8n.io/n8nio/n8n
   ```
4. Open `http://localhost:5678` → create the admin account → import the two reference workflows from `n8n/`.
5. Point workflows at the local server: `http://host.docker.internal:8080/api/ingest` (Windows containers can reach the host this way; add the Phase 2 auth token header when implemented).
6. Keep both `server.py` and `n8n` under `--restart unless-stopped` so a reboot brings everything back.

> **Note:** n8n is the orchestration layer only. `server.py` + SQLite remain the single source of truth; n8n POSTs leads to `/api/ingest` and never touches the dashboard.

If visual pipeline editing becomes valuable, run self-hosted n8n (Docker Desktop, localhost:5678, persistent volume for its database, restart policy `unless-stopped`) as the **pipeline conductor only**:

- n8n hourly workflow: scrape → parse → score → dedup → `POST /api/ingest` on server.py
- server.py stays the single source of truth (SQLite CRM, sending, drafting, dashboard)
- n8n never touches SQLite directly; the `/api/ingest` endpoint is the contract
- Maintenance responsibility sits with the technical owner, not the business owner

This keeps one data owner and gives clear roles: n8n conducts, server.py owns.