// Ajker Bazar static front end. Routes live in the URL hash: #/, #/search, #/submit, #/me, #/admin
import { SUPABASE_URL, SUPABASE_ANON_KEY } from "./config.js";
import { TR } from "./i18n.js";

const CATS = ["vegetable", "fish", "meat", "grocery", "others"];
const LIST_LIMIT = 100, MAX_BACKDATE = 7;
const $ = (s) => document.querySelector(s);

// ---------------------------------------------------------------- language
let lang = "bn";
try { if (localStorage.getItem("ab_lang") === "en") lang = "en"; } catch {}
const t = (k, a = {}) => TR[k][lang === "bn" ? 1 : 0].replace(/\{(\w+)\}/g, (_, n) => a[n] ?? "");
const dg = (x) => lang === "bn" ? String(x).replace(/\d/g, (d) => "০১২৩৪৫৬৭৮৯"[d]) : String(x);
const name = (o) => o ? (lang === "bn" ? o.name_bn || o.name_en : o.name_en || o.name_bn) : "";
const unit = (u) => t("u_" + u);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const byName = (a, b) => name(a).localeCompare(name(b), lang);

// ---------------------------------------------------------------- data
let db = null, user = null, admin = false, myName = null, locality = null, bazars = [], ref = null, seq = 0;

const check = ({ data, error }) => { if (error) throw error; return data; };

async function allRows(build) {   // the API returns at most 1000 rows per request
  const out = [];
  for (let from = 0; ; from += 1000) {
    const page = check(await build().range(from, from + 999));
    out.push(...page);
    if (page.length < 1000) return out;
  }
}

async function loadRef() {
  if (ref) return ref;
  const [regions, markets, products, units] = await Promise.all(
    ["regions", "markets", "products", "unit_conversions"].map((tb) =>
      allRows(() => db.from(tb).select("*").order(tb === "unit_conversions" ? "unit" : "id"))));
  const map = (list) => new Map(list.map((x) => [x.id, x]));
  ref = { regions, markets, products, units, R: map(regions), M: map(markets), P: map(products) };
  return ref;
}

async function prices(from, to, productId) {
  const rows = await allRows(() => {
    let q = db.from("prices").select("*").gte("price_date", from).lte("price_date", to).order("id");
    return productId ? q.eq("product_id", productId) : q;
  });
  return rows.map((r) => {
    const upz = ref.R.get(r.region_id), dist = ref.R.get(r.district_id);
    return { ...r, p: ref.P.get(r.product_id), upz, dist, div: ref.R.get(dist.parent_id),
      market: r.market_id ? name(ref.M.get(r.market_id)) : r.custom_market };
  });
}

// ---------------------------------------------------------------- helpers
const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Dhaka" }).format(new Date());
const addDays = (iso, n) => new Date(Date.parse(iso) + n * 864e5).toISOString().slice(0, 10);
const dayParam = (q, k, d) => /^\d{4}-\d\d-\d\d$/.test(q.get(k)) && !isNaN(Date.parse(q.get(k))) ? q.get(k) : d;
const link = (path, params = {}) => {
  const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
  return "#" + path + (s ? "?" + s : "");
};
const median = (v) => { const s = [...v].sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const avg = (v) => v.reduce((a, b) => a + b, 0) / v.length;
const newest = (rs) => rs.reduce((a, b) => (b.price_date > a.price_date || (b.price_date === a.price_date && b.id > a.id)) ? b : a);
const group = (rows, key) => rows.reduce((m, r) => m.set(key(r), [...(m.get(key(r)) || []), r]), new Map());
const opt = (v, label, cur) => `<option value="${esc(v)}"${String(v) === String(cur) ? " selected" : ""}>${esc(label)}</option>`;
const msg = (text, bad) => `<div class="msg${bad ? " err" : ""}">${esc(text)}</div>`;
const cta = (pid) => `<div class=cta-row><a class="btn pri" href="${link("/submit", { product: pid })}">${esc(t("submit_now"))}</a></div>`;
const hero = (title, sub, eyebrow = "", extra = "") =>
  `<section class="hero${extra ? "" : " mini"}">${eyebrow ? `<span class=eyebrow>${esc(eyebrow)}</span><br>` : ""}<h1 class=title>${esc(title)}</h1><p class=sub>${esc(sub)}</p>${extra}</section>`;

const catOpts = (cur) => opt("", t("f_all_types"), cur) + CATS.map((k) => opt(k, t("cat_" + k), cur)).join("");

function productOpts(cur, cat, blank) {
  return opt("", blank, cur) + CATS.filter((k) => !cat || k === cat).map((k) =>
    `<optgroup label="${esc(t("cat_" + k))}">` +
    ref.products.filter((p) => p.category === k).sort(byName).map((p) => opt(p.id, name(p), cur)).join("") + "</optgroup>").join("");
}

function regionOpts(cur) {
  return opt("", t("f_all_bd"), cur) + ref.regions.filter((r) => r.type === "division").sort(byName).map((dv) =>
    `<optgroup label="${esc(name(dv))}">` + opt("div:" + dv.id, t("f_all_div", { x: name(dv) }), cur) +
    ref.regions.filter((r) => r.parent_id === dv.id).sort(byName).map((d) => opt("dist:" + d.id, name(d), cur)).join("") + "</optgroup>").join("");
}

function inRegion(rows, region) {
  const [kind, id] = region.split(":");
  return kind === "div" ? rows.filter((r) => r.div.id === +id) : kind === "dist" ? rows.filter((r) => r.dist.id === +id) : rows;
}
const cleanRegion = (v) => /^(div|dist):\d+$/.test(v) && ref.R.has(+v.split(":")[1]) ? v : "";

function reasonText(codes) {
  return (codes || "").split(";").filter(Boolean).map((code) => {
    const [k, p, u, m, d] = code.split("|");
    return k === "anon" ? t("r_anon") : k === "newmkt" ? t("r_newmkt") : t("r_out", { p: dg(p), u: unit(u), m: dg(m), d: dg(d) });
  }).join("; ");
}

const maskedEmail = () => user.email[0] + "***@" + user.email.split("@")[1];
const shownName = () => myName || maskedEmail();
const contributor = (r) => r.contributor || t(r.anonymous ? "r_anon" : "contributor");

const FACE = '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/></svg>';
const photoUrl = () => {
  const url = user.user_metadata?.avatar_url || "";
  return url.startsWith("https://") ? url : "";
};
const avatar = () => photoUrl() ? `<img src="${esc(photoUrl())}" alt="" referrerpolicy="no-referrer">` : FACE;
const accountMenu = (route) => `<details class=acct id=acct><summary aria-label="${esc(t("me_title"))}" title="${esc(shownName())}">${avatar()}</summary>
<div class=drop><div class=who>${myName ? `<b>${esc(myName)}</b><br>` : ""}<small>${esc(user.email)}</small></div><a href="#/me"${route === "/me" ? " class=on" : ""}>${esc(t("me_title"))}</a>
<button type=button id=logout>${esc(t("logout"))}</button></div></details>`;

// ---------------------------------------------------------------- page frame
function frame(route, head, body) {
  document.documentElement.lang = lang;
  const nav = [["/", "nav_prices"], ["/search", "nav_search"], ["/submit", "nav_submit"], ...(admin ? [["/admin", "nav_admin"]] : [])];
  document.title = `${t(route === "/me" ? "me_title" : nav.find(([p]) => p === route)?.[1] || "nav_admin")} - ${t("site_name")}`;
  $("#app").innerHTML = `<header class=nav><div class=nav-in><a class=brand href="#/"><img src="static/logo.svg" alt="" width=34 height=34><span class=sm lang=en>Stat Mania</span><span class=sep></span><b>${esc(t("site_name"))}</b></a>
<input type=checkbox id=nt class=nt><label for=nt class=burger aria-label="${esc(t("menu"))}">&#9776;</label>
<ul class=menu>${nav.map(([p, k]) => `<li><a href="#${p}"${p === route ? " class=on" : ""}>${esc(t(k))}</a></li>`).join("")}
<li><a class=lg id=langbtn href="#">${esc(t("other_lang"))}</a></li>
${user ? "" : `<li><button class=lk data-login>${esc(t("login_google"))}</button></li>`}</ul>${user ? accountMenu(route) : ""}</div></header>
${head || "<div style=height:4.5rem></div>"}<main><div class=wrap>${body}</div></main>
<footer><div class=fg><div><div class=logo>${esc(t("site_name"))}</div><p>${esc(t("footer_blurb"))}</p></div>
<div><h4>${esc(t("browse"))}</h4><ul><li><a href="#/">${esc(t("recent_prices_link"))}</a></li>${CATS.map((k) => `<li><a href="${link("/", { category: k })}">${esc(t("cat_" + k))}</a></li>`).join("")}</ul></div>
<div><h4>${esc(t("contribute"))}</h4><ul><li><a href="#/search">${esc(t("nav_search"))}</a></li><li><a href="#/submit">${esc(t("submit_a_price"))}</a></li></ul></div></div>
<div class=fb>&copy; ${dg(new Date().getFullYear())} ${esc(t("copyright"))}</div></footer>`;

  $("#langbtn").onclick = (e) => {
    e.preventDefault();
    lang = lang === "bn" ? "en" : "bn";
    try { localStorage.setItem("ab_lang", lang); } catch {}
    render();
  };
  document.querySelectorAll("[data-login]").forEach((b) => b.onclick = login);
  if (user) {
    $("#logout").onclick = () => db.auth.signOut();
    const img = $("#acct img");
    if (img) img.onerror = () => { img.parentElement.innerHTML = FACE; };
  }
}

async function login() {
  if (!db) return;
  try { sessionStorage.setItem("ab_next", location.hash); } catch {}
  const { error } = await db.auth.signInWithOAuth({ provider: "google", options: { redirectTo: location.origin + location.pathname } });
  if (error) alert(t("e_net"));
}

// A filter form that rewrites the URL; the page then re-renders from it.
function bindFilters(form, path, extra = {}) {
  const go = () => { location.hash = link(path, { ...Object.fromEntries(new FormData(form)), ...extra }); };
  form.onsubmit = (e) => { e.preventDefault(); go(); };
  return go;
}

// ---------------------------------------------------------------- prices
async function dashboard(q) {
  const now = today();
  const from = dayParam(q, "from", addDays(now, -6)), to = dayParam(q, "to", now);
  const cat = CATS.includes(q.get("category")) ? q.get("category") : "";
  const region = cleanRegion(q.get("region") || ""), pid = ref.P.has(+q.get("product")) ? +q.get("product") : "";
  const sorts = {
    date: (a, b) => a.price_date.localeCompare(b.price_date),
    type: (a, b) => a.p.category.localeCompare(b.p.category),
    product: (a, b) => byName(a.p, b.p),
    region: (a, b) => byName(a.div, b.div) || byName(a.dist, b.dist) || byName(a.upz, b.upz),
    price: (a, b) => a.price_per_base - b.price_per_base,
  };
  const sort = Object.hasOwn(sorts, q.get("sort")) ? q.get("sort") : "date";
  const desc = sort === "date" ? q.get("dir") !== "asc" : q.get("dir") === "desc";

  const [range, todays] = await Promise.all([prices(from, to, pid), prices(now, now)]);
  const rows = inRegion(range.filter((r) => !cat || r.p.category === cat), region)
    .sort((a, b) => sorts[sort](a, b) * (desc ? -1 : 1) || b.price_date.localeCompare(a.price_date) || b.id - a.id);

  const stat = (n, l) => `<div class=stat><div class=num>${dg(n)}</div><div class=lab>${esc(t(l))}</div></div>`;
  const head = hero(t("site_name"), t("home_sub"), t("home_eyebrow"),
    `<div class=cta><a class="btn pri" href="#/submit">${esc(t("submit_a_price"))}</a><a class=btn href="#/search">${esc(t("compare_regions_cta"))}</a></div>
<div class=stats>${stat(todays.length, "stat_today")}${stat(new Set(todays.map((r) => r.district_id)).size, "stat_districts")}${stat(ref.markets.length, "stat_markets")}</div>`);

  let out = `<div class=card><form class=row id=filters>
<label>${esc(t("f_type"))}<select name=category>${catOpts(cat)}</select></label>
<label>${esc(t("f_region"))}<select name=region>${regionOpts(region)}</select></label>
<label>${esc(t("f_product"))}<select name=product>${productOpts(pid, "", t("f_all_products"))}</select></label>
<label>${esc(t("f_from"))}<input type=date name=from value="${from}"></label>
<label>${esc(t("f_to"))}<input type=date name=to value="${to}"></label>
<label>&nbsp;<button>${esc(t("f_show"))}</button></label></form></div>`;

  const bind = () => bindFilters($("#filters"), "/", { sort, dir: desc ? "desc" : "asc" });
  if (!rows.length) {
    out += `<p>${esc(t("no_match"))} <a href="#/submit">${esc(t("submit_one"))}</a>.</p>${msg(t("empty_hint"))}${cta(pid)}`;
    return { head, body: out, bind };
  }

  const th = (label, key, cls = "") => {
    const dir = sort === key ? (desc ? "asc" : "desc") : (key === "date" ? "desc" : "asc");
    const arrow = sort === key ? (desc ? " ▼" : " ▲") : "";
    return `<th class="${cls}"><a href="${link("/", { category: cat, region, product: pid, from, to, sort: key, dir })}">${esc(t(label))}${arrow}</a>`;
  };
  out += `<h2>${esc(t("recent"))} <small>${esc(t("recent_count", { n: dg(rows.length), m: dg(Math.min(rows.length, LIST_LIMIT)) }))}</small></h2>${cta(pid)}
<table><tr>${th("c_date", "date")}${th("c_type", "type")}${th("c_product", "product")}${th("c_region", "region")}<th>${esc(t("c_market"))}${th("c_unit_price", "price", "n")}<th class=n>${esc(t("c_paid"))}<th>${esc(t("a_by"))}` +
    rows.slice(0, LIST_LIMIT).map((r) => `<tr><td>${dg(r.price_date)}<td>${esc(t("cat_" + r.p.category))}<td>${esc(name(r.p))}
<td>${esc(name(r.dist))}<br><small>${esc(name(r.upz))}</small><td>${esc(r.market)}<td class=n><b>${dg(r.price_per_base.toFixed(1))}</b> <small>/${esc(unit(r.p.base_unit))}</small>
<td class=n><small>${esc(t("paid_for", { p: dg(r.price), q: dg(r.quantity), u: unit(r.unit) }))}</small><td>${esc(contributor(r))}`).join("") +
    `</table>${cta(pid)}<small>${esc(t("unit_note"))}</small>`;

  const groups = [...group(rows, (r) => r.product_id + "|" + r.district_id).values()]
    .sort((a, b) => byName(a[0].p, b[0].p) || byName(a[0].dist, b[0].dist));
  out += `<h2>${esc(t("summary"))} <small>${esc(t("same_filters"))}</small></h2><table><tr><th>${esc(t("c_product"))}<th>${esc(t("c_district"))}` +
    ["c_min", "c_median", "c_avg", "c_max", "c_n", "latest"].map((k) => `<th class=n>${esc(t(k))}`).join("") +
    groups.map((rs) => {
      const v = rs.map((r) => r.price_per_base), last = newest(rs);
      return `<tr><td>${esc(name(rs[0].p))} <small>/${esc(unit(rs[0].p.base_unit))}</small><td>${esc(name(rs[0].dist))}` +
        [Math.min(...v), median(v), avg(v), Math.max(...v)].map((x) => `<td class=n>${dg(x.toFixed(0))}`).join("") +
        `<td class=n>${dg(v.length)}<td class=n>${dg(last.price_per_base.toFixed(1))} <small>${dg(last.price_date)}</small>`;
    }).join("") + "</table>";

  if (pid) {
    out += `<h2>${esc(t("daily_avg"))} <small>${esc(t("this_product"))}</small></h2><table><tr><th>${esc(t("c_date"))}<th class=n>${esc(t("c_avg"))}<th class=n>${esc(t("c_n"))}` +
      [...group(rows, (r) => r.price_date)].sort().map(([d, rs]) =>
        `<tr><td>${dg(d)}<td class=n>${dg(avg(rs.map((r) => r.price_per_base)).toFixed(1))}<td class=n>${dg(rs.length)}`).join("") + "</table>";
  }
  return { head, body: out, bind };
}

// ---------------------------------------------------------------- search / compare
async function search(q) {
  const now = today();
  let from = dayParam(q, "from", addDays(now, -29)), to = dayParam(q, "to", now);
  if (from > to) [from, to] = [to, from];
  const term = (q.get("q") || "").trim().slice(0, 60);
  const cat = CATS.includes(q.get("category")) ? q.get("category") : "";
  const region = cleanRegion(q.get("region") || "");
  const by = ["division", "district", "upazila"].includes(q.get("by")) ? q.get("by") : region.startsWith("dist:") ? "upazila" : "district";
  let pid = ref.P.has(+q.get("product")) ? +q.get("product") : 0;
  const needle = term.toLowerCase();
  const matches = term ? ref.products.filter((p) => (!cat || p.category === cat) &&
    (p.name_en.toLowerCase().includes(needle) || p.name_bn.includes(needle))) : [];
  if (term) {   // a typed term overrides an earlier pick that doesn't match it
    if (!matches.some((p) => p.id === pid)) pid = matches.length === 1 ? matches[0].id : 0;
  }
  const flt = { category: cat, region, from, to, by: q.get("by") };
  const head = hero(t("s_title"), t("s_sub"));
  const form = `<div class=card><form id=sform><div class=sbox><input name=q value="${esc(term)}" placeholder="${esc(t("s_placeholder"))}" autocomplete=off><button>${esc(t("s_button"))}</button>
${[...q.keys()].length ? `<a class=btn href="#/search">${esc(t("reset"))}</a>` : ""}</div><div class=row style="margin-top:.6rem">
<label>${esc(t("f_type"))}<select name=category>${catOpts(cat)}</select></label>
<label>${esc(t("f_product"))}<select name=product>${productOpts(pid, cat, t("s_choose"))}</select></label>
<label>${esc(t("f_region"))}<select name=region>${regionOpts(region)}</select></label>
<label>${esc(t("f_from"))}<input type=date name=from value="${from}"></label>
<label>${esc(t("f_to"))}<input type=date name=to value="${to}"></label>
<label>${esc(t("s_group"))}<select name=by>${["district", "upazila", "division"].map((v) => opt(v, t("s_by_" + v), by)).join("")}</select></label></div></form></div>`;
  const bind = () => {
    const f = $("#sform"), go = bindFilters(f, "/search");
    for (const n of ["region", "from", "to", "by"]) f.elements[n].onchange = go;
    f.elements.category.onchange = () => {
      const c = f.elements.category.value;
      if (c && ref.P.get(+f.elements.product.value)?.category !== c) f.elements.product.value = "";
      go();
    };
    f.elements.product.onchange = () => { f.elements.q.value = ""; go(); };
  };

  const prod = ref.P.get(pid);
  if (!prod) {
    const chips = (ps) => `<div class=chips>${ps.map((p) => `<a class=chip href="${link("/search", { ...flt, product: p.id, q: term })}">${esc(name(p))}<small>${esc(t("cat_" + p.category))}</small></a>`).join("")}</div>`;
    let out = form;
    if (matches.length) out += `<p>${esc(t("s_found", { n: dg(matches.length) }))}</p>` + chips(matches);
    else {
      if (term) out += `<p>${esc(t("s_none", { q: term }))}</p>`;
      out += `<h3>${esc(t("s_all"))}</h3>` + CATS.filter((k) => !cat || k === cat).map((k) =>
        `<p style="margin:1rem 0 0"><small>${esc(t("cat_" + k))}</small></p>` + chips(ref.products.filter((p) => p.category === k).sort(byName))).join("");
    }
    return { head, body: out, bind };
  }

  const rows = inRegion(await prices(from, to, pid), region);
  const area = region ? name(ref.R.get(+region.split(":")[1])) : t("f_all_bd");
  let out = form + `<h2>${esc(name(prod))} <small>${esc(t("cat_" + prod.category))} · ${esc(area)} · ${dg(from)} – ${dg(to)}</small></h2>`;
  if (!rows.length) return { head, body: out + `<p>${esc(t("s_empty"))}</p>${msg(t("empty_hint"))}${cta(pid)}`, bind };

  const field = { division: "div", district: "dist", upazila: "upz" }[by];
  const stats = [...group(rows, (r) => r[field].id).values()].map((rs) => {
    const v = rs.map((r) => r.price_per_base);
    return { first: rs[0], area: rs[0][field], min: Math.min(...v), med: median(v), avg: avg(v), max: Math.max(...v), n: v.length, last: newest(rs) };
  }).sort((a, b) => a.med - b.med);
  const lo = stats[0], hi = stats.at(-1), last = newest(rows), ul = unit(prod.base_unit);
  const money = (x) => dg(x.toFixed(x < 100 ? 1 : 0));
  const gname = (s) => esc(name(s.area)) + (by === "upazila" ? ` <small>${esc(name(s.first.dist))}</small>` : "");
  const tile = (cls, k, v, sub) => `<div class="tile ${cls}"><div class=k>${esc(t(k))}</div><div class=v>${v}</div><small>${sub}</small></div>`;
  const spread = stats.length > 1 ? (hi.med / lo.med - 1) * 100 : 0;
  const per = esc(t("s_median_per", { u: ul }));
  out += "<div class=tiles>" + tile("lo", "s_cheapest_r", money(lo.med), `${gname(lo)} · ${per}`) +
    tile("hi", "s_priciest_r", money(hi.med), `${gname(hi)} · ${per}`) +
    tile("", "s_spread", dg(spread.toFixed(0)) + "%", esc(t("s_vs"))) +
    tile("", "s_national", money(median(rows.map((r) => r.price_per_base))), per) +
    tile("", "s_latest", money(last.price_per_base), `${esc(t("s_single"))}: ${esc(last.market)}, ${esc(name(last.dist))} · ${dg(last.price_date)}`) + "</div>" + cta(pid);
  out += `<table><tr><th>#<th>${esc(t("c_region"))}<th class=n>${esc(t("c_median"))} <small>(${esc(t("bdt"))}/${esc(ul)})</small><th style="min-width:140px">` +
    ["c_min", "c_avg", "c_max", "s_vs", "c_n", "latest"].map((k) => `<th class=n>${esc(t(k))}`).join("") + "<th>" +
    stats.map((s, i) => {
      const badge = stats.length < 2 ? "" : i === 0 ? `<span class="badge lo">${esc(t("s_cheapest"))}</span>` :
        i === stats.length - 1 ? `<span class="badge hi">${esc(t("s_priciest"))}</span>` : "";
      const target = by === "division" ? "div:" + s.area.id : "dist:" + s.first.dist.id;
      return `<tr><td>${dg(i + 1)}<td>${gname(s)}${badge}<td class=n><b>${money(s.med)}</b><td><div class=bar><i style="width:${(s.med / hi.med * 100).toFixed(0)}%"></i></div>
<td class=n>${money(s.min)}<td class=n>${money(s.avg)}<td class=n>${money(s.max)}<td class=n>${i ? dg("+" + ((s.med / lo.med - 1) * 100).toFixed(0) + "%") : "-"}<td class=n>${dg(s.n)}
<td class=n>${money(s.last.price_per_base)} <small>${dg(s.last.price_date)}</small><td><a href="${link("/", { product: pid, region: target, from, to })}">${esc(t("s_detail"))} →</a>`;
    }).join("") + `</table>${cta(pid)}<small>${esc(t("s_note"))}</small>`;
  return { head, body: out, bind };
}

// ---------------------------------------------------------------- locality
// The saved locality as form values: {division, district, upazila, market, custom_market}
function homeFields() {
  const out = {};
  for (let r = ref.R.get(locality?.region_id); r; r = ref.R.get(r.parent_id)) out[r.type === "city" ? "upazila" : r.type] = String(r.id);
  if (!out.upazila) return out;
  const typed = locality.custom_market;
  // a typed bazar may have been added to the list since it was saved
  const listed = locality.market_id || ref.markets.find((m) => m.region_id === +out.upazila && m.name_en.toLowerCase() === typed.toLowerCase())?.id;
  if (listed) out.market = String(listed);
  else if (typed) Object.assign(out, { market: "", custom_market: typed });
  return out;
}

function localityForm() {
  return `<div class=card><h3 style="margin-top:0">${esc(t("loc_title"))}</h3><small>${esc(t("loc_hint"))}</small><form id=locform>
<div class=row><label>${esc(t("f_division"))}<select name=division></select></label>
<label>${esc(t("f_district"))}<select name=district></select></label>
<label>${esc(t("f_upazila"))}<select name=upazila></select></label></div>
<label>${esc(t("f_market"))}<select name=market></select></label>
<label id=loc_cm>${esc(t("f_market_name"))}<input name=custom_market maxlength=80></label>
<p><button>${esc(t("n_save"))}</button> <button type=button id=addbazar>${esc(t("b_add"))}</button></p></form>
<h3>${esc(t("b_title"))}</h3><small>${esc(t("b_hint"))}</small>
<div class=chips>${bazars.map((b) => `<span class="chip pick">${esc(bazarName(b))}<button type=button class=sm data-remove="${b.id}" aria-label="${esc(t("b_remove"))}" title="${esc(t("b_remove"))}">✕</button></span>`).join("") || `<small>${esc(t("b_none"))}</small>`}</div></div>`;
}

function bindLocality() {
  const f = $("#locform"), el = f.elements, saved = homeFields();
  const options = (list, keep) => opt("", "—", keep) + list.sort(byName).map((x) => opt(x.id, name(x), keep)).join("");
  const kids = (id) => ref.regions.filter((r) => id && r.parent_id === +id);
  const typedToggle = () => { $("#loc_cm").style.display = el.market.value === "other" ? "block" : "none"; };
  const markets = (keep) => {
    const up = +el.upazila.value;
    el.market.innerHTML = options(ref.markets.filter((m) => m.region_id === up), keep) + (up ? opt("other", t("f_other_market"), keep) : "");
    typedToggle();
  };
  const upazilas = (keep, mk) => { el.upazila.innerHTML = options(kids(el.district.value), keep); markets(mk); };
  const districts = (keep, up, mk) => { el.district.innerHTML = options(kids(el.division.value), keep); upazilas(up, mk); };
  el.division.innerHTML = options(ref.regions.filter((r) => r.type === "division"), saved.division);
  districts(saved.district, saved.upazila, saved.market === "" ? "other" : saved.market);
  el.custom_market.value = saved.custom_market || "";
  el.division.onchange = () => districts();
  el.district.onchange = () => upazilas();
  el.upazila.onchange = () => markets();
  el.market.onchange = typedToggle;
  const changed = async (error, done) => {
    notice = error ? msg(t(TR[error.message] ? error.message : "e_net"), true) : msg(t(done));
    bazars = await loadBazars();
    await render();
    scrollTo(0, 0);
  };
  $("#addbazar").onclick = async () => {
    const typed = el.market.value === "other";
    const { error } = await db.rpc("add_bazar", {
      p_upazila: +el.upazila.value || null, p_market: typed ? null : +el.market.value || null,
      p_custom_market: typed ? el.custom_market.value : "",
    });
    await changed(error, "n_saved");
  };
  document.querySelectorAll("[data-remove]").forEach((x) => x.onclick = async () =>
    changed((await db.rpc("remove_bazar", { p_id: +x.dataset.remove })).error, "n_saved"));
  f.onsubmit = async (e) => {
    e.preventDefault();
    const region = +(el.upazila.value || el.district.value || el.division.value) || null;
    const typed = el.market.value === "other";
    const { error } = await db.rpc("set_locality", {
      p_region: region, p_market: typed ? null : +el.market.value || null, p_custom_market: typed ? el.custom_market.value : "",
    });
    if (error) notice = msg(t("e_net"), true);
    else {
      locality = (await db.rpc("my_locality")).data || null;
      draft = {};
      notice = msg(t("n_saved"));
    }
    await render();
    scrollTo(0, 0);
  };
}

// ---------------------------------------------------------------- bazar shortlist
const bazarName = (b) => {
  const m = b.market_id ? name(ref.M.get(b.market_id)) : b.custom_market;
  return `${m}, ${name(ref.R.get(b.upazila_id))}`;
};
const loadBazars = async () => (await db.rpc("my_bazars")).data || [];   // empty if the SQL isn't installed yet

// ---------------------------------------------------------------- submit
let draft = {}, notice = "";   // kept across re-renders (language switch, login state)

async function submit(q) {
  const d = { product: q.get("product") || "", date: today(), ...homeFields(), ...draft };
  const who = user ? t(admin ? "who_admin" : "who_in", { p: esc(shownName()) })
    : `${t("who_anon")} <button type=button class=sm data-login>${esc(t("login_google"))}</button> ${esc(t("who_login"))}`;
  const body = `${notice}<div class=card><p style="margin-top:0"><small>${who}</small></p><form id=pform>
<div class=row><label>${esc(t("f_type"))}<select name=category>${catOpts(d.category)}</select></label>
<label>${esc(t("f_product"))}<select name=product required></select></label>
<label>${esc(t("seen_on"))}<input type=date name=date value="${esc(d.date)}" min="${addDays(today(), -MAX_BACKDATE)}" max="${today()}" required></label></div>
${bazars.length ? `<label>${esc(t("b_title"))}</label><div class=chips>${bazars.map((b, i) => `<button type=button class=sm data-bazar="${i}">${esc(bazarName(b))}</button>`).join("")}</div>` : ""}
<div class=row><label>${esc(t("f_division"))}<select name=division></select></label>
<label>${esc(t("f_district"))}<select name=district></select></label>
<label>${esc(t("f_upazila"))}<select name=upazila required></select></label></div>
<label>${esc(t("f_market"))}<select name=market></select></label>
<label id=cm>${esc(t("f_market_name"))}<input name=custom_market maxlength=80 value="${esc(d.custom_market)}"></label>
<div class=row><label>${esc(t("f_total"))}<input name=price type=number step=any min=0 value="${esc(d.price)}" required></label>
<label>${esc(t("f_qty"))}<input name=quantity type=number step=any min=0 value="${esc(d.quantity)}" placeholder="${esc(t("f_qty_ph"))}" required></label>
<label>${esc(t("f_unit"))}<select name=unit></select></label></div>
<small>${esc(t("f_calc"))}</small>
<label>${esc(t("f_note"))}<input name=note maxlength=200 value="${esc(d.note)}"></label>
<p><button>${esc(t("f_submit"))}</button></p></form></div>`;

  const bind = () => {
    const f = $("#pform"), el = f.elements;
    const fill = (sel, list, keep, label = name) => {
      sel.innerHTML = list.map((x) => opt(x.id, label(x), keep)).join("");
    };
    const kids = (id) => ref.regions.filter((r) => r.parent_id === id).sort(byName);
    const units = (keep) => {
      const p = ref.P.get(+el.product.value);
      if (!p) return;
      const list = ref.units.filter((u) => u.base_unit === p.base_unit);
      el.unit.innerHTML = list.map((u) => opt(u.unit, unit(u.unit), list.some((x) => x.unit === keep) ? keep : p.default_unit)).join("");
    };
    const products = (keep) => {
      const list = ref.products.filter((p) => !el.category.value || p.category === el.category.value)
        .sort((a, b) => CATS.indexOf(a.category) - CATS.indexOf(b.category) || byName(a, b));
      fill(el.product, list, keep, (p) => `${name(p)} (${unit(p.base_unit)})`);
      units(d.unit);
    };
    const customToggle = () => {
      const typed = el.market.value === "";
      $("#cm").style.display = typed ? "block" : "none";
      el.custom_market.required = typed;
    };
    const markets = (keep) => {
      const list = ref.markets.filter((m) => m.region_id === +el.upazila.value).sort(byName);
      el.market.innerHTML = list.map((m) => opt(m.id, name(m), keep)).join("") + opt("", t("f_other_market"), keep ?? null);
      customToggle();
    };
    const upazilas = (keep, mk) => { fill(el.upazila, kids(+el.district.value), keep); markets(mk); };
    const districts = (keep, up, mk) => { fill(el.district, kids(+el.division.value), keep); upazilas(up, mk); };

    products(d.product);
    fill(el.division, ref.regions.filter((r) => r.type === "division").sort(byName), d.division);
    districts(d.district, d.upazila, d.market);
    el.category.onchange = () => products(el.product.value);
    el.product.onchange = () => units();
    el.division.onchange = () => districts();
    el.district.onchange = () => upazilas();
    el.upazila.onchange = () => markets();
    el.market.onchange = customToggle;
    f.querySelectorAll("[data-bazar]").forEach((x) => x.onclick = () => {
      const b = bazars[+x.dataset.bazar], up = ref.R.get(b.upazila_id), dist = ref.R.get(up.parent_id);
      el.division.value = dist.parent_id;
      districts(String(dist.id), String(up.id), String(b.market_id ?? ""));
      el.custom_market.value = b.custom_market;
      draft = Object.fromEntries(new FormData(f));
    });
    f.oninput = f.onchange = () => { draft = Object.fromEntries(new FormData(f)); };

    f.onsubmit = async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(f));
      draft = v;
      f.querySelector("button:not([type=button])").disabled = true;
      let res;
      try {
        res = check(await db.rpc("submit_price", {
          p_product: +v.product, p_upazila: +v.upazila, p_market: v.market ? +v.market : null,
          p_custom_market: v.custom_market, p_price: +v.price, p_quantity: +v.quantity,
          p_unit: v.unit, p_date: v.date, p_note: v.note,
        }));
      } catch (err) {
        console.error(err);
        res = { ok: false, error: "e_net" };
      }
      if (res.ok) {
        const a = { p: dg(res.ppb.toFixed(1)), u: unit(res.base_unit), r: reasonText(res.reason) };
        notice = msg(t(res.status === "verified" ? "ok_live" : "ok_held", a));
        draft = {};
      } else {
        const p = ref.P.get(+v.product);
        notice = msg(t(res.error, { n: dg(MAX_BACKDATE), p: name(p), b: p && unit(p.base_unit), u: v.unit && unit(v.unit) }), true);
      }
      await render();
      scrollTo(0, 0);
    };
  };
  return { head: hero(t("sub_title"), t("sub_sub")), body, bind };
}

// ---------------------------------------------------------------- my account
async function account() {
  const head = hero(t("me_title"), t("me_sub"));
  if (!user) return { head, body: `${msg(t("me_login"))}<p><button class=pri data-login>${esc(t("login_google"))}</button></p>` };
  const rows = check(await db.rpc("my_submissions"));
  const market = (r) => esc(r.market_id ? name(ref.M.get(r.market_id)) : r.custom_market);
  let body = `${notice}<div class=card><p style="margin-top:0">${esc(t("me_email"))}: <b>${esc(user.email)}</b><br><small>${esc(t("me_email_hint"))}</small></p><form id=nameform>
<label>${esc(t("n_label"))}<input name=name maxlength=30 value="${esc(myName)}" autocomplete=off></label>
<small>${esc(t("n_hint"))}</small><p><button>${esc(t("n_save"))}</button></p></form></div>
${localityForm()}<h2>${esc(t("me_history"))}</h2>`;
  body += !rows.length ? `<p>${esc(t("me_none"))} <a href="#/submit">${esc(t("submit_one"))}</a></p>` :
    "<table><tr>" + ["c_date", "c_product", "c_market", "a_total_qty", "c_unit_price", "a_status"].map((k) => `<th>${esc(t(k))}`).join("") +
    rows.map((r) => {
      const p = ref.P.get(r.product_id);
      const why = r.status === "pending" || r.status === "flagged" ? `<br><small>${esc(reasonText(r.flag_reason))}</small>` : "";
      return `<tr><td>${dg(r.price_date)}<td>${esc(name(p))}<td>${market(r)}<td>${dg(r.price)} / ${dg(r.quantity)} ${esc(unit(r.unit))}
<td>${dg(r.price_per_base.toFixed(1))} <small>/${esc(unit(p.base_unit))}</small><td>${esc(t("st_" + r.status))}${why}`;
    }).join("") + "</table>";

  const bind = () => {
    bindLocality();
    $("#nameform").onsubmit = async (e) => {
      e.preventDefault();
      const { data, error } = await db.rpc("set_name", { p_name: e.target.elements.name.value });
      if (error || !data.ok) notice = msg(t(data?.error || "e_net"), true);
      else { myName = data.name; notice = msg(t("n_saved")); }
      render();
    };
  };
  return { head, body, bind };
}

// ---------------------------------------------------------------- moderation
async function moderation() {
  const head = hero(t("a_title"), t("a_sub"));
  if (!admin) return { head, body: msg(t("a_denied"), true) };   // the database enforces this too
  const [queue, recent] = await Promise.all([true, false].map(async (p_queue) => check(await db.rpc("admin_list", { p_queue }))));
  const product = (s) => esc(name(ref.P.get(s.product_id)));
  const market = (s) => s.market_id ? esc(name(ref.M.get(s.market_id))) : `${esc(s.custom_market)} <small>${esc(t("a_typed"))}</small>`;
  const qty = (s) => `${dg(s.price)} / ${dg(s.quantity)} ${esc(unit(s.unit))}`;
  const btn = (s, action, label) => `<button class=sm data-id="${s.id}" data-do="${action}">${esc(t(label))}</button> `;
  const ths = (keys) => keys.map((k) => `<th>${k ? esc(t(k)) : ""}`).join("");
  let body = `${notice}<h2>${esc(t("a_queue"))}</h2>`;
  body += !queue.length ? `<p>${esc(t("a_nothing"))}</p>` :
    `<table><tr>${ths(["c_product", "c_market", "a_total_qty", "c_unit_price", "a_why", "f_note", ""])}` +
    queue.map((s) => `<tr><td>${product(s)}<td>${market(s)}, ${esc(name(ref.R.get(s.region_id)))}<td>${qty(s)}<td>${dg(s.price_per_base.toFixed(1))}
<td class=flag>${esc(reasonText(s.flag_reason))}<td>${esc(s.note)}<td class=acts>${s.market_id ? "" : btn(s, "addmarket", "a_approve_add")}${btn(s, "verified", "a_approve")}${btn(s, "rejected", "a_reject")}`).join("") + "</table>";
  body += `<h2>${esc(t("a_latest"))}</h2><table><tr>${ths(["c_date", "c_product", "c_market", "a_total_qty", "c_unit_price", "a_by", "a_status"])}` +
    recent.map((s) => `<tr><td>${dg(s.price_date)}<td>${product(s)}<td>${market(s)}<td>${qty(s)}<td>${dg(s.price_per_base.toFixed(1))}
<td>${esc(s.by_email || t("r_anon"))}<td>${esc(t("st_" + s.status))}`).join("") + "</table>";
  const bind = () => document.querySelectorAll("[data-do]").forEach((b) => b.onclick = async () => {
    b.disabled = true;
    const { error } = await db.rpc("admin_review", { p_id: +b.dataset.id, p_action: b.dataset.do });
    if (error) {
      const key = error.code === "23505" ? "a_merge" : TR[error.message] ? error.message : "e_net";
      notice = msg(t(key), true);
    } else {
      notice = msg(t("a_done", { x: t(b.dataset.do === "addmarket" ? "a_approve_add" : "st_" + b.dataset.do) }));
      if (b.dataset.do === "addmarket") ref = null;
    }
    render();
  });
  return { head, body, bind };
}

// ---------------------------------------------------------------- router
const ROUTES = { "/": dashboard, "/search": search, "/submit": submit, "/me": account, "/admin": moderation };

async function render() {
  const mine = ++seq;
  const [path, query] = (location.hash.slice(1) || "/").split("?");
  const route = ROUTES[path] ? path : "/";
  if (!db) return frame(route, hero(t("site_name"), t("home_sub")), msg(t("e_config"), true));
  if (!$("#app").innerHTML) frame(route, "", `<p>${esc(t("loading"))}</p>`);
  try {
    await loadRef();
    const view = await ROUTES[route](new URLSearchParams(query));
    if (mine !== seq) return;   // a newer navigation has started
    frame(route, view.head, view.body);
    view.bind?.();
  } catch (err) {
    console.error(err);
    if (mine === seq) frame(route, "", msg(t("e_net"), true));
  }
}

// close the account dropdown on an outside click, a choice inside it, or Escape
const closeAccount = () => $("#acct")?.removeAttribute("open");
document.addEventListener("click", (e) => { if (!e.target.closest("#acct") || e.target.closest(".drop a")) closeAccount(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeAccount(); });

addEventListener("hashchange", () => { notice = ""; scrollTo(0, 0); render(); });

async function setUser(session) {
  user = session?.user || null;
  admin = false;
  myName = null;
  locality = null;
  bazars = [];
  draft = {};
  if (user) [admin, myName, locality, bazars] = await Promise.all([
    db.rpc("is_admin").then((r) => r.data === true), db.rpc("my_name").then((r) => r.data || null), db.rpc("my_locality").then((r) => r.data || null), loadBazars()]);
}

async function start() {
  if (SUPABASE_URL && SUPABASE_ANON_KEY) {
    try {
      const { createClient } = await import("https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm");
      // PKCE returns ?code=... in the query string, which leaves the hash free for routing
      db = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, { auth: { flowType: "pkce" } });
      await setUser((await db.auth.getSession()).data.session);
      let next = null;
      try { next = sessionStorage.getItem("ab_next"); sessionStorage.removeItem("ab_next"); } catch {}
      if (next && !location.hash) history.replaceState(null, "", next);
      db.auth.onAuthStateChange((_event, session) => {
        if ((session?.user?.id || null) === (user?.id || null)) return;
        setTimeout(async () => { await setUser(session); render(); });   // no Supabase calls inside the callback
      });
    } catch (err) {
      console.error(err);
      db = null;
    }
  }
  render();
}
start();
