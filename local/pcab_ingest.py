#!/usr/bin/env python3
"""
PCAB licensee bulk downloader + local filter + ingest into the Lead Engine.

The PCAB verify site (pcabgovph.com) exposes a phpGrid/jqGrid JSON endpoint.
Server-side text filters are broken, so we bulk-download the entire license
base (18k+ rows, 37 pages) and filter locally by name keywords and region.

Usage:
    python pcab_ingest.py                  # full download + filter + ingest
    python pcab_ingest.py --dry-run        # fetch + filter, no POST
    python pcab_ingest.py --pages 3        # limit pages (testing)
    python pcab_ingest.py --limit 200      # cap leads POSTed
    python pcab_ingest.py --url http://127.0.0.1:8080/api/ingest

Stdlib only. ~1 req/sec between pages to stay polite.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.cookiejar import CookieJar

BASE = "https://pcabgovph.com"
VERIFY_PAGE = BASE + "/verify/index.php"
DATA_API = BASE + "/phpGrid/data.php"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Referer": VERIFY_PAGE,
    "X-Requested-With": "XMLHttpRequest",
}

# Trade-relevance keywords (any match => relevant to Merchant Wide's products)
NAME_KEYWORDS = [
    "ELECTRICAL", "PLUMBING", "ROAD", "CEMENT", "STEEL", "SUPPLY", "SUPPLIES",
    "TRADING", "CONSTRUCTION", "BUILDERS", "INFRASTRUCTURE", "CIVIL", "ENGINEERING",
]
# Luzon region keywords (name-embedded only; PCAB has no location column)
REGION_KEYWORDS = [
    "BULACAN", "PAMPANGA", "TARLAC", "BATAAN", "ZAMBALES", "NUEVA ECIJA",
    "NCR", "MANILA", "PASIG", "MAKATI", "QUEZON", "ORIGAS", "LAGUNA", "CAVITE",
    "BAGUIO", "DAGUPAN", "ANGELES", "SAN FERNANDO", "MALABON", "CALOOCAN",
]
TRADE_MAP = [
    ("ELECTRICAL", "Electrical works"),
    ("PLUMBING", "Plumbing"),
    ("ROAD", "Road & Infrastructure"),
    ("INFRASTRUCTURE", "Road & Infrastructure"),
    ("CEMENT", "Building construction"),
    ("STEEL", "Structural / rebar"),
]


def make_opener():
    cj = CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj)), cj


def warm_session(opener):
    req = urllib.request.Request(VERIFY_PAGE, headers=HEADERS)
    with opener.open(req, timeout=30) as r:
        return r.status


def fetch_page(opener, page, rows=500):
    params = {
        "dt": "json", "gn": "Licenses", "page": str(page), "rows": str(rows),
        "sidx": "id", "sord": "asc", "_search": "false",
        "nd": str(int(time.time() * 1000) + page),
    }
    url = DATA_API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    with opener.open(req, timeout=60) as r:
        body = r.read().decode("utf-8", errors="replace")
    if not body.startswith("{"):
        raise RuntimeError(f"page {page} returned non-JSON ({len(body)} bytes): {body[:120]}")
    return json.loads(body)


def parse_row(cell):
    # cell = [id, CompanyName, LicenseNum, AMO, Category, ValidTo, RegForGov]
    if len(cell) < 7:
        return {"license_num": "", "company": "", "amo": "", "category": "", "valid_to": "", "gov_infra": False}
    return {
        "license_num": cell[2],
        "company": cell[1].strip(),
        "amo": cell[3].strip(),
        "category": cell[4].strip(),
        "valid_to": cell[5].strip(),
        "gov_infra": cell[6].strip() == "1",
    }


def region_of(company):
    up = company.upper()
    for kw in REGION_KEYWORDS:
        if kw in up:
            return kw.title()
    return ""


def trade_of(company):
    up = company.upper()
    for kw, trade in TRADE_MAP:
        if kw in up:
            return trade
    return "Building construction"


def relevant(row):
    up = row["company"].upper()
    if not any(kw in up for kw in NAME_KEYWORDS):
        return False
    # drop expired licenses
    vt = row["valid_to"]
    if vt:
        try:
            if datetime.strptime(vt, "%Y-%m-%d") < datetime.now():
                return False
        except ValueError:
            pass
    return True


def to_lead(row):
    return {
        "company": row["company"],
        "location": region_of(row["company"]),
        "source": "PCAB",
        "project_type": trade_of(row["company"]),
        "notes": (f"PCAB license {row['license_num']}, category {row['category']}, "
                  f"valid until {row['valid_to']}, gov-infra registered: "
                  f"{'yes' if row['gov_infra'] else 'no'}."),
        "address": "",
    }


def post_batch(url, leads):
    body = json.dumps({"leads": leads[:500]}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.read().decode()[:200]}"}


def main():
    ap = argparse.ArgumentParser(description="PCAB licensee ingest")
    ap.add_argument("--dry-run", action="store_true", help="fetch + filter, no POST")
    ap.add_argument("--pages", type=int, default=0, help="limit page count (0 = all)")
    ap.add_argument("--limit", type=int, default=0, help="cap leads posted (0 = all)")
    ap.add_argument("--url", default="http://127.0.0.1:8080/api/ingest", help="ingest endpoint")
    ap.add_argument("--pause", type=float, default=0.6, help="seconds between pages")
    args = ap.parse_args()

    opener, _ = make_opener()
    print(f"[pcab] warming session…")
    warm_session(opener)

    all_rows, seen = [], set()
    page = 1
    while True:
        data = fetch_page(opener, page)
        rows = data.get("rows", [])
        total = data.get("records") or data.get("total") or 0
        for row in rows:
            r = parse_row(row.get("cell", []))
            if r["license_num"] and r["license_num"] not in seen:
                seen.add(r["license_num"])
                all_rows.append(r)
        print(f"[pcab] page {page}: {len(rows)} rows (total base: {total}, unique so far: {len(all_rows)})")
        last_page = int((total + 499) // 500) if total else page
        if len(rows) < 500 or (args.pages and page >= args.pages):
            break
        page += 1
        time.sleep(args.pause)

    qual = [r for r in all_rows if relevant(r)]
    print(f"[pcab] downloaded {len(all_rows)} unique licenses; {len(qual)} relevant after local filtering")

    leads = [to_lead(r) for r in qual]
    if args.limit:
        leads = leads[:args.limit]

    # preview
    print("\n[pcab] sample qualified leads:")
    for l in leads[:8]:
        print(f"   {l['company'][:50]:50} | {l['location'] or '(region unknown)':20} | {l['project_type']}")

    if args.dry_run:
        print("\n[pcab] --dry-run: not posting. Add POST by removing the flag.")
        return

    inserted_total, skipped_total = 0, 0
    for i in range(0, len(leads), 500):
        chunk = leads[i:i + 500]
        res = post_batch(args.url, chunk)
        if "error" in res:
            print(f"[pcab] batch {i // 500 + 1}: ERROR {res['error']}")
        else:
            inserted_total += res.get("inserted", 0)
            skipped_total += res.get("skipped", 0)
            print(f"[pcab] batch {i // 500 + 1}: inserted {res.get('inserted', 0)}, skipped {res.get('skipped', 0)}")
        time.sleep(0.5)

    print(f"\n[pcab] DONE — posted {len(leads)} qualified leads; server inserted {inserted_total}, skipped {skipped_total} (duplicates).")


if __name__ == "__main__":
    main()