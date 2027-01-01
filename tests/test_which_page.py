#!/usr/bin/env python3
"""Which page opens at `/` and `/ui`: UI_PAGE says, `next` when it is empty, and `?layout=` overrides it."""
import re
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("DATABASE_URL", "postgresql://test@127.0.0.1:1/test")
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
os.environ["ADMIN_TOKEN"] = "test-token-of-this-test"
os.environ.pop("UI_PAGE", None)
STATIC = ROOT / "app" / "static"

import main  # noqa: E402
import settings  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

main._HOUSE["at"] = 1e12     # there is no database here to read the node's own sensors from
c = TestClient(main.app)


def row(value):
    """The settings table holding this and nothing else, as a node reads it after a restart or an update."""
    settings._cache.update(at=time.time() + 3600, rows={} if value is None else {"UI_PAGE": value})


def served(path="/", **params):
    r = c.get(path, params=params)
    assert r.status_code == 200, (path, params, r.status_code)
    assert r.headers["cache-control"] == "no-cache, must-revalidate", r.headers
    return next((f for f in ("index", "mobile", "next", "setup", "doors", "report") if r.text == (STATIC / f"{f}.html").read_text()), r.text[:80])


SAME = {"classic": "index", "mobile": "mobile", "walk": "mobile", "next": "next", "setup": "setup", "doors": "doors", "report": "report"}
for setting, front in (("next", "next"), ("doors", "doors"), ("", "next")):
    row(setting or None)
    for layout in ("", "doors", "next", "classic", "mobile", "walk", "setup", "report"):
        for path in ("/", "/ui"):
            got = served(path, **({"layout": layout} if layout else {}))
            assert got == SAME.get(layout, front), (setting, layout, path, got)
print("which page: every layout by three settings")

# a value nobody knows, from .env: the new page, and the log says so once
said = []


class Keep(logging.Handler):
    def emit(self, record):
        said.append(record.getMessage())


logging.getLogger().addHandler(Keep())
main.log.addHandler(Keep())
row(None)
os.environ["UI_PAGE"] = "<b>old"
assert served() == "next" and served() == "next"
assert len({s for s in said if "UI_PAGE" in s}) == 1 and sum("UI_PAGE" in s for s in said) <= 2, said
os.environ["UI_PAGE"] = "doors"
assert served() == "doors", "UI_PAGE in .env is not read"
row("next")
assert served() == "next", "Set up's row does not win over .env"
os.environ.pop("UI_PAGE")
print("which page: a value nobody knows opens the new page and is said once")

# a stranger cannot change it, and the node refuses a value it does not know
row(None)
for head in ({}, {"Authorization": "Bearer wrong"}):
    r = c.put("/settings", json={"UI_PAGE": "doors"}, headers=head)
    assert r.status_code in (401, 403), r.status_code
try:
    settings.set("UI_PAGE", "classic")
    raise AssertionError("a value the node does not know was saved")
except ValueError:
    pass
assert settings.RUNTIME["UI_PAGE"][0] == "basics" and not settings.RUNTIME["UI_PAGE"][2] and not settings.RUNTIME["UI_PAGE"][3]
assert settings.CHOICES["UI_PAGE"] == ("next", "doors") and "UI_PAGE" in settings.PUBLIC
print("which page: only the household changes it, to next or doors, with no restart")

# a build without the new page still opens one
real = main.STATIC
import shutil  # noqa: E402
import tempfile  # noqa: E402
tmp = Path(tempfile.mkdtemp())
shutil.copy(real / "doors.html", tmp)
main.STATIC = tmp
row(None)
assert c.get("/").text == (real / "doors.html").read_text(), "a missing next.html does not serve the earlier page"
main.STATIC = real
print("which page: with no next.html the earlier page opens")

printer = (ROOT / "printer" / "print.py").read_text()
assert '"/ui?layout=doors#place/report"' in printer, "the printer asks for a page that may not be the one with the report"
setup = (STATIC / "doors-setup.js").read_text()
assert "UI_PAGE" in setup, "Set up has no row for it"
html = (STATIC / "next.html").read_text()
assert 'href="?layout=doors">Open the earlier page' in html, "the foot does not lead to the earlier page"
assert 'id="nx-back"' in html and 'id="nx-backshut"' in html, "the new page does not say where the way back is"
css = re.sub(r"/\*.*?\*/", "", (STATIC / "next.css").read_text(), flags=re.S)
for cls in re.search(r'<p class="([^"]+)" id="nx-back"', html)[1].split():
    assert not re.search(r"(?m)^\s*\." + re.escape(cls) + r" \{ display: none", css), f"the way back is never seen: .{cls} is hidden by another part of the page"
# a public link opens /ui and keeps / shut, so links from the new page and its report stay on the path they were read at
for f in [STATIC / "next.html", *STATIC.glob("next*.js"), *STATIC.glob("report.*")]:
    for page in ("doors", "report", "next#"):
        assert f"/?layout={page}" not in f.read_text(), f"{f.name} sends a public link's reader to / for {page}"
# the API page names every file the node serves beside its pages, and no other
part = (ROOT / "docs/site/api.md").read_text().split("### GET /static/{name}\n")[1].split("\n### ")[0].split("The names are ")[1].split("`node-ground.svg` is drawn")[0]
named = set()
for piece in re.split(r"(?=`[a-z]+-<name>)", part):
    family = re.match(r"`([a-z]+-)<name>(\.\w+)` for ", piece)
    named |= {family[1] + n + family[2] for n in re.findall(r"`([^`]+)`", piece[family.end():])} if family else set(re.findall(r"`([^`]+)`", piece))
assert named == set(main.COMPANIONS), ("docs/site/api.md", "leaves out", sorted(set(main.COMPANIONS) - named), "names what is not served", sorted(named - set(main.COMPANIONS)))
print("which page: ok")
