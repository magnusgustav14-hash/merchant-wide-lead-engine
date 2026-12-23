#!/usr/bin/env python3
"""
Merchant Wide Lead Engine — local server (stdlib only, no pip installs).

Serves the dashboard from ./public and exposes a small JSON API backed by
SQLite at ./data/leads.db. Optional Gemini drafting + Gmail sending via
config.json keys.

Run:  python server.py        (or double-click start.bat on Windows)
Then open: http://localhost:8080
"""
import json
import re
import smtplib
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from email.mime.text import MIMEText
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
PUBLIC_DIR = BASE / "public"
DATA_DIR = BASE / "data"
DB_PATH = DATA_DIR / "leads.db"
CONFIG_PATH = BASE / "config.json"
STATUS_PATH = DATA_DIR / "ingest_status.json"
BACKUP_DIR = DATA_DIR / "backups"

DEFAULT_CONFIG = {
    "gemini_api_key": "",
    "gemini_model": "gemini-3.5-flash-lite",  # gemini-2.0/2.5 deprecated as of Dec 2026; 3.8-flash 503s under load — lite is the reliable default
    "port": 8080,
    "smtp_user": "",            # his Gmail address
    "smtp_app_password": "",    # Gmail app password (16 chars, from myaccount.google.com/apppasswords)
    "from_name": "Merchant Wide",
    "viber_group_link": "",    # his Viber group invite URL — substituted into every [LINK] in AI drafts
    "ingest_enabled": False,   # PhilGEPS restructured its site (old search URL 500s); rework is Phase 2 item #1
    "ingest_interval_hours": 24,
    "ingest_url": "https://notices.philgeps.gov.ph/GEPSNONPILOT/Tender/RecentAwardNoticeUI.aspx?menuIndex=3",
}

# Scoring weights (mirrors the dashboard Guide tab and n8n workflow 01)
REGION_PRIORITY = {
    "bulacan": 100, "pampanga": 95, "nueva ecija": 90, "tarlac": 88,
    "bataan": 85, "zambales": 82, "quezon city": 75, "makati": 74,
    "pasig": 73, "manila": 72, "las pinas": 69, "calamba": 70,
}
PRODUCT_MATCH = {
    "road": ["cement", "aggregates"], "infrastructure": ["cement", "aggregates"],
    "building": ["steel", "plumbing", "electrical"], "condo": ["plumbing", "electrical"],
    "renovation": ["plumbing", "electrical"], "structural": ["steel"],
    "electrical": ["electrical"], "plumbing": ["plumbing"],
}

# ---------------------------------------------------------------- seed data
SEED_LEADS = [
    {"company": "Bulacan Foundation Builders Inc.", "location": "Bulacan", "source": "PhilGEPS", "project_type": "Road & Infrastructure", "score": 94, "status": "Pending", "address": "Brgy. San Rafael, Malolos City, Bulacan", "fb_url": "https://facebook.com/bulacanfoundationbuilders", "ig_handle": "@bfbuilders_ph", "email": "sales@bfbuilders.ph", "notes": "Won DPWH road-widening award in Malolos (Dec 18). Active Facebook page posting site photos. 12 years in operation. Team of ~40.", "draft": "Hi! Nakita namin na nanalo ang inyong team sa DPWH road project sa Malolos — congrats po!\n\nMerchant Wide po kami, Bulacan-based, with ready stock ng cement at aggregates. Delivered directly sa site within 48 hrs, wholesale pricing.\n\nJoin our Viber group para sa daily deals at price drops: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Pampanga Road Works Corp.", "location": "Pampanga", "source": "PhilGEPS", "project_type": "Road & Infrastructure", "score": 91, "status": "Pending", "address": "McArthur Highway, San Fernando City, Pampanga", "fb_url": "https://facebook.com/pampangaroadworks", "ig_handle": "@pampanga_roadworks", "email": "info@prwcorp.ph", "notes": "Awarded provincial road repair contract in San Fernando. Actively hiring heavy equipment operators on Facebook.", "draft": "Magandang araw po! Congrats sa inyong awarded road project sa San Fernando. Cement at aggregates available kami from our Bulacan depot — fast delivery straight to site.\n\nFor daily stock promos & quotes, join our Viber community: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Quezon City Metro Condo Developers", "location": "NCR (QC)", "source": "Places API", "project_type": "Condo fit-out", "score": 86, "status": "Pending", "address": "Ortigas Center, Pasig City, NCR", "fb_url": "https://facebook.com/qcmetrocondo", "ig_handle": "@qcmetrodev", "email": "projects@qcmcd.ph", "notes": "Launching new residential tower in QC; fit-out phase starting Q1. Listed on Google Maps with 4.3-star rating.", "draft": "Hi po! We noticed your upcoming condo project in Quezon City — exciting! Plumbing and electrical supplies ready stock kami, delivered from Bulacan.\n\nJoin our Viber group for wholesale pricing updates: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Tarlac Steel & Structure Co.", "location": "Tarlac", "source": "PCAB", "project_type": "Structural / rebar", "score": 84, "status": "Approved", "address": "Brgy. Lusit, Tarlac City, Tarlac", "fb_url": "https://facebook.com/tarlacsteelstructure", "ig_handle": "@tarlacsteelco", "email": "sales@tssc.ph", "notes": "PCAB Class A licensee. Recent commercial building projects in Tarlac City.", "draft": "Hello po! Saw your recent commercial projects sa Tarlac. We supply rebar and structural steel at wholesale rates from our Bulacan depot.\n\nDaily price drops posted in our Viber group: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Nueva Ecija Agri-Build Contractors", "location": "Nueva Ecija", "source": "PhilGEPS", "project_type": "Building construction", "score": 82, "status": "Pending", "address": "Gapan Public Market Area, Gapan City, Nueva Ecija", "fb_url": "https://facebook.com/neagribuild", "ig_handle": "@ne_agribuild", "email": "info@neagribuild.ph", "notes": "Won school building tender in Gapan. Public elementary construction — high-volume cement order likely.", "draft": "Hi po! Congrats sa school building project sa Gapan. Malaking volume ng cement ang kailangan diyan — we can quote bulk pricing delivered from Bulacan within 48 hrs.\n\nJoin our Viber group for deals: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Makati Fit-Out Solutions", "location": "NCR (Makati)", "source": "Places API", "project_type": "Renovation / fit-out", "score": 78, "status": "Rejected", "address": "Legazpi Village, Makati City, NCR", "fb_url": "https://facebook.com/makatifitsolutions", "ig_handle": "@makatifitout", "email": "hello@makatifit.ph", "notes": "Interior fit-out firm. Mostly finishes-focused; low material volume signal.", "draft": ""},
    {"company": "Bataan Cement Traders", "location": "Bataan", "source": "PCAB", "project_type": "Building construction", "score": 76, "status": "Pending", "address": "Balanga City Public Market, Balanga City, Bataan", "fb_url": "https://facebook.com/batacementtraders", "ig_handle": "@bct_traders", "email": "sales@bct.ph", "notes": "Existing hardware trader — potential competitor or partner. Flagged for manual review.", "draft": "Hi po! We're a Bulacan-based cement & steel supplier expanding to Bataan. Would love to explore supply partnership or bulk pricing.\n\nJoin our Viber community: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Zambales Coastal Builders", "location": "Zambales", "source": "Places API", "project_type": "Building construction", "score": 74, "status": "Pending", "address": "Olongapo City, Zambales", "fb_url": "https://facebook.com/zambalescoastalbuilders", "ig_handle": "@zcb_olongapo", "email": "info@zcbuilders.ph", "notes": "Residential builder in Olongapo. Active since 2019.", "draft": "Kumusta po! Nakita ang inyong residential projects sa Olongapo area. Cement, steel at plumbing supplies available from our Bulacan depot.\n\nFor daily promos & quotes: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Pasig Electrical Contractors Inc.", "location": "NCR (Pasig)", "source": "PCAB", "project_type": "Electrical works", "score": 72, "status": "Approved", "address": "Shaw Boulevard, Pasig City, NCR", "fb_url": "https://facebook.com/pasigelectricalcontractors", "ig_handle": "@pasig_elec_inc", "email": "quotes@pec-inc.ph", "notes": "PCAB electrical category. Commercial fit-out projects in Pasig & Taguig.", "draft": "Hi po! We supply electrical materials (wires, breakers, fittings) at wholesale from Bulacan. Saw your commercial projects sa Pasig area.\n\nJoin our Viber group for price updates: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Tarlac Farm & Home Builders", "location": "Tarlac", "source": "News", "project_type": "Building construction", "score": 70, "status": "Pending", "address": "Moncada, Tarlac", "fb_url": "https://facebook.com/tarlacfarmhome", "ig_handle": "@tarlac_farmhome", "email": "sales@tfhbuilders.ph", "notes": "Mentioned in local news for new agri-tourism resort construction.", "draft": "Hello po! Nabasa namin ang balita tungkol sa inyong bagong resort project. Cement at steel supplies ready kami from Bulacan — competitive bulk pricing.\n\nJoin our Viber community: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Calamba Southbuilders Corp.", "location": "Laguna (expansion)", "source": "Places API", "project_type": "Building construction", "score": 68, "status": "New", "address": "Calamba City, Laguna", "fb_url": "https://facebook.com/southbuilderscorp", "ig_handle": "@southbuilders_ph", "email": "info@sbc-ph.com", "notes": "South Luzon lead — outside current delivery zone. Queued for future depot expansion.", "draft": ""},
    {"company": "Malolos Hardware & Supply", "location": "Bulacan", "source": "PCAB", "project_type": "Hardware retail", "score": 66, "status": "Rejected", "address": "Malolos Public Market, Malolos City, Bulacan", "fb_url": "https://facebook.com/maloloshardware", "ig_handle": "@malolos_hw", "email": "sales@maloloshardware.ph", "notes": "Local hardware store in Malolos — likely a peer or competitor, not a buyer.", "draft": ""},
    {"company": "Angeles City Commercial Interiors", "location": "Pampanga", "source": "Places API", "project_type": "Renovation / fit-out", "score": 64, "status": "Pending", "address": "Angeles City, Pampanga", "fb_url": "https://facebook.com/angelescommercialinteriors", "ig_handle": "@aci_angeles", "email": "hello@acinteriors.ph", "notes": "Commercial interiors firm in Angeles. Plumbing and electrical fit-out work.", "draft": "Hi po! We supply plumbing & electrical materials for commercial fit-outs from our Bulacan depot. Saw your projects sa Angeles area.\n\nDaily deals in our Viber group: [LINK]\nReply STOP kung hindi niyo gusto matanggap."},
    {"company": "Cavite Gateway Developers", "location": "Cavite (expansion)", "source": "News", "project_type": "Condo fit-out", "score": 62, "status": "New", "address": "Imus City, Cavite", "fb_url": "https://facebook.com/cavitegatewaydev", "ig_handle": "@cavite_gateway", "email": "projects@cavitegateway.ph", "notes": "Announced new condo launch in Cavite. Outside Luzon delivery zone for now.", "draft": ""},
]

DRAFT_PROMPT = """You are a sales rep for Merchant Wide, a Philippine hardware supply company (cement, steel, plumbing, electrical) headquartered in Bulacan.

PRODUCTS: cement, steel (rebar), plumbing supplies, electrical supplies.
VALUE PROPS: fast delivery from Bulacan depot, competitive wholesale pricing, bulk discounts, reliable nationwide logistics via Lalamove partners.

PROSPECT DATA:
- Company: {company}
- Location: {location}
- Project type: {project_type}
- Source: {source}
- Enrichment notes: {notes}

TASK: Write ONE short Viber message (max 400 characters) in natural Taglish. It must:
1. Reference something specific about their project or company (from the data above).
2. Pitch only the products relevant to their project type.
3. Mention delivery from our Bulacan depot if they are within Central Luzon.
4. End with ONE clear call-to-action inviting them to join our Viber community for daily stock promos and quotes, e.g. "Join our Viber group para sa mga deals at price drops: [LINK]".
5. Include a brief opt-out line: "Reply STOP kung hindi niyo gusto matanggap."

Tone: respectful, professional but warm — like a trusted supplier, not spam. No exclamation-mark overload. Output ONLY the message text."""

EMAIL_DRAFT_PROMPT = """You are a sales rep for Merchant Wide, a Philippine hardware supply company (cement, steel, plumbing, electrical) headquartered in Bulacan.

PROSPECT DATA:
- Company: {company}
- Location: {location}
- Address: {address}
- Project type: {project_type}
- Enrichment notes: {notes}

TASK: Write a professional business EMAIL (not a chat message) to this prospect. Output in exactly this format:

SUBJECT: <one concise subject line, max 70 chars>
BODY:
<email body, 120-180 words, formal but warm English>

The email must: reference their specific project or company; pitch only products relevant to their project type; mention delivery from the Bulacan depot and wholesale pricing; close with a clear next step (reply for a quote, or join our Viber community). Sign off as "Merchant Wide — Hardware Supply Partner". No spam vibes, no exclamation-mark overload."""


# ---------------------------------------------------------------- database
COLUMNS = [
    ("address", "TEXT DEFAULT ''"), ("fb_url", "TEXT DEFAULT ''"),
    ("ig_handle", "TEXT DEFAULT ''"), ("email", "TEXT DEFAULT ''"),
    ("email_subject", "TEXT DEFAULT ''"), ("email_body", "TEXT DEFAULT ''"),
    ("email_sent_at", "TIMESTAMP"), ("viber_approved_at", "TIMESTAMP"),
    ("matched_products", "TEXT DEFAULT ''"),
]


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    DATA_DIR.mkdir(exist_ok=True)
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL, location TEXT NOT NULL, source TEXT,
            project_type TEXT, score INTEGER DEFAULT 0, status TEXT DEFAULT 'New',
            notes TEXT DEFAULT '', draft TEXT DEFAULT '', edited INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        # migrate older databases: add any missing columns
        existing = {r[1] for r in conn.execute("PRAGMA table_info(leads)")}
        for col, decl in COLUMNS:
            if col not in existing:
                conn.execute(f"ALTER TABLE leads ADD COLUMN {col} {decl}")
        if conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == 0:
            cols = ["company", "location", "source", "project_type", "score", "status", "notes", "draft"] + [c for c, _ in COLUMNS]
            placeholders = ",".join("?" * len(cols))
            for l in SEED_LEADS:
                conn.execute(f"INSERT INTO leads ({','.join(cols)}) VALUES ({placeholders})",
                             tuple(l.get(c, "") for c in cols))


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception as e:
            print(f"[warn] config.json unreadable ({e}); using defaults")
    return cfg


# ---------------------------------------------------------------- config API (settings form)
CONFIG_KEYS = (
    "gemini_api_key", "gemini_model", "smtp_user", "smtp_app_password",
    "from_name", "viber_group_link", "ingest_enabled", "ingest_interval_hours", "ingest_url",
)
MASK = "••••••••"


def mask_key(v):
    """Mask a secret for display: first 4 + dots + last 4 (or all dots if short)."""
    v = (v or "").strip()
    if not v:
        return ""
    if len(v) <= 8:
        return MASK
    return v[:4] + MASK + v[-4:]


def masked_config():
    """Config as safe to display in the browser (secrets masked)."""
    cfg = load_config()
    out = {k: cfg.get(k, "") for k in CONFIG_KEYS}
    out["gemini_api_key"] = mask_key(out["gemini_api_key"])
    out["smtp_app_password"] = mask_key(out["smtp_app_password"])
    out["ingest_enabled"] = bool(out["ingest_enabled"])
    out["ingest_interval_hours"] = int(out["ingest_interval_hours"] or 24)
    return out


def save_config(updates):
    """Merge allowed keys into config.json. Masked placeholder values are ignored
    so re-saving the form never destroys stored secrets."""
    cfg = load_config()
    for k in CONFIG_KEYS:
        if k not in updates:
            continue
        v = updates[k]
        if isinstance(v, str) and MASK in v:
            continue  # unchanged masked placeholder
        cfg[k] = v
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


# ---------------------------------------------------------------- scoring & parsing
def score_lead(l):
    """Apply the 0-100 lead score in place. Returns the lead dict."""
    score = 40
    loc = (l.get("location") or "").lower()
    for k, v in REGION_PRIORITY.items():
        if k in loc:
            score += int(v * 0.3)
            break
    pt = (l.get("project_type") or "").lower()
    for k, prods in PRODUCT_MATCH.items():
        if k in pt:
            score += 15
            l["matched_products"] = ", ".join(prods)
            break
    d = l.get("award_date")
    if d:
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d %b %Y", "%B %d, %Y"):
            try:
                dt = datetime.strptime(d.strip(), fmt)
                if (datetime.now() - dt).days <= 7:
                    score += 20
                break
            except ValueError:
                continue
    l["score"] = min(100, round(score))
    l.setdefault("status", "New")
    return l


def parse_philgeps(html):
    """Resilient regex parse of a PhilGEPS search-results page.
    Expected column order: company, project_type, location, award_date.
    Returns a list of raw lead dicts (scoring happens separately)."""
    leads = []
    row_re = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
    cell_re = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S | re.I)
    for m in row_re.finditer(html):
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip() for c in cell_re.findall(m.group(1))]
        if len(cells) < 4:
            continue
        company, ptype, location, date = cells[0], cells[1], cells[2], cells[3]
        if not company or company.lower().startswith(("reference", "no.", "company name", "procurement")):
            continue
        leads.append({"company": company, "project_type": ptype, "location": location, "award_date": date, "source": "PhilGEPS", "notes": ""})
    return leads


def ingest_leads(leads):
    """Dedup by company+location hash, score any lead missing a score, insert the rest.
    Returns (inserted_ids, skipped_count)."""
    ids, inserted, skipped = [], [], 0
    with db() as conn:
        existing = {(r["company"] + "|" + r["location"]).lower() for r in conn.execute("SELECT company, location FROM leads")}
        cols = ["company", "location", "source", "project_type", "score", "status", "notes", "draft",
                "address", "fb_url", "ig_handle", "email", "matched_products"]
        placeholders = ",".join("?" * len(cols))
        for l in leads:
            company = (l.get("company") or "").strip()
            location = (l.get("location") or "").strip()
            if not company:
                skipped += 1
                continue
            key = (company + "|" + location).lower()
            if key in existing:
                skipped += 1
                continue
            if not l.get("score"):
                score_lead(l)
            vals = [l.get(c, "") for c in cols]
            cur = conn.execute(f"INSERT INTO leads ({','.join(cols)}) VALUES ({placeholders})", vals)
            ids.append(cur.lastrowid)
            existing.add(key)
            inserted.append(l)
    return ids, skipped


def write_ingest_status(**kw):
    """Record the latest ingest run so the dashboard can show proof-of-life."""
    kw["last_run"] = datetime.now().isoformat(timespec="seconds")
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        STATUS_PATH.write_text(json.dumps(kw, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"[ingest] status write failed: {e}")


def read_ingest_status():
    try:
        return json.loads(STATUS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def create_backup():
    """One-click safety net: zip the CRM database, config, and ingest status
    into local/data/backups/backup-<timestamp>.zip. Returns the filename."""
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    out = BACKUP_DIR / f"backup-{ts}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if DB_PATH.exists():
            z.write(DB_PATH, "leads.db")
        if CONFIG_PATH.exists():
            z.write(CONFIG_PATH, "config.json")
        st = read_ingest_status()
        if st:
            z.writestr("ingest_status.json", json.dumps(st, indent=2))
    return out.name


SOURCE_FAILURE_LIMIT = 3      # consecutive failures before the source auto-pauses
SOURCE_COOLDOWN_HOURS = 24    # how long a paused source stays paused


def fetch_and_ingest(cfg):
    """Fetch the configured source page, parse, score, ingest. Returns inserted ids.
    Self-healing: tracks consecutive failures and auto-pauses a broken source for a
    cooldown period instead of hammering it every cycle."""
    url = cfg.get("ingest_url", "")
    if not url:
        print("[ingest] no ingest_url configured")
        return []
    st = read_ingest_status() or {}
    fails = int(st.get("consecutive_failures", 0) or 0)
    if fails >= SOURCE_FAILURE_LIMIT:
        try:
            age_h = (datetime.now() - datetime.fromisoformat(st.get("last_failure_at", ""))).total_seconds() / 3600
            if age_h < SOURCE_COOLDOWN_HOURS:
                print(f"[ingest] source paused after {fails} consecutive failures; auto-retry in {SOURCE_COOLDOWN_HOURS - age_h:.0f}h")
                return []
        except Exception:
            pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MerchantWide-LeadEngine/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8", errors="replace")
        leads = parse_philgeps(html)
        ids, skipped = ingest_leads(leads)
        write_ingest_status(source="PhilGEPS", fetched=len(leads), inserted=len(ids), skipped=skipped,
                            error=None, consecutive_failures=0)
        print(f"[ingest] parsed {len(leads)} rows, inserted {len(ids)}, skipped {skipped} (duplicates or empty)")
        return ids
    except Exception as e:
        write_ingest_status(source="PhilGEPS", error=str(e), consecutive_failures=fails + 1,
                            last_failure_at=datetime.now().isoformat(timespec="seconds"))
        raise


# ---------------------------------------------------------------- gemini (self-healing)
GEMINI_RETRYABLE = (500, 502, 503, 504)
GEMINI_MODEL_FALLBACKS = ("gemini-3.5-flash-lite", "gemini-3-flash-lite", "gemini-2.5-flash")


def _gemini_call(prompt, cfg):
    """Self-healing Gemini call: retries transient errors (5xx/timeout/network) with
    exponential backoff, and falls through a chain of known-good models if the
    configured model is deprecated (404 'no longer available')."""
    key = cfg.get("gemini_api_key", "").strip()
    if not key:
        raise RuntimeError('No Gemini API key configured. Add "gemini_api_key" to config.json (free at aistudio.google.com).')
    models = [cfg.get("gemini_model") or "gemini-3.5-flash-lite"]
    for m in GEMINI_MODEL_FALLBACKS:
        if m not in models:
            models.append(m)
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        # Gemini 3.x models think by default; low budget + output cap keeps drafts complete and fast
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 2048,
                             "thinkingConfig": {"thinkingLevel": "low"}},
    }).encode()
    last_err = None
    for model in models:
        for attempt in range(3):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    data = json.loads(resp.read())
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
            except urllib.error.HTTPError as e:
                err = ""
                try: err = e.read().decode("utf-8", "replace")[:300]
                except Exception: pass
                if e.code == 404 and "no longer" in err.lower():
                    last_err = f"Model '{model}' deprecated: {err[:140]}"
                    print(f"[gemini] {last_err} — falling through to next model")
                    break  # deprecated model → try next fallback
                if e.code in GEMINI_RETRYABLE:
                    last_err = f"HTTP {e.code} from '{model}': {err[:140]}"
                    print(f"[gemini] {last_err} — retrying ({attempt + 1}/3)")
                    time.sleep(2 ** attempt)  # backoff: 1s, 2s, 4s
                    continue
                raise RuntimeError(f"Gemini error (HTTP {e.code}) on '{model}': {err[:220]}")
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last_err = f"{type(e).__name__} from '{model}': {str(e)[:140]}"
                print(f"[gemini] {last_err} — retrying ({attempt + 1}/3)")
                time.sleep(2 ** attempt)
                continue
    raise RuntimeError(f"Gemini self-heal exhausted (tried: {', '.join(models)}). Last error: {last_err}")


def _apply_viber_link(text, cfg):
    """Swap the [LINK] placeholder in AI drafts for the configured Viber group link."""
    link = (cfg.get("viber_group_link") or "").strip()
    return text.replace("[LINK]", link) if link else text


def draft_with_gemini(lead, cfg):
    return _apply_viber_link(_gemini_call(DRAFT_PROMPT.format(**{k: lead.get(k, "") for k in ("company", "location", "project_type", "source", "notes")}), cfg), cfg)


def draft_email_with_gemini(lead, cfg):
    raw = _apply_viber_link(_gemini_call(EMAIL_DRAFT_PROMPT.format(**{k: lead.get(k, "") for k in ("company", "location", "address", "project_type", "notes")}), cfg), cfg)
    # Robust parse: model usually emits "SUBJECT: ... BODY: ..." but sometimes deviates.
    upper = raw.upper()
    bidx = upper.find("BODY:")
    if bidx != -1:
        sidx = upper.find("SUBJECT:")
        subject = raw[sidx + 8:bidx].strip() if sidx != -1 else ""
        body = raw[bidx + 5:].strip()
    else:
        lines = raw.splitlines()
        first = lines[0].strip() if lines else ""
        if first.upper().startswith("SUBJECT"):
            subject = first.split(":", 1)[1].strip()[:70] if ":" in first else first[:70]
        else:
            subject = first[:70]
        body = "\n".join(lines[1:]).strip() or raw
    if not subject:
        subject = f"Supply inquiry — {lead.get('company', '')}".strip()[:70]
    if not body:
        body = raw
    return subject, body


# ---------------------------------------------------------------- email sending (SMTP)
def send_email(to_addr, subject, body, cfg):
    user = cfg.get("smtp_user", "").strip()
    pw = cfg.get("smtp_app_password", "").strip()
    if not user or not pw:
        raise RuntimeError('Gmail sending not configured. Add "smtp_user" and "smtp_app_password" to config.json (app password from myaccount.google.com/apppasswords).')
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject or "(no subject)"
    msg["From"] = f'{cfg.get("from_name", "Merchant Wide")} <{user}>'
    msg["To"] = to_addr
    recipients = [a.strip() for a in to_addr.split(",") if a.strip()]
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(user, pw)
        s.sendmail(user, recipients, msg.as_string())


# ---------------------------------------------------------------- http handler
class Handler(SimpleHTTPRequestHandler):
    def _json(self, obj, code=200):
        payload = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        if self.path == "/api/leads":
            with db() as conn:
                rows = [dict(r) for r in conn.execute("SELECT * FROM leads ORDER BY score DESC, id ASC")]
            return self._json({"leads": rows})
        if self.path == "/api/health":
            cfg = load_config()
            return self._json({
                "ok": True,
                "gemini_configured": bool(cfg.get("gemini_api_key", "").strip()),
                "smtp_configured": bool(cfg.get("smtp_user", "").strip() and cfg.get("smtp_app_password", "").strip()),
                "viber_link_set": bool(cfg.get("viber_group_link", "").strip()),
                "ingest": read_ingest_status(),
            })
        if self.path == "/api/config":
            return self._json(masked_config())
        return super().do_GET()

    def do_PATCH(self):
        parts = self.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "leads":
            lead_id, patch = int(parts[2]), self._body()
            fields, values = [], []
            for col in ("status", "draft", "edited"):
                if col in patch:
                    fields.append(f"{col}=?")
                    values.append(patch[col])
            if patch.get("status") == "Approved":
                # stamp approval time so the dashboard can count "Approved & queued today"
                fields.append("viber_approved_at=CURRENT_TIMESTAMP")
            if not fields:
                return self._json({"error": "nothing to update"}, 400)
            fields.append("updated_at=CURRENT_TIMESTAMP")
            with db() as conn:
                cur = conn.execute(f"UPDATE leads SET {', '.join(fields)} WHERE id=?", (*values, lead_id))
                if cur.rowcount == 0:
                    return self._json({"error": "lead not found"}, 404)
            return self._json({"ok": True})
        return self._json({"error": "unknown route"}, 404)

    def do_POST(self):
        # One-click backup of the CRM database + config
        if self.path == "/api/backup":
            name = create_backup()
            return self._json({"ok": True, "file": name, "dir": "local/data/backups/"})

        # Settings form: save API keys / preferences
        if self.path == "/api/config":
            body = self._body()
            if not isinstance(body, dict):
                return self._json({"error": "body must be a JSON object"}, 400)
            updates = {}
            for k in CONFIG_KEYS:
                if k in body:
                    updates[k] = body[k]
            if not updates:
                return self._json({"error": "no known settings keys in body"}, 400)
            save_config(updates)
            return self._json({"ok": True, "config": masked_config()})

        # Settings form: test a service with the (unsaved) values in the form
        if self.path == "/api/config/test":
            body = self._body()
            service = str(body.get("service", ""))
            cfg = load_config()
            for k in CONFIG_KEYS:
                if k in body and isinstance(body[k], str) and MASK not in body[k]:
                    cfg[k] = body[k]
            try:
                if service == "gemini":
                    _gemini_call('Reply with the single word: OK', cfg)
                    return self._json({"ok": True, "service": "gemini",
                                       "message": "Gemini key works — AI drafting is ready."})
                if service == "smtp":
                    user = cfg.get("smtp_user", "").strip()
                    pw = cfg.get("smtp_app_password", "").strip()
                    if not user or not pw:
                        raise RuntimeError("Add your Gmail address and app password first, then test again.")
                    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
                        s.login(user, pw)
                    return self._json({"ok": True, "service": "smtp",
                                       "message": "Gmail login works — you can send emails."})
                return self._json({"error": f"unknown service '{service}' (try 'gemini' or 'smtp')"}, 400)
            except Exception as e:
                return self._json({"ok": False, "service": service, "message": str(e)})

        # Batch ingestion endpoint — contract for future n8n pipelines
        if self.path == "/api/ingest":
            body = self._body()
            leads = body.get("leads")
            if not isinstance(leads, list) or not leads:
                return self._json({"error": "body must contain a non-empty 'leads' array"}, 400)
            ids, skipped = ingest_leads(leads[:500])
            return self._json({"ok": True, "inserted": len(ids), "skipped": skipped, "inserted_ids": ids})

        parts = self.path.strip("/").split("/")
        if len(parts) < 3 or parts[0] != "api" or parts[1] != "leads":
            return self._json({"error": "unknown route"}, 404)
        lead_id, action = int(parts[2]), (parts[3] if len(parts) > 3 else "draft")
        body = self._body()
        cfg = load_config()
        with db() as conn:
            row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        if not row:
            return self._json({"error": "lead not found"}, 404)
        lead = dict(row)

        try:
            if action == "draft":
                text = draft_with_gemini(lead, cfg)
                with db() as conn:
                    conn.execute("UPDATE leads SET draft=?, edited=0, updated_at=CURRENT_TIMESTAMP WHERE id=?", (text, lead_id))
                return self._json({"ok": True, "draft": text})

            if action == "email-draft":
                subject, body_text = draft_email_with_gemini(lead, cfg)
                with db() as conn:
                    conn.execute("UPDATE leads SET email_subject=?, email_body=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (subject, body_text, lead_id))
                return self._json({"ok": True, "email_subject": subject, "email_body": body_text})

            if action == "email-send":
                subject = body.get("subject", lead.get("email_subject", ""))
                body_text = body.get("body", lead.get("email_body", ""))
                to_addr = (body.get("to") or lead.get("email") or "").strip()
                if not to_addr:
                    return self._json({"error": "No recipient email address — add one in the drawer."}, 400)
                with db() as conn:
                    conn.execute("UPDATE leads SET email_subject=?, email_body=?, email=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (subject, body_text, to_addr, lead_id))
                send_email(to_addr, subject, body_text, cfg)
                with db() as conn:
                    conn.execute("UPDATE leads SET email_sent_at=CURRENT_TIMESTAMP WHERE id=?", (lead_id,))
                return self._json({"ok": True, "sent_to": to_addr})

            return self._json({"error": f"unknown action '{action}'"}, 404)
        except Exception as e:
            return self._json({"error": str(e)}, 502)

    def log_message(self, fmt, *args):
        pass  # quiet


# ---------------------------------------------------------------- main
def main():
    init_db()
    cfg = load_config()

    # One-shot ingestion mode: python server.py --ingest
    if "--ingest" in sys.argv:
        ids = fetch_and_ingest(cfg)
        print(f"[ingest] done — {len(ids)} new lead(s) added")
        return

    port = int(cfg.get("port", 8080))
    handler = partial(Handler, directory=str(PUBLIC_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"Merchant Wide Lead Engine running at http://localhost:{port}")
    print(f"  Database: {DB_PATH}")
    print(f"  Gemini drafting: {'configured' if cfg.get('gemini_api_key') else 'NOT configured (edit config.json)'}")
    print(f"  Gmail sending:   {'configured' if cfg.get('smtp_user') and cfg.get('smtp_app_password') else 'NOT configured (edit config.json)'}")
    if cfg.get("ingest_enabled"):
        interval = float(cfg.get("ingest_interval_hours", 24))
        print(f"  Auto-ingest:     every {interval:g}h from {cfg.get('ingest_url', '?')[:60]}…")

        def ingest_loop():
            while True:
                time.sleep(interval * 3600)
                try:
                    fetch_and_ingest(cfg)
                except Exception as e:
                    print(f"[ingest] error: {e}")
        threading.Thread(target=ingest_loop, daemon=True).start()
    else:
        print("  Auto-ingest:     disabled (ingest_enabled=false in config.json)")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()