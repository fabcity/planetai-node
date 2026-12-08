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

# 2. script and link tags stay under /static/tg/, or relative to the page
for tag, attr in (("script", "src"), ("link", "href")):
    for ref in re.findall(rf"<{tag}\b[^>]*?\b{attr}=[\"']([^\"']*)[\"']", html):
        assert not re.match(r"[a-z][a-z0-9+.-]*:|//", ref, re.I), f"<{tag} {attr}={ref}> leaves the node"
        assert ref.startswith("/static/tg/") or not ref.startswith("/"), f"<{tag} {attr}={ref}> is not relative or /static/tg/"
assert re.search(r"<script\b[^>]*\bsrc=", html), "index.html loads no script"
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

# 5. it parses
node = shutil.which("node")
if node:
    r = subprocess.run([node, "--check", str(JS)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
else:
    print("  skipped: node is not installed, so tg.js was not syntax-checked")

print("tg page ok")
sys.exit(0)
