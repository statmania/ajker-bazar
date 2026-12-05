## New suggestions




# Ajker Bazar (আজকের বাজার) — Daily Commodity Price Tracker

A crowdsourced platform for daily market prices of vegetables, fish and meat in Bangladesh.

This is a **data-collection and aggregation platform**, not just a website. The UI is the easy part. The hard parts are **trust, units and moderation**.

---

## 1. What you're building

| Layer | Purpose |
|---|---|
| **Collection** | Users submit daily prices (product + market + price + unit, plus optional photo/note) |
| **Verification** | Filter spam, detect anomalies, confirm outliers |
| **Aggregation** | Public dashboards: min/median/avg/max by product × market × district × date |

Once you allow public input, **verification becomes the core engineering problem**, not the charts.

---

## 2. Data model

Get this right early, because it is the most expensive thing to change later.

```
regions
  id, name_en, name_bn, parent_id, type (division|district|upazila|city)

markets
  id, name_en, name_bn, region_id (upazila), district_id, type (kacha|retail|wholesale), lat, lng

products
  id, name_en, name_bn, category (vegetable|fish|meat|grocery|others),
  base_unit (kg|piece|litre), default_unit

unit_conversions
  unit (kg|maund|seer|piece|hali|dozen|litre), base_unit (kg|piece|litre), factor
  -- e.g. maund → 37.32 kg, hali → 4 pieces, dozen → 12 pieces

submissions
  id, product_id,
  market_id (0 if typed), custom_market,   -- user-typed name when the market isn't listed
  district_id, region_id (upazila),        -- always set, so district stats work for typed markets too
  price, unit, quantity,            -- raw: TOTAL price paid for this quantity, as entered
  price_per_base,                   -- unit price shown on the dashboard: price / quantity / factor
  submitter (email or anon:<ip hash>), anonymous, submitted_at, price_date, photo_url, note,
  status (pending|verified|rejected|flagged), flag_reason, ip_hash

users
  email (canonical), created_at, last_login   -- role: contributor, or moderator via the ADMIN_EMAILS setting for now;
  trusted/admin roles and trust_score arrive in Phase 2,
  trust_score, contributions_count, joined_at

price_snapshots   (daily rollup, generated nightly)
  date, product_id, region_id, market_id,
  min_price, max_price, avg_price, median_price, sample_count
```

**Non-negotiables**
- Every submission carries a **unit and quantity**. Vegetables are sold by kg, hali, piece, dozen or maund, not just kg.
- Store **both** the raw entry and the normalised price. Never overwrite the raw values.
- Every submission is tied to a **specific upazila and market**. Prices can differ by 30% or more within one city. A typed market name is allowed only as a fallback (see §6) and never reaches the dashboard unreviewed.
- Users enter the **total price paid** and the **quantity** (e.g. 230 BDT for 2.3 kg). The system calculates the unit price; users never do the division. The dashboard shows only unit prices.
- Keep **raw submissions forever**, even after rollup. You will want to re-aggregate when the rules change.
- A product only accepts units with the same base unit (eggs: piece/dozen/hali; tomato: kg/maund/seer). Enforce this in the form and on the server.

---

## 3. User roles

| Role | Can do |
|---|---|
| **Viewer** (no account) | Browse dashboards, filter by region/market/product/date |
| **Anonymous submitter** (no account) | Submit prices from the same form; every submission is held for review |
| **Contributor** | Signs up and logs in with an emailed one-time link (no password, no SMS); submissions on listed markets go live automatically unless flagged |
| **Trusted** | Submissions auto-approve; can flag others |
| **Moderator** | Approve/reject, merge duplicates, ban users |
| **Admin** | Manage regions, markets, products, units |

**MVP:** Anonymous + Contributor + Admin only. Add Trusted once there are about 50 regular contributors, and Moderator once the review queue regularly exceeds what one admin can clear in a day.

---

## 4. Tech stack options

### Option A — Fastest to launch (recommended for MVP)

| Piece | Tool |
|---|---|
| Frontend | Plain HTML/CSS/JS, or Astro for static pages |
| Backend | **Supabase** (auth + Postgres + storage + API out of the box) |
| Hosting | Netlify / Vercel / Cloudflare Pages (free tier) |
| Admin panel | Supabase Studio, or a simple Retool/Appsmith dashboard |

**Effort:** 3–4 weeks for a working MVP. **Cost:** $0 to start.

### Option B — Full control

| Piece | Tool |
|---|---|
| Frontend | Next.js / SvelteKit |
| Backend | Node (Fastify) or Python (FastAPI) |
| DB | Postgres + PostGIS (for map queries) |
| Auth | Lucia / Auth.js |
| Hosting | VPS (Hetzner/DO, $5–10/mo) |

**Effort:** 6–10 weeks. **Cost:** $10–30/mo.

### Option C — Lowest maintenance

Static site + Google Sheets as the backend, via Sheet.best or Google Apps Script.

Fine for a 3-month pilot. Breaks down beyond roughly 1,000 submissions/day.

### Local prototype (already in this repo)

`app.py` is a zero-dependency Python + SQLite prototype for trying the core flow with your own inputs. It is not a stack choice for production. See §9.

---

## 5. Feature phases

### Phase 1 — MVP (weeks 1–4)

- Product catalog (~50 items across five types: vegetable, fish, meat, grocery, others)
- Region list: 8 divisions, 64 districts, 499 upazilas (already compiled in `geo_data.py`, see §6), in English and Bangla
- Market list (manually seed the top 2–3 markets per district, about 200 markets)
- **Submission page:** works with or without login. Logging in is a popup (no page change). Fields: product type → product → date seen (today, or up to 7 days back) → division → district → upazila → market (or type the name if missing) → total price + quantity + unit
- **Unit price calculation** (total ÷ quantity ÷ unit factor) and the same-base-unit check
- **Language switch:** every page works in Bangla (default) and English, chosen with a toggle in the menu and remembered in a cookie. Entity names show the active language first and the other beside it; numerals follow the language
- **Public homepage:** a recent-prices list (newest first) that can be sorted by date, product type, product, region or unit price, and filtered by product type, region (division or district), product and date range; below it, a min/median/avg/max summary by product and district for the same filters
- **Product search and regional comparison:** search by English or Bangla name, then compare the median unit price per district or division, cheapest first, with the gap to the cheapest
- **Basic checks:** 1 submission per submitter/product/market/day; outlier flagging into an admin review queue
- **Review queue** for flagged, anonymous and typed-market submissions, with an "approve and add market" action
- **Email login for contributors, no SMS in the MVP:** enter an email, get a single-use link (20 minutes), open it and confirm. The account is created on first use, so the address is verified by construction. No passwords to store or reset. Gmail dots and `+tags` count as the same account

**Ship this and nothing else.** Get 20 real users submitting for 2 weeks before building more.

### Phase 2 — Trust & analytics (weeks 5–8)

- Photo upload on submission
- Trust score per user (approval rate + history)
- Smarter anomaly detection (see §6) using each market's own history
- Historical charts (7-day, 30-day trends)
- Compare products across districts
- Bengali UI toggle (names are bilingual from day 1; this adds the full UI)

### Phase 3 — Reach (weeks 9–16)

- **SMS / USSD submission** (critical in Bangladesh; not everyone has mobile data)
- WhatsApp bot as a submission channel
- PWA with offline submit (queues until online)
- SEO district pages (`/prices/dhaka/tomato`)
- CSV export and a public, rate-limited API for journalists and researchers

### Phase 4 — Institutional

- Verified-source badges (DAM, BBS, TCB)
- Alerts (e.g. "onion price rose 40% in 7 days in your district")
- Bulk upload for market officers
- Embeddable widgets for news sites

---

## 6. Hard problems — solve these before coding

### 🔴 Trust & spam
Price data is **easy to manipulate**, and real money rides on it (traders, hoarders, media narratives).

**Mitigations**
- Anonymous submission is allowed, but **only a logged-in contributor (verified email) can publish without review**. Anonymous entries are always held in the queue. Their limit is keyed on a hash of the IP, which is weak (shared mobile networks, easy to rotate), so keep the anonymous volume low enough for a human to review.
- Verified email addresses via one-time links. Email is cheap to create, so it deters casual abuse but not a determined person with many addresses. Mitigations built: one account per mailbox (Gmail aliases merged), link requests rate-limited per address and per IP, outlier flagging. Recommended next: hold each new account's first few submissions for review. SMS verification (SSL Wireless, Bulk SMS BD) is a Phase 3 option, alongside SMS/USSD submission.
- Rate limit: 1 submission per submitter per product per market per day.
- Optional photo of the price board or receipt; it raises the trust score.
- Show contributor reputation on each submission (subject to the privacy decision in §7).

**Outlier handling (two stages, so the rules don't contradict each other)**
1. *MVP:* flag any submission more than **40% off the same-day district median**, once at least 3 verified samples exist. Flagged items go to the review queue and stay off the dashboard until approved.
2. *Phase 2:* once markets have history, also flag values more than 2σ from that market's trailing 7-day average. Use both rules together; the district rule catches early-day outliers, the history rule catches slow drift.

**Known weakness:** a coordinated group submitting the same false price can move the median and defeat the rule. Trust scores, photo evidence and moderator spot-checks are the defence. Don't treat the median check as sufficient.

### 🔴 Unit standardisation
The same product is sold in different units in different places (lemons by hali, eggs by dozen, vegetables by kg or maund). Without a canonical unit model the aggregates are garbage.

**Fix:** the `unit_conversions` table in §2. Every submission stores the raw unit and quantity plus the normalised price per base unit. Aggregate only on the normalised value.

Confirm the conversions with a domain expert. Regional "seer" and "hali" definitions vary, so treat the seeded values as a starting point.

### 🔴 Geographic hierarchy
Bangladesh has 8 divisions, 64 districts, about 500 upazilas and thousands of markets. If users free-type market names you will get a dozen spellings of "Karwan Bazar".

**Fix:** users pick Division → District → Upazila → Market from cascading dropdowns, using a curated list. If the market isn't listed they may type its name, but:
- the entry is **held for review** and excluded from the dashboard until approved;
- the moderator either maps it to an existing market (fixing the spelling variant) or adds it as a new one;
- the typed name is stored separately from the curated `markets` table, so variants never pollute it.

**Region data (done).** `geo_data.py` holds the full division → district → upazila tree with Bangla and English names. Bangla names and structure come from the national portal's official list (https://bangladesh.gov.bd/views/upazila-list; 8 / 64 / 499 entries, although the page's own counter says 500). English upazila names use the spelling in each upazila's official website address on that same page (for example `Karimgonj`, `Mithamoin`, `Badargonj`). Word breaks and the "<District> Sadar" names come from the open `nuhil/bangladesh-geocode` dataset, and district names use current spellings (Cumilla, Barishal, Jashore, Bogura, Chattogram). Two caveats:
- **Official spellings are not always standard.** Following the official addresses gives forms like `Senbug` and `Louhajanj` where common usage is Senbagh and Louhajang. Decide whether to keep them or edit `geo_data.py`. Sadar names and word breaks were matched automatically and still need a proofread.
- **City areas are missing from the official list.** Dhaka, Chattogram, Khulna and Rajshahi districts list only their rural upazilas, so Karwan Bazar, Khatunganj and similar markets have no parent. I added five clearly marked `supplement` entries (Dhaka City North/South, Chattogram City, Khulna City, Rajshahi City), typed `city` in the database. Replace them with proper thana or ward lists once a domain expert weighs in.

Watch the "Other" rate. If more than ~10% of submissions use it, the seed list is missing markets and needs expanding.

### 🔴 Bengali + English
Every product, region and market needs **both names**. Users search in Bengali; journalists want English exports.

### 🔴 Low bandwidth
Many users will be on 3G. Keep pages under 100 KB and use no heavy JS frameworks on the submission form. The prototype is server-rendered HTML with a few lines of JS.

---

## 7. What you need

**People**
- 1 developer
- 1–2 trusted Bengali-speaking moderators
- 1 domain expert to seed and sanity-check the market and unit lists (ideally from a market information system or agricultural extension)

**Accounts/services**
- Domain name
- Hosting (Netlify/Vercel free tier is fine)
- Database (Supabase free tier: 500 MB, plenty for MVP)
- An outgoing-email account for login links (any SMTP service: Brevo, Mailgun, Amazon SES, or a Google Workspace app password). An SMS gateway is only needed later, for Phase 3 SMS/USSD submission
- Image storage (Supabase Storage or Cloudflare R2)

**Data to prepare before day 1**
- Product list (English + Bengali names, category, base unit, default unit)
- Region list (divisions → districts → upazilas): done, pending proofread
- Market list (top 2–3 per district, with Bengali names)
- Unit conversion table

**Legal / policy**
- Privacy policy (you're collecting email addresses)
- Terms of service (what happens to false submissions)
- **Decision needed:** show contributor names publicly, or only a pseudonymous ID and trust level?

---

## 8. Timeline & cost

| Phase | Duration | Cost (solo dev) |
|---|---|---|
| Phase 1 MVP | 3–4 weeks | $0–50 |
| Phase 2 | 4 weeks | $50–100 |
| Phase 3 | 8 weeks | $200–500 (mostly SMS) |
| Phase 4 | ongoing | depends on scale |

Phases 1–3 add up to roughly 16 weeks of full-time work. At part-time pace, expect **4–6 months to a genuinely useful public tool**. Estimates exclude the data-preparation work in §7, which can take as long as the MVP build.

---

## 9. What to do first

1. **Run the local prototype** and break it with your own inputs (below).
2. **Write the product, region, market and unit lists** in a spreadsheet. This is about 60% of the work, and it is data entry, not code.
3. **Build the real submission form** (static page + Supabase). Get 5 people to use it for 3 days.
4. **Watch what breaks.** Units will break first, then market selection, then trust.
5. **Only then** invest in the dashboard.

The dashboard is the visible part, but the collection pipeline decides whether it shows reality or noise.

### Running the local prototype

```
python3 app.py --demo      # http://127.0.0.1:8000, with 14 days of fake data
python3 app.py --reset     # wipe the local DB and start empty
```

Needs only Python 3.8+ (`app.py` plus `geo_data.py`). The submit page ships the whole region tree to the browser for the cascading dropdowns: about 35 KB, 11 KB gzipped, so it stays inside the 100 KB budget. Data lives in `ajker_bazar.db` (git-ignored).

| Page | What it does |
|---|---|
| `/` | Recent prices, sortable by clicking the column headers (date, type, product, region, unit price) and filterable by product type, region, product and date range (default: last 7 days). Below: a min/median/avg/max summary for the same filters, and a daily average when one product is selected |
| `/search` | One filter form: search text, product type, product dropdown, area (division or district), date range and grouping (district, upazila or division; it defaults to upazila when a district is chosen). A typed search term overrides a product picked earlier that doesn't match it. Shows the cheapest and priciest region, the spread and the overall median, plus the latest reported price (market, region, date), then a ranked table with a bar per region and each region's latest price and date (group by district or division, date range default 30 days), each linking to the filtered price list. A Reset button returns to the full product list. "Submit a price now" buttons sit above and below the price table, here and on `/` (they pre-select the product when one is chosen) |
| `/submit` | Product type (filters the product list), date seen, cascading Division → District → Upazila → Market dropdowns with a type-it-in fallback; total price + quantity + unit; works logged in or anonymous |
| `/admin` | Review queue (flagged, anonymous, typed-market) with Approve / Reject / "Approve + add market", plus latest submissions. No auth locally |

The **বাংলা / English** button in the header switches language (default Bangla). The **Log in** link opens a popup that asks for an email. Without SMTP settings the login link is printed in the server console, and with `--dev` it is also shown on the page, so you can test without any mail setup. Contributor emails are masked (`r***@gmail.com`) wherever they are displayed. Moderation (`/admin`) is limited to the emails in `ADMIN_EMAILS`.

Translations live in `i18n.py` (one table of English/Bangla pairs), so adding or correcting wording is a single-file edit. Moderation reasons are stored as language-neutral codes and rendered in each viewer's language.

Things worth trying:
- Enter total 230 BDT for quantity 2.3 kg. The unit price should come out as 100 BDT/kg.
- Submit anonymously. It should be held in `/admin`, not shown on the dashboard. Log in and submit again. It should go live.
- Choose "Other (type the name)" for a market. It should be held, and "Approve + add market" should add it to the list.
- Submit 70 BDT/kg for one Dhaka market, then 300 BDT/kg for another (logged in). The second should be flagged.
- Submit the same product and market twice from one account. The second should be rejected.
- Pick "hali" for a kg-based product. It should be refused.
- Submit eggs by the dozen and check that the dashboard shows per-piece prices.

**Deliberately missing from the prototype:** SMS, photos, trust scores, the 2σ history rule, nightly snapshots, password login and account recovery beyond requesting a new link. It seeds the full region tree (8 divisions, 64 districts, 499 upazilas, 5 city areas) but only 15 markets and 24 products. Those are Phase 1–2 work, and the seed lists are placeholders for the real data in §7.

### Deploying the prototype as an MVP

The prototype is one Python process plus a SQLite file, so a small VPS behind a TLS proxy is enough for a pilot.

| Setting | Purpose |
|---|---|
| `BASE_URL` | Public address, e.g. `https://bazar.example.org`. Used in login links; `https` also turns on the cookie `Secure` flag |
| `ADMIN_EMAILS` | Comma-separated moderator emails. Without it `/admin` is closed (open only with `--dev`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`, `SMTP_SECURITY` | Outgoing mail for login links (`starttls` default, `ssl`, or `none`) |
| `TRUST_PROXY=1` | Read the client IP from the proxy's `X-Forwarded-For`, so rate limits work per visitor. Set it only behind a proxy you control |

Run it without `--dev` and without `--demo`, keep `ajker_bazar.db` on persistent disk and back it up, and terminate HTTPS in the proxy (Caddy does this automatically). Never use `--dev` on a public server: it displays login links on the page.

