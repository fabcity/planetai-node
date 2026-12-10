"""Data › Report's smoke days (doors-data.js :: smokeHtml, smokeBlock, smokePage), lifted out and run in node against
fixtures of GET /smoke: the normal record, an empty one, a place always over the line, a month the node did not hear,
and a private node, which draws nothing.

JSON goes through a temp file, never argv (the 128 KB E2BIG limit on Linux CI).
Run: python3 tests/test_doors_smoke.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
fails: list[str] = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


if not shutil.which("node"):
    print("  ✓ doors-smoke: node not installed (skipped)")
    sys.exit(0)

RULE = {"line": 25.0, "ratio": 1.5, "hours": 2, "stations": 3}
SECT0 = {k: 0 for k in ("N", "NE", "E", "SE", "S", "SW", "W", "NW", "calm", "mixed", "none")}


def record(states: dict[str, str], high=0, line=RULE["line"]):
    days, months, hours, sectors = [], {}, [0] * 24, dict(SECT0)
    for d, st in sorted(states.items()):
        smoke = st == "smoke"
        days.append({"day": d, "state": st, "smoke_hours": 3 if smoke else 0, "peak": 40 if smoke else None,
                     "first_hour": 18 if smoke else None, "sector": "NW" if smoke else None, "wind": "measured" if smoke else "none"})
        months.setdefault(d[:7], {"smoke": 0, "clear": 0, "unheard": 0})[st] += 1
        if smoke:
            sectors["NW"] += 1
            for h in (18, 19, 20):
                hours[h] += 1
    return {"schema": "smoke-days-v0", "rule": {**RULE, "line": line}, "from": days[0]["day"], "to": days[-1]["day"],
            "distance": "ring", "days": days, "months": [{"month": k, **v} for k, v in sorted(months.items())],
            "hours": hours, "sectors": sectors, "high": high}


def span(start, n, f):
    d0 = date.fromisoformat(start)
    return {(d0 + timedelta(i)).isoformat(): f(i) for i in range(n)}


normal = record(span("2026-10-01", 40, lambda i: "smoke" if i in (2, 3, 20) else "unheard" if i == 5 else "clear"))
normal["sectors"].update(NW=2, calm=1)
gap = record({**span("2026-09-01", 30, lambda i: "smoke" if i == 4 else "clear"), **span("2026-10-01", 31, lambda i: "unheard"),
              **span("2026-11-01", 10, lambda i: "clear")})
always = record(span("2026-10-01", 30, lambda i: "unheard" if i == 0 else "clear"), high=20, line=35.5)
notquite = record(span("2026-10-01", 30, lambda i: "clear"), high=15)
arriving = json.loads(json.dumps(normal))           # smoke arriving now from the north-east, and said on two past days
arriving["arriving"] = {"sector": 1, "from": 10, "to": 25}
for _d in arriving["days"]:
    _d["arriving"] = _d["day"] in ("2026-10-03", "2026-10-09")
CASES = {"normal": normal, "arriving": arriving,
         "emptyarr": {"schema": "smoke-days-v0", "days": [], "starts": "2026-09-15", "arriving": {"sector": 6, "from": 0, "to": 10}},
         "badarr": {**normal, "arriving": {"sector": 9, "from": 10, "to": 25}}, "gap": gap, "always": always, "notquite": notquite,
         "empty": {"schema": "smoke-days-v0", "days": [], "starts": "2026-09-15"},
         "nostart": {"schema": "smoke-days-v0", "days": [], "starts": None},
         "long": record(span("2025-01-01", 600, lambda i: "smoke" if i % 50 == 0 else "clear")),
         "other": {"schema": "something-else", "days": []}, "off": None}

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / "c.json"
    p.write_text(json.dumps(CASES))
    prog = f"""
const fs = require('fs'), vm = require('vm');
const dd = fs.readFileSync('./app/static/doors-data.js', 'utf8'), core = fs.readFileSync('./app/static/doors-core.js', 'utf8');
const wm = fs.readFileSync('./app/static/doors-wallmap.js', 'utf8');
const lift = n => dd.match(new RegExp('^function ' + n + '\\\\([\\\\s\\\\S]*?\\\\n}}\\\\n', 'm'))[0];
const block = (src, re) => src.match(re)[0] + '\\n';
const src = core.match(/^const esc = .*$/m)[0] + '\\n' + wm.match(/^const notHouse = .*$/m)[0] + '\\n'
  + block(dd, /^const SMK = \\{{[\\s\\S]*?\\n\\}};/m) + block(dd, /^const SMK_LOC = .*$/m) + block(dd, /^const SMK_SECT = .*$/m)
  + block(dd, /^let SMOKE_LAST = .*$/m) + block(dd, /^const repState = .*$/m) + block(dd, /^const smokeLang = .*$/m)
  + lift('smokeHtml') + lift('smokeBlock') + lift('smokePage') + lift('printSmoke');
const cases = JSON.parse(fs.readFileSync({json.dumps(str(p))}, 'utf8')), out = {{ html: {{}}, print: {{}}, block: {{}} }};
const mk = (kind, answer, hash) => {{
  const sec = {{ innerHTML: 'old', hidden: false, dataset: {{}}, on: {{}}, addEventListener(e, f) {{ this.on[e] = f; }} }}, c = {{ D: {{ health: {{ kind }}, locale: 'en' }}, location: {{ hash: hash || '#data/report' }}, URLSearchParams,
    $: q => (q === '#d-smoke' ? sec : null), asked: 0,
    fetch: () => {{ c.asked++; return Promise.resolve({{ ok: answer != null, json: () => Promise.resolve(answer) }}); }} }};
  vm.createContext(c); vm.runInContext(src, c); return [c, sec];
}};
const [c0] = mk('community', null);
for (const [k, j] of Object.entries(cases)) for (const lc of ['en', 'es', 'id']) out.html[k + '.' + lc] = c0.smokeHtml(j, lc);
for (const k of ['normal', 'gap', 'empty', 'long', 'arriving']) out.print[k] = c0.smokePage(cases[k], 'en', '<div class="wfoot">F</div>', 'example-node');
(async () => {{
  for (const [label, kind, k, hash] of [['community', 'community', 'normal'], ['private', 'home', 'normal'], ['other', 'community', 'other'],
                                        ['off', 'community', 'off'], ['idlang', 'community', 'normal', '#data/report?lang=id'], ['district', 'district', 'empty']]) {{
    const [c, sec] = mk(kind, cases[k], hash); await c.smokeBlock(); await new Promise(r => setTimeout(r, 0));
    out.block[label] = {{ html: sec.innerHTML, hidden: sec.hidden, asked: c.asked, last: !!vm.runInContext('SMOKE_LAST', c) }};
  }}
  /* Print smoke days: sets the body's class, prints, and takes both away after printing */
  {{ const [c, sec] = mk('community', cases.normal); await c.smokeBlock(); await new Promise(r => setTimeout(r, 0));
    const cls = new Set(), box = {{ innerHTML: '' }}, L = {{}};
    Object.assign(c, {{ document: {{ body: {{ classList: {{ add: k => cls.add(k), remove: k => cls.delete(k) }} }} }},
      window: {{ addEventListener: (e, f) => {{ L[e] = f; }}, removeEventListener: e => {{ delete L[e]; }}, print: () => {{ out.printing = {{ cls: [...cls], page: box.innerHTML }}; }} }} }});
    c.$ = q => (q === '#wpages' ? box : null); c.D.health.node = 'example-node';
    sec.on.click({{ target: {{ closest: q => q === '[data-smokepdf]' }} }}); L.afterprint(); out.after = {{ cls: [...cls], page: box.innerHTML, listening: Object.keys(L) }}; }}
  /* Now's Smoke row (doors-now.js): only while the answer says smoke is arriving, a link to the record */
  {{ const now = fs.readFileSync('./app/static/doors-now.js', 'utf8'), c = {{}};
    vm.createContext(c); vm.runInContext(src + now.match(new RegExp('^function smokeAround\\\\([\\\\s\\\\S]*?\\\\n}}\\\\n', 'm'))[0], c);
    out.row = [cases.arriving.arriving, null, undefined, {{ sector: 9, from: 0, to: 10 }}, {{ sector: 2, from: 10, to: 10 }}].map(a => c.smokeAround(a)); }}
  console.log(JSON.stringify(out));
}})();
"""
    _p = subprocess.run(["node"], input=prog, capture_output=True, text=True)
    if _p.returncode:
        print(_p.stderr[-1500:])
        sys.exit(1)
    r = json.loads(_p.stdout)

H = r["html"]
strip = lambda h: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))  # noqa: E731

# ---- the normal record: the six parts, the counts in one sentence, the line from the rule
n = H["normal.en"]
g = H["gap.en"]
check(n.startswith("<h2>Smoke days</h2>"), n[:80])
check("3 smoke days since 1 October 2026. One day was not heard well enough to say." in n, strip(n)[:300])
check(all(t in n for t in ("<h3>Every day</h3>", "<h3>Smoke days by month</h3>", "<h3>The hours smoke was in the air</h3>",
                           "<h3>Where the wind came from on smoke days</h3>")), "the strip, the months, the hours and the rose")
check(n.count('class="skd smoke"') == 3 + 1 and n.count('class="skd clear"') == 36 + 1 and n.count('class="skd unheard"') == 1,
      "a cell a day in its state, plus the legend's two samples")
check('title="3 October 2026: a smoke day, 3 hours of smoke"' in n and 'title="6 October 2026: not heard well enough to say"' in n
      and 'title="1 October 2026: clear"' in n, "every cell says its day and state in words")
check('<b>3</b>' in n and '<b>0</b>' in n and "October 2026: 3 smoke days, 27 clear, 1 not heard" in n, "a number on each month's bar, and words")
check(n.count('class="skb"') == 2 + 24, "two months, 24 hours")
check('title="At 18:00, smoke on 3 of the smoke days"' in n and 'title="At 03:00, smoke on 0 of the smoke days"' in n, "every hour's bar says itself")
check("2 smoke days with the wind from the north-west" in n and ">NW 2<" in n and n.count("<path") == 1, "the rose: one wedge, NW, counted")
check("Calm on one smoke day." in n and "kept changing" not in n and "No wind was known" not in n, "calm counted in words; zero kinds left out")
check("at least 25 µg/m³ and at least 1.5 times" in n and "at least 3 outdoor sensors reporting" in n and "2 smoke hours or more" in n, "the rule's four numbers")
check("the outdoor ones in and around this cell" in n and "public" not in n and "not where the smoke came from" in n, "which sensors, and what direction means")
check(n.count('class="skd out"') == 22 and '.skd.out{visibility:hidden}' in (ROOT / "app/static/doors.html").read_text(), "days outside the record are absent, not gaps")
check(g.count('class="skd out"') == 22 and g.count('class="skd unheard"') == 31, "out and unheard stay apart")
for k, v in H.items():
    check(not re.search(r"\d+(\.\d+)?\s*°|\bdegrees?\b|grados|derajat", v), f"{k}: no degrees")
    check("35.5" not in v or k.startswith("always"), f"{k}: the line is only ever the node's")
check("1,5 veces" in H["normal.es"] and "3 días de humo desde el 1 de octubre de 2026." in H["normal.es"], strip(H["normal.es"])[:200])
check("3 hari berasap sejak 1 Oktober 2026." in H["normal.id"] and "Data satu hari tidak cukup untuk dinilai." in H["normal.id"], strip(H["normal.id"])[:200])
check(">BL 2<" in H["normal.id"] and ">NO 2<" in H["normal.es"], "the sectors' letters in each language")

# ---- the print button, the legend's gap, one label on the calendar, heights as numbers
check('<button type="button" class="ybtn" data-smokepdf="1">Print smoke days</button>' in n and "Imprimir días de humo" in H["normal.es"]
      and "Cetak hari berasap" in H["normal.id"], "a print button in each language")
check('<span class="skd gap"></span> not heard' in n and 'class="skd unheard" title=' in n, "the legend's gap has its own swatch; the cells stay blank")
check(n.count('role="img"') == 1 + 2 + 24 and '<div class="skcal" role="img" aria-label="Every day from 1 October 2026 to 9 November 2026: 3 smoke days, 36 clear, 1 not heard well enough to say.">' in n,
      "one label on the calendar, none on its cells")
check(not re.search(r'class="skd[^"]*"[^>]*aria-label', n), "no cell carries its own label")
check(all(re.fullmatch(r"\d+(\.\d+)?", h) for h in re.findall(r'style="height:([^%"]*)%', n)), "heights are plain numbers")

# ---- the three special states
check(H["empty.en"].startswith("<h2>Smoke days</h2><p class=\"sklead\">The record starts on 15 September 2026.</p>") and "data-smokepdf" in H["empty.en"], H["empty.en"])
check("El registro empieza el 15 de septiembre de 2026." in H["empty.es"] and "Catatan dimulai pada 15 September 2026." in H["empty.id"], "the start in es and id")
check("The record starts once this node reads the air outside." in H["nostart.en"], H["nostart.en"])
a = H["always.en"]
check("The air here is over 35.5 µg/m³ most hours, so no single day stands out as a smoke day. One day was not heard well enough to say." in a, strip(a)[:300])
check("since" not in strip(a).split("Every day")[0] and "Smoke days by month" not in a and "<svg" not in a, "no count of zero, no empty charts")
check("35,5 µg/m³" in H["always.es"] and "35,5 µg/m³" in H["always.id"], "the line in each language's numbers")
q = H["notquite.en"]
check("No smoke days since 1 October 2026." in q and "most hours" not in q, "half the days over the line is not most")
g = H["gap.en"]
check(g.count('class="skd unheard"') == 31 and 'title="15 October 2026: not heard well enough to say"' in g, "a month unheard is a month of gaps")
check('title="October 2026: not heard well enough to say"' in g and "<b>–</b>" in g, "its month's bar says it was not heard, not 0")
check("One smoke day since 1 September 2026. 31 days were not heard well enough to say." in g, strip(g)[:200])
check(all(H[f"{k}.{lc}"] == "" for k in ("other", "off") for lc in ("en", "es", "id")), "no schema, nothing drawn")

# ---- the role: a community node draws it, a private node draws nothing and asks nothing
B = r["block"]
check(B["community"]["html"].startswith("<h2>Smoke days</h2>") and not B["community"]["hidden"] and B["community"]["last"], B["community"])
check(B["private"] == {"html": "", "hidden": True, "asked": 0, "last": False}, B["private"])
check(B["other"]["html"] == "" and B["other"]["hidden"] and not B["other"]["last"], B["other"])
check(B["off"]["html"] == "" and B["off"]["hidden"], B["off"])
check("hari berasap sejak" in B["idlang"]["html"], "the Report's language in the address wins")
check("The record starts on 15 September 2026." in B["district"]["html"], B["district"])

# ---- the PDF page: one A4 sheet, the last 12 months of the strip, no screen heading
P = r["print"]
check(P["normal"].startswith('<section class="wpage spage"><div class="wk">example-node</div><h1>Smoke days</h1>') and "<h2>" not in P["normal"]
      and P["normal"].endswith('<div class="wfoot">F</div></section>'), P["normal"][:200])
check(P["empty"].count("wpage") == 1 and "The record starts on 15 September 2026." in P["empty"], P["empty"])
check(P["long"].count('class="skm"') == 12 and r["html"]["long.en"].count('class="skm"') == 20, "the page keeps the last 12 months; the screen all 20")
html = (ROOT / "app/static/doors.html").read_text()
A, row, c_print = r["html"], r["row"], r["print"]["arriving"]
check('<p class="sklead sknow">Smoke is arriving now from the north-east, 10 to 25 km away.</p>' in A["arriving.en"], "the open event leads the record")
check("Ahora llega humo desde el noreste, a entre 10 y 25 km." in A["arriving.es"] and "Asap sedang datang dari arah timur laut, 10 sampai 25 km dari sini." in A["arriving.id"], "in three languages")
check(A["arriving.en"].count('class="skd smoke arr"') == 1 and A["arriving.en"].count('class="skd clear arr"') == 2, "the two days it was said are marked, and the legend names the mark")
check("3 October 2026: a smoke day, 3 hours of smoke The node said smoke was arriving that day." in A["arriving.en"], "the day's cell says so")
check("sknow" not in A["normal.en"] and " arr" not in A["normal.en"] and "sknow" not in A["badarr.en"], "nothing without an event, or with a direction outside the eight")
check('sknow">Smoke is arriving now from the west, 0 to 10 km away.</p><p class="sklead">The record starts on 15 September 2026.' in A["emptyarr.en"], "an empty record still says it")
check("sknow" not in c_print, "the printed page does not say now")
check(row[0].startswith('<a class="row" href="#data/report" data-k="smoke"') and "10–25 km" in row[0] and "From the north-east." in row[0], row[0])
check(row[1:] == ["", "", "", ""], "no row without an event, a known direction and a band")
check("rows(); waterRow(); smokeRow(); drawDeclared();" in open("app/static/doors-now.js").read(), "Now draws the row")
check('<section id="d-smoke" class="dsec" data-reads="/smoke" data-pack="fire" hidden></section>' in html, "the section beside the report")
check(".wpage.spage" in html, "print rules for the smoke page")
dd = (ROOT / "app/static/doors-data.js").read_text()
check("report: ['Report', ['d-report', 'd-smoke'], () => { reportBlock(); smokeBlock(); }]" in dd, "the Report tab draws it")
check("smokePage(SMOKE_LAST, j.lang, foot(n), j.node)" in dd, "the Report's PDF carries the page")
check(not re.search(r"\b(25|35\.5)\b", dd[dd.index("function smokeHtml"):dd.index("function smokePage")]), "no line hard-coded in the page")

Pr, Af = r["printing"], r["after"]
check(Pr["cls"] == ["psmoke"] and Pr["page"].count('class="wpage spage"') == 1 and "data-smokepdf" not in Pr["page"] and "example-node" in Pr["page"], Pr)
check(Af == {"cls": [], "page": "", "listening": []}, Af)
check("body.psmoke>:not(#wpages){display:none!important}" in html and "body.psmoke .wpage{page:weekly" in html, "print shows the smoke page alone, A4 portrait")
check(".rlegend .skd.gap{border:1px dashed var(--hair)}" in html, "the legend's gap is a faint dashed hairline")

if fails:
    print("\n".join("  x " + f for f in fails))
    sys.exit(1)
print("  doors-smoke: six parts in en/es/id; empty, always-high and unheard-month states; gaps not clear; private draws nothing; one PDF page")
