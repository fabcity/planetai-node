"""The Cells part of the Node tab (app/static/next-cells.js): the node's area, and changing it.

Run with node against a stand-in for the page. Every cell and figure here is made up, over open ocean.
"""
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

SETUP = """
const plain = s => s.replace(/<[^>]*>/g, ' ').replace(/&#39;/g, "'").replace(/\\s+/g, ' ').trim();
/* A made-up hexagon at column q, row r, south of everything. */
const ring = (id, q, r) => { const x = 80.3 + 0.01 * (q + r / 2), y = -21.5 + 0.00866 * r;
  return [id, ...[0, 1, 2, 3, 4, 5].flatMap(i => [+(y + 0.00577 * Math.cos(i * Math.PI / 3)).toFixed(6), +(x + 0.00577 * Math.sin(i * Math.PI / 3)).toFixed(6)])]; };
const spot = []; for (let d = 0; d <= 4; d++) for (let q = -d; q <= d; q++) for (let r = -d; r <= d; r++)
  if (Math.max(Math.abs(q), Math.abs(r), Math.abs(q + r)) === d) spot.push([q, r]);
const at = i => ring('c' + i, ...spot[i]);
const cell = (i, more) => ({cell:'c' + i, state: i ? 'held' : 'home', ring: at(i), map:'here', stays: i ? null : 'The cell the node stands in cannot be released.', ...more});
const outside = () => ({map:true, satellite:true, days:30, seconds:300});
const community = (coming = 0) => ({outside: outside(), home:'c0', res:8, held:19, of:19, km2:14.2, community_ready:true,
  cells: [...Array(19).keys()].map(i => cell(i, i > 18 - coming ? {map:'coming'} : {})),
  beside: [...Array(18).keys()].map(i => ({cell:'c' + (19 + i), ring: at(19 + i)})),
  grown: [{at:null, count:19, added:[], removed:[], removed_rows:[]}]});
const home = () => ({outside: outside(), home:'c0', res:8, held:3, of:7, km2:2.2, community_ready:false,
  cells: [...Array(7).keys()].map(i => cell(i, i > 2 ? {state:'open', map:undefined, stays:undefined} : {}))});
let BODY = community(), REFUSE = false, SEEN = 0;
const posted = path => CALLS.filter(c => c[0] === path && c[1].method === 'POST').map(c => JSON.parse(c[1].body || '{}'));
Object.assign(ANSWERS, {
  'place/cells': opt => { if (opt.method !== 'POST') return BODY; if (REFUSE) return 409;
    const b = JSON.parse(opt.body); return {added: b.add, removed: b.remove, seen: 'seen-' + (++SEEN)}; },
  'place/cells/look': opt => { const b = JSON.parse(opt.body), add = b.cells ? b.cells.filter(c => Number(c.slice(1)) >= 19) : ['c19', 'c20'];
    if (add.length === 2 && b.cells) add.push('c30');
    return {add, rows: add.map(c => ({cell:c, ring: at(Number(c.slice(1)))})), already:0, refused:[], seen:'seen-look'}; },
});
const el = () => document.getElementById('nx-node-cells');
const html = () => el().innerHTML;
const text = () => plain(html());
const count = s => html().split(s).length - 1;
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(r => setTimeout(r, 0)); };
const send = async (type, d, more = {}) => { const t = {dataset: d, classList:{toggle(){}}, closest: s => (s.includes('data-cells-do') ? t : null), setAttribute(){}, focus(){}};
  for (const f of el().on[type] || []) await f({target: t, preventDefault() {}, ...more}); await settle(); };
const press = (act, id) => send('click', {cellsDo: act, ...(id ? {cell: id} : {})});
const key = (k, more = {}) => send('keydown', {cellsDo: 'surface'}, {key: k, ...more});
const wake = async (token = true) => { if (token) STORE.planetai_act = 't'; NXCells.draw(); await settle(); };
const out = v => console.log(JSON.stringify(v));
"""


def node(steps):
    prog = (STUB + "\n(async () => {" + SETUP + "use('next-core.js', 'next-cells.js');" + steps
            + "})().catch(e => { console.error(e); process.exit(1); });")
    ran = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert ran.returncode == 0, ran.stderr[-1500:]
    return json.loads(ran.stdout.strip().splitlines()[-1])


def a_private_node_has_no_limit_key_and_only_its_six():
    got = node("BODY = home(); await wake(); out([html(), text(), count('class=\"nx-c-cell')]);")
    html, text, hexes = got
    assert "mode-draw" not in html and "Draw the limit" not in text
    assert hexes == 7, hexes
    assert sorted(re.findall(r'data-cells-do="(?:claim|release)" data-cell="(c\d)"', html)) == [f"c{i}" for i in range(1, 7)]
    assert "3 of seven" in text, text
    sent = node("BODY = home(); ANSWERS['place/cells/c3/claim'] = BODY; await wake(); await press('claim', 'c3'); out(asked('place/cells/c3/claim'));")
    assert sent == 1, sent


def without_the_token_there_is_no_key():
    for body in ("community()", "home()"):
        assert node(f"BODY = {body}; await wake(false); out(html().includes('data-cells-do'));") is False, body


def nineteen_with_twelve_fetching_counts_nineteen():
    got = node("BODY = community(12); await wake(); out([text(), count('nx-c-mine'), count('nx-c-coming')]);")
    assert "19 cells" in got[0] and "12 cells are still being fetched." in got[0], got[0]
    assert got[1] == 19 and got[2] == 12, got[1:]


CHOSEN = "await wake(); await press('mode-one'); await press('pick', 'c19'); await press('pick', 'c20'); await press('review');"


def the_review_says_who_is_told_how_often_and_how_to_undo():
    got = node(CHOSEN + "out(text());")
    for said in ("The OpenStreetMap server this node asks and Google Earth Engine get the outline of each new cell",
                 "one cell every 5 minutes", "again every 30 days", "changes nothing about what the forecast asks",
                 "Undo puts this back until your next change or until you leave this tab",
                 "Neither can call back what has already been sent, and a cell being fetched at that moment may still be sent."):
        assert said in got, (said, got)
    no_sat = node("BODY.outside.satellite = false; " + CHOSEN + "out(text());")
    assert "Earth Engine" not in no_sat and "The OpenStreetMap server this node asks gets the outline of each new cell" in no_sat, no_sat
    off = node("BODY.outside.map = false; " + CHOSEN + "out(text());")
    assert "the place pack is off" in off and "gets the outline" not in off and "Earth Engine" not in off, off


def a_private_node_says_what_adding_one_of_its_six_sends():
    got = node("BODY = home(); await wake(); out(text());")
    assert ("Adding a cell sends its outline to the OpenStreetMap server this node asks and to Google Earth Engine, "
            "then again every 30 days.") in got and "cannot be called back, and a cell being fetched at that moment may still be sent." in got, got
    one = node("BODY = home(); BODY.outside.satellite = false; await wake(); out(text());")
    assert "Earth Engine" not in one and "then again every 30 days" in one, one
    off = node("BODY = home(); BODY.outside.map = false; await wake(); out(text());")
    assert "Adding a cell sends nothing outside" in off and "OpenStreetMap server" not in off, off
    assert "sends its outline" not in node("BODY = home(); await wake(false); out(text());")


def the_list_is_the_one_the_nodes_look_answered():
    got = node(CHOSEN + "out([posted('place/cells/look'), count('data-cells-do=\"tick\"'), text(), posted('place/cells').length]);")
    assert got[0] == [{"cells": ["c19", "c20"]}], got[0]
    assert got[1] == 3 and "Add these 3 cells" in got[2], got[1:3]
    assert got[3] == 0, "nothing is posted before the last press"


def an_unticked_cell_is_not_posted():
    got = node(CHOSEN + "await press('tick', 'c20'); const before = posted('place/cells').length; const said = text(); await press('add'); out([before, said, posted('place/cells')]);")
    assert got[0] == 0 and "Add these 2 cells" in got[1], got[:2]
    assert got[2] == [{"add": ["c19", "c30"], "remove": ["c20"], "seen": "seen-look"}], got[2]


def leaving_out_a_cell_from_before_says_it_is_forgotten():
    held = CHOSEN.replace("await wake();", """const looking = ANSWERS['place/cells/look'];
      ANSWERS['place/cells/look'] = o => ({...looking(o), before: ['c30']}); await wake();""", 1)
    assert held != CHOSEN
    kept, new, old = node(held + """const a = text(); await press('tick', 'c20'); const b = text(); await press('tick', 'c30');
      out([a, b, text()]);""")
    said = "Cell 3 was the node's before. Left out, the node forgets it, and Undo does not bring it back."
    assert said not in kept and said not in new, "only when that cell is left out"
    assert said in old, old


def undo_sends_the_reverse():
    got = node(CHOSEN + "await press('add'); const said = text(); await press('undo'); out([said, posted('place/cells')[1]]);")
    assert "Undo" in got[0] and got[1] == {"add": [], "remove": ["c19", "c20", "c30"], "aside": [], "seen": "seen-1"}, got


def undo_leaves_a_claim_from_before_stored():
    got = node("""const sending = ANSWERS['place/cells'];
      ANSWERS['place/cells'] = o => { const a = sending(o); return o.method === 'POST' ? {...a, rejoined: ['c30']} : a; };"""
               + CHOSEN + "await press('add'); await press('undo'); out(posted('place/cells')[1]);")
    assert got == {"add": [], "remove": ["c19", "c20"], "aside": ["c30"], "seen": "seen-1"}, got


def undo_goes_with_the_tab_and_never_comes_after_it():
    left = node(CHOSEN + "await press('add'); NXCells.leave(); out(html().includes('data-cells-do=\"undo\"'));")
    assert left is False, "leaving the Node tab ends Undo"
    late = node(CHOSEN + """const sending = ANSWERS['place/cells'], door = document.getElementById('nx-node');
      ANSWERS['place/cells'] = o => { if (o.method === 'POST') { door.hidden = true; NXCells.leave(); } return sending(o); };
      await press('add'); door.hidden = false; out(html().includes('data-cells-do="undo"'));""")
    assert late is False, "a change that ends after the person left offers no Undo"
    part = node(CHOSEN + """await press('add'); location.hash = '#nx-node-cells'; for (const f of EV.hashchange || []) await f({});
      await settle(); out(html().includes('data-cells-do="undo"'));""")
    assert part is True, "a part of the same tab keeps it"
    assert "NXCells.leave()" in (ROOT / "app" / "static" / "next-node.js").read_text()


def a_change_in_who_is_told_asks_for_the_press_again():
    said, first, second = node("BODY.outside.map = false; " + CHOSEN + """BODY = {...BODY, outside: outside()};
      await press('add'); const a = text(), n = posted('place/cells').length; await press('add'); out([a, n, posted('place/cells').length]);""")
    assert first == 0 and "changed" in said and "get the outline of each new cell" in said, said
    assert second == 1, "the second press adds"
    one = node("""BODY = home(); BODY.outside.map = false; ANSWERS['place/cells/c3/claim'] = BODY; await wake(); BODY = {...BODY, outside: outside()};
      await press('claim', 'c3'); const n = asked('place/cells/c3/claim'); await press('claim', 'c3'); out([n, asked('place/cells/c3/claim')]);""")
    assert one == [0, 1], one


def an_undo_that_adds_shows_the_new_sentence_too():
    said, first, second = node("""await wake(); await press('mode-take'); await press('take', 'c18'); await press('remove');
      const n = posted('place/cells').length; BODY = {...BODY, outside: {...outside(), satellite: false}};
      await press('undo'); const a = text(), b = posted('place/cells').length - n; await press('undo');
      out([a, b, posted('place/cells').length - n]);""")
    assert first == 0 and "has changed" in said and "gets the outline of each new cell" in said, said
    assert "until your next change" not in said, "an Undo has no Undo of its own"
    assert second == 1, "the second press adds"


def an_undo_that_adds_says_who_is_told_before_the_press():
    took, new, added = node("""await wake(); await press('mode-take'); await press('take', 'c18'); await press('remove'); const a = text();
      BODY = {...BODY, outside: {...outside(), satellite: false}}; NXCells.draw(); await settle(); const b = text();
      """ + CHOSEN.replace("await wake();", "") + """await press('add'); out([a, b, text()]);""")
    assert "get the outline of each new cell" in took and "until your next change" not in took, took
    assert "gets the outline of each new cell" in new, "a reading that finds a change draws it beside Undo"
    assert "Undo" in added and "the outline of each new cell" not in added, "an Undo that only takes away sends nothing"


def a_reading_that_lands_meanwhile_still_asks_again():
    said, sent = node("""BODY.outside.map = false; """ + CHOSEN + """const late = {...BODY, outside: outside()}, get = NX.get;
      let free, held = false;
      NX.get = p => (p === 'place/cells' && !held ? (held = true, new Promise(r => { free = () => r(late); })) : get(p));
      const pressed = press('add'); await settle(); BODY = late; NXCells.draw(); await settle(); free(); await pressed;
      out([text(), posted('place/cells').length]);""")
    assert sent == 0 and "has changed" in said, said


def an_older_read_does_not_undo_a_change_on_screen():
    got = node("""let free; await wake(); await press('mode-one'); await press('pick', 'c19'); await press('review');
      const get = NX.get, old = JSON.parse(JSON.stringify(BODY)); let held = false;
      NX.get = p => (p === 'place/cells' && !held ? (held = true, new Promise(r => { free = () => r(old); })) : get(p));
      NXCells.draw();
      BODY = {...BODY, cells: [...BODY.cells, cell(19)]};
      await press('add'); const a = count('nx-c-mine'); free(); await settle(); out([a, count('nx-c-mine')]);""")
    assert got == [20, 20], got


def the_roads_stay_where_they_are_when_a_cell_is_added():
    got = node("""const f = {outline: [[[0, 0], [100, 0], [100, 100], [0, 100]]], lines: [[[10, 10], [90, 90]]]};
      ANSWERS['frame/roads'] = f; ANSWERS['frame/water'] = f; await wake();
      const road = () => (html().match(/<path class="nx-c-road"[^>]*>/) || [''])[0];
      const a = road(); BODY = {...BODY, cells: [...BODY.cells, cell(19)]}; NXCells.draw(); await settle(); out([a, road()]);""")
    assert got[0] and got[0] == got[1], got


def a_refusal_shows_what_changed_and_keeps_the_drawing():
    got = node("REFUSE = true; ANSWERS.body = {detail:'The cells have <b>changed</b>.', added:['c25'], removed:[], seen:'x'};"
               + CHOSEN + "await press('add'); out([text(), html(), count('nx-c-pick')]);")
    assert "1 cell was added" in got[0] and "Review" in got[0], got[0]
    assert "<b>changed" not in got[1] and got[2] >= 2, got[2]


def the_limit_is_drawn_and_taken_back_without_a_mouse():
    got = node("""await wake(); await press('mode-draw'); const three = async () => { for (const k of ['ArrowRight', 'Enter', 'ArrowDown', 'Enter', 'ArrowLeft', 'Enter']) await key(k); };
      await three(); const a = text(); await key('Backspace'); const b = text(); await key('Enter'); await key('c'); const c = text();
      await press('review'); const look = posted('place/cells/look'); await press('cancel'); await press('start-again'); out([a, b, c, look, text()]);""")
    a, b, c, look, again = got
    assert "3 corners" in a and "2 corners" in b and "closed" in c.lower(), got[:3]
    assert look[0]["rule"] == "middle" and look[0]["polygon"]["type"] == "Polygon", look
    ring = look[0]["polygon"]["coordinates"][0]
    assert len(ring) == 4 and ring[0] == ring[-1] and all(80 < x < 81 and -22 < y < -21 for x, y in ring), ring
    assert "No corners" in again, again


def take_one_away_says_why_not_for_the_rest():
    got = node("BODY.cells[5].stays = 'That would cut the node\\'s area in two.'; await wake(); await press('mode-take'); const why = text(); await press('take', 'c7'); await press('remove'); out([why, posted('place/cells')]);")
    assert "cannot be released" in got[0] and "in two" in got[0], got[0]
    assert got[1] == [{"add": [], "remove": ["c7"], "seen": "seen-look"}], got[1]


def nothing_covers_the_drawing_on_a_phone():
    css = (ROOT / "app" / "static" / "next-cells.css").read_text()
    for block in re.findall(r"\.nx-c-(?:dock|list)\b[^{]*\{([^}]*)\}", css):
        assert not re.search(r"position:\s*(fixed|absolute|sticky)", block), block
    html = node("await wake(); await press('mode-one'); await press('pick', 'c19'); await press('review'); out(html());")
    assert 0 <= html.find("nx-c-map") < html.find("nx-c-dock") < html.find("nx-c-list"), "the map comes first, in the flow"


def the_node_tab_draws_it_and_its_files_are_named():
    assert "NXCells" in (ROOT / "app" / "static" / "next-node.js").read_text()
    main = (ROOT / "app" / "main.py").read_text()
    assert '"next-cells.js"' in main and '"next-cells.css"' in main


def a_change_made_is_said_when_the_cells_do_not_come_again():
    said, sends = node(CHOSEN + """const sending = ANSWERS['place/cells']; let gone = false; ANSWERS['place/cells'] = o => { if (o.method === 'POST') gone = true; else if (gone) return 500; return sending(o); };
      await press('add'); const a = text(); await press('undo'); out([a, posted('place/cells').length]);""")
    assert "The change is made" in said and "Undo" in said, said
    assert sends == 2, sends


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if callable(fn) and fn.__module__ == "__main__" and name != "node":
            fn()
            print(f"  ✓ {name}")
    print("✓ the cells part of the Node tab")
