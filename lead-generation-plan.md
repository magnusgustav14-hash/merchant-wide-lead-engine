# Merchant Wide — Hardware Supply Lead Generation Automation (n8n)

**Company:** Merchant Wide · Cement, steel, plumbing & electrical supplies · Depot: Bulacan · Target market: hardware stores and active construction projects across Luzon.

**Goal:** 100–1,000 qualified leads/day nationwide (Luzon focus), funneled into a Viber community where the owner can broadcast and follow up — with AI-personalized first-touch messages powered by his own AI subscription.

---

## 1. The Big Picture

```
[Ingestion] → [Dedup + Enrichment] → [Scoring & Prioritization] → [CRM Store]
                                                                        ↓
                                              [AI Personalized Message Drafts]
                                                                        ↓
                                              [Human Approval Queue (optional)]
                                                                        ↓
                                              [Viber DM w/ Community Invite Link]
                                                                        ↓
                                              [Follow-up Sequences + Analytics]
```

The core insight: **you don't need 1,000 cold leads to close 2 deals.** You need a funnel where the top of the funnel is cheap and automated, and the bottom (personalized outreach) is high-quality. At realistic B2B conversion rates (~1–3% from qualified lead → deal), 100 well-qualified leads/day is plenty for 1–2 closings/day.

---

## 2. Lead Sources (ranked by quality & automation-friendliness)

### Tier A — High-intent, public, automatable
| Source | What it gives you | How to ingest in n8n |
|---|---|---|
| **PhilGEPS** (philgeps.gov.ph) | Daily government construction tender awards & notices — contractors who just won projects need materials NOW | HTTP Request node scraping the public listings; filter by Luzon regions |
| **DPWH project awards** | Awarded infrastructure projects + winning contractor names | Scrape DPWH website / press releases |
| **PCAB licensees directory** | ~10k+ accredited contractors, categorized (building, roads, electrical, plumbing) and by region | Scrape the public licensee list; refresh weekly |
| **Google Places API** | Hardware stores, construction firms, real estate developers per city/municipality | Google Maps Places API (paid but cheap: ~$200 free credit/month covers a lot) |

### Tier B — Medium intent, semi-automated
| Source | Notes |
|---|---|
| **LGU building permits** | Major cities (Quezon City, Makati, Cebu is Visayas but relevant if expanding) publish permit data; high-value signal = new construction starting |
| **Real estate project launches** | New subdivisions/condos = sustained material demand. Scrape developer announcements + news |
| **Facebook groups/pages** | Construction & hardware communities in PH are huge. Semi-manual: n8n monitors, human engages |
| **Business directories** (Yellow Pages PH, Kompass) | Bulk contact data; lower quality but fills volume gaps |

### Tier C — Volume fillers
- News scraping ("new mall/condo/hospital construction in [province]") via Google News RSS → extract company names.
- LinkedIn (ToS risk — use carefully or skip).

**Realistic daily yield:** PhilGEPS + PCAB + Places API alone can produce 200–500 unique, qualified leads/day across Luzon without any scraping fragility. Tier B/C push toward the 1,000 ceiling.

### 2.1 Source strategy (added Dec 22, 2026)

**The two kinds of leads — and why the mix matters:**

| Type | What it is | Where it comes from | Realistic yield |
|---|---|---|---|
| **Project-triggered (hot, scarce)** | Companies that *just won* a project and need materials now | PhilGEPS awards, news, LGU portals | **10–30/day** across Luzon after construction-relevant filtering |
| **Recurring buyers (volume engine, abundant)** | Licensed contractors + hardware stores who buy cement/steel/plumbing/electrical *continuously*, project or not | PCAB directory, Google Places | **100–1,000/day** by rotating daily sweeps |

PhilGEPS awards alone cannot hit 100/day — that's a hard ceiling. The volume target is met by recurring buyers; project-triggered leads are the HIGH-score hot subset surfaced on the dashboard.

**Wiring status (as of Dec 22, 2026):** only PhilGEPS awards are live. The rest are planned:

| Priority | Source | Why | Effort |
|---|---|---|---|
| 1 | **PCAB licensees** | Biggest volume unlock; fully public; no scraping fragility; categorized by trade + region | Scrape public list, refresh weekly, sweep fresh batch daily |
| 2 | **Google Places API** | Thousands of firms/hardware stores per city; $200/mo free credit covers Luzon | Official API, key + billing setup |
| 3 | **PhilGEPS *upcoming* bids** | Pre-award leads — quote before the winner is picked | Same scraper, different listing page |
| 4 | **LGU procurement portals** | Small city projects (Malolos, San Fernando…) often bypass PhilGEPS | Per-city scrapers |
| 5 | **DPWH regional data** | Someone already scrapes all 18 regions (morph07/dpwh-scraper) — borrow change-detection pattern | Scrape + diff |
| 6 | **Google News RSS keyword sweeps** | "road construction [province]", "condo launch [city]" — few/day but high intent | RSS poll |
| 7 | **PhilGEPS RSS fallback** | Lower-fragility than HTML scraping (Cris032293/Philgeps-RSS) | RSS poll |
| 8 | **SEC registered corporations** | No contacts, but verifies leads found elsewhere | On-demand lookup |

### 2.2 PCAB probe results (verified live, Dec 23, 2026)

**URL:** `pcabgovph.com/verify/` (mirror: `pcab.construction.gov.ph/verify/`). The old `pcab.org.ph` / `pcab.dti.gov.ph` domains are dead.

**Data API:** `https://pcabgovph.com/phpGrid/data.php?dt=json&gn=Licenses` — a phpGrid/jqGrid JSON endpoint.

**Required to get data (learned the hard way):**
1. Fetch `verify/index.php` first with a cookie jar (sets `PHPSESSID`)
2. Send `Referer: https://pcabgovph.com/verify/index.php` and `X-Requested-With: XMLHttpRequest`
3. Full param set: `page`, `rows` (max 500), `sidx=id`, `sord=asc`, `_search=false`, unique `nd` cache-buster

**Fields:** CompanyName, LicenseNum, AMO (owner), Category (AAA–E capacity tier), ValidTo (expiry), Reg-for-Gov-Infra (1/0). **No address/location column** — region must come from name heuristics or later Places enrichment.

**Verified:** 18,219 active licenses. `rows=500` works → **37 pages, ~1 min full download.** Pages paginate correctly (verified ids contiguous across pages).

**Quirk:** server-side text filters (`filters` with `cn`/`bw` on CompanyName) are broken — they return a constant 374-record set regardless of term. Date/numeric filters work. **Solution: bulk-download everything and filter locally** (name keywords: ELECTRICAL / PLUMBING / ROAD / CEMENT / STEEL / SUPPLY / TRADING; region keywords: BULACAN / PAMPANGA / TARLAC / etc.; plus Category tier + ValidTo recency).

**Recommended Phase 2A scraper design:** weekly cron → warm session → 37 sequential page fetches (1 req/sec) → parse `rows[].cell` → dedup by LicenseNum → upsert into SQLite → local filter/score/enrich. One-time base refresh, not a daily scrape.

**The real bottleneck is triage, not discovery.** A salesman can review ~50–100 leads/day. The system's job at 1,000/day intake:

1. Ingest 1,000+/day from all sources
2. Score + dedup + gate at ≥60
3. **Auto-surface only ~30–60 HIGH/MEDIUM leads/day** on the dashboard
4. Keep the rest as a searchable backlog

The scoring engine (base 40 + proximity ≤30 + product match 15 + recency 20, gate ≥60) already implements this. **Rule: don't add new sources until the current five are wired and running.**

---

## 3. Enrichment & Scoring (the part that makes it worth showing)

For each raw lead, n8n runs an enrichment chain:

1. **Dedup** — hash company name + location; skip if already in CRM or contacted in last N days.
2. **Web search** (via AI node with web search tool, or SerpAPI/Tavily) — find the company's website/Facebook page and recent activity.
3. **Extract public signals:**
   - Recent projects they're working on (from their FB/website/news)
   - Company size, years in operation
   - Location relative to his depots/branches
4. **Score 0–100** based on:
   - Recency of activity (won a tender this week = hot 🔥)
   - Project type match with his catalog (e.g., road works → cement/aggregates; condo fit-out → plumbing/electrical)
   - Geographic proximity to his supply depots
   - Contactability (has phone/email/FB?)

Only leads scoring above a threshold enter the outreach queue. This is how you keep quality high at 1,000/day volume.

---

## 4. AI-Personalized Messaging (his own subscription)

**Recommended model: Google Gemini Flash (e.g., gemini-2.0-flash / latest flash tier).**
Why: it's the cheapest frontier-class model (~$0.10–0.60 per million tokens), handles Taglish and Filipino context well, has built-in web search grounding for enrichment, and n8n has a native Google Gemini node. At 500 personalized messages/day this costs roughly **$1–3/month** — negligible.

Fallback options: OpenAI `gpt-4o-mini` (similar cost, slightly weaker Taglish) or Claude Haiku (best prose quality, pricier). Start with Gemini Flash; swap later if message quality disappoints.

Product-line matching logic (cement / steel / plumbing / electrical):
- Road & infrastructure works → cement, aggregates
- Building/condo structural work → steel (rebar)
- Fit-out & renovation → plumbing + electrical
- Message templates keyed to project type found in enrichment data.

n8n's **AI Agent node** with his API key:

- **Input:** lead name, company, public data found in enrichment, his product catalog + value props.
- **Output:** a short, natural Taglish message that references something specific about them ("Saw your team won the DPWH road project in Nueva Ecija — we can supply ready-mix concrete delivered to site within 48 hrs…").
- **Tone rules baked into the prompt:** respectful, no spam vibes, one clear CTA (join Viber community / reply for a quote).

**Critical safeguard:** every message goes through an **approval queue first** (Google Sheets or Telegram bot where he taps ✅/✏️/❌). After 2–3 weeks of him approving ~90% as-is, he can flip to auto-send. This protects his reputation and keeps him in the loop — and it's a great demo moment: "watch AI draft this, you approve, it sends."

---

## 5. Viber Strategy (the honest part)

> **Decision (Dec 23, 2026):** ALL Viber *API* integrations — briefing bot, auto group-invites, failure alerts — are deferred to **Phase 3**. Viber remains the funnel: outreach stays manual DM + the "Copy briefing to Viber" button through Phases 1–2. Rationale: Viber Business Messages requires manual account approval with weeks of lead time; removing it from Phase 2 keeps that phase focused on sources + orchestration.

Viber is popular in PH but has constraints:

- **Bots can't mass-add people to groups/communities.** So the flow is: personalized DM → message contains a **community invite link** → they join themselves.
- **Viber Business Messages API** (official, paid) allows sending messages at scale with buttons and links — this is the right tool once volume justifies it (~₱ per-message pricing). Start with manual/personal Viber for the first phase; migrate to Business API when he's closing consistently.
- **The community itself becomes his asset:** a "Hardware Supply Deals Luzon" community where he posts daily stock promos, price drops, and availability. Leads who join stay engaged — this is the retention layer most lead-gen setups miss.

**Message flow per lead:**
1. Personalized DM (AI-drafted, human-approved) with invite link.
2. If no response in 3 days → one follow-up variant ("Just checking if you saw my message…").
3. On join → welcome message + pinned promo post.

---

## 6. n8n Workflow Architecture

| # | Workflow | Trigger | Purpose |
|---|---|---|---|
| W1 | `ingest-philgeps` | Cron (hourly) | Scrape new tender awards → CRM |
| W2 | `ingest-pcab` | Cron (weekly) | Refresh contractor directory |
| W3 | `ingest-places` | Cron (daily, rotating regions) | Google Places sweep per city |
| W4 | `enrich-score-dedup` | On new CRM record | Enrichment chain + scoring |
| W5 | `draft-messages` | On qualified lead | AI message generation → approval queue |
| W6 | `send-viber` | Approval confirmed | Send DM via Viber (manual phase) / Business API (phase 2) |
| W7 | `follow-ups` | Cron | Check non-responders, send follow-up once |
| W8 | `analytics-daily` | Cron (end of day) | Report: leads in, qualified, sent, joined community, replies → Google Sheet/dashboard |

**Storage:** Start with **Google Sheets** (zero cost, he can see everything). Graduate to **Airtable or Supabase** when dedup logic and volume outgrow sheets.

---

## 7. Compliance & Anti-Spam Notes (important for PH)

- **Data Privacy Act of 2012:** all sources are public business data; include opt-out line in messages ("Reply STOP to unsubscribe"). Keep a suppression list in the CRM.
- **Viber anti-spam:** never mass-add; DM + link only. Rate-limit sends (e.g., max 50–100/day initially, ramp up). Personalized messages with real references are what keep accounts healthy.
- **Scraping etiquette:** cache results, respect robots.txt where feasible, don't hammer PhilGEPS — hourly polling is plenty since they post during business hours.

---

## 8. Phased Rollout

### Phase 1 (Weeks 1–2): MVP — prove the funnel
- W1 (PhilGEPS) + W3 (Places API for top 10 Luzon cities) → Google Sheets CRM
- Manual enrichment spot-checks; simple scoring rule (recency + location)
- AI drafts messages → he approves each in a sheet → sends manually from his phone Viber
- **Target: 50–100 leads/day, first community invite link live**

### Phase 2 (Weeks 3–6): Automate & scale sources
- Add PCAB + DPWH ingestion; full enrichment chain automated
- Approval queue via Telegram bot (tap to approve)
- Rate-limited semi-auto sending; follow-up workflow
- **Target: 300–500 leads/day**

### Phase 3 (Months 2–3): Optimize & monetize the community
- Viber Business Messages API migration
- A/B test message variants; track reply/join/close rates per source
- LGU permit + real estate launch sources for volume ceiling
- **Target: 1,000 leads/day, measurable cost-per-close**

---

## 9. Decisions Made (as of Dec 2026)

1. **AI model:** Gemini Flash recommended (cheapest frontier-class, good Taglish, native n8n node). He doesn't have a subscription yet — recommend he create a Google AI Studio account (free tier available) and add the API key to n8n.
2. **Depot:** one branch in **Bulacan**. Geographic scoring: Central Luzon first (Bulacan, Pampanga, Nueva Ecija, Tarlac, Bataan, Zambales), then NCR, then rest of Luzon as he expands. Bulacan is a construction hotspot — good starting market.
3. **Product line:** cement, steel, plumbing, electrical → project-type matching logic in §4.
4. **Viber:** he has a business profile (used for Lalamove rider coordination), but that's not the same as paid Viber Business Messages API access. Phase 1 = manual sending from his phone; evaluate the official API in Phase 2 once volume justifies it.
5. **Budget:** Google Places free credit tier likely sufficient; n8n self-hosted (~$0) or cloud starter (~$20/mo).

### Still open
- **Approval comfort:** approve every AI-drafted message at first (recommended), or auto-send from day one?

---

## 10. Why This Will Actually Close Deals

The magic isn't volume — it's that each message says something *true and specific* about the prospect ("we saw your road project in Nueva Ecija"). Contractors and hardware stores get generic spam constantly; a message that proves you did homework converts at multiples of the rate. The automation's job is to find those hooks at scale (1,000/day) so his human time goes only to conversations that matter.