#!/usr/bin/env python3
"""Ajker Bazar - local prototype of the daily commodity price tracker.

Zero dependencies (Python 3.8+ stdlib only). Run:

    python3 app.py            # http://127.0.0.1:8000
    python3 app.py --demo     # also seed ~2 weeks of fake submissions
    python3 app.py --reset    # delete the local DB and start fresh

Pages: /  (prices)   /search  (compare)   /submit  (form)   /admin  (moderation queue)

Login is by emailed one-time link (see auth.py). Without SMTP settings the link is printed in this console;
with --dev it is also shown on the page, and /admin is open to everyone unless ADMIN_EMAILS is set.
Environment: ADMIN_EMAILS, BASE_URL, TRUST_PROXY=1, SMTP_HOST/PORT/USER/PASS/FROM/SECURITY (see auth.py).
"""
import argparse
import hashlib
import html
import json
import os
import random
import sqlite3
import statistics
import sys
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import auth
from geo_data import GEO_DATA
from i18n import CTX, DEFAULT_LANG, dg, lang, lbl, nm, ocol, pname, t, unit

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ajker_bazar.db")
OUTLIER_PCT = 0.40       # flag if >40% off the district median
SETTINGS = {"dev": False, "base_url": os.environ.get("BASE_URL", "").rstrip("/") or "http://127.0.0.1:8000"}
ADMIN_EMAILS = {e for e in (auth.canon_email(x) for x in os.environ.get("ADMIN_EMAILS", "").split(",")) if e}
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"   # only behind a proxy you control: it supplies X-Forwarded-For
MAX_BACKDATE = 7         # days back a price may be reported for
MIN_SAMPLES = 3          # need this many same-day/district samples to judge outliers
H = html.escape

# ---------------------------------------------------------------- seed data
# unit -> (base unit, factor to base). Price is normalised to the base unit.
UNITS = {
    "kg": ("kg", 1.0), "maund": ("kg", 37.32), "seer": ("kg", 0.9331),
    "piece": ("piece", 1.0), "hali": ("piece", 4.0), "dozen": ("piece", 12.0),
    "litre": ("litre", 1.0),
}
# product types shown in filters and on the submit form: key -> (English, Bangla)
CATEGORIES = {
    "vegetable": ("Vegetable", "সবজি"), "fish": ("Fish", "মাছ"), "meat": ("Meat", "মাংস"),
    "grocery": ("Grocery", "মুদি"), "others": ("Others", "অন্যান্য"),
}
# (en, bn, category, base, default_unit)
PRODUCTS = [
    ("Tomato", "টমেটো", "vegetable", "kg", "kg"),
    ("Potato", "আলু", "vegetable", "kg", "kg"),
    ("Onion (local)", "পেঁয়াজ (দেশি)", "vegetable", "kg", "kg"),
    ("Green chili", "কাঁচা মরিচ", "vegetable", "kg", "kg"),
    ("Brinjal", "বেগুন", "vegetable", "kg", "kg"),
    ("Lemon", "লেবু", "vegetable", "piece", "hali"),
    ("Rui (Rohu)", "রুই", "fish", "kg", "kg"),
    ("Hilsa (Ilish)", "ইলিশ", "fish", "kg", "kg"),
    ("Tilapia", "তেলাপিয়া", "fish", "kg", "kg"),
    ("Broiler chicken", "ব্রয়লার মুরগি", "meat", "kg", "kg"),
    ("Beef", "গরুর মাংস", "meat", "kg", "kg"),
    ("Eggs (farm)", "ডিম (ফার্ম)", "grocery", "piece", "dozen"),
    ("Rice (miniket)", "চাল (মিনিকেট)", "grocery", "kg", "kg"),
    ("Lentil (masur)", "মসুর ডাল", "grocery", "kg", "kg"),
    ("Sugar", "চিনি", "grocery", "kg", "kg"),
    ("Flour (atta)", "আটা", "grocery", "kg", "kg"),
    ("Soybean oil", "সয়াবিন তেল", "grocery", "litre", "litre"),
    ("Milk (loose)", "দুধ (খোলা)", "grocery", "litre", "litre"),
    ("LPG cylinder (12 kg)", "এলপি গ্যাস সিলিন্ডার (১২ কেজি)", "others", "piece", "piece"),
]
BASE_PRICE = {  # rough BDT per base unit, used only for --demo data
    "Tomato": 70, "Potato": 45, "Onion (local)": 80, "Green chili": 160, "Brinjal": 80,
    "Lemon": 12, "Rui (Rohu)": 330, "Hilsa (Ilish)": 1500, "Tilapia": 220,
    "Broiler chicken": 190, "Beef": 780, "Eggs (farm)": 12,
    "Rice (miniket)": 75, "Lentil (masur)": 130, "Sugar": 130, "Flour (atta)": 60,
    "Soybean oil": 190, "Milk (loose)": 90, "LPG cylinder (12 kg)": 1450,
}
# Starter markets only: (district, upazila, market en, market bn, type). Names must exist in geo_data.py.
MARKETS = [
    ("Dhaka", "Dhaka City North", "Karwan Bazar", "কারওয়ান বাজার", "wholesale"),
    ("Dhaka", "Dhaka City North", "Mirpur 1 Bazar", "মিরপুর ১ বাজার", "retail"),
    ("Dhaka", "Dhaka City South", "Shantinagar Bazar", "শান্তিনগর বাজার", "kacha"),
    ("Gazipur", "Gazipur Sadar", "Joydebpur Bazar", "জয়দেবপুর বাজার", "retail"),
    ("Gazipur", "Kaliakair", "Kaliakair Bazar", "কালিয়াকৈর বাজার", "kacha"),
    ("Chattogram", "Chattogram City", "Reazuddin Bazar", "রিয়াজউদ্দিন বাজার", "wholesale"),
    ("Chattogram", "Chattogram City", "Khatunganj", "খাতুনগঞ্জ", "wholesale"),
    ("Chattogram", "Chattogram City", "Chaktai Bazar", "চাকতাই বাজার", "retail"),
    ("Cox's Bazar", "Cox's Bazar Sadar", "Cox's Bazar Kacha Bazar", "কক্সবাজার কাঁচা বাজার", "kacha"),
    ("Rajshahi", "Rajshahi City", "Shaheb Bazar", "সাহেব বাজার", "retail"),
    ("Rajshahi", "Rajshahi City", "Alupotti", "আলুপট্টি", "wholesale"),
    ("Khulna", "Khulna City", "Sonadanga Bazar", "সোনাডাঙ্গা বাজার", "retail"),
    ("Khulna", "Khulna City", "Boro Bazar", "বড় বাজার", "kacha"),
    ("Sylhet", "Sylhet Sadar", "Kazir Bazar", "কাজীর বাজার", "retail"),
    ("Sylhet", "Sylhet Sadar", "Amborkhana Bazar", "আম্বরখানা বাজার", "kacha"),
]

SCHEMA_VERSION = 5
SCHEMA = """
CREATE TABLE regions(id INTEGER PRIMARY KEY, name_en TEXT, name_bn TEXT,
    parent_id INTEGER REFERENCES regions(id), type TEXT);
CREATE TABLE markets(id INTEGER PRIMARY KEY, name_en TEXT, name_bn TEXT,
    region_id INTEGER REFERENCES regions(id),      -- upazila
    district_id INTEGER REFERENCES regions(id), type TEXT);
CREATE TABLE products(id INTEGER PRIMARY KEY, name_en TEXT, name_bn TEXT,
    category TEXT, base_unit TEXT, default_unit TEXT);
CREATE TABLE unit_conversions(unit TEXT PRIMARY KEY, base_unit TEXT, factor REAL);
CREATE TABLE submissions(
    id INTEGER PRIMARY KEY, product_id INTEGER,
    market_id INTEGER NOT NULL DEFAULT 0,          -- 0 = market typed by user, see custom_market
    custom_market TEXT NOT NULL DEFAULT '',
    district_id INTEGER, region_id INTEGER,        -- district / upazila chosen
    price REAL, unit TEXT, quantity REAL, price_per_base REAL,
    submitter TEXT, anonymous INTEGER, note TEXT, submitted_at TEXT, price_date TEXT,
    status TEXT, flag_reason TEXT,
    UNIQUE(submitter, product_id, market_id, custom_market, price_date));
""" + auth.AUTH_SCHEMA


def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    if os.path.exists(DB_PATH):
        c = db()
        v = c.execute("PRAGMA user_version").fetchone()[0]
        if v == 4:                       # v4 -> v5 only adds the login tables; nothing is lost
            c.executescript(auth.AUTH_SCHEMA)
            c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            c.commit()
            v = SCHEMA_VERSION
        c.close()
        if v != SCHEMA_VERSION:
            sys.exit("Local DB is from an older version. Back it up, then run: python3 app.py --reset")
        return
    c = db()
    c.executescript(SCHEMA)
    c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    for u, (b, f) in UNITS.items():
        c.execute("INSERT INTO unit_conversions VALUES(?,?,?)", (u, b, f))
    for p in PRODUCTS:
        c.execute("INSERT INTO products(name_en,name_bn,category,base_unit,default_unit) VALUES(?,?,?,?,?)", p)
    upz_ids = {}
    for div_en, div_bn, districts in GEO_DATA:
        div_id = c.execute("INSERT INTO regions(name_en,name_bn,type) VALUES(?,?,'division')", (div_en, div_bn)).lastrowid
        for d_en, d_bn, upazilas in districts:
            d_id = c.execute("INSERT INTO regions(name_en,name_bn,parent_id,type) VALUES(?,?,?,'district')",
                             (d_en, d_bn, div_id)).lastrowid
            for u_en, u_bn, source in upazilas:
                # supplements (city-corporation areas) are typed 'city', real upazilas 'upazila'
                u_id = c.execute("INSERT INTO regions(name_en,name_bn,parent_id,type) VALUES(?,?,?,?)",
                                 (u_en, u_bn, d_id, "upazila" if source == "official" else "city")).lastrowid
                upz_ids[(d_en, u_en)] = (u_id, d_id)
    for d_en, u_en, m_en, m_bn, m_type in MARKETS:
        u_id, d_id = upz_ids[(d_en, u_en)]
        c.execute("INSERT INTO markets(name_en,name_bn,region_id,district_id,type) VALUES(?,?,?,?,?)",
                  (m_en, m_bn, u_id, d_id, m_type))
    c.commit()
    c.close()


def seed_demo():
    c = db()
    if c.execute("SELECT COUNT(*) FROM submissions").fetchone()[0]:
        return
    rnd = random.Random(7)
    prods = c.execute("SELECT * FROM products").fetchall()
    markets = c.execute("SELECT * FROM markets").fetchall()
    for back in range(14):
        d = (date.today() - timedelta(days=back)).isoformat()
        for m in markets:
            mfac = rnd.uniform(0.9, 1.15)
            for p in prods:
                if rnd.random() < 0.3:
                    continue
                trend = 1 + (14 - back) * 0.004
                ppb = BASE_PRICE[p["name_en"]] * mfac * trend * rnd.uniform(0.93, 1.07)
                unit = p["default_unit"]
                price = ppb * UNITS[unit][1]
                c.execute("""INSERT OR IGNORE INTO submissions(product_id,market_id,district_id,region_id,price,unit,
                    quantity,price_per_base,submitter,anonymous,note,submitted_at,price_date,status)
                    VALUES(?,?,?,?,?,?,1,?,?,0,'',?,?,'verified')""",
                          (p["id"], m["id"], m["district_id"], m["region_id"], round(price, 1), unit, round(ppb, 2),
                           f"demo{rnd.randint(1, 9)}", datetime.now().isoformat(timespec="seconds"), d))
    c.commit()
    c.close()


# ---------------------------------------------------------------- logic
def district_median(c, product_id, district_id, day):
    vals = [r[0] for r in c.execute("""SELECT price_per_base FROM submissions
        WHERE product_id=? AND district_id=? AND price_date=? AND status='verified'""",
                                    (product_id, district_id, day))]
    return (statistics.median(vals), len(vals)) if vals else (None, 0)


def add_submission(form, email, ip):
    """email = logged-in contributor or None (anonymous). Returns (ok, message) in the current UI language."""
    c = db()
    try:
        try:
            product_id = int(form["product"])
            upazila_id = int(form["upazila"])
            market_id = int(form.get("market") or 0)
            price, qty = float(form["price"]), float(form["quantity"])
        except (KeyError, ValueError):
            return False, t("e_fill")
        if not (0 < price < 10_000_000 and 0 < qty < 100_000):
            return False, t("e_range")
        u = form.get("unit", "")
        prod = c.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
        upz = c.execute("SELECT * FROM regions WHERE id=? AND type IN ('upazila','city')", (upazila_id,)).fetchone()
        conv = c.execute("SELECT * FROM unit_conversions WHERE unit=?", (u,)).fetchone()
        if not (prod and upz and conv):
            return False, t("e_unknown")
        if conv["base_unit"] != prod["base_unit"]:
            return False, t("e_unit", p=pname(prod["name_en"], prod["name_bn"]), b=unit(prod["base_unit"]), u=unit(u))
        custom = ""
        if market_id:
            mkt = c.execute("SELECT * FROM markets WHERE id=? AND region_id=?", (market_id, upazila_id)).fetchone()
            if not mkt:
                return False, t("e_mk_upz")
        else:
            custom = " ".join(form.get("custom_market", "").split())[:80]
            if not custom:
                return False, t("e_mk_none")
        try:
            picked = date.fromisoformat(form.get("date") or date.today().isoformat())
        except ValueError:
            return False, t("e_date")
        if not (date.today() - timedelta(days=MAX_BACKDATE) <= picked <= date.today()):
            return False, t("e_date_rng", n=dg(MAX_BACKDATE))
        day = picked.isoformat()
        ppb = price / qty / conv["factor"]
        submitter = email or "anon:" + ip
        # Verified contributor + listed market -> automatic checks. Anything else waits for a human.
        # Reasons are stored as language-neutral codes and rendered per viewer (see reason_text).
        reasons = (["anon"] if not email else []) + (["newmkt"] if not market_id else [])
        status = "pending" if reasons else "verified"
        med, n = district_median(c, product_id, upz["parent_id"], day)
        if n >= MIN_SAMPLES and abs(ppb - med) / med > OUTLIER_PCT:
            status = "flagged"
            reasons.append(f"out|{ppb:.0f}|{prod['base_unit']}|{med:.0f}|{(ppb - med) / med:+.0%}")
        reason = ";".join(reasons)
        try:
            c.execute("""INSERT INTO submissions(product_id,market_id,custom_market,district_id,region_id,price,unit,
                quantity,price_per_base,submitter,anonymous,note,submitted_at,price_date,status,flag_reason)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (product_id, market_id, custom, upz["parent_id"], upazila_id, price, u, qty, ppb, submitter,
                       0 if email else 1, form.get("note", "")[:200],
                       datetime.now().isoformat(timespec="seconds"), day, status, reason))
        except sqlite3.IntegrityError:
            return False, t("e_dup")
        c.commit()
        p, ul = dg(f"{ppb:.1f}"), unit(prod["base_unit"])
        if status == "verified":
            return True, t("ok_live", p=p, u=ul)
        return True, t("ok_held", p=p, u=ul, r=reason_text(reason))
    finally:
        c.close()


def reason_text(codes):
    """Render stored reason codes ('anon;newmkt;out|300|kg|50|+495%') in the current language."""
    out = []
    for code in filter(None, (codes or "").split(";")):
        k, *a = code.split("|")
        if k == "anon":
            out.append(t("r_anon"))
        elif k == "newmkt":
            out.append(t("r_newmkt"))
        elif k == "out":
            out.append(t("r_out", p=dg(a[0]), u=unit(a[1]), m=dg(a[2]), d=dg(a[3])))
        else:
            out.append(code)
    return "; ".join(out)


# ---------------------------------------------------------------- pages
CSS = """
:root{--bg:#05070d;--bg2:#0a0f1e;--cyan:#00e5ff;--purple:#a855f7;--pink:#ff2fb4;--line:rgba(0,229,255,.25);
--text:#e8ecf7;--body:#c7cee6;--muted:#9aa4c2;--glass:rgba(255,255,255,.04);--edge:rgba(255,255,255,.1)}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--text);color-scheme:dark;
 font:16px/1.6 'Segoe UI',Roboto,system-ui,'Noto Sans Bengali',sans-serif}
a{color:var(--cyan);text-decoration:none}a:hover{color:#7dd3fc}
/* navbar */
.nav{position:fixed;inset:0 0 auto 0;z-index:10;background:rgba(5,7,13,.82);-webkit-backdrop-filter:blur(10px);
 backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.nav-in{max-width:1200px;margin:0 auto;padding:.55rem 1.25rem;display:flex;align-items:center;gap:1rem;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:.55rem;font-weight:800;font-size:1.2rem;color:var(--text)!important;margin-right:auto}
.brand img{width:34px;height:34px;border-radius:9px;display:block}
.brand .sm{color:var(--text);letter-spacing:.01em}.brand .sep{width:1px;height:1.3em;background:var(--edge)}
@media(max-width:480px){.brand .sep{display:none}.brand{font-size:1.05rem;gap:.4rem}}
.brand b{background:linear-gradient(90deg,var(--cyan),var(--purple));-webkit-background-clip:text;background-clip:text;color:transparent}
.menu{display:flex;align-items:center;gap:.25rem;list-style:none;margin:0;padding:0}
.menu a,.menu button.lk{color:var(--text);padding:.45rem .8rem;border-radius:.5rem;font:inherit;background:none;border:0;cursor:pointer}
.menu a:hover,.menu a.on,.menu button.lk:hover{color:var(--cyan)}
.menu a.on{background:rgba(0,229,255,.08)}
.menu form{display:inline;margin:0}.who{color:var(--muted);font-size:.9rem;padding:0 .4rem}
.nt,.burger{display:none}
.burger{cursor:pointer;font-size:1.5rem;line-height:1;color:var(--text);padding:.2rem .5rem}
@media(max-width:820px){.burger{display:block}.menu{display:none;width:100%;flex-direction:column;align-items:stretch}
 .nt:checked~.menu{display:flex}}
/* hero */
.hero{background:radial-gradient(1200px 600px at 50% -10%,#0e1930 0%,var(--bg) 60%);text-align:center;padding:6.5rem 1.25rem 2.5rem}
.hero.mini{padding:5.5rem 1.25rem 1.5rem}
.eyebrow{display:inline-block;font-size:.75rem;letter-spacing:.3em;text-transform:uppercase;color:var(--cyan);
 border:1px solid var(--line);border-radius:999px;padding:.35rem 1rem;margin-bottom:1.25rem;background:rgba(0,229,255,.06);
 box-shadow:0 0 20px rgba(0,229,255,.15)}
.title{font-size:clamp(2.2rem,7vw,4.2rem);font-weight:800;margin:0 0 .6rem;letter-spacing:.02em;
 background:linear-gradient(90deg,var(--cyan),#7dd3fc 25%,var(--purple) 55%,var(--pink) 85%);
 -webkit-background-clip:text;background-clip:text;color:transparent}
.mini .title{font-size:clamp(1.8rem,5vw,2.8rem)}
.sub{max-width:640px;margin:0 auto 1.6rem;color:#aab4d0}
.cta{display:flex;justify-content:center;gap:1rem;flex-wrap:wrap}
.btn,button.btn,main button,dialog button{display:inline-flex;align-items:center;gap:.5rem;padding:.6rem 1.4rem;border-radius:999px;font:600 .95rem inherit;
 cursor:pointer;border:1px solid rgba(232,236,247,.25);background:rgba(255,255,255,.03);color:var(--text)!important;transition:.2s}
.btn:hover,main button:hover,dialog button:hover{transform:translateY(-2px);border-color:var(--purple);box-shadow:0 0 25px rgba(168,85,247,.35)}
.btn.pri,main button.pri,main form>p>button:only-child,main form button:not([type=button]):not(.lk):not(.sm),dialog form button:not([type=button]):not(.sm){color:#04101c!important;border:0;
 background:linear-gradient(90deg,var(--cyan),#38bdf8);box-shadow:0 0 25px rgba(0,229,255,.4)}
.btn.pri:hover,main form button:not([type=button]):not(.lk):not(.sm):hover,dialog form button:not([type=button]):not(.sm):hover{box-shadow:0 0 40px rgba(0,229,255,.65);border:0}
main button.sm,dialog button.sm{padding:.25rem .8rem;font-size:.85rem}
.stats{display:flex;justify-content:center;gap:clamp(1.5rem,5vw,4rem);flex-wrap:wrap;padding:2rem 1.25rem 0}
.stat{text-align:center}.stat .num{font-size:2rem;font-weight:800;color:#fff;text-shadow:0 0 20px rgba(0,229,255,.4)}
.stat .lab{font-size:.75rem;letter-spacing:.15em;text-transform:uppercase;color:#7f8bab}
/* content */
main{background:var(--bg2);padding:2.5rem 1.25rem 3rem}
.wrap{max-width:1200px;margin:0 auto}
h2{color:#f2f5ff;font-size:1.5rem;border-bottom:1px solid rgba(255,255,255,.08);padding-bottom:.3rem;margin:2rem 0 1rem}
h2:first-child{margin-top:0}h3{color:#f2f5ff}
p,li,td,th,label{color:var(--body)}small,.bn{color:var(--muted)}.bn{font-size:.9em}.flag{color:#ffab70}
.card{background:linear-gradient(160deg,rgba(255,255,255,.045),rgba(255,255,255,.015));border:1px solid var(--edge);
 border-radius:1.1rem;padding:1.25rem 1.5rem;margin-bottom:1.25rem}
table{display:block;overflow-x:auto;border-collapse:collapse;width:100%;margin:.5rem 0;background:var(--glass);
 border:1px solid var(--edge);border-radius:.8rem}
th,td{padding:.55rem .8rem;text-align:left;border-bottom:1px solid rgba(255,255,255,.08)}
th{color:#fff;white-space:nowrap}td.n,th.n{text-align:right}tr:hover td{background:rgba(0,229,255,.04)}
th a{color:#fff}th a:hover{color:var(--cyan)}
/* forms */
form.row,.row{display:flex;gap:.8rem;flex-wrap:wrap;align-items:flex-end}.row>*{flex:1 1 150px}
label{display:block;margin:.7rem 0 .2rem;font-size:.9rem;color:var(--muted)}
input,select{width:100%;font:inherit;color:var(--text);background:rgba(255,255,255,.05);border:1px solid var(--edge);
 border-radius:.5rem;padding:.5rem .7rem}
input:focus,select:focus{outline:0;border-color:var(--cyan);box-shadow:0 0 0 3px rgba(0,229,255,.15)}
option,optgroup{background:var(--bg2);color:var(--text)}
.msg{padding:.7rem 1rem;background:rgba(0,229,255,.07);border:1px solid var(--line);border-left:4px solid var(--cyan);
 border-radius:.5rem;margin:0 0 1rem;color:var(--text)}
.msg.err{background:rgba(255,47,180,.08);border-color:rgba(255,47,180,.35);border-left-color:var(--pink)}
dialog{background:var(--bg2);color:var(--text);border:1px solid var(--line);border-radius:1rem;padding:1.25rem 1.5rem;
 box-shadow:0 0 60px rgba(0,229,255,.15);max-width:min(92vw,380px)}dialog::backdrop{background:rgba(0,0,0,.65)}
/* footer */
footer{background:#070a14;border-top:1px solid var(--edge);padding:3rem 1.25rem 1.5rem;color:var(--muted)}
.fg{display:grid;grid-template-columns:2fr 1fr 1fr;gap:2rem;max-width:1200px;margin:0 auto}
.fg h4{color:#f2f5ff;margin:0 0 .8rem}.fg ul{list-style:none;margin:0;padding:0}.fg li{margin-bottom:.5rem;padding-left:.9rem;position:relative}
.fg li:before{content:"";position:absolute;left:0;top:.7em;width:5px;height:5px;border-radius:99px;background:var(--cyan);opacity:.7}
.fg a{color:var(--muted)}.fg a:hover{color:var(--cyan)}.fg p{margin:.5rem 0 0;font-size:.9rem;max-width:34ch;color:var(--muted)}
.logo{font-weight:800;font-size:1.15rem;color:#f2f5ff}
.fb{max-width:1200px;margin:2rem auto 0;padding-top:1.2rem;border-top:1px solid var(--edge);font-size:.85rem}
@media(max-width:700px){.fg{grid-template-columns:1fr}}
/* search / compare */
.sbox{display:flex;gap:.6rem;flex-wrap:wrap}.sbox input{flex:1 1 260px;font-size:1.05rem}
.chips{display:flex;flex-wrap:wrap;gap:.6rem;margin:.6rem 0 0}
.chip{display:inline-flex;flex-direction:column;padding:.55rem 1rem;border-radius:.8rem;border:1px solid var(--edge);
 background:var(--glass);color:var(--text)!important}.chip:hover{border-color:var(--cyan);box-shadow:0 0 20px rgba(0,229,255,.2)}
.chip small{color:var(--muted)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:1rem;margin:1rem 0}
.tile{background:linear-gradient(160deg,rgba(255,255,255,.05),rgba(255,255,255,.015));border:1px solid var(--edge);border-radius:1rem;padding:1rem 1.2rem}
.tile .k{font-size:.75rem;letter-spacing:.12em;text-transform:uppercase;color:#7f8bab}.tile .v{font-size:1.6rem;font-weight:800;color:#fff}
.tile.lo .v{color:#4ade80}.tile.hi .v{color:#ffab70}
.bar{height:8px;min-width:120px;border-radius:99px;background:rgba(255,255,255,.08);overflow:hidden}
.bar i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,var(--cyan),var(--purple))}
.badge{font-size:.72rem;border-radius:99px;padding:.1rem .55rem;margin-left:.4rem;border:1px solid}
.badge.lo{color:#4ade80;border-color:#4ade8066}.badge.hi{color:#ffab70;border-color:#ffab7066}
.cta-row{display:flex;justify-content:center;margin:.9rem 0}
.menu a.lg{border:1px solid var(--edge);border-radius:999px;padding:.25rem .8rem;font-size:.9rem}
"""

NAV = [("/", "nav_prices", "prices"), ("/search", "nav_search", "search"),
       ("/submit", "nav_submit", "submit"), ("/admin", "nav_admin", "admin")]


def hero(title, sub, eyebrow="", extra=""):
    eb = f'<span class=eyebrow>{H(eyebrow)}</span><br>' if eyebrow else ""
    return f'<section class="hero{"" if extra else " mini"}">{eb}<h1 class=title>{title}</h1><p class=sub>{H(sub)}</p>{extra}</section>'


def cta_btn(href="/submit"):
    return f'<div class=cta-row><a class="btn pri" href="{H(href)}">{H(t("submit_now"))}</a></div>'


def page(title, body, next_url="/", active="", head=""):
    who = getattr(CTX, "email", None)
    items = "".join(f'<li><a href="{u}"{" class=on" if k == active else ""}>{H(t(key))}</a></li>' for u, key, k in NAV)
    other = "en" if lang() == "bn" else "bn"
    items += f'<li><a class=lg href="/lang?l={other}&amp;next={H(quote(next_url, safe=""))}">{H(t("other_lang"))}</a></li>'
    if who:
        items += (f'<li><span class=who>{H(auth.mask_email(who))}</span></li><li><form method=post action=/logout>'
                  f'<input type=hidden name=next value="{H(next_url)}"><button class=lk>{H(t("logout"))}</button></form></li>')
    else:
        items += f'<li><button class=lk type=button onclick="document.getElementById(\'login\').showModal()">{H(t("login"))}</button></li>'
    cats = "".join(f'<li><a href="/?category={k}">{H(pname(*CATEGORIES[k]))}</a></li>' for k in CATEGORIES)
    return f"""<!doctype html><html lang="{lang()}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{H(title)} - {H(t("site_name"))}</title>
<link rel="icon" href="/static/favicon.ico" sizes="32x32"><link rel="icon" href="/static/logo.svg" type="image/svg+xml">
<style>{CSS}</style>
<header class=nav><div class=nav-in><a class=brand href="/"><img src="/static/logo.svg" alt="" width=34 height=34><span class=sm lang=en>Stat Mania</span><span class=sep></span><b>{H(t("site_name"))}</b></a>
<input type=checkbox id=nt class=nt><label for=nt class=burger aria-label="{H(t("menu"))}">&#9776;</label>
<ul class=menu>{items}</ul></div></header>
{head or "<div style=height:4.5rem></div>"}<main><div class=wrap>{body}</div></main>
<footer><div class=fg>
<div><div class=logo>{H(t("site_name"))}</div><p>{H(t("footer_blurb"))}</p></div>
<div><h4>{H(t("browse"))}</h4><ul><li><a href="/">{H(t("recent_prices_link"))}</a></li>{cats}</ul></div>
<div><h4>{H(t("contribute"))}</h4><ul><li><a href="/search">{H(t("nav_search"))}</a></li><li><a href="/submit">{H(t("submit_a_price"))}</a></li><li><a href="/admin">{H(t("nav_admin"))}</a></li></ul></div></div>
<div class=fb>&copy; {dg(date.today().year)} {H(t("copyright"))}</div></footer>
<dialog id=login><form method=post action=/login>
<input type=hidden name=next value="{H(next_url)}"><h3 style="margin-top:0">{H(t("login_title"))}</h3>
<label>{H(t("login_email"))}<input name=email type=email required autocomplete=email placeholder="name@example.com"></label>
<small>{H(t("login_hint"))}</small>
<p><button>{H(t("login_send"))}</button> <button class=sm type=button onclick="this.closest('dialog').close()">{H(t("cancel"))}</button></p>
</form></dialog></html>"""


def cat_name(k):
    return pname(*CATEGORIES.get(k, (k, k)))


def cat_label(k):
    return lbl(*CATEGORIES.get(k, (k, k)))


def opt(v, label, cur):
    return f'<option value="{H(str(v))}"{" selected" if str(v) == str(cur) else ""}>{H(label)}</option>'


def day_param(g, k, default):
    try:
        return date.fromisoformat(g(k)).isoformat()
    except ValueError:
        return default.isoformat()


def qs(d):
    return "&".join(f"{k}={quote(str(v))}" for k, v in d.items())


def sorts():
    r, p = ocol("r."), ocol("p.")
    return {"date": "s.price_date", "region": f"{ocol('dv.')}, {r}, {ocol('u.')}", "product": p,
            "type": "p.category", "price": "s.price_per_base"}


LIST_LIMIT = 100


def region_opts(c, cur):
    """<option>s for the Region filter: all of Bangladesh, then each division (all of it) with its districts."""
    regs = opt("", t("f_all_bd"), cur)
    for dv in c.execute(f"SELECT * FROM regions WHERE type='division' ORDER BY {ocol()}").fetchall():
        regs += f'<optgroup label="{H(lbl(dv["name_en"], dv["name_bn"]))}">' + \
            opt(f"div:{dv['id']}", t("f_all_div", x=pname(dv["name_en"], dv["name_bn"])), cur)
        for d in c.execute(f"SELECT * FROM regions WHERE parent_id=? ORDER BY {ocol()}", (dv["id"],)):
            regs += opt(f"dist:{d['id']}", lbl(d["name_en"], d["name_bn"]), cur)
        regs += "</optgroup>"
    return regs


def dashboard(q):
    c = db()
    g = lambda k, d="": q.get(k, [d])[0]
    today = date.today()
    d_from, d_to = day_param(g, "from", today - timedelta(days=6)), day_param(g, "to", today)
    cat = g("category") if g("category") in CATEGORIES else ""
    region, pid = g("region"), g("product")
    SORTS = sorts()
    sort = g("sort") if g("sort") in SORTS else "date"
    desc = (g("dir") != "asc") if sort == "date" else (g("dir") == "desc")
    where, args = ["s.status='verified'", "s.price_date BETWEEN ? AND ?"], [d_from, d_to]
    if cat:
        where.append("p.category=?"); args.append(cat)
    if region.startswith("div:") and region[4:].isdigit():
        where.append("dv.id=?"); args.append(int(region[4:]))
    elif region.startswith("dist:") and region[5:].isdigit():
        where.append("r.id=?"); args.append(int(region[5:]))
    else:
        region = ""
    if pid.isdigit():
        where.append("p.id=?"); args.append(int(pid))
    else:
        pid = ""
    rows = c.execute(f"""SELECT s.*, p.name_en pe, p.name_bn pb, p.category, p.base_unit,
        r.name_en re, r.name_bn rb, u.name_en ue, u.name_bn ub,
        COALESCE(m.name_en, s.custom_market) me, m.name_bn mb
        FROM submissions s JOIN products p ON p.id=s.product_id
        JOIN regions r ON r.id=s.district_id JOIN regions u ON u.id=s.region_id
        JOIN regions dv ON dv.id=r.parent_id LEFT JOIN markets m ON m.id=s.market_id
        WHERE {' AND '.join(where)}
        ORDER BY {SORTS[sort]} {'DESC' if desc else 'ASC'}, s.price_date DESC, s.id DESC""", args).fetchall()

    # ---- filter form
    cats = opt("", t("f_all_types"), cat) + "".join(opt(k, cat_label(k), cat) for k in CATEGORIES)
    regs = region_opts(c, region)
    prods = opt("", t("f_all_products"), pid)
    for k in CATEGORIES:
        ps = c.execute(f"SELECT * FROM products WHERE category=? ORDER BY {ocol()}", (k,)).fetchall()
        if ps:
            prods += f'<optgroup label="{H(cat_label(k))}">' + "".join(opt(p["id"], pname(p["name_en"], p["name_bn"]), pid) for p in ps) + "</optgroup>"
    n_today, n_dist = c.execute("""SELECT COUNT(*), COUNT(DISTINCT district_id) FROM submissions
        WHERE status='verified' AND price_date=?""", (today.isoformat(),)).fetchone()
    n_mk = c.execute("SELECT COUNT(*) FROM markets").fetchone()[0]
    c.close()
    stat = lambda n, l: f'<div class=stat><div class=num>{dg(n)}</div><div class=lab>{H(l)}</div></div>'
    cta = (f'<div class=cta><a class="btn pri" href="/submit">{H(t("submit_a_price"))}</a>'
           f'<a class=btn href="/search">{H(t("compare_regions_cta"))}</a><a class=btn href="#prices">{H(t("browse_prices"))}</a></div>')
    home = hero(H(t("site_name")), t("home_sub"), t("home_eyebrow"),
                cta + f'<div class=stats>{stat(n_today, t("stat_today"))}{stat(n_dist, t("stat_districts"))}{stat(n_mk, t("stat_markets"))}</div>')
    out = f"""<div class=card id=prices><form class=row>
<label>{H(t("f_type"))}<select name=category>{cats}</select></label>
<label>{H(t("f_region"))}<select name=region>{regs}</select></label>
<label>{H(t("f_product"))}<select name=product>{prods}</select></label>
<label>{H(t("f_from"))}<input type=date name=from value="{d_from}"></label>
<label>{H(t("f_to"))}<input type=date name=to value="{d_to}"></label>
<input type=hidden name=sort value="{sort}"><input type=hidden name=dir value="{'desc' if desc else 'asc'}">
<label>&nbsp;<button>{H(t("f_show"))}</button></label></form></div>"""
    here = "/?" + qs({k: v[0] for k, v in q.items() if v and v[0]})
    sub_url = "/submit" + (f"?product={pid}" if pid else "")
    if not rows:
        return page(t("nav_prices"), out + f'<p>{H(t("no_match"))} <a href=/submit>{H(t("submit_one"))}</a>.</p><div class=msg>{H(t("empty_hint"))}</div>' + cta_btn(sub_url), here, "prices", home)

    # ---- recent prices (sortable)
    def th(label, key, cls=""):
        nd = "asc" if (sort == key and desc) else ("desc" if sort == key else ("desc" if key == "date" else "asc"))
        link = "/?" + qs({"category": cat, "region": region, "product": pid, "from": d_from, "to": d_to, "sort": key, "dir": nd})
        arrow = (" ▼" if desc else " ▲") if sort == key else ""
        return f'<th class="{cls}"><a href="{H(link)}">{H(label)}{arrow}</a>'
    out += f'<h2>{H(t("recent"))} <small>{H(t("recent_count", n=dg(len(rows)), m=dg(min(len(rows), LIST_LIMIT))))}</small></h2>'
    out += cta_btn(sub_url) + "<table><tr>" + th(t("c_date"), "date") + th(t("c_type"), "type") + th(t("c_product"), "product") \
        + th(t("c_region"), "region") + f'<th>{H(t("c_market"))}' + th(t("c_unit_price"), "price", "n") + f'<th class=n>{H(t("c_paid"))}'
    for s_ in rows[:LIST_LIMIT]:
        paid = t("paid_for", p=dg(f"{s_['price']:g}"), q=dg(f"{s_['quantity']:g}"), u=unit(s_["unit"]))
        out += (f"<tr><td>{dg(s_['price_date'])}<td>{H(cat_name(s_['category']))}"
                f"<td>{H(pname(s_['pe'], s_['pb']))}"
                f"<td>{nm(s_['re'], s_['rb'])}<br><small>{H(pname(s_['ue'], s_['ub']))}</small>"
                f"<td>{nm(s_['me'], s_['mb'])}<td class=n><b>{dg(format(s_['price_per_base'], '.1f'))}</b> <small>/{H(unit(s_['base_unit']))}</small>"
                f"<td class=n><small>{H(paid)}</small>")
    out += f'</table>' + cta_btn(sub_url) + f'<small>{H(t("unit_note"))}</small>'

    # ---- summary by product x district for the same filter
    groups = {}
    for r in rows:
        groups.setdefault((r["pe"], r["pb"], r["base_unit"], r["re"], r["rb"]), []).append(r)
    out += (f'<h2>{H(t("summary"))} <small>{H(t("same_filters"))}</small></h2><table><tr><th>{H(t("c_product"))}<th>{H(t("c_district"))}'
            f'<th class=n>{H(t("c_min"))}<th class=n>{H(t("c_median"))}<th class=n>{H(t("c_avg"))}<th class=n>{H(t("c_max"))}<th class=n>{H(t("c_n"))}<th class=n>{H(t("latest"))}')
    key = (lambda kv: (kv[0][1] or kv[0][0], kv[0][4] or kv[0][3])) if lang() == "bn" else (lambda kv: (kv[0][0], kv[0][3]))
    for (pe, pb, bu, re_, rb), rs in sorted(groups.items(), key=key):
        v = [x["price_per_base"] for x in rs]
        last = max(rs, key=lambda x: (x["price_date"], x["id"]))
        out += (f"<tr><td>{H(pname(pe, pb))} <small>/{H(unit(bu))}</small><td>{nm(re_, rb)}"
                f"<td class=n>{dg(f'{min(v):.0f}')}<td class=n>{dg(f'{statistics.median(v):.0f}')}<td class=n>{dg(f'{sum(v) / len(v):.0f}')}"
                f"<td class=n>{dg(f'{max(v):.0f}')}<td class=n>{dg(len(v))}"
                f"<td class=n>{dg(format(last['price_per_base'], '.1f'))} <small>{dg(last['price_date'])}</small>")
    out += "</table>"
    if pid:
        by_day = {}
        for r in rows:
            by_day.setdefault(r["price_date"], []).append(r["price_per_base"])
        out += (f'<h2>{H(t("daily_avg"))} <small>{H(t("this_product"))}</small></h2><table><tr><th>{H(t("c_date"))}'
                f'<th class=n>{H(t("c_avg"))}<th class=n>{H(t("c_n"))}')
        out += "".join(f"<tr><td>{dg(d)}<td class=n>{dg(f'{sum(v) / len(v):.1f}')}<td class=n>{dg(len(v))}" for d, v in sorted(by_day.items())) + "</table>"
    return page(t("nav_prices"), out, here, "prices", home)


def search_page(q):
    c = db()
    try:
        return _search_page(c, q)
    finally:
        c.close()


def _search_page(c, q):
    g = lambda k, d="": q.get(k, [d])[0].strip()
    today = date.today()
    d_from, d_to = day_param(g, "from", today - timedelta(days=29)), day_param(g, "to", today)
    if d_from > d_to:
        d_from, d_to = d_to, d_from
    term = g("q").replace("%", "").replace("_", "")[:60]
    cat = g("category") if g("category") in CATEGORIES else ""
    region = g("region")
    area_sql, area_args = "", []
    if region.startswith("div:") and region[4:].isdigit():
        area_sql, area_args = " AND dv.id=?", [int(region[4:])]
    elif region.startswith("dist:") and region[5:].isdigit():
        area_sql, area_args = " AND r.id=?", [int(region[5:])]
    else:
        region = ""
    by = g("by") if g("by") in ("division", "district", "upazila") else ("upazila" if region.startswith("dist:") else "district")
    pid = int(g("product")) if g("product").isdigit() else 0
    flt = {"category": cat, "region": region, "from": d_from, "to": d_to, "by": g("by")}
    here = "/search?" + qs({k: v[0] for k, v in q.items() if v and v[0]})
    head = hero(H(t("s_title")), t("s_sub"))
    sub_url = lambda: "/submit" + (f"?product={pid}" if pid else "")

    # a typed search term overrides a product picked earlier that doesn't match it
    matches = []
    if term:
        like = f"%{term}%"
        matches = c.execute(f"SELECT * FROM products WHERE (name_en LIKE ? OR name_bn LIKE ?){' AND category=?' if cat else ''} "
                            f"ORDER BY category, {ocol()}", (like, like) + ((cat,) if cat else ())).fetchall()
        if pid and pid not in [m["id"] for m in matches]:
            pid = 0
        if not pid and len(matches) == 1:
            pid = matches[0]["id"]

    # ---- filter form (always shown)
    allp = c.execute(f"SELECT * FROM products ORDER BY category, {ocol()}").fetchall()
    cats = opt("", t("f_all_types"), cat) + "".join(opt(k, cat_label(k), cat) for k in CATEGORIES)
    prods = f'<option value="">{H(t("s_choose"))}</option>' + "".join(
        f'<option value="{p["id"]}" data-cat="{p["category"]}"{" selected" if p["id"] == pid else ""}>{H(pname(p["name_en"], p["name_bn"]))}</option>'
        for p in allp)
    bys = "".join(opt(v, t(k), by) for v, k in (("district", "s_by_district"), ("upazila", "s_by_upazila"), ("division", "s_by_division")))
    reset = f'<a class=btn href="/search">{H(t("reset"))}</a>' if (term or g("product") or cat or region or g("from") or g("to") or g("by")) else ""
    form = (f'<div class=card><form id=sform action=/search><div class=sbox><input name=q value="{H(term)}" placeholder="{H(t("s_placeholder"))}" '
            f'autofocus autocomplete=off><button>{H(t("s_button"))}</button>{reset}</div>'
            f'<div class=row style="margin-top:.6rem">'
            f'<label>{H(t("f_type"))}<select name=category id=scat>{cats}</select></label>'
            f'<label>{H(t("f_product"))}<select name=product id=sprod>{prods}</select></label>'
            f'<label>{H(t("f_region"))}<select name=region>{region_opts(c, region)}</select></label>'
            f'<label>{H(t("f_from"))}<input type=date name=from value="{d_from}"></label>'
            f'<label>{H(t("f_to"))}<input type=date name=to value="{d_to}"></label>'
            f'<label>{H(t("s_group"))}<select name=by>{bys}</select></label></div></form></div>'
            '<script>const ct=document.getElementById("scat"),pr=document.getElementById("sprod");'
            'const P=[...pr.options].map(o=>({v:o.value,t:o.text,c:o.dataset.cat||""}));'
            'function fp(){const cur=pr.value;pr.innerHTML="";P.filter(x=>!x.v||!ct.value||x.c===ct.value).forEach(x=>{'
            'const o=new Option(x.t,x.v);o.dataset.cat=x.c;pr.add(o)});if([...pr.options].some(o=>o.value===cur))pr.value=cur}'
            'const sf=document.getElementById("sform");'
            'ct.onchange=()=>{fp();sf.submit()};'
            'pr.onchange=()=>{sf.elements.q.value="";sf.submit()};'   # a typed term would otherwise override the new pick
            '["region","from","to","by"].forEach(n=>sf.elements[n].onchange=()=>sf.submit());fp();</script>')

    def chips(ps):
        keep = {k: v for k, v in flt.items() if v}
        return '<div class=chips>' + "".join(
            f'<a class=chip href="/search?{H(qs({**keep, "product": p["id"], "q": term}))}">{H(pname(p["name_en"], p["name_bn"]))}'
            f'<small>{H(cat_name(p["category"]))}</small></a>' for p in ps) + '</div>'

    # ---- no product chosen yet: let the user pick one
    prod = next((p for p in allp if p["id"] == pid), None)
    if not prod:
        out = form
        if term and matches:
            out += f'<p>{H(t("s_found", n=dg(len(matches))))}</p>' + chips(matches)
        else:
            if term:
                out += f'<p>{H(t("s_none", q=term))}</p>'
            out += f'<h3>{H(t("s_all"))}</h3>'
            for k in CATEGORIES:
                if cat and k != cat:
                    continue
                ps = [p for p in allp if p["category"] == k]
                if ps:
                    out += f'<p style="margin:1rem 0 0"><small>{H(cat_label(k))}</small></p>' + chips(ps)
        return page(t("nav_search"), out, here, "search", head)

    # ---- comparison for the chosen product
    grp = {"division": "dv", "district": "r", "upazila": "u"}[by]
    rows = c.execute(f"""SELECT {grp}.id gid, {grp}.name_en ge, {grp}.name_bn gb, r.id did, s.price_per_base v, s.price_date d, s.id sid,
        r.name_en re, r.name_bn rb, COALESCE(m.name_en, s.custom_market) me, m.name_bn mb
        FROM submissions s JOIN regions r ON r.id=s.district_id JOIN regions u ON u.id=s.region_id
        JOIN regions dv ON dv.id=r.parent_id LEFT JOIN markets m ON m.id=s.market_id
        WHERE s.status='verified' AND s.product_id=? AND s.price_date BETWEEN ? AND ?{area_sql}""",
                    (pid, d_from, d_to, *area_args)).fetchall()
    area = c.execute("SELECT name_en, name_bn FROM regions WHERE id=?", (int(region.split(":")[1]),)).fetchone() if region else None
    scope = " · ".join(filter(None, [pname(*area) if area else t("f_all_bd"), f"{dg(d_from)} – {dg(d_to)}"]))
    out = form + f'<h2>{H(pname(prod["name_en"], prod["name_bn"]))} <small>{H(cat_name(prod["category"]))} · {H(scope)}</small></h2>'
    if not rows:
        return page(t("nav_search"), out + f'<p>{H(t("s_empty"))}</p><div class=msg>{H(t("empty_hint"))}</div>' + cta_btn(sub_url()), here, "search", head)
    groups = {}
    for r in rows:
        groups.setdefault((r["gid"], r["ge"], r["gb"]), []).append(r)
    newest = lambda rs: max(rs, key=lambda x: (x["d"], x["sid"]))
    stats = sorted(((k, min(x["v"] for x in rs), statistics.median([x["v"] for x in rs]), sum(x["v"] for x in rs) / len(rs),
                     max(x["v"] for x in rs), len(rs), newest(rs), rs[0]) for k, rs in groups.items()), key=lambda x: x[2])
    lo, hi, last = stats[0], stats[-1], newest(rows)
    allmed = statistics.median([r["v"] for r in rows])
    ul = unit(prod["base_unit"])
    money = lambda x: dg(f"{x:.1f}" if x < 100 else f"{x:.0f}")
    tile = lambda cls, k, v, sub="": f'<div class="tile {cls}"><div class=k>{H(k)}</div><div class=v>{v}</div><small>{sub}</small></div>'
    spread = (hi[2] / lo[2] - 1) * 100 if len(stats) > 1 and lo[2] else 0
    gname = lambda k, r: nm(k[1], k[2]) + (f' <small>{nm(r["re"], r["rb"])}</small>' if by == "upazila" else "")
    out += '<div class=tiles>' + tile("lo", t("s_cheapest_r"), money(lo[2]), f'{gname(lo[0], lo[7])} · {H(t("s_median_per", u=ul))}') \
        + tile("hi", t("s_priciest_r"), money(hi[2]), f'{gname(hi[0], hi[7])} · {H(t("s_median_per", u=ul))}') \
        + tile("", t("s_spread"), dg(f"{spread:.0f}") + "%", H(t("s_vs"))) \
        + tile("", t("s_national"), money(allmed), H(t("s_median_per", u=ul))) \
        + tile("", t("s_latest"), money(last["v"]), f'{H(t("s_single"))}: {nm(last["me"], last["mb"])}, {nm(last["re"], last["rb"])} · {dg(last["d"])}') + '</div>'
    out += cta_btn(sub_url()) + (f'<table><tr><th>#<th>{H(t("c_region"))}<th class=n>{H(t("c_median"))} <small>({H(t("bdt"))}/{H(ul)})</small><th style="min-width:140px">'
            f'<th class=n>{H(t("c_min"))}<th class=n>{H(t("c_avg"))}<th class=n>{H(t("c_max"))}<th class=n>{H(t("s_vs"))}<th class=n>{H(t("c_n"))}<th class=n>{H(t("latest"))}<th>')
    for i, (key, mn, md, av, mx, n, lt, first) in enumerate(stats, 1):
        badge = (f'<span class="badge lo">{H(t("s_cheapest"))}</span>' if i == 1 and len(stats) > 1 else
                 f'<span class="badge hi">{H(t("s_priciest"))}</span>' if i == len(stats) and len(stats) > 1 else "")
        vs = f"+{(md / lo[2] - 1) * 100:.0f}%" if i > 1 and lo[2] else "-"
        target = f"div:{key[0]}" if by == "division" else f"dist:{key[0] if by == 'district' else first['did']}"
        link = "/?" + qs({"product": pid, "region": target, "from": d_from, "to": d_to})
        out += (f'<tr><td>{dg(i)}<td>{gname(key, first)}{badge}<td class=n><b>{money(md)}</b>'
                f'<td><div class=bar><i style="width:{md / hi[2] * 100:.0f}%"></i></div>'
                f'<td class=n>{money(mn)}<td class=n>{money(av)}<td class=n>{money(mx)}<td class=n>{dg(vs)}<td class=n>{dg(n)}'
                f'<td class=n>{money(lt["v"])} <small>{dg(lt["d"])}</small>'
                f'<td><a href="{H(link)}">{H(t("s_detail"))} →</a>')
    out += '</table>' + cta_btn(sub_url()) + f'<small>{H(t("s_note"))}</small>'
    return page(t("nav_search"), out, here, "search", head)


def geo_tree(c):
    """division > district > upazila > markets, as nested lists for the form's cascading dropdowns."""
    def kids(parent):
        return c.execute(f"SELECT * FROM regions WHERE parent_id IS ? ORDER BY {ocol()}", (parent,)).fetchall()
    L = lambda r: lbl(r["name_en"], r["name_bn"])
    tree = []
    for dv in kids(None):
        dists = []
        for d in kids(dv["id"]):
            upz = []
            for u in kids(d["id"]):
                ms = c.execute(f"SELECT id,name_en,name_bn FROM markets WHERE region_id=? ORDER BY {ocol()}", (u["id"],))
                upz.append([u["id"], L(u), [[m[0], lbl(m[1], m[2])] for m in ms]])
            dists.append([d["id"], L(d), upz])
        tree.append([dv["id"], L(dv), dists])
    return tree


def submit_page(msg=None, ok=True, form=None):
    form = form or {}
    c = db()
    prods = c.execute(f"SELECT * FROM products ORDER BY category, {ocol()}").fetchall()
    units = c.execute("SELECT * FROM unit_conversions").fetchall()
    tree = json.dumps(geo_tree(c), ensure_ascii=False).replace("</", "<\\/")
    c.close()
    sel = lambda k, v: " selected" if str(form.get(k, "")) == str(v) else ""
    cat_opts = f'<option value="">{H(t("f_all_types"))}</option>' + "".join(
        f'<option value="{k}"{sel("category", k)}>{H(cat_label(k))}</option>' for k in CATEGORIES)
    po = "".join(f'<option value="{p["id"]}" data-cat="{p["category"]}" data-base="{p["base_unit"]}" data-def="{p["default_unit"]}"{sel("product", p["id"])}>{H(pname(p["name_en"], p["name_bn"]))} ({H(unit(p["base_unit"]))})</option>' for p in prods)
    uo = "".join(f'<option value="{u["unit"]}" data-base="{u["base_unit"]}"{sel("unit", u["unit"])}>{H(unit(u["unit"]))}</option>' for u in units)
    banner = f'<div class="msg{"" if ok else " err"}">{H(msg)}</div>' if msg else ""
    v = lambda k: H(form.get(k, ""))
    email = getattr(CTX, "email", None)
    who = (t("who_in", p=H(auth.mask_email(email))) if email else
           t("who_anon") + f" <a href='#' onclick=\"document.getElementById('login').showModal();return false\">{H(t('login'))}</a> {H(t('who_login'))}")
    pre = json.dumps({k: form.get(k, "") for k in ("division", "district", "upazila", "market")})
    other = json.dumps(t("f_other_market"), ensure_ascii=False)
    return page(t("nav_submit"), f"""{banner}<div class=card><p style="margin-top:0"><small>{who}</small></p><form method=post action=/submit>
<div class=row>
<label>{H(t("f_type"))}<select name=category id=category>{cat_opts}</select></label>
<label>{H(t("f_product"))}<select name=product id=product>{po}</select></label>
<label>{H(t("seen_on"))}<input type=date name=date value="{v('date') or date.today().isoformat()}" min="{(date.today() - timedelta(days=MAX_BACKDATE)).isoformat()}" max="{date.today().isoformat()}" required></label></div>
<div class=row>
<label>{H(t("f_division"))}<select name=division id=division></select></label>
<label>{H(t("f_district"))}<select name=district id=district></select></label>
<label>{H(t("f_upazila"))}<select name=upazila id=upazila></select></label></div>
<label>{H(t("f_market"))}<select name=market id=market></select></label>
<label id=cm_l style="display:none">{H(t("f_market_name"))}<input name=custom_market id=cm maxlength=80 value="{v('custom_market')}"></label>
<div class=row>
<label>{H(t("f_total"))}<input name=price type=number step=any min=0 value="{v('price')}" required></label>
<label>{H(t("f_qty"))}<input name=quantity type=number step=any min=0 value="{v('quantity')}" placeholder="{H(t("f_qty_ph"))}" required></label>
<label>{H(t("f_unit"))}<select name=unit id=unit>{uo}</select></label></div>
<small>{H(t("f_calc"))}</small>
<label>{H(t("f_note"))}<input name=note maxlength=200 value="{v('note')}"></label>
<p><button>{H(t("f_submit"))}</button></p></form></div>
<script>
const T={tree},PRE={pre},OTHER={other},$=id=>document.getElementById(id);
function fill(sel,items,keep,blank){{sel.innerHTML='';if(blank)sel.add(new Option(blank,''));
 items.forEach(i=>sel.add(new Option(i[1],i[0])));if(keep)sel.value=keep}}
const dv=$('division'),di=$('district'),up=$('upazila'),mk=$('market');
const cur=(list,id)=>(list.find(x=>String(x[0])===String(id))||[0,0,[]])[2];
function onDiv(k){{fill(di,cur(T,dv.value),k);onDist(PRE.upazila)}}
function onDist(k){{fill(up,cur(cur(T,dv.value),di.value),k);onUpz(PRE.market)}}
function onUpz(k){{const ms=cur(cur(cur(T,dv.value),di.value),up.value);fill(mk,ms.concat([['',OTHER]]),k);onMk()}}
function onMk(){{$('cm_l').style.display=mk.value===''?'block':'none';$('cm').required=mk.value===''}}
fill(dv,T,PRE.division);onDiv(PRE.district);
dv.onchange=()=>{{PRE.upazila=PRE.market='';onDiv()}};di.onchange=()=>{{PRE.market='';onDist()}};
up.onchange=()=>onUpz();mk.onchange=onMk;
const p=$('product'),u=$('unit'),ct=$('category');
const P=[...p.options].map(o=>({{v:o.value,t:o.text,b:o.dataset.base,d:o.dataset.def,c:o.dataset.cat}}));
function f(){{const o=p.selectedOptions[0];if(!o)return;
 for(const x of u.options)x.hidden=x.disabled=x.dataset.base!==o.dataset.base;
 if(u.selectedOptions[0].disabled)u.value=o.dataset.def}}
function fp(){{const cur=p.value;p.innerHTML='';
 P.filter(x=>!ct.value||x.c===ct.value).forEach(x=>{{const o=new Option(x.t,x.v);o.dataset.base=x.b;o.dataset.def=x.d;p.add(o)}});
 if([...p.options].some(o=>o.value===cur))p.value=cur;f()}}
ct.onchange=fp;p.onchange=f;fp();</script>""", "/submit", "submit", hero(H(t("sub_title")), t("sub_sub")))


def admin_page(msg=None):
    c = db()
    q = """SELECT s.*, p.name_en pe, p.name_bn pb, m.name_en mn_en, m.name_bn mn_bn, u.name_en ue, u.name_bn ub
        FROM submissions s JOIN products p ON p.id=s.product_id LEFT JOIN markets m ON m.id=s.market_id
        JOIN regions u ON u.id=s.region_id """
    rows = c.execute(q + "WHERE s.status IN ('flagged','pending') ORDER BY s.id DESC").fetchall()
    recent = c.execute(q + "ORDER BY s.id DESC LIMIT 15").fetchall()
    c.close()
    mk = lambda s: nm(s["mn_en"], s["mn_bn"]) if s["market_id"] else f'{H(s["custom_market"])} <small>{H(t("a_typed"))}</small>'
    qty = lambda s: f"{dg(format(s['price'], 'g'))} / {dg(format(s['quantity'], 'g'))} {H(unit(s['unit']))}"
    out = (f'<div class=msg>{H(msg)}</div>' if msg else "") + f'<h2>{H(t("a_queue"))}</h2>'
    if not rows:
        out += f'<p>{H(t("a_nothing"))}</p>'
    else:
        out += (f'<table><tr><th>{H(t("c_product"))}<th>{H(t("c_market"))}<th class=n>{H(t("a_total_qty"))}'
                f'<th class=n>{H(t("c_unit_price"))}<th>{H(t("a_why"))}<th>')
        for s in rows:
            add = f'<button class=sm name=do value=addmarket>{H(t("a_approve_add"))}</button> ' if not s["market_id"] else ""
            out += (f"<tr><td>{H(pname(s['pe'], s['pb']))}<td>{mk(s)}, {H(pname(s['ue'], s['ub']))}<td class=n>{qty(s)}"
                    f"<td class=n>{dg(format(s['price_per_base'], '.1f'))}<td class=flag>{H(reason_text(s['flag_reason']))}"
                    f"<td><form method=post action=/admin style='display:inline'>"
                    f"<input type=hidden name=id value={s['id']}>{add}<button class=sm name=do value=verified>{H(t('a_approve'))}</button> "
                    f"<button class=sm name=do value=rejected>{H(t('a_reject'))}</button></form>")
        out += "</table>"
    out += (f'<h2>{H(t("a_latest"))}</h2><table><tr><th>{H(t("c_date"))}<th>{H(t("c_product"))}<th>{H(t("c_market"))}'
            f'<th class=n>{H(t("a_total_qty"))}<th class=n>{H(t("c_unit_price"))}<th>{H(t("a_by"))}<th>{H(t("a_status"))}')
    for s in recent:
        by = H(t("r_anon")) if s["anonymous"] else H(auth.mask_email(s["submitter"]))
        out += (f"<tr><td>{dg(s['price_date'])}<td>{H(pname(s['pe'], s['pb']))}<td>{mk(s)}<td class=n>{qty(s)}"
                f"<td class=n>{dg(format(s['price_per_base'], '.1f'))}<td>{by}<td>{H(t('st_' + s['status']))}")
    return page(t("nav_admin"), out + "</table>", "/admin", "admin", hero(H(t("a_title")), t("a_sub")))


def admin_action(form):
    c = db()
    try:
        do, sid = form.get("do"), form.get("id")
        if do in ("verified", "rejected"):
            c.execute("UPDATE submissions SET status=? WHERE id=?", (do, sid))
        elif do == "addmarket":
            s = c.execute("SELECT * FROM submissions WHERE id=? AND market_id=0", (sid,)).fetchone()
            if not s:
                return t("a_not_typed")
            m = c.execute("SELECT id FROM markets WHERE region_id=? AND lower(name_en)=lower(?)",
                          (s["region_id"], s["custom_market"])).fetchone()
            mid = m[0] if m else c.execute(
                "INSERT INTO markets(name_en,name_bn,region_id,district_id,type) VALUES(?,?,?,?,'retail')",
                (s["custom_market"], "", s["region_id"], s["district_id"])).lastrowid
            c.execute("UPDATE submissions SET status='verified', market_id=?, custom_market='' WHERE id=?", (mid, sid))
        else:
            return t("a_unknown")
        c.commit()
        return t("a_done", x=t("st_" + do) if do in ("verified", "rejected") else t("a_approve_add"))
    except sqlite3.IntegrityError:
        return t("a_merge")
    finally:
        c.close()


def not_found():
    return page(t("nf_title"), f'<p>{H(t("nf_body"))} <a href=/>{H(t("nf_back"))}</a>.</p>', "/", "", hero("404", t("nf_title")))


# ---------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    def send(self, body, code=200, headers=()):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for h in headers:
            self.send_header(*h)
        self.end_headers()
        self.wfile.write(data)

    STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
    TYPES = {".svg": "image/svg+xml", ".ico": "image/x-icon", ".png": "image/png"}

    def send_static(self, name):
        path = os.path.join(self.STATIC, name)       # basename only: no directory traversal
        ext = os.path.splitext(name)[1]
        if ext not in self.TYPES or not os.path.isfile(path):
            return self.send(not_found(), 404)
        data = open(path, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", self.TYPES[ext])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, to, headers=()):
        to = to if to.startswith("/") and not to.startswith("//") else "/"
        self.send_response(303)
        self.send_header("Location", to)
        for h in headers:
            self.send_header(*h)
        self.end_headers()

    def client_ip(self):
        if TRUST_PROXY and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[-1].strip()    # the entry our own proxy appended
        return self.client_address[0]

    def load_user(self):
        # cookie names are prefixed: cookies are shared across ports on 127.0.0.1, so other local apps
        # (or an older run of this one) must not be able to change the language or log-in state
        CTX.email, CTX.lang, session = None, DEFAULT_LANG, ""
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "ab_session":
                session = v
            elif k == "ab_lang" and v in ("bn", "en"):
                CTX.lang = v
        self.session = session
        if session:
            c = db()
            try:
                CTX.email = auth.session_email(c, session)
            finally:
                c.close()

    def cookie(self, name, value, max_age=None, http_only=True):
        flags = "Path=/; SameSite=Lax" + ("; HttpOnly" if http_only else "") + \
            (f"; Max-Age={max_age}" if max_age is not None else "") + ("; Secure" if SETTINGS["base_url"].startswith("https://") else "")
        return ("Set-Cookie", f"{name}={value}; {flags}")

    def admin_allowed(self):
        """Moderators are the emails in ADMIN_EMAILS. With none configured, only --dev opens /admin."""
        return (CTX.email in ADMIN_EMAILS) if ADMIN_EMAILS else SETTINGS["dev"]

    def denied(self):
        msg = t("a_denied") if ADMIN_EMAILS else t("a_not_set")
        self.send(page(t("a_denied_title"), f'<div class="msg err">{H(msg)}</div>', "/admin", "admin", hero(H(t("a_denied_title")), "")), 403)

    def do_GET(self):
        self.load_user()
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/":
            self.send(dashboard(q))
        elif u.path == "/search":
            self.send(search_page(q))
        elif u.path == "/submit":
            pre = q.get("product", [""])[0]
            self.send(submit_page(form={"product": pre} if pre.isdigit() else None))
        elif u.path == "/admin":
            self.send(admin_page()) if self.admin_allowed() else self.denied()
        elif u.path == "/auth":
            self.auth_confirm(q.get("token", [""])[0])
        elif u.path.startswith("/static/") or u.path == "/favicon.ico":
            self.send_static(os.path.basename(u.path))
        elif u.path == "/lang":
            new = q.get("l", [DEFAULT_LANG])[0]
            new = new if new in ("bn", "en") else DEFAULT_LANG
            self.redirect(q.get("next", ["/"])[0], [self.cookie("ab_lang", new, 31536000, http_only=False)])
        else:
            self.send(not_found(), 404)

    # ---- email login: request a link -> open it (GET shows a button) -> confirm (POST) -> session
    def auth_confirm(self, token):
        c = db()
        try:
            found = auth.peek_link(c, token)
        finally:
            c.close()
        if not found:
            return self.send(page(t("auth_title"), f'<div class="msg err">{H(t("auth_bad"))}</div>', "/", "", hero(H(t("auth_title")), "")), 400)
        body = (f'<div class=card><p>{t("auth_body", e=H(auth.mask_email(found[0])))}</p><form method=post action=/auth>'
                f'<input type=hidden name=token value="{H(token)}"><button>{H(t("login"))}</button></form></div>')
        self.send(page(t("auth_title"), body, "/", "", hero(H(t("auth_title")), "")))

    def start_login(self, form):
        nxt = form.get("next", "/")
        nxt = nxt if nxt.startswith("/") and not nxt.startswith("//") else "/"
        typed = auth.clean_email(form.get("email"))
        c = db()
        try:
            status, token = auth.create_link(c, typed, nxt, hashlib.sha256(self.client_ip().encode()).hexdigest()[:12])
        finally:
            c.close()
        if status != "ok":
            key, code = ("login_bad", 400) if status == "invalid" else ("login_limit", 429)
            return self.send(page(t("login"), f'<div class="msg err">{H(t(key))}</div>', "/", "", hero(H(t("login_title")), "")), code)
        link = f'{SETTINGS["base_url"]}/auth?token={token}'
        how = auth.deliver(typed, t("mail_subject"), t("mail_body", m=dg(auth.TOKEN_MINUTES), link=link))
        body = f'<div class=card><p>{H(t("chk_body", e=typed, m=dg(auth.TOKEN_MINUTES)))}</p>'
        if how == "console":
            body += f'<p class=flag>{H(t("chk_console"))}</p>'
            if SETTINGS["dev"]:                     # never on a real server: anyone could read other people's links
                body += f'<p><small>{H(t("chk_dev"))}</small><br><a href="{H(link)}">{H(link)}</a></p>'
        self.send(page(t("chk_title"), body + "</div>", "/", "", hero(H(t("chk_title")), "")))

    def finish_login(self, form):
        c = db()
        try:
            used = auth.use_link(c, form.get("token", ""))
            if not used:
                return self.send(page(t("auth_title"), f'<div class="msg err">{H(t("auth_bad"))}</div>', "/", "", hero(H(t("auth_title")), "")), 400)
            session = auth.start_session(c, used[0])
        finally:
            c.close()
        self.redirect(used[1] or "/", [self.cookie("ab_session", session, auth.SESSION_DAYS * 86400)])

    def do_POST(self):
        self.load_user()
        try:
            n = min(int(self.headers.get("Content-Length", 0)), 100_000)
        except ValueError:
            n = 0
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode(errors="replace")).items()}
        if self.path == "/login":
            self.start_login(form)
        elif self.path == "/auth":
            self.finish_login(form)
        elif self.path == "/logout":
            c = db()
            try:
                auth.end_session(c, self.session)
            finally:
                c.close()
            self.redirect(form.get("next", "/"), [self.cookie("ab_session", "", 0)])
        elif self.path == "/submit":
            ip = hashlib.sha256(self.client_ip().encode()).hexdigest()[:12]
            ok, msg = add_submission(form, CTX.email, ip)
            self.send(submit_page(msg, ok, {} if ok else form), 200 if ok else 400)
        elif self.path == "/admin":
            self.send(admin_page(admin_action(form))) if self.admin_allowed() else self.denied()
        else:
            self.send(not_found(), 404)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--demo", action="store_true", help="seed fake data for the last 14 days")
    ap.add_argument("--reset", action="store_true", help="delete local DB first")
    ap.add_argument("--dev", action="store_true", help="show login links on the page; open /admin when ADMIN_EMAILS is unset")
    a = ap.parse_args()
    SETTINGS["dev"] = a.dev
    if not os.environ.get("BASE_URL"):
        SETTINGS["base_url"] = f"http://127.0.0.1:{a.port}"
    if a.reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()
    if a.demo:
        seed_demo()
    print(f"http://127.0.0.1:{a.port}  (db: {DB_PATH})")
    print(f"login links: {'emailed' if auth.smtp_configured() else ('shown on the page (--dev)' if a.dev else 'printed here (no SMTP)')}; "
          f"moderators: {', '.join(sorted(ADMIN_EMAILS)) if ADMIN_EMAILS else ('anyone (--dev)' if a.dev else 'nobody - set ADMIN_EMAILS')}")
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()
