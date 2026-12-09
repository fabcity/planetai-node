"""The bot's page in Telegram, checked as files: it may reach no host but this node (and Telegram's web client by
postMessage), its calls are the routes app/tg.py has, and every element its script looks up is in the markup.

    python3 tests/test_tg_page.py
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "app/static/tg/index.html"
JS = ROOT / "app/static/tg/tg.js"
TG = (ROOT / "app/tg.py").read_text()
html = HTML.read_text()
assert JS.exists(), "app/static/tg/tg.js is missing: the page has no script"
js = JS.read_text()

# 1. no host but Telegram's web client, and only as the postMessage target
for name, text in (("index.html", html), ("tg.js", js)):
    for url in re.findall(r"https?://[^\s\"'`<>)]+", text):
        assert url == "https://web.telegram.org", f"{name} names {url}: the page may reach the node and nothing else"
assert "https://web.telegram.org" in js, "tg.js has no postMessage target for Telegram's web client"
assert "xmlns" not in html, "an xmlns is a URL: draw icons with the catalogue's emoji and CSS shapes"

# 2. script and link tags stay on the node: under /tg/ or /static/tg/, or (links only) relative to the page
for tag, attr in (("script", "src"), ("link", "href")):
    for ref in re.findall(rf"<{tag}\b[^>]*?\b{attr}=[\"']([^\"']*)[\"']", html):
        assert not re.match(r"[a-z][a-z0-9+.-]*:|//", ref, re.I), f"<{tag} {attr}={ref}> leaves the node"
        assert ref.startswith(("/tg/", "/static/tg/")) or (tag == "link" and not ref.startswith("/")), f"<{tag} {attr}={ref}> is not under /tg/"
# the page is served at /tg as well as /tg/, so a relative script would load from /tg.js in one of them: it is absolute
scripts = re.findall(r"<script\b[^>]*?\bsrc=[\"']([^\"']*)[\"']", html)
assert scripts, "index.html loads no script"
assert all(src.startswith("/tg/") for src in scripts), f"a script src must be absolute under /tg/, got {scripts}"
# the script it loads is served: GET /tg/tg.js in app/tg.py (a flat /static/{name} route cannot carry /static/tg/tg.js)
assert '@router.get("/tg.js"' in TG, "app/tg.py does not serve tg.js"

# 3. every fetch( goes to /tg/api/…, and every path the page calls is a POST route in app/tg.py
fetches = re.findall(r"fetch\(\s*([^,)]+)", js)
assert fetches, "tg.js never calls the node"
for f in fetches:
    assert re.match(r"[\"']/tg/api/", f), f"fetch({f}) does not go to /tg/api/"
called = set(re.findall(r"\bapi\(\s*[\"']([a-z]+)[\"']", js))
assert called >= {"me", "save", "today", "week"}, f"tg.js calls only {sorted(called)}"
for name in called:
    assert f'@router.post("/api/{name}")' in TG, f"tg.js calls /tg/api/{name}, which app/tg.py does not serve"

# 4. every id tg.js looks up is in index.html
ids = set(re.findall(r"""(?:getElementById|\$)\(\s*["']([\w-]+)["']""", js))
assert ids, "tg.js looks up no element"
for i in ids:
    assert re.search(rf"""\bid=["']{re.escape(i)}["']""", html), f"tg.js looks up #{i}, and index.html has none"

# 5. nothing that writes markup from data, runs strings, or keeps initData anywhere but memory
for name, text in (("index.html", html), ("tg.js", js)):
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "localStorage",
                   "sessionStorage", "document.cookie", "indexedDB"):
        assert banned not in text, f"{name} uses {banned}"
code = re.sub(r"//[^\n]*", "", js)
assert len(re.findall(r"tgWebAppData", code)) == 1, "tgWebAppData is read once, from the fragment, and goes nowhere else"
assert "location.hash" in code and "location.search" not in code, "initData comes from the fragment only"
for line in code.splitlines():
    if "initData" in line:
        assert not re.search(r"[?&]\s*[\"'`]?\s*\+\s*initData|initData\s*\+|\$\{\s*initData", line) and "console" not in line, f"initData in a URL or a log: {line.strip()}"
assert re.search(r"[\"']X-Telegram-Init-Data[\"']\s*:\s*initData", js), "initData travels in the header"
assert not any("initData" in u for u in re.findall(r"fetch\(\s*([^,]+),", js)), "initData is in a fetch URL"
assert "--tg-ok" not in html, "dead CSS variable"
assert "@supports (color: color-mix" in html and html.count("color-mix") >= 3, "color-mix needs its plain fallback first"

# 5b. the report page: standalone, one fetch of the PDF, ends in location.replace, both word sets
REPORT = (ROOT / "app/static/tg/report.html").read_text()
assert '@router.get("/report"' in TG, "app/tg.py does not serve the report page"
assert not re.findall(r"<(?:script|link)\b[^>]*\b(?:src|href)=", REPORT), "report.html is one file: no script or link tags"
assert [f.strip() for f in re.findall(r"fetch\(\s*([^,)]+)", REPORT)] == ["PDF"] and 'var PDF = "/place/report.pdf"' in REPORT
assert re.search(r"location\.replace\(PDF\)\s*;\s*\}\)\s*;\s*\}\)\.catch\(fail\)", REPORT), "report.html must end in location.replace once the body is read"
assert 'fetch(PDF, v ? {} : { cache: "no-cache" })' in REPORT, "a versioned address may come from the cache, the plain one is fetched with no-cache"
assert 'var PDF = "/place/report.pdf" + (v ? "?v=" + v : "")' in REPORT and "/^[0-9]{1,20}$/.test(q.get(\"v\")" in REPORT
for words in ("Fetching the report, {got} of {size} MB", "Opening it", "The report did not come through.", "Open it here",
              "Mengambil laporan, {got} dari {size} MB", "Membukanya", "Laporannya tidak sampai.", "Buka di sini"):
    assert words in REPORT, f"report.html lacks: {words}"
for url in re.findall(r"https?://[^\s\"'`<>)]+", REPORT):
    raise AssertionError(f"report.html names {url}")
for banned in ("innerHTML", "eval(", "localStorage", "document.write"):
    assert banned not in REPORT, f"report.html uses {banned}"
low = REPORT.lower()
for w in ("this house", "the house", "your house", "household", "indoor", "rumah ini", "rumah tangga", "dalam ruangan"):
    assert w not in low, f"report.html says {w}"

# 6. it parses
node = shutil.which("node")
if node:
    r = subprocess.run([node, "--check", str(JS)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
else:
    print("  skipped: node is not installed, so tg.js was not syntax-checked")

# 7. it behaves: the page and script run in jsdom with a fake fetch and bridge (skips itself when jsdom is not there)
if node:
    r = subprocess.run([node, str(ROOT / "tests/test_tg_page_smoke.js")], capture_output=True, text=True)
    sys.stdout.write("".join(l + "\n" for l in r.stdout.splitlines() if "skipped" in l))
    assert r.returncode == 0, r.stdout + r.stderr

print("tg page ok")
sys.exit(0)
