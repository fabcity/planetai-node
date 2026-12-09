// Runs the real app/static/tg/index.html and tg.js in jsdom, with a fake fetch and a fake Telegram bridge.
// Needs jsdom: found with require() or in $JSDOM_DIR (a node_modules folder); without it the test says skipped.
//     node tests/test_tg_page_smoke.js
"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
let JSDOM;
try { ({ JSDOM } = require(process.env.JSDOM_DIR ? path.join(process.env.JSDOM_DIR, "jsdom") : "jsdom")); }
catch (e) { console.log("  skipped: jsdom is not installed, so the page's behaviour was not run"); process.exit(0); }

const DIR = path.join(__dirname, "..", "app", "static", "tg");
const html = fs.readFileSync(path.join(DIR, "index.html"), "utf8").replace(/<script src="[^"]*"><\/script>/, "");
const js = fs.readFileSync(path.join(DIR, "tg.js"), "utf8");
const CAT = [
  { name: "weekly", label: "Weekly report", about: "The week.", when: "Mondays", icon: "📋", group: "week" },
  { name: "air", label: "Air", about: "Air.", when: "Daily", icon: "🌫️", group: "event" },
  { name: "surf", label: "Surf", about: "Surf.", when: "17:00", icon: "🏄", group: "event" },
];
const HASH = "#tgWebAppData=" + encodeURIComponent("query_id=A&user=%7B%22id%22%3A1%7D&hash=ab");
const tick = (n = 5) => new Promise((r) => setTimeout(r, n));
const me = (picks, o = {}) => ({ place: "Ungasan", lang: "en", picks, catalogue: CAT, public_url: "https://node.test", ...o });
const TODAY = (n) => ({ date: "2026-12-08", lines: [{ feed: "air", icon: "🌫️", label: "Air", time: "09:12", text: "answer " + n, data: null }], quiet: [] });
const WEEK = (link) => ({ head: "Ungasan", lines: ["a line"], link, bars: [{ day: "2026-11-30", pm25: 30 }, { day: "2026-12-01", pm25: null }] });

// A page whose calls wait until the test answers them: q.reply(name, body | {status, error}) answers the oldest.
async function open(first, hash = HASH) {
  const dom = new JSDOM(html, { url: "https://node.test/tg/" + hash, runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window, d = w.document, sent = [], posted = [], waiting = [];
  w.fetch = (url, o) => new Promise((res) => waiting.push({ name: url.split("/").pop(), body: JSON.parse(o.body), hdr: o.headers["X-Telegram-Init-Data"], res }));
  w.TelegramWebviewProxy = { postEvent: (e, data) => posted.push([e, JSON.parse(data)]) };
  const q = {
    w, d, sent, posted, waiting,
    reply(name, out) {
      const i = waiting.findIndex((c) => c.name === name);
      assert(i >= 0, `no waiting call to ${name}`);
      const [c] = waiting.splice(i, 1);
      sent.push(c);
      c.res({ ok: !(out && out.status), status: (out && out.status) || 200, json: async () => (out && out.status ? { error: out.error } : out) });
      return c;
    },
    text: () => d.body.textContent.replace(/\s+/g, " "),
    sw: (name) => d.querySelector(`[data-focus="f:${name}"]`),
    tab: (name) => d.getElementById("tab-" + name),
    button: () => posted.filter((p) => p[0] === "web_app_setup_main_button").pop()[1],
  };
  w.eval(js);
  await tick();
  q.reply("me", first);
  await tick();
  return q;
}

const toFeeds = async (q) => { q.reply("today", TODAY(0)); await tick(); q.tab("feeds").click(); await tick(); };

(async () => {
  // opens on Feeds with no row, on Today with one; the signed data is sent as it came
  let q = await open(me(null));
  assert.equal(q.tab("feeds").getAttribute("aria-selected"), "true");
  assert.equal(q.d.querySelectorAll("[role=switch]").length, 3);
  assert(q.text().includes("This node keeps only your chat number and what you picked."));
  q = await open(me(["air"]));
  assert.equal(q.tab("today").getAttribute("aria-selected"), "true");
  q.reply("today", TODAY(1)); await tick();
  assert(q.text().includes("answer 1"));
  assert.equal(q.sent[0].hdr, "query_id=A&user=%7B%22id%22%3A1%7D&hash=ab");
  console.log("ok  opens on the right tab");

  // a double tap on one switch before any answer ends off, from the latest state
  q = await open(me(["weekly"])); await toFeeds(q);
  q.sw("air").click(); q.sw("air").click();
  assert.equal(q.sw("air").getAttribute("aria-checked"), "false");
  await tick();
  assert.deepEqual(q.reply("save", me(["weekly"])).body.feeds, ["weekly"]);
  await tick();
  assert.deepEqual(q.reply("save", me(["weekly"])).body.feeds, ["weekly"], "the last save ends off");
  await tick();
  assert.equal(q.sw("air").getAttribute("aria-checked"), "false");
  assert.equal(q.sw("weekly").getAttribute("aria-checked"), "true");

  // two different switches while the first save is out: the first answer does not flick the second back
  q = await open(me(["weekly"])); await toFeeds(q);
  q.sw("air").click(); await tick();
  q.sw("surf").click();
  assert.deepEqual(q.reply("save", me(["weekly", "air"])).body.feeds, ["weekly", "air"]);
  await tick();
  assert.equal(q.sw("surf").getAttribute("aria-checked"), "true", "no flicker from the first answer");
  assert.equal(q.sw("air").getAttribute("aria-checked"), "true");
  assert.deepEqual(q.reply("save", me(["weekly", "air", "surf"])).body.feeds, ["weekly", "air", "surf"]);
  await tick();
  assert.equal(q.sw("surf").getAttribute("aria-checked"), "true");
  console.log("ok  a double tap ends off, and no flicker while saves are queued");

  // a tab opened while a save is pending waits for it, and shows what the save left
  q = await open(me(["weekly"])); await toFeeds(q);
  q.sw("surf").click();
  q.tab("today").click(); await tick();
  assert(q.text().includes("Loading") && q.waiting.every((c) => c.name === "save"), "Today does not fetch before the save answers");
  q.reply("save", me(["weekly", "surf"])); await tick();
  assert(q.waiting.some((c) => c.name === "today"), "Today is fetched after the save");
  while (q.waiting.length) q.reply("today", TODAY(2));
  await tick();
  assert(q.text().includes("answer 2") && !q.text().includes("Loading"));
  console.log("ok  Today waits for a pending save");

  // a save that lands while Today is showing leaves the tab fresh, never stuck on Loading
  q = await open(me(["air"]));
  q.reply("today", TODAY(1)); await tick();
  q.tab("feeds").click(); await tick();
  assert(q.text().includes("Weekly report"));
  q.sw("surf").click();
  q.tab("today").click(); await tick();
  q.reply("save", me(["air", "surf"])); await tick();
  while (q.waiting.length) q.reply("today", TODAY(3));
  await tick();
  assert(q.text().includes("answer 3") && !q.text().includes("answer 1") && !q.text().includes("Loading"));
  console.log("ok  the visible tab ends fresh after a save");

  // an older answer never lands over a newer one
  q = await open(me(["air"]));
  q.tab("week").click(); await tick();            // asks for week (old)
  q.tab("today").click(); await tick();
  q.tab("week").click(); await tick();            // asks again (new)
  const olds = q.waiting.filter((c) => c.name === "week");
  assert.equal(olds.length, 2);
  const [oldest, newest] = olds;
  q.waiting.splice(q.waiting.indexOf(newest), 1); q.waiting.splice(q.waiting.indexOf(oldest), 1);
  const ans = (c, link) => c.res({ ok: true, status: 200, json: async () => WEEK(link) });
  ans(newest, "https://node.test/ui#new"); await tick();
  ans(oldest, "https://node.test/ui#old"); await tick();
  assert.equal(q.button().is_visible, true);
  q.w.Telegram.WebView.receiveEvent("main_button_pressed");
  assert.deepEqual(q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1], { url: "https://node.test/ui#new" });
  console.log("ok  a stale answer is ignored");

  // a failed tab says so and offers Try again; it is never a silent Loading
  q = await open(me(["air"]));
  q.reply("today", { status: 500, error: "The node could not answer that. Try again in a moment." }); await tick();
  assert(q.text().includes("Try again") && !q.text().includes("Loading"), q.text());
  q.tab("feeds").click(); q.tab("today").click(); await tick();
  q.reply("today", TODAY(4)); await tick();
  assert(q.text().includes("answer 4"));
  q.tab("week").click(); await tick();
  q.reply("week", { status: 503, error: "x" }); await tick();
  q.d.querySelector(".retry").click(); await tick();
  q.reply("week", WEEK("https://node.test/ui#data/report")); await tick();
  assert(q.text().includes("a line"));
  console.log("ok  a failed tab can be retried");

  // no row: tapping Bahasa Indonesia asks the node for the catalogue in that language, and the words switch with it
  const CAT_ID = CAT.map((f) => ({ ...f, label: f.label + " (id)", about: "Tentang " + f.name }));
  q = await open(me(null));
  assert(q.text().includes("Weekly report"));
  q.d.querySelector('[data-focus="l:id"]').click(); await tick();
  assert(q.text().includes("Kabar") || q.text().includes("Pilih yang ingin"), "the page's own words switch at once");
  assert.deepEqual(q.reply("me", me(null, { lang: "id", catalogue: CAT_ID })).body, { lang: "id" });
  await tick();
  assert(q.text().includes("Weekly report (id)") && q.text().includes("Tentang air"), "the feed words follow");
  assert.equal(q.waiting.length, 0, "it made no save");
  // back to English before the first answer: the older answer does not land over the newer one
  q = await open(me(null));
  q.d.querySelector('[data-focus="l:id"]').click(); await tick();
  q.d.querySelector('[data-focus="l:en"]').click(); await tick();
  q.reply("me", me(null, { lang: "id", catalogue: CAT_ID })); await tick();
  q.reply("me", me(null)); await tick();
  assert(q.text().includes("Weekly report") && !q.text().includes("(id)") && q.d.querySelector('[data-focus="l:en"]').getAttribute("aria-checked") === "true");
  // with a row the language is a save, not a me call
  q = await open(me(["air"])); q.reply("today", TODAY(0)); await tick(); q.tab("feeds").click(); await tick();
  q.d.querySelector('[data-focus="l:id"]').click(); await tick();
  assert.deepEqual(q.waiting.map((c) => c.name), ["save"]);
  console.log("ok  the language with no row");

  // a failed save puts the switch back and says so
  q = await open(me(["weekly"])); await toFeeds(q);
  q.sw("air").click(); await tick();
  q.reply("save", { status: 500, error: "no" }); await tick();
  assert.equal(q.sw("air").getAttribute("aria-checked"), "false");
  assert(q.d.getElementById("note").textContent.includes("did not save"));
  console.log("ok  a failed save");

  // the report button: https only, and the node's own address when it has one
  for (const [link, pub, shown] of [["https://node.test/ui#r", "https://node.test", true], ["http://node.test/ui#r", "", false],
    ["https://elsewhere.test/ui", "https://node.test", false], ["https://node.test.evil.test/x", "https://node.test", false], [null, "https://node.test", false]]) {
    q = await open(me(["air"], { public_url: pub }));
    q.tab("week").click(); await tick();
    q.reply("week", WEEK(link)); await tick();
    assert.equal(q.button().is_visible, shown, `${link} with ${pub}`);
    q.w.Telegram.WebView.receiveEvent("main_button_pressed");
    assert.equal(q.posted.filter((p) => p[0] === "web_app_open_link").length, shown ? 1 : 0, `${link} opens only when shown`);
  }
  console.log("ok  the report link");

  // a link to the node's PDF opens through /tg/report with the language and colours; any other link opens as it is
  q = await open(me(["air"], { place: "Ungasan" }));
  q.tab("week").click(); await tick();
  q.reply("week", WEEK("https://node.test/place/report.pdf")); await tick();
  q.w.Telegram.WebView.receiveEvent("main_button_pressed");
  const wrapped = q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1].url;
  assert(wrapped.startsWith("https://node.test/tg/report#") && wrapped.includes("lang=en") && wrapped.includes("place=Ungasan") && !wrapped.includes("place/report.pdf"), wrapped);
  // a versioned PDF link passes its digits on as v; an unversioned one carries none
  assert(!wrapped.includes("v="), wrapped);
  q = await open(me(["air"], { place: "Ungasan" }));
  q.tab("week").click(); await tick();
  q.reply("week", WEEK("https://node.test/place/report.pdf?v=20261209112947")); await tick();
  q.w.Telegram.WebView.receiveEvent("main_button_pressed");
  const vwrapped = q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1].url;
  assert(vwrapped.startsWith("https://node.test/tg/report#") && vwrapped.includes("v=20261209112947") && !vwrapped.includes("place/report.pdf"), vwrapped);
  q = await open(me(["air"]));
  q.tab("week").click(); await tick();
  q.reply("week", WEEK("https://node.test/ui#place/report")); await tick();
  q.w.Telegram.WebView.receiveEvent("main_button_pressed");
  assert.deepEqual(q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1], { url: "https://node.test/ui#place/report" });
  console.log("ok  the PDF link opens through the progress page");

  // report.html: builds the versioned PDF address from a valid v, ignores a bad one; a versioned address may come from the
  // cache (it never changes, and the handover opens that copy), the plain one is fetched with no-cache
  for (const [hash, want] of [["#lang=en&v=20261209112947", "/place/report.pdf?v=20261209112947"], ["#lang=en&v=1;x", "/place/report.pdf"],
    ["#lang=en&v=abc", "/place/report.pdf"], ["#lang=en", "/place/report.pdf"]]) {
    const rd = new JSDOM(fs.readFileSync(path.join(DIR, "report.html"), "utf8"), { url: "https://node.test/tg/report" + hash, runScripts: "dangerously", pretendToBeVisual: true,
      beforeParse(w) { w.__f = []; w.fetch = (u, o) => { w.__f.push([u, o]); return new Promise(() => {}); }; } });
    assert.equal(rd.window.__f.length, 1, hash);
    assert.equal(rd.window.__f[0][0], want, hash);
    assert.equal(rd.window.__f[0][1].cache, want.includes("?v=") ? undefined : "no-cache", hash);
  }
  console.log("ok  the report page's versioned fetch");

  // a spot with two runs lists both
  q = await open(me(["surf"]));
  q.reply("today", { date: "2026-12-08", quiet: [], lines: [{ feed: "surf", icon: "🏄", label: "Surf", time: "17:00", text: "t",
    data: [{ spot: "Uluwatu", day: "x", runs: [[7, 10], [15, 17]], line: { en: "1.6 m", id: "1,6 m" } }] }] }); await tick();
  assert.equal(q.d.querySelector(".spot").getAttribute("aria-label"), "Uluwatu, 07:00 to 10:00, 15:00 to 17:00");
  assert.equal(q.d.querySelectorAll(".strip i").length, 2);
  // the pack's evening hour runs to 18:30: the page says so, and the bar reaches the end of the strip
  q = await open(me(["surf"]));
  q.reply("today", { date: "2026-12-08", quiet: [], lines: [{ feed: "surf", icon: "🏄", label: "Surf", time: "17:00", text: "t",
    data: [{ spot: "Canggu", day: "x", runs: [[15, 18.5]], line: { en: "1 m", id: "1 m" } }, { spot: "Balangan", day: "x", runs: [[5, 7]], line: { en: "1 m", id: "1 m" } }] }] }); await tick();
  const sp = [...q.d.querySelectorAll(".spot")];
  assert.equal(sp[0].getAttribute("aria-label"), "Canggu, 15:00 to 18:30");
  assert.equal(sp[1].getAttribute("aria-label"), "Balangan, 06:00 to 07:00");
  assert.match(sp[0].querySelector(".strip i").getAttribute("style"), /left:72\.0%;width:28\.0%/);
  console.log("ok  surf strips");

  // Today: a row per picked feed in the catalogue's order (never the weekly), each with its figure now, 48 hours of
  // bars (measured solid, the forecast pale, over the line marked), the line on what is ahead, and what the feed sent
  const CAT2 = [CAT[0], CAT[1], { name: "heat", label: "Heat", about: "H.", when: "W", icon: "🌡️", group: "event" },
    CAT[2], { name: "rain", label: "Rain and floods", about: "R.", when: "W", icon: "🌧️", group: "event" }];
  const pm = Array.from({ length: 48 }, (_, i) => (i < 10 ? 12 : i === 30 ? 40 : 20));
  q = await open(me(["rain", "weekly", "surf", "heat", "air"], { catalogue: CAT2 }));
  q.reply("today", { date: "2026-12-09", hours: { start: "2026-12-09T00:00:00+08:00", now: 9.5 },
    lines: [{ feed: "surf", icon: "🏄", label: "Surf", time: "17:00", text: "Uluwatu looks good", day: "today",
      data: [{ spot: "Uluwatu", runs: [[7, 10]], line: { en: "0.8 m", id: "0,8 m" } }] }],
    quiet: [{ feed: "heat", icon: "🌡️", label: "Heat" }],
    figures: { air: { head: "14 µg/m³", bars: pm, past: 10, scale: [0, 40], line: 35, text: "The highest for the rest of today is 22, at 23:00." },
      rain: { head: "dry so far", bars: Array(48).fill(0), strength: Array(48).fill(0.1), past: 0, scale: [0, 2], line: null, text: "Tomorrow looks dry." } },
    sources: ["Open-Meteo (CC-BY 4.0)", "CAMS"] }); await tick();
  const rows = [...q.d.querySelectorAll(".row[data-feed]")];
  assert.deepEqual(rows.map((r) => r.getAttribute("data-feed")), ["air", "heat", "surf", "rain"]);
  const airSt = rows[0].querySelector(".st");
  assert.equal(airSt.querySelectorAll("i").length, 48);
  assert.equal(airSt.querySelectorAll("i.m").length, 10, "the measured hours are drawn solid");
  assert.equal(airSt.querySelectorAll("i.over").length, 1, "the one hour over the line is marked");
  assert.match(airSt.querySelector("b.now").getAttribute("style"), /left:19\.8%/);
  assert.match(airSt.querySelector("b.mid").getAttribute("style"), /left:50(\.0)?%/);
  assert.equal(airSt.getAttribute("role"), "img");
  assert.equal(airSt.getAttribute("aria-label"), "14 µg/m³. The highest for the rest of today is 22, at 23:00.");
  assert(rows[0].textContent.includes("14 µg/m³") && rows[0].textContent.includes("22, at 23:00"));
  assert.equal(rows[3].querySelectorAll(".st i[style]").length, 0, "a zero draws no bar");
  assert(rows[1].textContent.includes("Heat") && rows[1].textContent.includes("Nothing yet today"));
  assert(rows[2].querySelector("h3").textContent.includes("Surf, today") && rows[2].querySelector("h3").textContent.includes("sent 17:00"));
  assert(rows[2].textContent.includes("Uluwatu looks good") && rows[2].querySelector(".spot"));
  assert.equal(q.d.querySelectorAll(".tk").length, 1, "one row of hours above the strips");
  assert(q.d.querySelector(".tk").textContent.includes("Thu"));
  assert(!q.text().includes("Nothing today"));
  assert(q.text().includes("Forecast from Open-Meteo (CC-BY 4.0) and CAMS."));
  // an answer without figures (an older node, or the figures failed) still lists what the feeds said
  q = await open(me(["air", "surf"]));
  q.reply("today", TODAY(7)); await tick();
  assert(q.text().includes("answer 7") && !q.d.querySelector(".st") && !q.d.querySelector(".tk"));
  q = await open(me(["air"], { lang: "id", catalogue: CAT2 }));
  q.reply("today", { date: "2026-12-09", hours: { start: "2026-12-09T00:00:00+08:00", now: 20 }, lines: [], quiet: [],
    figures: {}, sources: [] }); await tick();
  assert(q.text().includes("Belum ada apa-apa hari ini"));
  console.log("ok  today's rows, strips and credits");

  // the node link: the phone page in Telegram's phone apps, the normal page elsewhere
  const withPlatform = (p) => HASH + "&tgWebAppPlatform=" + p;
  const nodeBtn = (q) => [...q.d.querySelectorAll("button.row")].find((b) => b.textContent.includes("Open the node"));
  for (const [platform, url] of [["ios", "https://node.test/ui?layout=mobile"], ["android", "https://node.test/ui?layout=mobile"],
    ["android_x", "https://node.test/ui?layout=mobile"], ["tdesktop", "https://node.test/ui"], ["macos", "https://node.test/ui"], ["weba", "https://node.test/ui"]]) {
    q = await open(me(["air"]), withPlatform(platform));
    nodeBtn(q).click();
    assert.deepEqual(q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1], { url }, platform);
  }
  q = await open(me(["air"]));                                              // no platform in the launch params: the normal page
  nodeBtn(q).click();
  assert.deepEqual(q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1], { url: "https://node.test/ui" });
  q = await open(me(["air"], { public_url: "https://x.ts.net:8443/" }), withPlatform("ios"));   // the node's public address, no double slash
  nodeBtn(q).click();
  assert.deepEqual(q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1], { url: "https://x.ts.net:8443/ui?layout=mobile" });
  q = await open(me(["air"], { public_url: "" }));                          // none set: this page's own address
  nodeBtn(q).click();
  assert.deepEqual(q.posted.filter((p) => p[0] === "web_app_open_link").pop()[1], { url: "https://node.test/ui" });
  q = await open(me(["air"], { public_url: "http://node.test" }));          // Telegram opens https only
  assert.equal(nodeBtn(q), undefined, "no link for an http address");
  q.tab("today").click(); q.reply("today", TODAY(1)); await tick();
  assert.equal(nodeBtn(q), undefined);
  q = await open(me(["air"]));                                              // the link is on every tab
  q.tab("today").click(); q.reply("today", TODAY(1)); await tick();
  assert.ok(nodeBtn(q), "on Today too");
  q = await open(me(["air"], { lang: "id" }));
  assert.ok([...q.d.querySelectorAll("button.row")].some((b) => b.textContent.includes("Buka node")), "in Indonesian");
  console.log("ok  the node link");
  console.log("tg page behaviour ok");
})().catch((e) => { console.error(e); process.exit(1); });
