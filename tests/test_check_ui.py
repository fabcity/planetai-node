"""Proof that the dashboard's design gates fail when they should.

A gate nobody has watched fail is a gate that passes for the wrong reason — a regex that never matched, a file
read from the wrong path. Every rule in tools/check_ui.py's visual-language section exists because that thing
shipped to real households, so each one gets broken here on purpose against a copy of the real index.html.

Run: python3 tests/test_check_ui.py
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(tmp, script=ROOT / "tools" / "check_ui.py"):
    r = subprocess.run([sys.executable, str(script)],
                       cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def tree():
    """A throwaway copy of the files check_ui.py reads. The page is three of them now."""
    tmp = Path(tempfile.mkdtemp(prefix="planetai-ui-"))
    (tmp / "app" / "static").mkdir(parents=True)
    # The two drawings the node serves as documents of their own go too: no stylesheet on the page
    # can reach inside them, so the SMIL rule has to be checked against the files themselves.
    for f in ("index.html", "dashboard.js", "dashboard.css", "learn.json",
              "signs.svg", "node-ground.svg", "tokens.css"):
        shutil.copy(ROOT / "app" / "static" / f, tmp / "app" / "static" / f)
    # the doors mark their parts in their own markup, and the learn check reads those marks too
    for pattern in ("doors*.*", "next*.*", "report*.*", "setup*.*", "planetai-theme.css"):
        for f in (ROOT / "app" / "static").glob(pattern):
            shutil.copy(f, tmp / "app" / "static" / f.name)
    shutil.copy(ROOT / "app" / "main.py", tmp / "app" / "main.py")
    for f in (ROOT / "app").glob("*.py"):                   # every core router (GET /ground/*, /geo/*, ...)
        if re.search(r"APIRouter\((?!prefix)", f.read_text()):   # every core router with no prefix, as check_ui reads them
            shutil.copy(f, tmp / "app" / f.name)
    for f in (ROOT / "packs").glob("*/routes.py"):          # a pack's own routes are the node's too (/forecast)
        (tmp / "packs" / f.parent.name).mkdir(parents=True, exist_ok=True)
        shutil.copy(f, tmp / "packs" / f.parent.name / "routes.py")
    for f in (ROOT / "packs").glob("*/pack.yaml"):          # the names no script of the new page may write
        (tmp / "packs" / f.parent.name).mkdir(parents=True, exist_ok=True)
        shutil.copy(f, tmp / "packs" / f.parent.name / "pack.yaml")
    shutil.copy(ROOT / "app" / "ask.py", tmp / "app" / "ask.py")
    (tmp / "app" / "issues").mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "app" / "issues" / "api.py", tmp / "app" / "issues" / "api.py")
    shutil.copy(ROOT / "init.sql", tmp / "init.sql")
    return tmp


def broken(name, mutate, expect, where="dashboard.css"):
    """Apply one violation to the real page and require check_ui.py to name it.

    `where` because the page is three files now. The visual-language rules are about the
    stylesheet, so that is the default; a rule about the markup or the script names its own.
    """
    tmp = tree()
    try:
        p = tmp / "app" / "static" / where
        before = p.read_text()
        after = mutate(before)
        assert after != before, f"{name}: the mutation changed nothing — this test is not testing anything"
        p.write_text(after)
        rc, out = run(tmp)
        assert rc == 1, f"{name}: check_ui.py passed a page that breaks the rule\n{out}"
        assert re.search(expect, out, re.I), f"{name}: it failed, but not about this\nwanted /{expect}/\ngot:\n{out}"
        print(f"  · {name}: caught — {out.strip().splitlines()[0].strip()[:96]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def sub(old, new):
    def f(s):
        assert s.count(old) >= 1, f"anchor not found in the file under test: {old[:60]!r}"
        return s.replace(old, new, 1)
    return f


def prepend_js(line):
    """A violation at the top of the script. Same reasoning as prepend() below."""
    return lambda s: line + "\n" + s


def prepend(css):
    """Most of these violations are `add a rule that breaks one`. Where in the file does not
    matter, so they go at the top rather than hunting an anchor that may be renamed."""
    return lambda s: css + "\n" + s


# The page as it ships must pass, or every assertion below proves nothing.
tmp = tree()
rc, out = run(tmp)
assert rc == 0, f"the shipped page does not pass its own gates:\n{out}"
shutil.rmtree(tmp, ignore_errors=True)
print("  · the shipped page passes")

# 1. a regular hexagon as decoration — the .bighex that shipped, near enough verbatim
broken("hexagon", prepend(
    ".bighex{position:absolute;right:-8%;width:min(60%,420px);"
    "clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);background:var(--ink)}"),
    r"six-sided clip-path")

# ...but a small glyph is a bullet, not wallpaper, and must still pass
tmp = tree()
q = tmp / "app" / "static" / "dashboard.css"
q.write_text(".hexbullet{width:24px;clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%)}\n"
             + q.read_text())
rc, out = run(tmp)
assert rc == 0, f"a 24px hexagon bullet should pass; the gate is too wide:\n{out}"
shutil.rmtree(tmp, ignore_errors=True)
print("  · a 24px hexagon bullet still passes")

# 2. the website palette
broken("web-green", prepend(".x{color:#7AC943}"), r"#7AC943.*web-green")
broken("web-blue", prepend(".x{stroke:#3FA9F5}"), r"#3FA9F5.*web-blue")

# 3. gradients and glows
broken("radial-gradient", prepend(
    ".glow{position:fixed;background:radial-gradient(circle,rgba(32,56,141,.35),transparent 60%)}"),
    r"radial-gradient\(\) is in the stylesheet")

# 4. radius, on a selector that is not on the legacy list
broken("pill control", prepend(".newbtn{border-radius:999px;padding:6px 14px;width:40px}"),
       r"rounds a control to 999px")
broken("round card", prepend(".panel{border-radius:26px}"), r"rounds a card to 26px")

# 5. provenance carrying a verdict — the layer's role tokens, which is what the page uses now
broken("prov colour", prepend(".prov{color:var(--rings)}"), r"prov.*carries a colour")
broken("prov inline colour",
       # #page is no longer empty — it carries the "asking the node…" header until boot() answers —
       # so the mutation goes on its opening tag rather than on a literal empty div.
       sub('<div id="page">', '<div id="page" class="prov" style="color:#00A057">'),
       r"prov in its class or id carries an inline colour", where="index.html")

# 6. orange away from the satellite, in both registers' oranges
broken("orange act button", prepend(".btn.act{background:var(--satellite-only)}"),
       r"paints with orange away from the satellite")
broken("paper orange astray", prepend(".chip{color:#DB7200}"),
       r"paints with orange away from the satellite")

# 7. the dark register's blue. The page declares no register in its markup — render() sets
#    data-theme on <html> for the Wall — so the lifted blue must not be in the stylesheet at all.
broken("lifted blue on paper", prepend(".x{color:#7FA5E8}"),
       r"#7FA5E8.*(outside the dark register|does not declare)")

# 8. an asset the node does not serve, and one that is not under static/ at all
# These used to break a src the RENDERER wrote — the hero's ground, at `static/node-ground.svg`. The
# modular page has no literal asset reference in dashboard.js at all: its one companion is the sign
# sprite, written as `static/signs.svg#sign-${id}`, and a reference carrying a template expression is
# excluded by rule 8's own character class because those are routes and not assets. So both cases
# break the document's own three links instead, which is where every asset this page loads now is.
broken("unserved asset", sub('href="static/tokens.css"', 'href="tokens.css"'),
       r"loads tokens\.css, which is not under static/", where="index.html")
broken("asset off the allowlist", sub('href="static/tokens.css"', 'href="static/tokens2.css"'),
       r"COMPANIONS allowlist does not serve", where="index.html")
broken("stylesheet off the allowlist",
       sub('href="static/dashboard.css"', 'href="static/theme2.css"'),
       r"COMPANIONS allowlist does not serve", where="index.html")

# 8b. the page computes no H3: neither h3-js nor deck.gl's own hexagon layer, which computes the ring in the browser
broken("h3-js on the page", prepend_js("window.x = new deck.H3HexagonLayer({ getHexagon: d => d.id });"),
       r"computes H3 itself \(H3HexagonLayer\)", where="dashboard.js")
broken("an h3 call on the page", prepend_js("const r = h3.cellToBoundary('8888');"),
       r"computes H3 itself \(h3\.cellToBoundary\)", where="dashboard.js")
broken("a vendored library off the allowlist", prepend_js("const L = { src: 'static/leaflet.js' };"),
       r"loads static/leaflet\.js, which app/main\.py's COMPANIONS allowlist does not serve", where="dashboard.js")

# 9. the stylesheets: a font nothing serves, and a CDN
broken("font off the allowlist", prepend('@font-face{font-family:"Z";src:url("Nope.ttf")}'),
       r"loads Nope\.ttf, which app/main\.py's COMPANIONS allowlist does not serve")
broken("a CDN in a stylesheet", prepend("@import url('https://fonts.googleapis.com/css2?family=X');"),
       r"from the network")

# 10. the node's own words, shouted into a different unit
# `text-transform:uppercase` on one character is a translation: `µ` uppercases to `M`, so the hero and the wall
# drew "17 MG/M³" where the node had written "17 µg/m³" — milligrams for micrograms — two lines above a sentence
# that had the unit right. Both prose sites must stay inside .said, and a new uppercasing rule must be looked at
# by a person rather than discovered on a shelf screen.
broken("the kicker's reason unwrapped",
       sub('<span class="said">\u00b7 ${esc(d.reason_text[LOC])}</span>',
           '<span>\u00b7 ${esc(d.reason_text[LOC])}</span>'),
       r"kicker's reason.*no longer wrapped in \.said", where="dashboard.js")
broken("a readout's title unwrapped",
       sub('<div class="lab"><span class="said">${esc(o.title)}</span>',
           '<div class="lab">${esc(o.title)}'),
       r"readout's title.*no longer wrapped in \.said", where="dashboard.js")
broken("a new uppercasing rule nobody looked at",
       prepend(".newshout{text-transform:uppercase}"),
       r"is a new text-transform:uppercase rule")

# 11. a box that fills the screen, inside another one
# `.wall` sets min-height:100vh and a padding, and index.html carried it on the section and on the mount inside
# it. Both applied, so the wall was one viewport plus two paddings — 1208px on a 1080px screen. A wall does not
# scroll, so the footer carrying `As of HH:MM` and the word `stale` was off the bottom of it at 1440.
broken("a viewport-height class on an element and its own ancestor",
       sub('<div class="wrap"><p class="note">Asking',
           '<div class="wallbox"><div class="wallbox"></div></div><div class="wrap"><p class="note">Asking'),
       r"\.wallbox sets a viewport height and is on <div>.*inside <div>", where="index.html")

# 12. a learn mark with nothing behind it, and an entry nothing draws
# Both are silent: the page renders either way and the only way to find out is to be the tester who
# presses a question mark and gets nothing. So they are counted at build time instead.
broken("a mark the layer does not have",
       sub("learn: ['cards', 'raw', 'figure']", "learn: ['cards', 'raw', 'figure', 'weather']"),
       r"draws a learn mark 'weather' that app/static/learn\.json does not have", where="dashboard.js")
broken("an entry nothing on the page draws",
       sub("learn: ['rho', 'refusals']", "learn: ['rho']"),
       r"learn\.json carries 'refusals' and nothing on the page draws it", where="dashboard.js")

# 13. SVG SMIL, which reduced motion cannot reach
# The netmap shipped an <animate> and it was rewritten in CSS for exactly this reason. Nothing
# stopped the next drawing reaching for it again; this does. Prose about SMIL is not a violation —
# the page's own note explains why the wires are not drawn that way — so the rule wants an attribute.
broken("an SVG <animate> in the script",
       prepend_js('const SMIL = \'<animate attributeName="opacity" dur="2s"/>\';'),
       r"dashboard\.js writes an SVG <animate>.*reduced motion cannot reach smil", where="dashboard.js")
broken("an <animateTransform> inside a drawing the node serves",
       sub("</svg>", '<animateTransform attributeName="transform" dur="3s"/></svg>'),
       r"node-ground\.svg carries an SVG <animateTransform>", where="node-ground.svg")
# and the other half: the page already TALKS about SMIL, in a note a reader sees and in this repo's
# own comments. A rule that cannot tell the two apart would have been red the day it was written.
tmp = tree()
p = tmp / "app" / "static" / "dashboard.js"
p.write_text("/* the netmap once used <animate> and does not any more */\n" + p.read_text())
rc, out = run(tmp)
assert rc == 0, f"prose mentioning <animate> was read as a violation:\n{out}"
shutil.rmtree(tmp, ignore_errors=True)
print("  · prose mentioning <animate> is left alone: the rule wants an attribute")

# The routes a band prints beside its kicker. A section with no `reads:` is a band nobody can trace
# back to the node; a route app/main.py does not define is a citation that answers 404.
broken("a section with no reads",
       sub("  reads: ['/effect'],\n", ""),
       r"section 'effect' declares no `reads:`", where="dashboard.js")
broken("a section that reads a route the node does not have",
       sub("  reads: ['/effect'],", "  reads: ['/effects'],"),
       r"section 'effect' reads /effects, which app/main\.py does not define", where="dashboard.js")
# A doors part names its learn mark in the markup; a key the build never wrote is a part learn lists as its bare key.
broken("a doors part whose learn mark is not in learn.json",
       sub('data-learn="now-todo"', 'data-learn="now-to-do"'),
       r"draws a learn mark 'now-to-do'", where="doors.html")


# --- the page at /?layout=next --------------------------------------------------------------------------------
# The same rules read the new page's files, and each one is broken again there: a rule that reads one page and is
# believed to read two is a gate nobody has watched fail. Every message about the new page starts with the name of
# the file it is about, because the page is several files.
def next_tree():
    """tree(), with the new page in it, and the script that reads it."""
    tmp = tree()
    script = (ROOT / "tools" / "check_ui.py").read_text()
    (tmp / "check_ui.py").write_text(script)
    return tmp


def next_broken(name, edits, expect, first=None):
    """One violation on the new page. `edits` is {file: mutation}, and the message must name `first`, which is
    the file the fault is in: the only file edited, unless the test says otherwise."""
    first = first or list(edits)[0]
    tmp = next_tree()
    try:
        for f, mutate in edits.items():
            p = tmp / "app" / "main.py" if f == "main.py" else tmp / "app" / "static" / f
            before = p.read_text()
            after = mutate(before)
            assert after != before, f"{name}: the mutation changed nothing, so this test is not testing anything"
            p.write_text(after)
        rc, out = run(tmp, tmp / "check_ui.py")
        assert rc == 1, f"next: {name}: check_ui.py passed a page that breaks the rule\n{out}"
        want = rf"^  x {re.escape(first)}: .*(?:{expect})"
        assert re.search(want, out, re.I | re.M), f"next: {name}: it failed, but not about this\nwanted /{want}/\ngot:\n{out}"
        print(f"  · next: {name}: caught, in {first}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def add(text):
    return lambda s: s + "\n" + text + "\n"


def body(markup):
    return lambda s: s.replace("</body>", markup + "\n</body>", 1)


tmp = next_tree()
rc, out = run(tmp, tmp / "check_ui.py")
assert rc == 0, f"the new page does not pass the gates it is about to be broken against:\n{out}"
# Which rules ran on which page is printed, so a rule that stopped reading a page is seen.
ran = {m.group(1): set(m.group(2).split(", ")) for m in re.finditer(r"^  (\S+\.html): (.+)$", out, re.M)}
assert set(ran) == {"index.html", "next.html", "report.html", "setup.html"}, f"the script does not print what it ran on each page:\n{out}"
assert ran["index.html"] - ran["next.html"] == {"reads", "stats view", "prose in a shout"}, ran
assert ran["next.html"] - ran["index.html"] == {"colours are variables", "no pack or metric named",
                                                "no figure worked out", "nothing outside the node",
                                                "nothing inline", "every file listed"}, ran
assert ran["report.html"] == ran["next.html"], ran          # the report's page is held to every rule of the new page
# Set up moved out of the older page as it was: its capitals, its words for packs and its links out stay
assert ran["next.html"] - ran["setup.html"] == {"capitals", "no pack or metric named", "nothing outside the node"}, ran
shutil.rmtree(tmp, ignore_errors=True)
print("  · the new page passes, and the script says which rules ran on it")

if shutil.which("node"):
    next_broken("a script that does not parse", {"next-core.js": add("const = 1;")}, r"does not parse")
else:
    print("  · next: a script that does not parse: skipped, there is no Node.js here to parse it with")
next_broken("an id that is not in the page", {"next-core.js": add("$('#nowhere');")},
            r"references #nowhere, which is not in the markup", first="next.html")
# next-now.js names an element by its bare id, because its `$` is getElementById
next_broken("an id that is not in the page, named without the #", {"next-now.js": add("$('nowhere');")},
            r"references #nowhere, which is not in the markup", first="next.html")
next_broken("a report page that asks a route the node does not have", {"report.js": add("fetch('/layer');")},
            r"calls /layer, which app/main\.py does not define", first="report.html")
next_broken("a route the node does not have", {"next-core.js": add("fetch('/layer');")},
            r"calls /layer, which app/main\.py does not define", first="next.html")
next_broken("a route the node does not have, asked for the way the page asks",
            {"next-core.js": lambda t: t.replace("get('layers')", "get('layer')")},
            r"calls /layer, which app/main\.py does not define", first="next.html")
next_broken("a route the node does not have, asked for from another file",
            {"next-now.js": lambda t: t.replace("NX.get('actions'", "NX.get('action'")},
            r"calls /action, which app/main\.py does not define", first="next.html")
next_broken("a file asked for that the node does not serve",
            {"next-bar.js": lambda t: t.replace("fetch('static/learn.json')", "fetch('static/lern.json')")},
            r"asks for static/lern\.json, which app/main\.py's COMPANIONS allowlist does not serve", first="next.html")
next_broken("a hidden part that a display rule brings back",
            {"next.html": body('<div class="brk" id="brk" hidden></div>'), "next.css": add(".brk{display:grid}"),
             "next-core.js": add("$('#brk').hidden = true;")},
            r"hides #brk, but \.brk sets display:", first="next.css")
for how, script in {"named without the #": "$('brk').hidden = true;",
                    "named without the #, by way of a variable": "const brk = $('brk'); brk.hidden = true;"}.items():
    next_broken(f"a hidden part that a display rule brings back, {how}",
                {"next.html": body('<div class="brk" id="brk" hidden></div>'), "next.css": add(".brk{display:grid}"),
                 "next-now.js": add(script)},
                r"hides #brk, but \.brk sets display:", first="next.css")
next_broken("a hexagon as wallpaper", {"next.css": add(
    ".big{width:300px;clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%)}")}, r"six-sided clip-path")
next_broken("a website colour", {"next.css": add(":root{--x:#7AC943}")}, r"#7AC943.*web-green")
next_broken("a gradient", {"next.css": add(".x{background:linear-gradient(var(--ink),var(--ground))}")},
            r"linear-gradient\(\)")
next_broken("a round key", {"next.css": add(".newkey{border-radius:12px}")}, r"rounds a control to 12px")
next_broken("a round key, by way of a variable",
            {"next.css": add(":root{--r9:12px}\n.newkey{border-radius:var(--r9)}")}, r"rounds a control to 12px")
next_broken("a round card", {"next.css": add(".panel{border-radius:19px}")}, r"rounds a card to 19px")
next_broken("orange away from the satellite", {"next.css": add(".x{color:var(--satellite-only)}")},
            r"paints with orange away from the satellite")
next_broken("a file the node does not serve", {"main.py": lambda s: s.replace("next-core.js", "next-kore.js")},
            r"static/next-core\.js, which app/main\.py's COMPANIONS allowlist does not serve", first="next.html")
next_broken("a cell worked out in the page", {"next-core.js": add("const c = h3.cellToBoundary('88');")},
            r"computes H3 itself")
next_broken("a height of the screen inside another", {
    "next.css": add(".tall{min-height:100vh}"),
    "next.html": body('<div class="tall"><div class="tall"></div></div>')},
    r"\.tall sets a viewport height and is on <div> at next\.html line", first="next.html")
next_broken("capitals set by a rule", {"next.css": add(".x{text-transform:uppercase}")}, r"sets capitals")
next_broken("small capitals", {"next.css": add(".x{font-variant-caps:all-small-caps}")}, r"sets capitals")
next_broken("a mu in the script", {"next-core.js": add("const u = '\u00b5g/m3';")}, r"writes a mu")
next_broken("a mu in the stylesheet", {"next.css": add('.x::after{content:"\u00b5g"}')}, r"writes a mu")
next_broken("a note without a label", {"next-core.js": add("const n = { id: 'n1', text: 'words' };")},
            r"'n1' has no `label:`")
next_broken("an address outside the node", {"next-core.js": add("fetch('https://example.org/x');")},
            r"names https://example\.org")
next_broken("a picture whose address is only a query", {"next.html": body('<img alt="" src="?variant=paper">')},
            r"a src that is only a query names no file")
next_broken("the same, written by a script", {"next-core.js": lambda t: t + '\nconst pic = v => `<img alt="" src="?variant=${v}">`;\n'},
            r"a src that is only a query names no file", first="next.html")
next_broken("a file named by a link in a script", {"next-core.js": add("const a = '<a href=\"static/none.pdf\">x</a>';")},
            r"none\.pdf", first="next.html")
tmp = next_tree()                       # a link to a part of this page names no file, whatever the part is called
core = tmp / "app" / "static" / "next-core.js"
core.write_text(core.read_text() + "\nconst part = '<a href=\"#p/x\">x</a><a href=\"?layout=next#p/x\">x</a>';\n")
rc, out = run(tmp, tmp / "check_ui.py")
assert rc == 0, f"a link inside this page is read as a file:\n{out}"
next_broken("an address without its scheme", {"next.html": body('<img alt="" src="//example.org/x.png">')},
            r"names //example\.org")
next_broken("an SVG <animate>", {"next-core.js": add("const a = '<animate attributeName=\"r\" dur=\"1s\"/>';")},
            r"writes an SVG <animate>")
# The three rules only the new page has.
next_broken("a colour written in a script", {"next-core.js": add("say.style.color = '#336699';")},
            r"writes the colour #336699")
next_broken("a colour function in a script", {"next-core.js": add("say.style.color = 'rgb(1,2,3)';")},
            r"writes the colour rgb\(")
next_broken("a colour outside the variables", {"next.css": add(".x{color:#336699}")}, r"writes the colour #336699")
next_broken("a named colour", {"next.css": add(".x{background:white}")}, r"writes the colour white")
next_broken("a colour in the markup", {"next.html": body('<p style="color:#336699"></p>')},
            r"writes the colour #336699")
next_broken("a pack's name", {"next-core.js": add("const p = 'air-quality';")}, r"names the pack air-quality")
next_broken("a metric's name", {"next-core.js": add('const m = "pm25";')}, r"names the metric pm25")
next_broken("a metric read as a field", {"next-core.js": add("const v = row.pm25;")}, r"names the metric pm25")
for sum_ in ("Math.max(...a.map(x => x.value))", "Math.min(a.value, 3)", "a.sort((x, y) => x.value - y.value)",
             "a.reduce((t, x) => t + x.value, 0)"):
    next_broken(f"a figure worked out with {sum_[:8]}", {"next-core.js": add(f"const w = {sum_};")},
                r"works out a figure from \.value")
# And what keeps those rules honest as the page grows: nothing written where no rule reads it.
next_broken("a script in the markup", {"next.html": body("<script>let a = 1;</script>")}, r"has a script written in it")
next_broken("a style in the markup", {"next.html": body("<style>.a{top:0}</style>")}, r"has a style written in it")
next_broken("a handler in the markup", {"next.html": body('<button onclick="go()">Go</button>')},
            r"has a script written in it")

# A file of the new page that nobody listed is a file no rule reads, and a listed one that is missing is a page
# checked in part.
tmp = next_tree()
(tmp / "app" / "static" / "next-more.js").write_text("const more = 1;\n")
rc, out = run(tmp, tmp / "check_ui.py")
assert rc == 1 and "next-more.js: no page in PAGES lists it" in out, out
shutil.rmtree(tmp, ignore_errors=True)
tmp = next_tree()
(tmp / "app" / "static" / "next.css").unlink()
rc, out = run(tmp, tmp / "check_ui.py")
assert rc == 1 and "next.css: the page next.html lists it and it is not there" in out, out
shutil.rmtree(tmp, ignore_errors=True)
print("  · next: a file nobody lists, and a listed file that is missing: caught")

# What the rules must leave alone: a colour among the variables, ink by its name, an id, an entity and the name of
# the drawing language.
tmp = next_tree()
for f, text in (("next.css", ":root{--y:#336699}\n[data-theme=\"dark\"]{--y:rgb(1 2 3)}\n.x{color:currentColor;background:transparent}"),
                ("next-core.js", "const ns = 'http://www.w3.org/2000/svg'; $('#nx-say'); const e = '&#8217;'; const z = Math.max(1, 2);"
                                 "\n// https://example.org is a comment, and so is #336699")):
    p = tmp / "app" / "static" / f
    p.write_text(p.read_text() + "\n" + text + "\n")
rc, out = run(tmp, tmp / "check_ui.py")
assert rc == 0, f"the new page's rules catch what they should leave alone:\n{out}"
shutil.rmtree(tmp, ignore_errors=True)
print("  · next: a variable's colour, an id, an entity and a comment are left alone")

print("check_ui: every visual-language gate fails when the page breaks its rule, on both pages")
