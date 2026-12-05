"""UI language for Ajker Bazar: Bangla (default) or English, chosen per request from the `lang` cookie.

t("key", n=3)      translated UI string, formatted with keyword args
dg("12.5")         digits in Bangla numerals when the UI is Bangla
nm(en, bn)         entity name as escaped HTML, in the current language only
lbl(en, bn)        the same as plain text (for <option> labels)
Nothing is ever shown in both languages at once. If a name is missing in the current language
(e.g. a market an admin added without a Bangla name) the other language is used as a fallback.
"""
import threading
from html import escape as H

CTX = threading.local()   # per request: CTX.lang ("bn"|"en"), CTX.phone (logged-in contributor or None)
DEFAULT_LANG = "bn"


def lang():
    return getattr(CTX, "lang", DEFAULT_LANG)


# key: (English, Bangla)
TR = {
    # navigation / chrome
    "site_name": ("Ajker Bazar", "আজকের বাজার"),
    "nav_prices": ("Prices", "দাম"), "nav_search": ("Search", "খুঁজুন"),
    "nav_submit": ("Submit price", "দাম জানান"), "nav_admin": ("Moderation", "মডারেশন"),
    "login": ("Log in", "লগ ইন"), "logout": ("Log out", "লগ আউট"), "cancel": ("Cancel", "বাতিল"),
    "other_lang": ("বাংলা", "English"), "menu": ("Menu", "মেনু"),
    "login_title": ("Log in or sign up", "লগ ইন বা সাইন আপ"), "login_email": ("Email", "ইমেইল"),
    "login_hint": ("We'll email you a one-time link. No password needed, and your account is created the first time you use it.",
                   "আমরা আপনাকে একটি এককালীন লিংক ইমেইল করব। পাসওয়ার্ড লাগবে না; প্রথমবার ব্যবহার করলেই অ্যাকাউন্ট তৈরি হবে।"),
    "login_send": ("Email me a link", "লিংক পাঠান"),
    "login_bad": ("Enter a valid email address.", "সঠিক ইমেইল ঠিকানা দিন।"),
    "login_limit": ("Too many requests. Please try again in an hour.", "অনেকগুলো অনুরোধ হয়েছে। এক ঘণ্টা পরে আবার চেষ্টা করুন।"),
    "chk_title": ("Check your email", "আপনার ইমেইল দেখুন"),
    "chk_body": ("If {e} is a valid address, a login link is on its way. It works once and expires in {m} minutes. Check spam if you don't see it.",
                 "{e} ঠিকানাটি সঠিক হলে একটি লগ ইন লিংক পাঠানো হয়েছে। এটি একবারই কাজ করে এবং {m} মিনিট পরে মেয়াদ শেষ হয়। না পেলে স্প্যাম দেখুন।"),
    "chk_console": ("Email isn't set up on this server, so nothing was sent. The link was printed in the server console.",
                    "এই সার্ভারে ইমেইল সেট করা নেই, তাই কিছু পাঠানো হয়নি। লিংকটি সার্ভার কনসোলে ছাপা হয়েছে।"),
    "chk_dev": ("Development mode: email isn't set up, so here is your link:", "ডেভেলপমেন্ট মোড: ইমেইল সেট করা নেই, তাই আপনার লিংক এখানে:"),
    "auth_title": ("Confirm log in", "লগ ইন নিশ্চিত করুন"),
    "auth_body": ("Tap the button to log in as <b>{e}</b>.", "<b>{e}</b> হিসেবে লগ ইন করতে বোতামে চাপ দিন।"),
    "auth_bad": ("This link is invalid, expired or already used. Request a new one.",
                 "এই লিংকটি সঠিক নয়, মেয়াদ শেষ বা আগেই ব্যবহার করা হয়েছে। নতুন লিংক চেয়ে নিন।"),
    "mail_subject": ("Your login link for Ajker Bazar", "আজকের বাজারে লগ ইন করার লিংক"),
    "mail_body": ("Open this link to log in (it works once and expires in {m} minutes):\n\n{link}\n\nIf you didn't ask for this, ignore this email.",
                  "লগ ইন করতে এই লিংকটি খুলুন (এটি একবারই কাজ করে এবং {m} মিনিট পরে মেয়াদ শেষ হয়):\n\n{link}\n\nআপনি অনুরোধ না করে থাকলে এই ইমেইল উপেক্ষা করুন।"),
    "a_denied_title": ("Moderators only", "শুধু মডারেটরদের জন্য"),
    "a_denied": ("Log in with a moderator email to open this page.", "এই পাতা খুলতে মডারেটরের ইমেইল দিয়ে লগ ইন করুন।"),
    "a_not_set": ("No moderator is configured on this server. Set the ADMIN_EMAILS environment variable.",
                  "এই সার্ভারে কোনো মডারেটর ঠিক করা নেই। ADMIN_EMAILS এনভায়রনমেন্ট ভ্যারিয়েবল সেট করুন।"),
    "footer_blurb": ("Crowdsourced daily prices of vegetables, fish, meat and groceries from markets across Bangladesh.",
                     "সারা বাংলাদেশের বাজার থেকে সবজি, মাছ, মাংস ও মুদি পণ্যের দৈনিক দাম, মানুষের দেওয়া তথ্যে।"),
    "browse": ("Browse", "দেখুন"), "recent_prices_link": ("Recent prices", "সাম্প্রতিক দাম"),
    "submit_now": ("Submit a price now", "এখনই দাম জানান"),
    "contribute": ("Contribute", "অবদান রাখুন"), "submit_a_price": ("Submit a price", "দাম জানান"),
    "copyright": ("Ajker Bazar. Local prototype.", "আজকের বাজার। লোকাল প্রোটোটাইপ।"),
    "nf_title": ("Page not found", "পাতাটি পাওয়া যায়নি"),
    "nf_body": ("That page doesn't exist.", "ওই পাতাটি নেই।"), "nf_back": ("Back to prices", "দামের পাতায় ফিরুন"),
    # home
    "home_eyebrow": ("Daily prices · Bangladesh", "দৈনিক দাম · বাংলাদেশ"),
    "home_sub": ("What vegetables, fish, meat and groceries cost today, reported by people at the market.",
                 "আজ সবজি, মাছ, মাংস ও মুদি পণ্যের দাম কত, বাজারের মানুষদের দেওয়া তথ্য থেকে।"),
    "browse_prices": ("Browse prices", "দাম দেখুন"), "compare_regions_cta": ("Compare regions", "অঞ্চল তুলনা করুন"),
    "stat_today": ("Prices today", "আজকের দাম"), "stat_districts": ("Districts reporting", "যেসব জেলা থেকে তথ্য এসেছে"),
    "stat_markets": ("Markets listed", "তালিকাভুক্ত বাজার"),
    "f_type": ("Product type", "পণ্যের ধরন"), "f_all_types": ("All types", "সব ধরন"),
    "f_region": ("Region", "অঞ্চল"), "f_all_bd": ("All Bangladesh", "সারা বাংলাদেশ"),
    "f_all_div": ("All {x} division", "{x} বিভাগের সব"),
    "f_product": ("Product", "পণ্য"), "f_all_products": ("All products", "সব পণ্য"),
    "f_from": ("From", "শুরু"), "f_to": ("To", "শেষ"), "f_show": ("Show", "দেখুন"),
    "no_match": ("No verified prices match. Widen the dates or", "এই শর্তে যাচাইকৃত কোনো দাম নেই। তারিখের পরিসর বাড়ান বা"),
    "submit_one": ("submit one", "একটি দাম জানান"),
    "recent": ("Recent prices", "সাম্প্রতিক দাম"),
    "recent_count": ("({n} in range, showing {m})", "(পরিসরে {n}টি, দেখানো হচ্ছে {m}টি)"),
    "c_date": ("Date", "তারিখ"), "c_type": ("Type", "ধরন"), "c_product": ("Product", "পণ্য"),
    "c_region": ("Region", "অঞ্চল"), "c_market": ("Market", "বাজার"), "c_unit_price": ("Unit price", "একক দাম"),
    "c_paid": ("Paid", "পরিশোধ"), "paid_for": ("{p} for {q} {u}", "{q} {u} এর জন্য {p}"),
    "unit_note": ("Unit price in BDT = total price / quantity, converted to kg / litre / piece.",
                  "একক দাম (টাকা) = মোট দাম ÷ পরিমাণ, কেজি / লিটার / পিসে রূপান্তর করা।"),
    "summary": ("Summary", "সারসংক্ষেপ"), "same_filters": ("(same filters)", "(একই ফিল্টার)"),
    "c_district": ("District", "জেলা"), "c_min": ("Min", "সর্বনিম্ন"), "c_median": ("Median", "মধ্যমা"),
    "c_avg": ("Avg", "গড়"), "c_max": ("Max", "সর্বোচ্চ"), "c_n": ("N", "সংখ্যা"),
    "daily_avg": ("Daily average", "দৈনিক গড়"), "this_product": ("(this product, these filters)", "(এই পণ্য, এই ফিল্টার)"),
    # search / compare
    "s_title": ("Search prices", "দাম খুঁজুন"),
    "s_sub": ("Find a product and compare what it costs in different regions.",
              "একটি পণ্য খুঁজুন আর অঞ্চলভেদে এর দাম তুলনা করুন।"),
    "s_placeholder": ("e.g. tomato", "যেমন: টমেটো"), "s_button": ("Search", "খুঁজুন"),
    "s_found": ("{n} products found", "{n}টি পণ্য পাওয়া গেছে"),
    "s_none": ("No product matches “{q}”. Pick one from the list below.", "“{q}” নামে কোনো পণ্য নেই। নিচের তালিকা থেকে বেছে নিন।"),
    "s_all": ("All products", "সব পণ্য"),
    "reset": ("Reset", "রিসেট"), "latest": ("Latest", "সর্বশেষ"),
    "s_latest": ("Latest reported price", "সর্বশেষ জানানো দাম"),
    "s_group": ("Group by", "গ্রুপ"), "s_detail": ("Details", "বিস্তারিত"),
    "s_cheapest_r": ("Cheapest region", "সবচেয়ে সস্তা অঞ্চল"), "s_priciest_r": ("Priciest region", "সবচেয়ে দামি অঞ্চল"),
    "s_median_per": ("median per {u}", "মধ্যমা, প্রতি {u}"), "s_single": ("single report", "একটি তথ্য"),
    "s_by_upazila": ("Upazila", "উপজেলা"), "s_choose": ("— choose a product —", "— পণ্য বাছুন —"),
    "s_by_district": ("District", "জেলা"), "s_by_division": ("Division", "বিভাগ"),
    "empty_hint": ("Nothing here yet. Anonymous and new-market submissions wait for approval in Moderation; log in to publish directly. For sample data, restart the app with: python3 app.py --demo",
                   "এখানে এখনো কিছু নেই। নামহীন ও নতুন বাজারের জমা মডারেশনে অনুমোদনের অপেক্ষায় থাকে; সরাসরি প্রকাশ করতে লগ ইন করুন। নমুনা তথ্য পেতে অ্যাপটি এভাবে চালু করুন: python3 app.py --demo"),
    "s_empty": ("No verified prices for this product in the chosen period.", "নির্বাচিত সময়ে এই পণ্যের কোনো যাচাইকৃত দাম নেই।"),
    "s_cheapest": ("Cheapest", "সবচেয়ে সস্তা"), "s_priciest": ("Priciest", "সবচেয়ে দামি"),
    "s_spread": ("Spread", "ব্যবধান"), "s_national": ("Overall median", "সামগ্রিক মধ্যমা"),
    "s_vs": ("vs cheapest", "সবচেয়ে সস্তার তুলনায়"), "s_per": ("per {u}", "প্রতি {u}"),
    "s_note": ("Cheapest, priciest and the bars compare each region's median unit price over the chosen dates, cheapest first. "
               "The latest price and the Max column are single reports, so they can be above or below a median. Regions with few prices are less reliable.",
               "সবচেয়ে সস্তা, সবচেয়ে দামি ও বারগুলো নির্বাচিত তারিখে প্রতি অঞ্চলের একক দামের মধ্যমা তুলনা করে, সস্তা থেকে দামি ক্রমে। "
               "সর্বশেষ দাম ও সর্বোচ্চ কলাম একটি করে তথ্য, তাই মধ্যমার চেয়ে বেশি বা কম হতে পারে। কম দামের তথ্য থাকা অঞ্চল কম নির্ভরযোগ্য।"),
    # submit
    "sub_title": ("Submit a price", "দাম জানান"),
    "sub_sub": ("Enter the total you paid and how much you got. We work out the unit price.",
                "মোট কত দিয়েছেন আর কতটুকু পেয়েছেন লিখুন। একক দাম আমরা হিসাব করে নেব।"),
    "who_in": ("Submitting as <b>{p}</b>: prices go live unless flagged.",
               "<b>{p}</b> হিসেবে জমা দিচ্ছেন: সমস্যা ধরা না পড়লে দাম সরাসরি প্রকাশিত হবে।"),
    "who_anon": ("Submitting <b>anonymously</b>: your price is held for review.",
                 "<b>নাম প্রকাশ না করে</b> জমা দিচ্ছেন: আপনার দাম যাচাইয়ের জন্য অপেক্ষায় থাকবে।"),
    "who_login": ("to skip the wait.", "অপেক্ষা এড়াতে।"),
    "seen_on": ("Price seen on", "দাম দেখার তারিখ"),
    "f_division": ("Division", "বিভাগ"), "f_district": ("District", "জেলা"), "f_upazila": ("Upazila", "উপজেলা"),
    "f_market": ("Market", "বাজার"), "f_other_market": ("Other (type the name)", "অন্যান্য (নাম লিখুন)"),
    "f_market_name": ("Market name (not in the list)", "বাজারের নাম (তালিকায় নেই)"),
    "f_total": ("Total price paid (BDT)", "মোট দাম (টাকা)"), "f_qty": ("Quantity bought", "কত পেয়েছেন"),
    "f_qty_ph": ("e.g. 2.3", "যেমন ২.৩"), "f_unit": ("Unit", "একক"),
    "f_calc": ("Unit price is calculated for you: total price / quantity.", "একক দাম হিসাব করে দেওয়া হবে: মোট দাম ÷ পরিমাণ।"),
    "f_note": ("Note (optional)", "মন্তব্য (ঐচ্ছিক)"), "f_submit": ("Submit", "জমা দিন"),
    # submit messages
    "e_fill": ("Fill in product, area, total price and quantity (numbers).", "পণ্য, এলাকা, মোট দাম ও পরিমাণ (সংখ্যায়) পূরণ করুন।"),
    "e_range": ("Price and quantity must be positive and realistic.", "দাম ও পরিমাণ ধনাত্মক ও বাস্তবসম্মত হতে হবে।"),
    "e_unknown": ("Unknown product, area or unit.", "পণ্য, এলাকা বা একক চেনা যায়নি।"),
    "e_unit": ("{p} is sold by {b}; '{u}' doesn't apply.", "{p} বিক্রি হয় {b} হিসেবে; '{u}' এখানে প্রযোজ্য নয়।"),
    "e_mk_upz": ("That market isn't in the chosen upazila.", "ওই বাজার নির্বাচিত উপজেলায় নেই।"),
    "e_mk_none": ("Choose a market, or type its name if it isn't listed.", "একটি বাজার বেছে নিন, তালিকায় না থাকলে নাম লিখুন।"),
    "e_date": ("That date isn't valid.", "তারিখটি সঠিক নয়।"),
    "e_date_rng": ("Date must be within the last {n} days (not in the future).", "তারিখ গত {n} দিনের মধ্যে হতে হবে (ভবিষ্যতের নয়)।"),
    "e_dup": ("You already submitted this product for this market on that date (1 per day).",
              "ওই তারিখে এই বাজারের জন্য এই পণ্যের দাম আপনি আগেই জমা দিয়েছেন (দিনে ১টি)।"),
    "ok_live": ("Saved. Unit price: {p} BDT per {u}. It is now on the price list.", "জমা হয়েছে। একক দাম: প্রতি {u} {p} টাকা। এটি এখন দামের তালিকায় আছে।"),
    "ok_held": ("Saved. Unit price: {p} BDT per {u}. Held for review ({r}); it will appear once approved.",
                "জমা হয়েছে। একক দাম: প্রতি {u} {p} টাকা। যাচাইয়ের জন্য রাখা হয়েছে ({r}); অনুমোদনের পর দেখা যাবে।"),
    "r_anon": ("anonymous", "নামহীন"), "r_newmkt": ("market not in list", "বাজার তালিকায় নেই"),
    "r_out": ("{p}/{u} vs district median {m} ({d})", "{p}/{u}, জেলার মধ্যমা {m} এর তুলনায় ({d})"),
    # admin
    "a_title": ("Moderation queue", "মডারেশন কিউ"),
    "a_sub": ("Approve, reject or add markets for anonymous, flagged and typed-market submissions.",
              "নামহীন, চিহ্নিত ও নিজে লেখা বাজারের জমাগুলো অনুমোদন, বাতিল বা বাজার যোগ করুন।"),
    "a_queue": ("Review queue", "যাচাইয়ের অপেক্ষায়"), "a_nothing": ("Nothing to review.", "যাচাইয়ের কিছু নেই।"),
    "a_total_qty": ("Total / qty", "মোট / পরিমাণ"), "a_why": ("Why held", "কেন আটকানো"),
    "a_approve_add": ("Approve + add market", "অনুমোদন + বাজার যোগ"), "a_approve": ("Approve", "অনুমোদন"),
    "a_reject": ("Reject", "বাতিল"), "a_latest": ("Latest 15 submissions", "সর্বশেষ ১৫টি জমা"),
    "a_by": ("By", "জমাদাতা"), "a_status": ("Status", "অবস্থা"), "a_typed": ("(typed)", "(লেখা)"),
    "a_done": ("Done: {x}.", "হয়েছে: {x}।"), "a_not_typed": ("Not a typed-market submission.", "এটি নিজে লেখা বাজারের জমা নয়।"),
    "a_unknown": ("Unknown action.", "অজানা কাজ।"),
    "a_merge": ("Can't merge: that user already has a submission for this market today.",
                "একত্র করা যাচ্ছে না: ওই ব্যবহারকারী আজ এই বাজারের জন্য আগেই জমা দিয়েছেন।"),
    "st_verified": ("verified", "যাচাইকৃত"), "st_pending": ("pending", "অপেক্ষমাণ"),
    "st_flagged": ("flagged", "চিহ্নিত"), "st_rejected": ("rejected", "বাতিল"),
    # units / money
    "bdt": ("BDT", "টাকা"),
    "u_kg": ("kg", "কেজি"), "u_maund": ("maund", "মণ"), "u_seer": ("seer", "সের"), "u_piece": ("piece", "পিস"),
    "u_hali": ("hali", "হালি"), "u_dozen": ("dozen", "ডজন"), "u_litre": ("litre", "লিটার"),
}

_BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def t(key, **kw):
    s = TR[key][1 if lang() == "bn" else 0]
    return s.format(**kw) if kw else s


def dg(x):
    s = str(x)
    return s.translate(_BN_DIGITS) if lang() == "bn" else s


def unit(u):
    return t("u_" + u)


def pname(en, bn):
    """A name in the current language, falling back to the other one when it is missing."""
    en, bn = (en or "").strip(), (bn or "").strip()
    return (bn or en) if lang() == "bn" else (en or bn)


def nm(en, bn):
    return H(pname(en, bn))


def lbl(en, bn):
    return pname(en, bn)


def ocol(prefix=""):
    """SQL expression that sorts names alphabetically in the current language."""
    return f"COALESCE(NULLIF({prefix}name_bn,''),{prefix}name_en)" if lang() == "bn" else f"{prefix}name_en"
