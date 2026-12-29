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

got = node("""const twenty = Array.from({length: 24}, (_, i) => ({key: 'k|' + i, kind: 'value', w: 1}));
pagesSave([{id: 'full-ab12', name: 'Full', tiles: twenty}]);
NXPages.drop('full-ab12', 3); NXPages.add('full-ab12', 'two', []);
const full = {said: NXPages.restore('full-ab12'), html: NXPages.html('full-ab12')};
NXPages.drop('full-ab12', 23); NXPages.restore('full-ab12');            // the one just taken off, back again
NXPages.drop('full-ab12', 23); NXPages.drop('full-ab12', 22);
const set = localStorage.setItem; localStorage.setItem = () => { throw new Error('full'); };
const unsaved = NXPages.restore('full-ab12'); localStorage.setItem = set;
const after = NXPages.html('full-ab12').includes('data-back-place'), back = NXPages.restore('full-ab12');
console.log(JSON.stringify({full, unsaved, after, back, n: pagesLoad()[0].tiles.length}));""")
assert got["full"]["said"] is False and "data-back-place" not in got["full"]["html"], got["full"]["said"]
assert "24 places is the most" in got["full"]["html"].split("ON THIS PAGE")[0], "a full page says why the place cannot come back"
assert got["unsaved"] is False and got["after"] and got["back"] is True and got["n"] == 23, got
# a page past the fourth is not one this page shows, and it is counted all the same
got = node("""const many = n => Array.from({length: n}, (_, i) => ({key: 'k|' + i, kind: 'value', w: 1})), me = n => ({id: 'x-ab12', name: 'X', tiles: many(n)});
pagesSave([me(24)]); NXPages.drop('x-ab12', 3); pagesSave([...'abcd'].map(c => ({id: c, name: c, tiles: []})).concat(me(24)));
console.log(JSON.stringify([NXPages.restore('x-ab12'), JSON.parse(STORE['planetai_pages_v1'])[4].tiles.length]));""")
assert got == [False, 24], got
# what the page cannot read is not drawn, and stays where it is while the places around it move
got = node("""const t = k => ({key: k, kind: 'value', w: 1}), keys = () => pagesLoad()[0].tiles.map(x => (x && x.key) || 0);
pagesSave([{id: 'x-ab12', name: 'X', tiles: [null, t('a|1'), {odd: 1}, t('b|2'), t('c|3')]}]);
NXPages.move('x-ab12', 1, -1); const moved = keys(); NXPages.drop('x-ab12', 1); const dropped = keys();
NXPages.restore('x-ab12'); const back = keys(); NXPages.move('x-ab12', 2, 1); console.log(JSON.stringify([moved, dropped, back, keys()]));""")
assert got == [[0, "b|2", 0, "a|1", "c|3"], [0, "b|2", 0, "c|3"], [0, "b|2", 0, "a|1", "c|3"], [0, "b|2", 0, "a|1", "c|3"]], got
print("  · a place that could not go back can still be brought back")

got = node("""NX.data.issues.metrics.m_fine = {issue: 'aa', label: 'fine'};
NX.data.issues.issues = {aa: {metric: 'm_one', headline: 'yard', stack: {yard: {value: 3, sensors: ['ours', 'ours-2']}}}};
pagesSave([{id: 'a-ab12', name: 'A', tiles: []}]); const at = d => `2026-01-0${d}T00:00:00Z`, row = (sensor_id, metric, d) => ({sensor_id, metric, ts: at(d)});
const adds = rows => { NXPages.add('a-ab12', 'one', rows); return pagesLoad()[0].tiles.pop().key; };
const all = [row('theirs', 'm_fine', 5), row('theirs', 'm_one', 4), row('ours', 'm_fine', 3), row('ours', 'm_one', 1), row('ours-2', 'm_one', 2)];
const got = {all: adds(all), away: adds(all.filter(r => r.sensor_id === 'theirs')), other: adds(all.filter(r => r.metric === 'm_fine'))};
NXPages.add('a-ab12', 'one', all); NXPages.drop('a-ab12', 0); got.said = NXPages.html('a-ab12');
pagesSave([{id: 'a-ab12', name: 'A', tiles: [{key: 'x|m_lost', kind: 'value', w: 1}]}]); NXPages.drop('a-ab12', 0); got.box = NXPages.html('a-ab12');
const full = Array.from({length: 24}, () => ({key: 'x|m_two', kind: 'value', w: 1})); pagesSave([{id: 'f-ab12', name: 'F', tiles: [...full, {key: 'x|m_two', kind: 'value', w: 1}]}]);
NXPages.drop('f-ab12', 0); got.full = NXPages.html('f-ab12'); console.log(JSON.stringify(got));""")
assert got["all"] == "ours-2|m_one", ("the box takes the reading the sheet's own figure stands on, not the newest of any kind", got["all"])
assert got["away"] == "theirs|m_one", ("without a station of that figure, the figure's own kind of reading", got["away"])
assert got["other"] == "ours|m_fine", ("without that kind of reading, the figure's own station", got["other"])
assert "One &lt;b&gt; was taken off." in got["said"] and "One <b>" not in got["said"], "the line names the layer that was taken off, escaped"
assert "lost &lt;b&gt; was taken off." in got["box"], "a box that no layer holds is named by its reading"
assert "Two was taken off." in got["full"] and "data-back-place" not in got["full"], "and on a full page too"
print("  · a layer added here is the reading its sheet shows, and the line that brings it back names it")

got = node("""pagesSave([{id: 'a-ab12', name: 'A', tiles: []}, {id: 'b-ab12', name: 'B', tiles: []}]);
await fire('DOMContentLoaded'); const wait = () => new Promise(r => setTimeout(r, 30)), el = ELS['nx-p'], typed = {id: 'nx-pg-name', tagName: 'INPUT', value: 'half typed', defaultValue: 'A', dataset: {}};
location.hash = '#p/a-ab12'; await wait();
const field = {value: ''}; el.querySelectorAll = () => [typed]; el.querySelector = s => (s === '#nx-pg-name' ? field : null);
NXPages.rename('b-ab12', 'Bee'); NX.emit('sheets'); await wait(); const other = field.value;   // the same page, nothing new to draw
NXPages.add('a-ab12', 'two', []); NX.emit('sheets'); await wait(); const same = field.value; field.value = '';
location.hash = '#p/b-ab12'; await wait(); console.log(JSON.stringify({other, same, next: field.value}));""")
assert got == {"other": "", "same": "half typed", "next": ""}, ("a name half typed stays with its own page", got)
print("  · what was typed on one page is not put on another")

got = node("""await fire('DOMContentLoaded'); const bar = ELS['nx-pages'];
const key = {type: 'button', dataset: {newpage: ''}}, press = hit => { for (const f of bar.on.click) f({target: {closest: () => hit}}); };
press(key); const field = {value: 'Kit', focused: 0, focus() { this.focused++; document.activeElement = this; }};
bar.querySelector = s => (s === '#nx-pg-new' && bar.innerHTML.includes('nx-pg-new') ? next : null); let next = field; field.focus();
let html = bar.innerHTML; const fresh = () => ({value: '', focused: 0, focus() { this.focused++; document.activeElement = this; }});
Object.defineProperty(bar, 'innerHTML', {get: () => html, set: v => { html = v; next = fresh(); }});
pagesSave([{id: 'a-ab12', name: 'A', tiles: []}]); await fire('storage', {key: 'planetai_pages_v1'});
const typed = {value: next.value, focused: next.focused, page: html.includes('#p/a-ab12')};
document.activeElement = null; await fire('storage', {key: 'planetai_pages_v1'}); const away = {value: next.value, focused: next.focused};
for (const f of bar.on.keydown) f({key: 'Escape'}); press(key);
console.log(JSON.stringify({typed, away, again: next.value}));""")
assert got["typed"] == {"value": "Kit", "focused": 1, "page": True}, ("the name being typed goes when the bar is drawn anew", got)
assert got["away"] == {"value": "Kit", "focused": 0} and got["again"] == "", got
print("  · a new page's name survives the bar being drawn anew")
