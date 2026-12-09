"use strict";
// The community bot's page inside Telegram: three tabs (Feeds, Today, Week) over four calls to this node.
// No Telegram script and no other host: the bridge below is the few events the page needs, written out by hand.

// The page's own words. The feeds' words (label, what it sends, when) come from the node with the catalogue.
const WORDS = {
  en: {
    tab_feeds: "Feeds", tab_today: "Today", tab_week: "Week",
    feeds_sub: "Pick what you want to get.",
    g_week: "Every week", g_event: "When it happens", lang_hdr: "Language",
    keeps: "This node keeps only your chat number and what you picked.",
    stopped: "Done. This node no longer keeps your chat. Switch a feed on to come back.",
    today_title: "Today", today_sub: "{date}, the feeds you picked",
    none_picked: "You have not picked a feed yet. Pick one on the Feeds tab.",
    today_empty: "Your feeds have said nothing yet today.",
    quiet_one: "Nothing yet today", about_today: "{label}, today", about_tomorrow: "{label}, tomorrow",
    credit: "Forecast from {names}.", and: "and", sent: "sent {time}",
    week_title: "This week", bars_title: "Fine dust by day", bars_unit: "µg/m³",
    no_bars: "No fine dust readings for this week yet.",
    bar_has: "{day}: {n} µg/m³", bar_none: "{day}: no reading",
    run: "{from} to {to}", spot_has: "{spot}, {runs}", spot_none: "{spot}, no good hours",
    report: "Open the full report",
    node_link: "Open the node",
    not_in_tg: "Open this page from the bot in Telegram.",
    err_node: "The node could not answer that. Try again in a moment.",
    err_net: "Could not reach the node. Try again in a moment.",
    err_save: "That did not save. Try again.",
    retry: "Try again", loading: "Loading",
  },
  id: {
    tab_feeds: "Kabar", tab_today: "Hari ini", tab_week: "Minggu ini",
    feeds_sub: "Pilih yang ingin kamu terima.",
    g_week: "Setiap minggu", g_event: "Saat terjadi", lang_hdr: "Bahasa",
    keeps: "Node ini hanya menyimpan nomor chat kamu dan pilihanmu, tidak ada yang lain.",
    stopped: "Selesai. Node ini tidak lagi menyimpan chat kamu. Nyalakan satu kabar untuk kembali.",
    today_title: "Hari ini", today_sub: "{date}, kabar yang kamu pilih",
    none_picked: "Kamu belum memilih kabar. Pilih satu di tab Kabar.",
    today_empty: "Kabar pilihanmu belum menyampaikan apa pun hari ini.",
    quiet_one: "Belum ada apa-apa hari ini", about_today: "{label}, hari ini", about_tomorrow: "{label}, besok",
    credit: "Prakiraan dari {names}.", and: "dan", sent: "dikirim {time}",
    week_title: "Minggu ini", bars_title: "Debu halus per hari", bars_unit: "µg/m³",
    no_bars: "Belum ada data debu halus untuk minggu ini.",
    bar_has: "{day}: {n} µg/m³", bar_none: "{day}: tidak ada data",
    run: "{from} sampai {to}", spot_has: "{spot}, {runs}", spot_none: "{spot}, tidak ada jam bagus",
    report: "Buka laporan lengkap",
    node_link: "Buka node",
    not_in_tg: "Buka halaman ini dari bot di Telegram.",
    err_node: "Node tidak bisa menjawab. Coba lagi sebentar.",
    err_net: "Tidak bisa menghubungi node. Coba lagi sebentar.",
    err_save: "Belum tersimpan. Coba lagi.",
    retry: "Coba lagi", loading: "Memuat",
  },
};

const $ = (id) => document.getElementById(id);
// S.data and S.err hold what each of Today and Week last got; S.seq numbers their requests so an older answer never
// lands over a newer one. S.want is the picks as the person has them on screen while saves are still in flight.
const S = { me: null, lang: "en", tab: "feeds", data: {}, err: {}, seq: { today: 0, week: 0 }, want: new Set(), pending: 0, failed: "", theme: {} };
const T = (key, vars) => (WORDS[S.lang][key] || WORDS.en[key] || key).replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] != null ? vars[k] : ""));

// ---- the bridge to Telegram ----
const initData = new URLSearchParams(location.hash.slice(1)).get("tgWebAppData") || "";   // kept in memory only

function post(event, data) {
  try {
    if (window.TelegramWebviewProxy) {
      window.TelegramWebviewProxy.postEvent(event, JSON.stringify(data || {}));
    } else if (window.parent && window.parent !== window) {
      window.parent.postMessage(JSON.stringify({ eventType: event, eventData: data || {} }), "https://web.telegram.org");
    }
  } catch (e) { /* opened outside Telegram: nothing to tell */ }
}

function receive(type, data) {
  if (type === "theme_changed" && data && data.theme_params) { applyTheme(data.theme_params); mainButton(); }
  else if (type === "main_button_pressed") openReport();
}
window.Telegram = { WebView: { receiveEvent: receive } };
window.addEventListener("message", (e) => {
  if (e.source !== window.parent) return;
  try { const m = JSON.parse(e.data); receive(m.eventType, m.eventData); } catch (err) { /* not for us */ }
});

// ---- Telegram's colours ----
const THEME = {
  bg_color: "--tg-bg", text_color: "--tg-text", hint_color: "--tg-hint", link_color: "--tg-link",
  button_color: "--tg-btn", button_text_color: "--tg-btn-text", secondary_bg_color: "--tg-sec",
  section_bg_color: "--tg-sect", section_header_text_color: "--tg-sect-hdr",
};

function colour(v) {
  if (typeof v === "number") v = "#" + (v & 0xffffff).toString(16).padStart(6, "0");
  if (typeof v === "string" && /^#[0-9a-f]{3}$/i.test(v)) v = "#" + [...v.slice(1)].map((c) => c + c).join("");
  return typeof v === "string" && /^#[0-9a-f]{6}$/i.test(v) ? v : null;
}

function applyTheme(p) {
  if (!p || typeof p !== "object") return;
  const root = document.documentElement.style;
  for (const [key, prop] of Object.entries(THEME)) {
    const c = colour(p[key]);
    if (c) { root.setProperty(prop, c); S.theme[key] = c; }
  }
  const bg = S.theme.bg_color;
  if (bg) {
    const lum = (parseInt(bg.slice(1, 3), 16) * 0.299 + parseInt(bg.slice(3, 5), 16) * 0.587 + parseInt(bg.slice(5, 7), 16) * 0.114) / 255;
    root.colorScheme = lum < 0.5 ? "dark" : "light";
  }
}

// ---- the node ----
async function api(name, body) {
  let r;
  try {
    r = await fetch("/tg/api/" + name, {
      method: "POST",
      headers: { "X-Telegram-Init-Data": initData, "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
  } catch (e) { throw { net: true }; }
  let j = null;
  try { j = await r.json(); } catch (e) { /* no body */ }
  if (!r.ok) throw { status: r.status, text: j && typeof j.error === "string" ? j.error : "" };
  return j;
}

function why(e) {
  if (e.status === 401) return T("not_in_tg");
  if (e.net) return T("err_net");
  return e.text || T("err_node");
}

// ---- drawing ----
function h(tag, a, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(a || {})) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "hue") e.style.setProperty("--h", String(Number(v) || 0));
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) e.append(c);   // a string becomes a text node
  return e;
}

const HUE = { weekly: 265, air: 285, heat: 38, waves: 215, surf: 195, fire: 12, rain: 200 };
const hue = (name) => HUE[name] != null ? HUE[name] : [...String(name)].reduce((n, ch) => (n * 31 + ch.charCodeAt(0)) % 360, 7);
const ico = (name, glyph) => h("span", { class: "ico", hue: hue(name), "aria-hidden": "true" }, glyph || "");
const group = (rows, title) => [title ? h("h2", { class: "hdr" }, title) : null, h("div", { class: "group" }, rows)];
const fmt = (opts, d) => new Intl.DateTimeFormat(S.lang, opts).format(d);
const day = (iso) => { const [y, m, d] = String(iso).split("-").map(Number); return new Date(y, (m || 1) - 1, d || 1); };
const hhmm = (x) => { const m = Math.round(x * 60); return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };

const byFocus = (key) => [...document.querySelectorAll("[data-focus]")].find((e) => e.getAttribute("data-focus") === key);
function setNote(text) { $("note").textContent = text || ""; $("note").hidden = !text; }

function feedRow(f, on, i) {
  return h("button", {
    class: "row", role: "switch", "aria-checked": on ? "true" : "false", "aria-label": f.label,
    "aria-describedby": `fa-${i} fw-${i}`, "data-focus": "f:" + f.name, onclick: () => toggle(f.name),
  },
  ico(f.name, f.icon),
  h("span", { class: "t" }, h("h3", {}, f.label), h("p", { id: `fa-${i}` }, f.about), h("p", { class: "d", id: `fw-${i}` }, f.when)),
  h("span", { class: "trk", "aria-hidden": "true" }));
}

function feedsView() {
  const picks = S.pending ? S.want : new Set(S.me.picks || []);
  const out = [], all = S.me.catalogue;
  for (const [g, title] of [["week", "g_week"], ["event", "g_event"]]) {
    const items = S.me.catalogue.filter((f) => f.group === g);
    if (items.length) out.push(group(items.map((f) => feedRow(f, picks.has(f.name), all.indexOf(f))), T(title)));
  }
  const langs = [["en", "English"], ["id", "Bahasa Indonesia"]].map(([code, name]) => h("button", {
    class: "row", role: "radio", "aria-checked": S.lang === code ? "true" : "false", "data-focus": "l:" + code,
    onclick: () => setLang(code),
  }, h("span", { class: "t" }, h("span", { class: "one", lang: code }, name)), h("span", { class: "tick", "aria-hidden": "true" }, S.lang === code ? "✓" : "")));
  out.push(h("h2", { class: "hdr", id: "lang-hdr" }, T("lang_hdr")), h("div", { class: "group", role: "radiogroup", "aria-labelledby": "lang-hdr" }, langs));
  out.push(h("p", { class: "foot" }, T("keeps")));
  return out;
}

// Surf: `data` is a list of spot windows {spot, runs: [[from, to]], line: {en, id}}, in local hours.
const isSpots = (d) => Array.isArray(d) && d.length > 0 && d.every((s) => s && typeof s.spot === "string" && Array.isArray(s.runs));

function spotsView(spots) {
  const text = (s) => (s.line && (s.line[S.lang] || s.line.en)) || "";
  const same = spots.every((s) => text(s) === text(spots[0]));
  const LO = 6, HI = 18.5, span = HI - LO;   // the pack runs to dusk: its 18:00 hour ends at 18:30
  const clamp = (x) => Math.min(HI, Math.max(LO, Number(x) || LO));
  const hours = h("div", { class: "hrs", "aria-hidden": "true" }, h("span"), h("div", { class: "ticks" }, [6, 9, 12, 15, 18].map((x) => h("span", { style: `left:${((x - LO) / span * 100).toFixed(1)}%` }, String(x).padStart(2, "0")))));
  const rows = spots.map((s) => {
    const runs = s.runs.filter((r) => Array.isArray(r) && r.length === 2 && clamp(r[1]) > clamp(r[0]));
    const said = runs.map((r) => T("run", { from: hhmm(clamp(r[0])), to: hhmm(clamp(r[1])) })).join(", ");
    const label = runs.length ? T("spot_has", { spot: s.spot, runs: said }) : T("spot_none", { spot: s.spot });
    const bars = runs.map((r) => { const a = clamp(r[0]), b = clamp(r[1]); return h("i", { style: `left:${((a - LO) / span * 100).toFixed(1)}%;width:${((b - a) / span * 100).toFixed(1)}%` }); });
    return [h("div", { class: "spot", role: "img", "aria-label": label }, h("span", {}, s.spot), h("div", { class: "strip" }, bars)),
      same ? null : h("p", { class: "d" }, text(s))];
  });
  return [hours, rows, same && text(spots[0]) ? h("p", { class: "d" }, text(spots[0])) : null];
}

// Today: a row per picked feed. `figures[feed]` is {head, bars (48 hours from local midnight), past, scale, line, text,
// strength?}; `hours` is {start, now}. The bars before `past` were measured and are drawn solid, the rest is the forecast.
const pct = (x) => (Math.min(48, Math.max(0, x)) / 48 * 100).toFixed(1) + "%";

function strip(fig, name, hours) {
  const [lo, hi] = Array.isArray(fig.scale) ? fig.scale : [0, 1], span = (hi - lo) || 1;
  const bars = fig.bars.slice(0, 48).map((v, i) => {
    if (typeof v !== "number" || !isFinite(v) || v <= lo) return h("i");
    const solid = i < (fig.past || 0), s = Array.isArray(fig.strength) ? fig.strength[i] : null;
    const op = solid ? 1 : typeof s === "number" ? 0.2 + 0.6 * s : 0.45;
    const over = typeof fig.line === "number" && v >= fig.line;
    return h("i", { class: [solid ? "m" : "", over ? "over" : ""].join(" ").trim() || null,
      style: `height:${Math.max(4, Math.min(100, (v - lo) / span * 100)).toFixed(1)}%;opacity:${op.toFixed(2)}` });
  });
  const label = [fig.head, fig.text].filter(Boolean).join(". ").replace(/\.\./g, ".");
  return h("div", { class: "st", hue: hue(name), role: "img", "aria-label": label },
    bars, h("b", { class: "mid", style: "left:50%" }), h("b", { class: "now", style: "left:" + pct(hours.now) }));
}

function ticks(hours) {
  const d = new Date(String(hours.start).slice(0, 10) + "T12:00:00");
  d.setDate(d.getDate() + 1);
  const marks = [[0, "00"], [6, "06"], [12, "12"], [18, "18"], [24, fmt({ weekday: "short" }, d)], [30, "06"], [36, "12"], [42, "18"]];
  return h("div", { class: "tk", "aria-hidden": "true" }, marks.map(([x, t]) => h("span", { style: "left:" + pct(x) }, t)));
}

function dayRow(f, fig, line, hours) {
  const drawn = fig && Array.isArray(fig.bars) && hours && typeof hours.now === "number";
  const title = line && line.day ? T("about_" + line.day, { label: f.label }) : f.label;
  const right = fig && fig.head ? fig.head : line && !fig ? (line.day ? T("sent", { time: line.time }) : line.time) : null;
  const said = line ? (fig ? h("p", { class: "d" }, line.time + " · " + line.text) : h("p", {}, line.text)) : null;
  return h("div", { class: "row", "data-feed": f.name }, ico(f.name, f.icon), h("div", { class: "t" },
    h("h3", {}, title, right ? h("span", {}, right) : null),
    drawn ? strip(fig, f.name, hours) : null,
    fig && fig.text ? h("p", {}, fig.text) : null,
    line && isSpots(line.data) ? spotsView(line.data) : null,
    said,
    !fig && !line ? h("p", { class: "d" }, T("quiet_one")) : null));
}

function todayView() {
  const t = S.data.today, picks = S.me.picks || [];
  if (!picks.length) return [h("p", { class: "foot" }, T("none_picked"))];
  const lines = new Map((t.lines || []).map((l) => [l.feed, l])), figs = t.figures || {};
  // picked, or answered for: the node answers for what was picked when it read, which a save in flight can be ahead of
  const mine = S.me.catalogue.filter((f) => f.name !== "weekly" && (picks.includes(f.name) || lines.has(f.name) || figs[f.name]));
  if (!mine.length) return [h("p", { class: "foot" }, T("today_empty"))];
  const rows = mine.map((f) => dayRow(f, figs[f.name], lines.get(f.name), t.hours));
  const drawn = t.hours && mine.some((f) => figs[f.name] && Array.isArray(figs[f.name].bars));
  const names = Array.isArray(t.sources) ? t.sources.filter((x) => typeof x === "string") : [];
  const list = names.length > 1 ? names.slice(0, -1).join(", ") + " " + T("and") + " " + names[names.length - 1] : names[0];
  return [drawn ? ticks(t.hours) : null, group(rows), list ? h("p", { class: "foot" }, T("credit", { names: list })) : null];
}

function weekView() {
  const w = S.data.week, bars = w.bars || [], top = Math.max(1, ...bars.map((b) => b.pm25 || 0));
  const dust = bars.some((b) => b.pm25 != null) ? group([h("div", { class: "row" }, ico("air", "🌫️"), h("div", { class: "t" },
    h("h3", {}, T("bars_title"), h("span", {}, T("bars_unit"))),
    h("div", { class: "wk" }, bars.map((b) => {
      const d = fmt({ weekday: "long", day: "numeric", month: "short" }, day(b.day));
      const label = b.pm25 == null ? T("bar_none", { day: d }) : T("bar_has", { day: d, n: Math.round(b.pm25) });
      return h("div", { role: "img", "aria-label": label, title: label }, b.pm25 == null ? null : h("i", { style: `height:${Math.max(4, b.pm25 / top * 100).toFixed(1)}%` }));
    })),
    h("div", { class: "wkd", "aria-hidden": "true" }, bars.map((b) => h("span", {}, fmt({ weekday: "narrow" }, day(b.day)))))))]) : null;
  const lines = w.lines.map((l) => h("div", { class: "row" }, h("div", { class: "t" }, h("p", { class: "one" }, l))));
  return [dust, bars.length && !dust ? h("p", { class: "foot" }, T("no_bars")) : null, lines.length ? group(lines) : null];
}

function render() {
  const feeds = S.tab === "feeds";
  const keep = document.activeElement && document.activeElement.getAttribute("data-focus");
  $("place").textContent = S.tab === "today" ? T("today_title") : S.tab === "week" ? T("week_title") : S.me.place;
  $("sub").textContent = feeds ? T("feeds_sub")
    : S.tab === "today" ? T("today_sub", { date: S.data.today ? fmt({ weekday: "short", day: "numeric", month: "long" }, day(S.data.today.date)) : "" })
      : (S.data.week && S.data.week.head) || "";
  document.documentElement.lang = S.lang;
  for (const b of $("tabs").children) {
    const on = b.dataset.tab === S.tab;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
    b.lastElementChild.textContent = T("tab_" + b.dataset.tab);
    if (on) $("panel").setAttribute("aria-labelledby", b.id);
  }
  $("tabs").setAttribute("aria-label", S.me.place);
  const body = feeds ? feedsView() : S.err[S.tab] ? errGroup(S.err[S.tab], () => retry(S.tab))
    : !S.data[S.tab] || S.pending ? [h("p", { class: "foot", role: "status" }, T("loading"))] : S.tab === "today" ? todayView() : weekView();
  const to = nodeLink();
  if (to && S.me) body.push(group([h("button", { class: "row", onclick: openNode }, h("span", { class: "t" }, T("node_link")), h("span", { class: "tick", "aria-hidden": "true" }, "↗"))]));
  $("panel").replaceChildren(...body.flat(3).filter(Boolean));
  const back = keep && byFocus(keep);
  if (back) back.focus();
  mainButton();
}

const retryable = (e) => e.net || e.status >= 500;

function errGroup(e, again) {
  return [h("div", { class: "group" }, h("div", { class: "row" }, h("div", { class: "t" }, h("p", { class: "one", role: "alert" }, why(e))))),
    again && retryable(e) ? h("button", { class: "retry", onclick: again }, T("retry")) : null].filter(Boolean);
}

function fatal(e, again) {
  $("tabs").hidden = true;
  $("place").textContent = "";
  $("sub").textContent = "";
  $("panel").replaceChildren(...errGroup(e, again));
}

// ---- what the person does ----
let saving = Promise.resolve();

function toggle(name) {
  post("web_app_trigger_haptic_feedback", { type: "selection_change" });
  if (!S.pending) S.want = new Set(S.me.picks || []);
  S.want.has(name) ? S.want.delete(name) : S.want.add(name);              // from the latest state, so a double tap ends off
  const row = byFocus("f:" + name);
  if (row) row.setAttribute("aria-checked", String(S.want.has(name)));    // at once; the last answer redraws it
  queue();
}

let langSeq = 0;

function setLang(code) {
  if (code === S.lang) return;
  S.lang = code;
  setNote("");
  if (S.me.picks === null && !S.pending) {                                // no row yet: nothing to store, but the feeds' words follow
    render();
    return wordsIn(code);
  }
  if (!S.pending) S.want = new Set(S.me.picks || []);
  queue();
  render();
}

// With no row the node has the language only as a hint, so ask for the catalogue in it. An answer that comes after
// another tap, a pick or a row is not used: the latest tap, or the save's own answer, settles the page.
async function wordsIn(code) {
  const n = ++langSeq;
  try {
    const me = await api("me", { lang: code });
    if (n !== langSeq || S.pending || S.me.picks !== null || S.lang !== code) return;
    S.me = me;
    S.lang = me.lang;                                                     // a row made elsewhere since keeps its own
    render();
  } catch (e) {
    if (n === langSeq && !S.pending) { setNote(why(e)); render(); }
  }
}

// Saves run one after another, each sending what the page shows by then. Nothing is redrawn from an answer while
// another save is still waiting, so a switch never flickers back; the last answer settles the page.
function queue() {
  S.pending++;
  saving = saving.then(save).then(() => { if (--S.pending === 0) settle(); });
}

async function save() {
  try {
    const me = await api("save", { feeds: [...S.want], lang: S.lang });
    S.me = me;
    S.failed = "";
    for (const t of ["today", "week"]) { S.data[t] = null; S.err[t] = null; S.seq[t]++; }   // the picks changed what they show
  } catch (e) {
    post("web_app_trigger_haptic_feedback", { type: "notification", notification_type: "error" });
    S.failed = e.status === 401 || e.net ? why(e) : T("err_save");
  }
}

function settle() {
  S.want = new Set(S.me.picks || []);
  if (S.failed) S.lang = S.me.lang;
  else if (S.me.lang !== S.lang) S.lang = S.me.lang;
  setNote(S.failed || (S.me.stopped ? T("stopped") : ""));
  render();
  if (S.tab !== "feeds" && !S.data[S.tab]) load(S.tab);                       // whatever the order, the visible tab ends fresh
}

async function load(tab) {
  const n = ++S.seq[tab];
  S.err[tab] = null;
  let data = null, err = null;
  try { data = await (tab === "today" ? api("today") : api("week")); } catch (e) { err = e; }
  if (n !== S.seq[tab]) return;                                              // an older answer never lands over a newer one
  S.data[tab] = data;
  S.err[tab] = err;
  if (S.tab === tab && !S.pending) render();
}

function retry(tab) { S.err[tab] = null; render(); load(tab); }

async function show(tab) {
  S.tab = tab;
  setNote("");
  render();
  if (tab === "feeds") return;
  await saving;                                                              // what a pending save changes comes first
  if (S.tab === tab) load(tab);
}

// The report link opens only when it is https and, if the node has a public address, one of its own.
function reportLink() {
  const link = S.tab === "week" && S.data.week && S.data.week.link;
  if (typeof link !== "string") return null;
  try { if (new URL(link).protocol !== "https:") return null; } catch (e) { return null; }
  const base = String(S.me.public_url || "").replace(/\/+$/, "");
  return !base || link === base || link.startsWith(base + "/") ? link : null;
}

function mainButton() {
  const t = S.theme;
  post("web_app_setup_main_button", reportLink()
    ? { is_visible: true, is_active: true, is_progress_visible: false, text: T("report"), ...(t.button_color ? { color: t.button_color } : {}), ...(t.button_text_color ? { text_color: t.button_text_color } : {}) }
    : { is_visible: false });
}

// The node itself: its phone page inside Telegram's iOS and Android apps, the normal page everywhere else. The platform
// comes from the launch parameters Telegram puts in the hash. The address is the node's public one, else this page's own.
const MOBILE = ["ios", "android", "android_x"];
function nodeLink() {
  const base = String(S.me.public_url || "").replace(/\/+$/, "") || location.origin;
  if (!base.startsWith("https://")) return null;
  const platform = new URLSearchParams(location.hash.slice(1)).get("tgWebAppPlatform") || "";
  return base + (MOBILE.includes(platform) ? "/ui?layout=mobile" : "/ui");
}

function openNode() {
  const link = nodeLink();
  if (link) post("web_app_open_link", { url: link });
}

// The week link to the PDF opens through /tg/report, a page that shows the download while it comes: Telegram's own
// browser shows nothing until the whole file is there. It takes the language and the theme colours in the hash.
const PDF_END = /\/place\/report\.pdf(\?v=[0-9]{1,20})?$/;
function reportTarget(link) {
  if (!PDF_END.test(link)) return link;
  const t = S.theme, h = new URLSearchParams({ lang: S.lang }), v = PDF_END.exec(link)[1];
  if (v) h.set("v", v.slice(3));
  for (const [k, v] of [["bg", t.bg_color], ["text", t.text_color], ["hint", t.hint_color], ["button", t.button_color], ["button_text", t.button_text_color],
    ["place", S.me.place]]) if (v) h.set(k, v);
  return link.replace(PDF_END, "/tg/report") + "#" + h.toString();
}

function openReport() {
  const link = reportLink();
  if (link) post("web_app_open_link", { url: reportTarget(link) });
}

function keys(e) {
  const tabs = [...$("tabs").children], i = tabs.findIndex((b) => b === document.activeElement);
  const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
  if (i < 0 || to == null) return;
  e.preventDefault();
  const b = tabs[(to + tabs.length) % tabs.length];
  b.focus();
  show(b.dataset.tab);
}

async function start() {
  post("web_app_ready");
  post("web_app_expand");
  try { applyTheme(JSON.parse(new URLSearchParams(location.hash.slice(1)).get("tgWebAppThemeParams") || "{}")); } catch (e) { /* defaults */ }
  S.lang = /^id\b/.test(navigator.language || "") ? "id" : "en";
  $("place").textContent = "";
  if (!initData) return fatal({ status: 401 });
  try {
    S.me = await api("me");
  } catch (e) { return fatal(e, start); }
  S.lang = S.me.lang;
  $("tabs").hidden = false;
  for (const b of $("tabs").children) b.addEventListener("click", () => show(b.dataset.tab));
  $("tabs").addEventListener("keydown", keys);
  show(S.me.picks === null ? "feeds" : "today");
}

start();
