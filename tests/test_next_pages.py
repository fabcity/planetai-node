#!/usr/bin/env python3
"""The pages a household made, on the new page: the same store and the same #p/<id> address as today's page, so a page
made in one opens in the other. The page's own functions run in node; the drawing is checked in a browser,
tools/next_check.mjs."""
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STATIC = ROOT / "app" / "static"
STUB = (ROOT / "tests" / "nx_stub.js").read_text()
TODAY = (STATIC / "doors-now.js").read_text()
# today's page's own three lines for the store, run as they are written there
STORE_THERE = "\n".join(re.search(rf"^{re.escape(a)}.*$", TODAY, re.M).group()
                        for a in ("const PAGE_MAX", "const pagesLoad", "const pagesSave")).replace("const ", "var ")

DATA = """
Object.assign(NX.data, {health: {locale: 'en'},
  layers: {layers: [{key: 'one', issue: 'aa', pack: 'p1', name: {en: 'One <b>'}, state: 'live', colour: 'air', figure: {value: 3, unit: 'u', dp: 0, label: {en: ''}}, drawing: {kind: 'hexagons'}},
                    {key: 'two', issue: null, pack: 'p2', name: {en: 'Two'}, state: 'absent', colour: 'soil', figure: null, reason: {en: 'nothing yet'}, drawing: {kind: 'hexagons'}}]},
  issues: {metrics: {m_one: {issue: 'aa', label: 'first'}, m_two: {label: 'second'}, m_lost: {label: 'lost <b>'}},
           sections: [{pack: 'p2', id: 's', readouts: [{sensor_id: 'x', metric: 'm_two'}]}], issues: {}}});
"""


def node(steps, before=""):
    prog = (STUB + before + "\n" + STORE_THERE + "\nuse('next-core.js', 'next-stack.js', 'next-pages.js');\n(async () => {"
            + DATA + steps + "})().catch(e => { console.error(e); process.exit(1); });")
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


there = """pagesSave([{id: 'kitchen-ab12', name: 'Kitchen', tiles: [{key: 's1|m_one', kind: 'dial', w: 2}, {key: 'x|m_two', kind: 'value', w: 1},
  {key: 's9|m_lost', kind: 'line', w: 1}, {key: 's2|m_one', kind: 'bars', w: 1}]}]);"""
got = node(there + """const p = NXPages.all()[0];
console.log(JSON.stringify({names: NXPages.all().map(x => x.name), places: NXPages.places(p).map(x => x.layer && x.layer.key), html: NXPages.html(p.id)}));""")
assert got["names"] == ["Kitchen"] and got["places"] == ["one", "two", None, "one"], got["places"]
assert got["html"].count('class="nx-pg-place"') == 4, "as many places as the page had boxes"
assert "no layer here" in got["html"] and "lost &lt;b&gt;" in got["html"] and "lost <b>" not in got["html"]
assert "One &lt;b&gt;" in got["html"] and "One <b>" not in got["html"], "a name from the node is escaped"
assert got["html"].count('class="nx-key"') == 2, "one sheet for each layer; a second box of the same layer says so"
assert "shown above" in got["html"]
print("  · a page saved by today's page opens here with its name and as many places")

got = node("""ANSWERS = {packs: [{id: 'p1', metrics: ['m_deep']}, {id: 'p2', metrics: ['m_both']}, {id: 'p3', metrics: ['m_both']}]};
pagesSave([{id: 'sea-ab12', name: 'Sea', tiles: [{key: 's|m_deep', kind: 'value', w: 1}, {key: 's|m_both', kind: 'value', w: 1}, {key: 's|m_no_name', kind: 'value', w: 1}]}]);
await fire('DOMContentLoaded'); location.hash = '#p/sea-ab12'; await new Promise(r => setTimeout(r, 50));
console.log(JSON.stringify({places: NXPages.places(NXPages.all()[0]).map(x => x.layer && x.layer.key), html: NXPages.html('sea-ab12')}));""")
assert got["places"] == ["one", "two", None], ("a reading that one layer's pack declares is that layer", got["places"])
assert "m no name" in got["html"] and "m_no_name" not in re.sub(r'="[^"]*"', "", got["html"]), "a reading with no name is read as words"
print("  · a box goes to the layer whose pack declares its reading, when only one layer is its")

got = node(there + """NXPages.rename('kitchen-ab12', '  Kitchen by the window and more  '); NXPages.move('kitchen-ab12', 0, 1);
NXPages.drop('kitchen-ab12', 2); NXPages.add('kitchen-ab12', 'two', [{sensor_id: 'z', metric: 'm_two', ts: '2026-01-01T00:00:00Z'}]);
NXPages.add('kitchen-ab12', 'one', [{sensor_id: 'old', metric: 'm_one', ts: '2026-01-01T00:00:00Z'}, {sensor_id: 'new', metric: 'm_one', ts: '2026-01-02T00:00:00Z'}]);
const made = NXPages.make('Garden <b>');
console.log(JSON.stringify({there: pagesLoad(), made, nav: NXPages.nav()}));""")
first, second = got["there"]
assert first["name"] == "Kitchen by the window an" and len(first["name"]) == 24
assert [t["key"] for t in first["tiles"]] == ["x|m_two", "s1|m_one", "s2|m_one", "layer|two", "new|m_one"], first["tiles"]
assert all({"key", "kind", "w"} <= set(t) for t in first["tiles"]), "today's page reads key, kind and w"
assert second["id"] == got["made"] and second["tiles"] == [] and re.fullmatch(r"garden-b-[a-z0-9]{4}", second["id"]), second
assert "Garden &lt;b&gt;" in got["nav"] and f'href="#p/{second["id"]}"' in got["nav"] and "data-newpage" in got["nav"]
print("  · what is saved here reads on today's page: names, order, key, kind and width")

got = node("""for (const n of ['a', 'b', 'c', 'd']) NXPages.make(n); console.log(JSON.stringify({more: NXPages.make('e'), n: pagesLoad().length, plus: NXPages.nav().includes('data-newpage')}));""")
assert got == {"more": None, "n": 4, "plus": False}, got
print("  · four pages is the most, as on today's page")

for broken in ("{not json", '{"a": 1}', "null", "7", '[null, 3, {"id": 5}, {"id": "x"}]'):
    got = node(f"""localStorage.setItem('planetai_pages_v1', {json.dumps(broken)});
console.log(JSON.stringify({{all: NXPages.all(), nav: NXPages.nav(), html: NXPages.html('x')}}));""")
    assert got["all"] == [] and "not in this browser" in got["html"], (broken, got)
got = node("""Object.defineProperty(globalThis, 'localStorage', {configurable: true, get() { throw new Error('no storage'); }});
console.log(JSON.stringify({all: NXPages.all(), made: NXPages.make('a'), nav: NXPages.nav()}));""")
assert got["all"] == [], got
print("  · a broken store gives no pages and no error")

got = node(there + """NXPages.make('Second'); NXPages.remove('kitchen-ab12');
const gone = {n: pagesLoad().length, html: NXPages.html('kitchen-ab12')};
NXPages.restore(); console.log(JSON.stringify({gone, back: pagesLoad()}));""")
assert got["gone"]["n"] == 1 and "data-back-page" in got["gone"]["html"] and "Kitchen" in got["gone"]["html"], got["gone"]
assert [p["name"] for p in got["back"]] == ["Kitchen", "Second"] and len(got["back"][0]["tiles"]) == 4
got = node(there + """NXPages.drop('kitchen-ab12', 1); const html = NXPages.html('kitchen-ab12'); NXPages.restore();
console.log(JSON.stringify({html, keys: pagesLoad()[0].tiles.map(t => t.key)}));""")
assert "data-back-place" in got["html"] and got["keys"] == ["s1|m_one", "x|m_two", "s9|m_lost", "s2|m_one"], got["keys"]
print("  · a page or a place that was deleted comes back where it was")
