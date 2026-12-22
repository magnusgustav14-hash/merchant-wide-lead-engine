# Free & Public API Research — Merchant Wide Lead Engine

**Verified via live GitHub Search API scrape on Dec 20, 2026** (6 queries via shell + curl; raw JSON responses archived in `gh_results/`). Star counts and push dates are as-of that scrape.

---

## Query results (what actually exists on GitHub)

### 1. "philgeps" — 78 repos, none dominant

| Repo | Stars | Last push | Verdict |
|---|---|---|---|
| [xmpuspus/ph-civic-data-mcp](https://github.com/xmpuspus/ph-civic-data-mcp) | 4 | 2026-12-18 | **Active.** PH civic data as MCP tools (PSA OpenSTAT catalog, hazards, weather…). Could plug into Bionic directly |
| [Cris032293/Philgeps-RSS](https://github.com/Cris032293/Philgeps-RSS) | 0 | 2025-09 | **RSS feed for PhilGEPS** — polling RSS beats scraping HTML; low-fragility ingestion source |
| [csiiiv/philgeps-awards-dashboard](https://github.com/csiiiv/philgeps-awards-dashboard) | 1 | 2025-12 | Procurement transparency dashboard; ideas source |
| [deyosa/philgeps-ml-project](https://github.com/deyosa/philgeps-ml-project) | 1 | 2026-11 | ML risk score for which biddings end without contract — interesting for our scoring model |
| [CoreProc/procurement-web](https://github.com/CoreProc/procurement-web) | 5 | 2014 | Marked INACTIVE; dead |
| dale0333/philgeps-search | 0 | 2026-12-17 | Chrome extension for filtering open opportunities |

**Takeaway:** no maintained, starred PhilGEPS scraper exists → our own scraper is justified, and **Philgeps-RSS is worth trying as a lower-fragility ingestion source**.

### 2. "viber bot" — 483 repos; official libraries exist

| Repo | Stars | Last push | Verdict |
|---|---|---|---|
| [Yoctol/bottender](https://github.com/Yoctol/bottender) | 4,281 | 2024-04 | Multi-platform chatbot framework (Viber included) |
| [Viber/viber-bot-python](https://github.com/Viber/viber-bot-python) | 185 | 2024-03 | **Official Viber org Python library** |
| [Viber/viber-bot-node](https://github.com/Viber/viber-bot-node) | 109 | 2023-03 | Official Node library |
| [Viber/build-a-bot-with-zero-coding](https://github.com/Viber/build-a-bot-with-zero-coding) | 486 | 2022-03 | Google-Sheets-based Viber survey bot, no backend |
| Bogdaan/viber-bot-php | 238 | 2022-01 | PHP bot interface |

**Takeaway:** official Viber bot SDKs exist (python/node). They require a Viber public account + webhook server — that's the **scale-up path** when manual DM sending isn't enough. Until then, DM + invite link remains safest (no bot = no ban risk).

### 3. "philippines lead generation" — 3 repos, all junk

Landing pages and VA profiles. **No existing PH lead-gen tooling exists** — strong validation that we're building something genuinely new for this market.

### 4. "google places scraper" — 284 repos; working options available

| Repo | Stars | Last push | Verdict |
|---|---|---|---|
| [patxijuaristi/google_maps_scraper](https://github.com/patxijuaristi/google_maps_scraper) | 118 | 2025-02 | Most-starred; scrape Places data |
| [lyyka/google-maps-businesses-scraper](https://github.com/lyyka/google-maps-businesses-scraper) | 69 | 2022-12 | Selenium-based |
| [christivn/mapScraper](https://github.com/christivn/mapScraper) | 30 | 2026-11-03 | **Active.** Headless Python scraper for Places data |
| [FujiwaraChoki/LeadGen](https://github.com/FujiwaraChoki/LeadGen) | 36 | 2023-11 | Maps scraper + contact scraping pipeline in Go |

**Takeaway:** Places scraping without the official API is feasible (headless browser), but ToS-gray and fragile. Official API with its $200/mo free credit remains the clean primary; scrapers are the zero-cost fallback.

### 5. "dpwh scraper" — 3 repos; someone's already doing it

| Repo | Stars | Last push | Verdict |
|---|---|---|---|
| [csiiiv/dpwh-transparency-data-api-scraper](https://github.com/csiiiv/dpwh-transparency-data-api-scraper) | 9 | 2025-12 | Scraped DPWH transparency server |
| [morph07/dpwh-scraper](https://github.com/morph07/dpwh-scraper) | 0 | 2025-09 | Scrapes all 18 DPWH regions + monitors for changes |

**Takeaway:** DPWH region data is scrapable and someone monitors it for changes — borrow the change-detection pattern (only process new/changed awards).

### 6. "free public apis" — 2,461 repos; two master indexes confirmed

| Repo | Stars | Verdict |
|---|---|---|
| [public-apis/public-apis](https://github.com/public-apis/public-apis) | **505,568** | The canonical free-API index. Browse when new needs arise |
| [public-api-lists/public-api-lists](https://github.com/public-api-lists/public-api-lists) | 16,632 | Curated, searchable, **and offers a free JSON API** — can be queried programmatically |

---

## Updated adoption recommendations

1. **Own PhilGEPS scraper** (justified — nothing maintained exists) + **try Philgeps-RSS** as a lower-fragility fallback ingestion source.
2. **DPWH scraper** borrowing morph07's change-detection pattern: only process awards that are new or changed since last run.
3. **Places scraping as zero-cost fallback**, official API ($200/mo credit) as clean primary.
4. **Overpass + Nominatim** (keyless) for hardware-store discovery and geocoding — still the best free gap-filler.
5. **Clearbit → Google favicon** for automatic logo population.
6. **Viber DM + invite link** for outreach (primary); official `viber-bot-python` SDK is the documented scale-up path when volume demands it.
7. **Email via Gmail SMTP app password** (built). No Telegram — PH users read it as a scam signal.
8. **public-api-lists free JSON API** for future API discovery without manual browsing.

## Raw data archive

`gh_results/*.json` — full unedited GitHub Search API responses for all six queries (Dec 20, 2026).