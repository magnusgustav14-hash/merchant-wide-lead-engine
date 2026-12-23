# Merchant Wide Lead Engine

A lead-generation system for a Philippine hardware wholesaler (cement, steel, plumbing, electrical) based in Bulacan. It finds construction companies and hardware stores across Luzon that need materials, scores them, drafts personalized outreach messages with AI, and presents everything on a clean dashboard the owner can work from in minutes a day.

**Runs fully locally on the owner's laptop** — a small Python server, a SQLite CRM, and the dashboard. No cloud, no subscriptions (except the optional free-tier Gemini API key).

> **Status:** Phase 1 (local stack) complete. Phase 2 (scheduled n8n pipeline + source expansion) planned; **Phase 3 adds Viber integration** (chatbot, auto-invites, alerts). The repo ships with sample data so you can explore the dashboard without running anything.

---

## What it does, every day

1. **Ingests** new prospects from public sources (currently PhilGEPS award listings; PCAB and Google Places next)
2. **Scores** each lead 0–100 (proximity to depot, product match, recency) and dedupes
3. **Drafts** a personalized Viber message (and optional email) with Gemini, based on the prospect's public data
4. **Presents** a morning briefing + a prioritized approval queue — the owner reviews ~30–60 HIGH/MEDIUM leads/day
5. **Sends** approved messages via Viber; formal follow-ups via Gmail SMTP

The owner is a salesman, not a data person — every label is in plain English (HIGH/MEDIUM/LOW, "Waiting" / "Ready to send" / "Passed over").

## Architecture

```
Owner's laptop
├── local/server.py        stdlib-only Python server @ localhost:8080 (no pip installs)
│     ├── SQLite CRM (data/leads.db)
│     ├── Gemini drafting (Viber message + personalized email)
│     ├── Gmail SMTP sending (app password)
│     ├── auto-ingest: PhilGEPS scrape every 24h → score → dedup → insert
│     ├── ingest health tracking (data/ingest_status.json → shown on dashboard)
│     └── POST /api/ingest  ← contract a future n8n pipeline posts to
├── local/public/index.html  dashboard (Meta Ads Manager-inspired, light + dark)
└── local/start.bat           launcher (starts server + opens browser)
```

## Quick start

1. Install **Python 3.10+** (python.org)
2. Unzip this repo and open the `local/` folder
3. Double-click **`start.bat`** (Windows) or run `python server.py` (any OS)
4. Browser opens at `http://localhost:8080` — the **offline demo** loads with sample data
5. Follow the **onboarding tour**, then open **Settings** to paste your Gemini / Gmail / Viber keys

### Optional: real data

- **Gemini API key** (free at aistudio.google.com) → enables AI message drafting
- **Gmail app password** (myaccount.google.com/apppasswords) → enables email sending
- **Viber group invite link** → substituted into every AI-drafted message
- Keys are pasted into the dashboard's **Settings** form and saved to `local/config.json` on the laptop only. They're masked after saving and never sent anywhere.

## What's built

- Morning briefing card with time-of-day-aware greeting (morning / afternoon / end-of-day) + one-tap copy to Viber
- Prioritized approval queue with search, filters, and score-based priority words
- Lead drawer: map location, address, Facebook / Instagram / email, editable AI drafts, multi-recipient email composer
- AI email generation + Gmail sending with confirmation modal
- Undo window on approve/reject (6 seconds)
- First-run onboarding tour (5 steps, replayable from Settings)
- Settings: API keys with test buttons, Viber group link, page background presets (light mode)
- Light + dark themes, Liquid Glass styling, Philippine time everywhere
- Ingest health indicator ("Last lead check: … N new leads found")
- CSV export

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| **1** | Local stack: server, SQLite CRM, dashboard, manual PhilGEPS ingest | ✅ Complete |
| **2** | Docker + self-hosted n8n as pipeline conductor → `POST /api/ingest`; PhilGEPS scraper rebuild + PCAB + Google Places sources | Planned — reference workflows in `n8n/` |
| **3** | **All Viber integration** (briefing bot via Business Messages API, auto group-invites, failure alerts), opt-out ("Reply STOP") suppression tracking, Gmail API inbox reading, Google Places exact-coordinate enrichment | Ideas |

## Known limitations (honest list)

- **Demo mode shows sample data.** The offline copy (`dashboard/`) never touches the server — it's for exploration and demos.
- **PhilGEPS source is under rework.** As of Dec 2026, PhilGEPS restructured its site: the old search URL (`GEPSSEARCH?searchType=award`) now returns HTTP 500. The current site (`notices.philgeps.gov.ph`) publishes a static list of recent award notices (title + amount only — no company/location/date), and the detailed award abstracts are fully JavaScript-rendered (Ajax). Auto-ingest is therefore **disabled by default**; rebuilding the scraper (static list + abstract data via Ajax endpoint or headless browser, plus exploring the "Open Opportunities" pre-award page) is Phase 2 item #1.
- **Keyless Google Maps embed** in the lead drawer (no API key needed, but less precise than the Places API).
- **Secrets in plaintext** in `local/config.json` — mitigated by localhost-only binding and never committing the file (see `.gitignore`).
- **`POST /api/ingest` is unauthenticated** — acceptable while localhost-only; a shared token is planned for Phase 2.

## Screenshots

| Overview | Leads approval queue |
|---|---|
| ![Overview](docs/overview.png) | ![Leads queue](docs/leads-queue.png) |

| Lead drawer (map, contacts, email composer) | Settings (API keys form) |
|---|---|
| ![Lead drawer](docs/lead-drawer.png) | ![Settings](docs/settings.png) |

## License

MIT — see [LICENSE](LICENSE).