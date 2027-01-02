"""The Place door (app/static/next-place.js): the kilometre cell by cell, the years, the map against the satellite and
the names. Run with node against a stand-in for the page. The answers are made up.
"""
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STUB = (ROOT / "tests" / "nx_stub.js").read_text()


def square(x, y, r=100):
    return [[x - r, y - r], [x + r, y - r], [x + r, y + r], [x - r, y + r], [x - r, y - r]]


def cell(n, x, y, **more):
    return {"n": n, "kind": {"key": "houses", "en": "Houses among green"}, "inside": 100, "outline": square(x, y),
            "map": 41, "satellite": 58, "only_satellite": 17, "road_m": 312, "path_m": 44,
            "names": [{"name": "<b>Warung</b>", "group": "eating"}],
            "share": {"roof": 23, "green": 44, "road": 9, "water": 3, "open": 21},
            "less": {"map": 31, "road_m": 29, "roof": 27, "green": 14}} | more


KM = {"as_of": "2026-11-03T06:00:00+00:00", "cells": "small", "edge_m": 188, "radius_m": 1000, "map_at": "2026-09-06",
      "satellite_at": "2026-09-07",
      "whole": {"map": 812, "satellite": 990, "only_satellite": 203, "road_m": 9100, "path_m": 800, "mapped_of_hundred": 79},
      "list": [cell(1, 0, 0), cell(12, 200, 0, inside=30, less=None,
                                   kind={"key": "outside", "en": "Mostly outside the circle"})],
      "names": [{"group": "eating", "word": {"en": "Eating"}, "n": 1, "places": [{"name": "<b>Warung</b>", "cell": 1}]}],
      "empty": [{"group": "health", "word": {"en": "clinic"}}, {"group": "school", "word": {"en": "school"}}]}
KM["sides"] = {"small": 188, "street": 71}
KM["kinds"] = [{"key": "houses", "en": "Houses among green", "n": 33}, {"key": "outside", "en": "Mostly outside the circle", "n": 4}]
KM["sorted"] = {"map": list(range(0, 80, 2)), "only_satellite": list(range(40)), "road_m": list(range(0, 400, 10)),
                "path_m": list(range(40)), "names": [0] * 39 + [1], "roof": list(range(40)), "green": list(range(40))}
KM["list"][0]["less"] = {"map": 31, "only_satellite": 17, "road_m": 29, "path_m": 36, "names": 39, "roof": 27, "green": 14}
NO_SAT = json.loads(json.dumps(KM))
NO_SAT.update(satellite_at=None)
NO_SAT["whole"].update(satellite=None, only_satellite=None, mapped_of_hundred=None)
EARTH = {"imagery": {"sentinel": [2023, 2024, 2025]}, "attribution": "made up",
         "changes": [{"year_a": 2023, "year_b": 2024, "hectares_over_threshold": 30.5, "share_over_threshold": .097, "radius_m": 1000},
                     {"year_a": 2024, "year_b": 2025, "hectares_over_threshold": 40, "share_over_threshold": .127, "radius_m": 1000}]}
LAYERS = [{"key": "buildings", "pack": "place", "group": "ground", "name": {"en": "Buildings <b>"}, "state": "live",
           "time": {"word": {"en": "cached"}}, "licence": {"credit": "made up"},
           "usable": {"word": "usable"}, "drawing": {"shape": "buildings", "href": "/frame/buildings"}},
          {"key": "green", "pack": "place", "group": "ground", "name": {"en": "Plants"}, "state": "absent", "time": None,
           "licence": {}, "usable": {"word": "not_yet"}, "drawing": {"shape": "green", "href": "/frame/green"}},
          {"key": "heat", "pack": "place", "group": "sky", "name": {"en": "Heat"}, "state": "live",
           "figure": {"model": True}, "time": {"word": {"en": "today"}}, "licence": {},
           "usable": {"word": "with_care"}, "drawing": {"shape": "picture", "href": "/frame/picture"}}]

def named(x, y, name="<b>Warung</b>"):
    return {"name": name, "group": "eating", "at": [x, y]}


PLAN = {"as_of": "2026-11-03T06:00:00+00:00", "radius_m": 1000, "map_at": "2026-09-06", "satellite_at": "2026-09-07",
        "cell": {"edge_m": 497, "outline": square(0, 0, 450)}, "buildings": [[square(0, 0, 8)]], "only_satellite": [[square(40, 0, 8)]],
        "roads": [[[-900, 0], [900, 0]]], "paths": [[[0, 0], [0, 200]]], "green": [[square(300, 300, 60)]], "water": [[square(-300, 0, 40)]],
        "streams": [], "places": [named(20, 20)], "left_out": {}}
BARE = PLAN | {"satellite_at": None, "only_satellite": None, "green": [], "water": [], "left_out": {"buildings": 1200}}

READING = {"facts_at": "2026-11-03T06:00:00Z", "rules": {"sections": [
    {"id": "ground", "heading": "The ground", "lines": ["Most of it is open."]},
    {"id": "water", "heading": "Water", "lines": ["A stream <b>crosses</b> it."]}], "avenues": [],
    "blind": [{"what": "How hot the roofs get", "command": "planetai run heat fetch", "facts": []},
              {"what": "The air outside", "command": "an outdoor sensor of your own, measuring for 30 days", "facts": []}]},
    "written": None, "written_at": None, "by": "node", "state": "rules", "refused": [], "credits": [], "can_write": False}

SETUP = """
const plain = s => s.replace(/<[^>]*>/g, '').replace(/\\s+/g, ' ').trim();
Object.assign(ANSWERS, {health: {node:'Test node', locale:'en', tz:'Asia/Makassar'},
  layers: {layers: %s, as_of:'2026-11-03T06:10:00Z'}, issues: {issues: []}, earth: %s,
  'place/gaps': {untyped: 66}, 'place/kilometre': %s, 'place/kilometre/plan': %s, 'place/reading': %s});
const order = () => (el('nx-place-end').ahead || []).map(x => x.id.replace('nx-place-', ''));
const community = () => { ANSWERS.layers.kind = 'community'; };
ANSWERS['place/kilometre/small/1/request'] = {text: 'curl "$NODE_URL/area" -d CELL-AS-SENT'};
const el = id => document.getElementById(id), html = id => el('nx-place-' + id).innerHTML;
const all = () => ['in', 'none', 'hand', 'over', 'lays', 'legend', 'years-in', 'compare-in', 'names-in', 'reading-in', 'gaps-in', 'find', 'use', 'how']
  .map(i => i === 'in' ? el('nx-place-in').innerHTML : html(i)).join('\\n');
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(r => setTimeout(r, 0)); };
const wake = async (hash = '#place') => { location.hash = hash; fire('DOMContentLoaded'); await settle(); };
const pick = attr => value => s => (s.includes('data-' + attr) ? {dataset: {[attr === 'do' ? 'do' : attr]: String(value)}, classList: {contains: () => false}} : null);
const press = async (match, detail = 1) => { el('nx-place-in').on.click.forEach(f => f({detail, target: {closest: match}, preventDefault() {}})); await settle(); };
const key = async (name, n, inDialog) => { el('nx-place-in').on.keydown.forEach(f => f({key: name, preventDefault() {}, target: {closest:
  s => (s.includes('data-n') && n != null ? {dataset: {n: String(n)}} : s === 'dialog' && inDialog ? {} : null)}})); await settle(); };
const out = v => console.log(JSON.stringify(v));
"""


def node(steps, km=KM, narrow=False, token=True, plan=PLAN, layers=None):
    prog = (STUB + "\n(async () => {" + SETUP % (json.dumps(layers or LAYERS), json.dumps(EARTH), json.dumps(km), json.dumps(plan), json.dumps(READING))
            + ("NARROW = true;" if narrow else "") + ("STORE.planetai_act = 't';" if token else "")
            + "use('next-core.js', 'next-pile.js', 'next-place.js');" + steps + "})().catch(e => { console.error(e); process.exit(1); });")
    ran = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert ran.returncode == 0, ran.stderr[-1500:]
    return json.loads(ran.stdout.strip().splitlines()[-1])


def the_cell_in_hand_is_drawn_whole():
    km = json.loads(json.dumps(KM))
    cell1 = km["list"][0]
    cell1["outline"] = square(300, 300, 120)
    hand = node("await wake(); await press(pick('n')(1)); out(html('hand'));", km=km)
    x, y, w, h = [float(v) for v in re.search(r'id="nx-place-cellpic"[^>]*viewBox="([^"]+)"', hand).group(1).split()]
    for px, py in cell1["outline"]:
        assert x < px < x + w and y < -py < y + h, (px, py, x, y, w, h)
    assert "<img" not in hand and "xMidYMid meet" in hand, hand
    assert 'class="nx-pl-c-cell"' in hand and 'data-mark="veg"' in hand, hand


def the_satellite_cut_to_the_cells_is_drawn_inside_them_and_nowhere_else():
    """Without X-Half the picture has the box round the cells for edges, and paper round the cells inside that box."""
    outline = [square(0, 0, 200), square(400, 100, 200)]
    got = node("""const said = []; let path = 0;
      globalThis.Path2D = class { constructor() { this.at = []; } moveTo(x, y) { this.at.push([x, y]); } lineTo(x, y) { this.at.push([x, y]); } closePath() {} };
      globalThis.getComputedStyle = () => ({getPropertyValue: () => '#000'});
      globalThis.createImageBitmap = async () => 'sat';
      const pen = new Proxy({}, {get: (_, k) => (...a) => { if (['clip', 'drawImage', 'save', 'restore'].includes(k)) said.push([k, k === 'clip' ? a[0].at : a]); }, set: () => true});
      el('nx-place-cv').getContext = () => pen;
      ANSWERS['frame/picture'] = {}; ANSWERS['frame/buildings'] = {shape: 'buildings', half: 600, outline: %s, polygons: [], lines: []};
      await wake(); said.length = 0; await press(pick('lay')('heat')); out(said);""" % json.dumps(outline))
    last = got[-4:]
    assert [k for k, _ in last] == ["save", "clip", "drawImage", "restore"], got
    assert last[1][1] == [[x, -y] for ring in outline for x, y in ring], last[1]
    assert last[2][1] == ["sat", -200, -300, 800, 500], last[2]


def the_nodes_own_label_keeps_off_the_cell_in_hand():
    km = json.loads(json.dumps(KM))
    km["list"][0]["outline"] = square(0, 560, 100)
    got = node("""await wake(); const m = el('nx-place-mine'), at = () => m.classList.contains('nx-pl-under-cell');
      const a = at(); await press(pick('n')(1)); out([a, at()]);""", km=km)
    assert got == [False, True], got


def a_cell_in_hand_shows_what_was_sent():
    hand, over = node("await wake(); await press(pick('n')(1)); out([plain(html('hand')), html('over')]);")
    for want in ("Cell 1", "Houses among green", "buildings on the map41", "more only the satellite counts17", "road312 m",
                 "path44 m", "31 of the other cells have less", "29 of the other cells have less", "Warung",
                 "under a roof23 %", "green cover44 %", "road9 %", "water3 %", "open ground21 %"):
        assert want in hand, (want, hand)
    assert 'aria-pressed="true"' in over


def a_finger_and_the_keys_reach_the_same_cell():
    finger = node("await wake(); await press(pick('n')(12)); out(html('hand'));")
    keys = node("await wake(); await key('ArrowRight', 1); await key('Enter', 12); out(html('hand'));")
    assert finger == keys and "Cell 12" in finger
    down = node("await wake(); await key('Enter', 12); await key('Escape', 12); out([plain(html('hand')), el('nx-place-cell-12').focused]);")
    assert down[0].startswith("Press any cell") and down[1]


def mostly_outside_says_so_and_has_no_rank():
    hand = node("await wake(); await press(pick('n')(12)); out(plain(html('hand')));")
    assert "Mostly outside the kilometre" in hand and "of the other cells have less" not in hand, hand


def a_street_cell_is_one_key_that_comes_closer():
    small = [[c[0] / 4, c[1] / 4] for c in square(0, 0)]
    km = json.loads(json.dumps(KM))
    km["list"] = [cell(1, 0, 0, outline=small), cell(12, 900, 900, outline=[[x + 900, y + 900] for x, y in small])]
    how, hand, box = node("await wake(); await press(pick('n')(1)); out([html('how') || el('nx-place-how').textContent, plain(html('hand')), el('nx-place-over').attrs.viewBox]);", km=km)
    assert hand.startswith("Press any cell") and float(box.split()[2]) < 1000, (how, hand, box)


def no_satellite_count_draws_no_hexagon():
    got, gaps = node("await wake(); out([html('compare-in'), html('hand')]);", km=NO_SAT)
    assert "No satellite count here yet." in got and "<polygon" not in got and "hundred" not in got


def the_hundred_is_the_nodes():
    got = node("await wake(); out(html('compare-in'));")
    assert got.count('class="nx-pl-on"') == 79 and got.count('class="nx-pl-sat"') == 21
    assert "812" in got and "203" in got and "79" in got and 'href="#map"' in got


def the_hundred_is_filled_from_the_middle():
    got = node("await wake(); out(html('compare-in'));")
    hexes = re.findall(r'class="nx-pl-(on|sat)" points="([^"]*)"', got)
    def far(pts):
        xy = [tuple(map(float, p.split(","))) for p in pts.split()]
        return sum(x for x, _ in xy) / 6, sum(y for _, y in xy) / 6
    mids = [(kind, far(p)) for kind, p in hexes]
    cx, cy = (sum(m[i] for _, m in mids) / len(mids) for i in (0, 1))
    mean = lambda kind: sum(((x - cx) ** 2 + (y - cy) ** 2) ** .5 for k, (x, y) in mids if k == kind) / sum(k == kind for k, _ in mids)
    assert mean("on") < mean("sat"), "what the map has sits in the middle"


def the_years_are_ten_hectares_a_hexagon_on_the_dark_screen():
    got = node("""await wake(); out([html('years-in'), el('nx-place-yb-2025').classList.contains('nx-pl-inhand'),
      el('nx-place-yb-2024').classList.contains('nx-pl-inhand')]);""")
    page, now, before = got
    cols = re.findall(r'<li id="nx-place-yb-(\d+)".*?<b>([^<]*)</b>.*?<path d="([^"]*)"', page, re.S)
    assert [(y, ha, d.count("M")) for y, ha, d in cols] == [("2024", "30.5", 4), ("2025", "40", 4)], cols
    assert "nx-screen" in page and "One cell, ten hectares" in page and "within 1,000 m" in page
    assert "12.7 % of the ground" in plain_(page) and now and not before


def what_the_map_names_has_one_bead_a_place():
    got = node("await wake(); out(html('names-in'));")
    assert got.count('class="nx-pl-bead"') == 1 and "one bead each" in got


def a_cell_in_hand_is_marked_on_the_line_the_node_sorted():
    hand = node("await wake(); await press(pick('n')(1)); out(html('hand'));")
    dots = re.findall(r'class="nx-pl-at" cx="([\d.]+)"', hand)
    assert len(dots) == 5, dots                                    # one under each figure
    assert abs(float(dots[0]) - 31 / 39 * 270 - 3) < .2, dots
    assert "17 of the other cells have less" in plain_(hand)


def the_kinds_are_counted_under_the_plan():
    got = node("await wake(); out(html('tally'));")
    combs = [d.count("M") for d in re.findall(r'<path d="([^"]*)"', got)]
    assert combs == [33, 4], combs
    assert "Houses among green" in got and "Mostly outside the circle" in got


def a_layer_card_says_how_old_how_it_is_known_and_what_it_is_good_for():
    got = node("await wake(); out(html('lays'));")
    words = plain_(got)
    for want in ("ground 1 of 2 held", "sky 1 of 1 held", "cached", "live", "model", "not held", "usable", "with care", "not yet"):
        assert want in words, (want, words)


def the_size_keys_carry_the_metres():
    got = node("await wake(); out([el('nx-place-small').textContent, el('nx-place-street').textContent]);")
    assert got == ["188 m block", "71 m street"], got


def the_plan_is_asked_of_the_node_whole():
    got = node("await wake(); out(CALLS.map(c => String(c[0])));")
    assert "place/kilometre/plan" in got and not any("frame/" in p for p in got), got


def legend_(page):
    return dict((words, mark) for mark, words in re.findall(r'<li><svg class="nx-pl-sign (nx-pl-m-[\w-]+)[^>]*>.*?<span>([^<]*)</span>', page))


def the_legend_names_what_is_drawn_each_with_its_own_mark():
    page = node("await wake(); out(html('legend'));")
    got = legend_(page)
    for words in ("building on the map", "building only the satellite sees", "green ground", "water", "road", "path",
                  "place with a name on the map", "the node's cell, 497 m a side", "1,000 m around the node"):
        assert words in got, (words, got)
    assert "the cell in hand" not in got and "stream" not in got, got
    css = open(os.path.join(ROOT, "app", "static", "next-place.css")).read()
    shapes = dict(re.findall(r'<li><svg class="nx-pl-sign (nx-pl-m-[\w-]+)[^>]*>(.*?)</svg>', page))
    looks = {words: (shapes[mark], *re.findall(rf"\.{mark}(?![\w-])[^{{]*{{([^}}]*)}}", css)) for words, mark in got.items()}
    assert len(set(looks.values())) == len(got), looks          # the shape and its rule, whatever the class is called
    hand = legend_(node("await wake(); await press(pick('n')(1)); out(html('legend'));"))
    assert "the cell in hand" in hand, hand


def what_is_not_drawn_is_not_in_the_legend_and_what_was_left_out_is_said():
    page = node("await wake(); out(html('legend'));", km=NO_SAT, plan=BARE)
    got = legend_(page)
    assert not {"building only the satellite sees", "green ground", "water"} & set(got), got
    assert "1,200 buildings" in plain_(page) and "made up" in page and "Map of" in page


def the_plan_comes_first_and_the_cells_are_a_second_view():
    first, second = node("""await wake();
      const at = () => [el('nx-place-view-plan').attrs['aria-pressed'], el('nx-place-view-cells').attrs['aria-pressed'], html('legend'), html('inview')];
      const a = at(); await press(pick('lay')('cells')); out([a, at()]);""")
    assert first[:2] == ["true", "false"] and second[:2] == ["false", "true"]
    assert "Houses among green" not in first[2] and "houses and built" in second[2]
    assert plain_(first[3]) == "In view the plan 2 cells, 188 m a side", plain_(first[3])
    assert "the cells by what each holds" in second[3]


def the_plan_carries_its_own_name_scale_and_north():
    got = node("await wake(); out(['mine', 'scale', 'north'].map(i => [el('nx-place-' + i).textContent, el('nx-place-' + i).hidden]));")
    assert got[0] == ["the node's cell, 497 m a side", False] and got[1] == ["500 m", False] and got[2][1] is False, got


def the_prompt_says_what_a_press_gives():
    got = node("await wake(); out([el('nx-place-how').textContent, el('nx-place-how2').textContent]);")
    assert got == ["Press any cell on the map", "to see its figures and what you can take from it."], got


def a_house_is_named_only_on_a_private_node():
    words = "await wake(); out([el('nx-place-title').textContent, el('nx-place-meta').textContent, el('nx-place-in').innerHTML]);"
    title, meta, page = node(words)
    assert title == "The ground around the house" and "the node's own cell, 497 m a side" in meta, (title, meta)
    assert "the place on paper, to print or keep" in page
    ANSWERS_ = "Object.assign(ANSWERS, {layers: {...ANSWERS.layers, kind: 'community'}}); "
    title, meta, page = node(ANSWERS_ + words)
    assert title == "The ground around the node" and "house" not in (title + meta).lower(), (title, meta)


def the_groups_come_biggest_first():
    km = json.loads(json.dumps(KM))
    km["names"] = [{"group": "worship", "word": {"en": "Worship"}, "n": 1, "places": [{"name": "a", "cell": 1}]},
                   {"group": "shops", "word": {"en": "Shops"}, "n": 3, "places": [{"name": "b", "cell": 1}] * 3}]
    got = node("await wake(); out(html('names-in'));", km=km)
    assert got.index("Shops") < got.index("Worship"), got


def the_names_and_what_the_map_lacks():
    got = node("await wake(); out(html('names-in'));")
    assert "The map names no clinic and no school here yet." in plain_(got), got
    assert "<b>Warung" not in got and "&lt;b&gt;Warung" in got


def plain_(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", s)).strip()


def no_map_says_how_to_bring_one():
    km = json.loads(json.dumps(KM))
    km.update(map_at=None, list=[], names=[], empty=[])
    got, hidden = node("await wake(); out([html('none'), el('nx-place-grid').hidden]);", km=km)
    assert "planetai run place refresh" in got and hidden is True


def no_token_says_the_households_key_opens_it():
    got = node("await wake(); out([plain(html('key') || el('nx-place-key').textContent), el('nx-place-key').hidden, el('nx-place-cells').hidden]);", token=False)
    assert "holds the household's key" in got[0] and got[1:] == [False, True], got
    assert node("await wake(); out(el('nx-place-key').hidden);") is True


def reduced_motion_stands_on_the_last_year_and_steps():
    got = node("""await wake(); const name = () => el('nx-place-yearname').textContent, seen = [name()];
      await press(pick('do')('play')); seen.push(name(), TIMERS.size); await press(pick('do')('back')); seen.push(name()); out(seen);""", narrow=True)
    assert got[0].endswith("2025"), got
    assert got[1].endswith("2023") and got[3].endswith("2025"), got
    assert got[2] <= 1, "nothing plays by itself"


def the_years_wait_while_the_page_is_hidden():
    got = node("""await wake(); const name = () => el('nx-place-yearname').textContent, tick = () => [...TIMERS.values()].forEach(t => t.f()), seen = [];
      await press(pick('do')('play')); const first = name(); document.hidden = true; tick(); tick(); seen.push(name() === first);
      document.hidden = false; tick(); seen.push(name() === first); out(seen);""")
    assert got == [True, False], got


def use_this_cell():
    got = node("""await wake(); await press(pick('n')(1)); await press(pick('do')('use')); const box = html('use'), text = el('nx-place-request').value;
      const open = el('nx-place-use').open; let copied = '';
      globalThis.navigator.clipboard = { writeText: async t => { copied = t; } }; await press(pick('do')('copy'));
      await key('Escape', null, true); out([box, text, copied, open, el('nx-place-use').open, el('nx-place-cell-1').focused]);""")
    box, text, copied, was, now, focus = got
    assert "Neither carries the cell's figures." in box and "scale bar" in box and "satellite" in box and 'href="#map/cell/small/1"' in box
    for kind in ("png", "svg"):
        assert f'data-save="{kind}"' in box
    assert text == copied == 'curl "$NODE_URL/area" -d CELL-AS-SENT'
    assert was and not now and focus >= 2, got[3:]


def no_key_says_figures():
    got = node("await wake(); await press(pick('n')(1)); await press(pick('do')('use')); out(all());")
    for label in re.findall(r"<(?:button|a)\b[^>]*>(.*?)</(?:button|a)>", got, re.S):
        assert "figure" not in label.lower(), label
    assert "<b>Warung" not in got and "Buildings <b>" not in got, "the node's words are escaped"
    assert 'href="?layout=report#place"' in got


def a_key_opens_the_whole_report_and_a_reader_gets_the_place():
    for token, href in ((True, "?layout=report"), (False, "?layout=report#place")):
        assert node("await wake(); out(el('nx-place-report').href);", token=token) == href


def an_address_opens_the_same_thing():
    assert "Cell 12" in node("await wake('#place/cell/12'); out(html('hand'));")
    got = node("await wake('#place/street/1'); out([html('hand'), CALLS.map(c => c[2]).filter(u => u.includes('cells=street')).length]);")
    assert "Cell 1<" in got[0] and got[1] == 1


def on_a_phone_the_lower_parts_are_folded_under_the_nodes_own_line():
    got = node("""await wake(); const s = id => el('nx-place-' + id).classList.contains('nx-pl-shut');
      const a = [...['years', 'cells', 'satellite', 'gaps', 'names'].map(s), el('nx-place-satellite-sum').textContent];
      await press(pick('fold')('satellite')); out([...a, s('satellite'), el('nx-place-satellite-fold').textContent]);""")
    assert got[:5] == [False, False, True, True, True], got
    assert "79 are on the map too" in got[5]
    assert got[6:] == [False, "Shut"], got
    assert node("await wake('#place/satellite'); out(el('nx-place-satellite').classList.contains('nx-pl-shut'));") is False


def a_round_that_fails_keeps_the_kilometre():
    got = node("""await wake(); const parts = ['tally', 'lays', 'compare-in', 'years-in'], a = parts.map(html);
      for (const k of Object.keys(ANSWERS)) if (k.startsWith('place/') || k === 'earth' || k.startsWith('frame')) ANSWERS[k] = 'down';
      const later = new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString(); ANSWERS.layers = {...ANSWERS.layers, as_of: later};
      await NX.load(); await settle();
      const n = CALLS.length; await NX.load(); await settle();
      out([a, parts.map(html), el('nx-place-grid').hidden, html('late') || el('nx-place-late').textContent, CALLS.slice(n).some(c => String(c[0]).startsWith('place/kilometre'))]);""")
    assert got[0] == got[1], [b[:300] for a, b in zip(*got[:2]) if a != b]
    assert not got[2] and "did not answer everything" in got[3], got[2:4]
    assert got[4], "a round that failed is asked again with the next one, not in ten minutes"


def the_first_answer_is_waited_for_and_the_page_says_so():
    """The node works the kilometre out from the whole map the first time, which takes longer than any other answer."""
    got = node("""const said = () => [el('nx-place-none').hidden, el('nx-place-none').textContent || html('none'), el('nx-place-grid').hidden];
      const kept = ANSWERS['place/kilometre']; let land; AbortSignal.timeout = ms => ({ ms });
      ANSWERS['place/kilometre'] = () => new Promise(r => { land = r; });
      await wake(); const a = said(); land(typeof kept === 'function' ? kept({}) : kept); await settle(); const b = said();
      await press(pick('size')('street')); const c = said(); land(typeof kept === 'function' ? kept({}) : kept); await settle();
      const ms = p => CALLS.filter(x => x[0] === p).map(x => x[1].signal.ms);
      out([a, b, c, said(), ms('place/kilometre'), ms('earth')]);""")
    for waiting in (got[0], got[2]):
        assert not waiting[0] and "working out" in waiting[1] and waiting[2], waiting
    for there in (got[1], got[3]):
        assert there[0] and not there[2], there
    assert min(got[4]) >= 60_000 and got[5] == [20_000], got[4:]


STREAMS = {"key": "drainage", "pack": "terrain", "group": "water", "name": {"en": "Where rain runs"}, "state": "live",
           "time": {"word": {"en": "once"}}, "licence": {"credit": "ground model made up"}, "usable": {"word": "usable"},
           "drawing": {"shape": "streams", "href": "/frame/streams"}}
RIVERS = {**PLAN, "streams": [[[-300, 0], [300, 40]]]}


def the_drainage_layer_is_its_own_drawing_and_never_the_rivers_of_the_plan():
    got = node("""ANSWERS['frame/streams'] = { polygons: [], lines: [[[0, 0], [90, 60]]], credit: 'ground model made up' };
      await wake(); const whole = html('legend'); await press(pick('lay')('drainage'));
      out([whole, html('legend'), CALLS.map(c => c[2]).filter(u => u.includes('frame/streams?sheet=1')).length]);""",
               plan=RIVERS, layers=[*LAYERS, STREAMS])
    whole, own, asked = got
    assert "stream" in legend_(whole) and "ground model" not in whole, "the rivers on the plan are not the drainage"
    assert asked == 1 and "Where rain runs" in own and "nx-pl-hue-streams" in own and "ground model" in own, got
    assert "stream" not in legend_(own), legend_(own)


def a_year_the_node_did_not_send_is_said_and_asked_for_again():
    got = node("""globalThis.URL.createObjectURL = () => 'blob:year'; globalThis.URL.revokeObjectURL = () => {};
      ANSWERS['earth/frame.png'] = 'down'; await wake();
      const was = [el('nx-place-year').hidden, el('nx-place-yearsaid').textContent];
      ANSWERS['earth/frame.png'] = {}; await press(pick('year')('2025'));
      out([was, [el('nx-place-year').hidden, el('nx-place-yearsaid').textContent], asked('earth/frame.png')]);""")
    was, now, times = got
    assert was == [True, "The node did not send this year's picture. Press the year to ask again."], was
    assert now == [False, ""] and times == 2, got


def a_drawing_the_node_could_not_send_is_asked_for_again_and_one_it_refused_is_not():
    for first, want in (("'down'", [2, True]), (503, [2, True]), (404, [1, False])):
        got = node(f"""await wake(); ANSWERS['frame/streams'] = {first}; const n = asked('frame/streams');
          await press(pick('lay')('drainage')); await press(pick('lay')('plan'));
          ANSWERS['frame/streams'] = {{ polygons: [], lines: [[[0, 0], [90, 60]]], credit: 'lines made up' }};
          await press(pick('lay')('drainage')); out([asked('frame/streams') - n, html('legend').includes('lines made up')]);""",
                   plan=RIVERS, layers=[*LAYERS, STREAMS])
        assert got == want, (first, got)


def a_picture_that_cannot_be_read_is_said_and_asked_for_again():
    got = node("""const gone = []; globalThis.URL.createObjectURL = () => 'blob:year'; globalThis.URL.revokeObjectURL = u => gone.push(u);
      ANSWERS['earth/frame.png'] = {}; await wake(); const img = el('nx-place-year');
      await press(pick('do')('play')); const playing = el('nx-place-play').textContent;
      img.onerror(); const was = [img.hidden, el('nx-place-yearsaid').textContent, el('nx-place-play').textContent, gone];
      await press(pick('year')('2025')); out([playing, was, [img.hidden, el('nx-place-yearsaid').textContent], asked('earth/frame.png')]);""")
    playing, was, now, times = got
    assert playing == "Stop", got
    assert was == [True, "The node did not send this year's picture. Press the year to ask again.", "Play", ["blob:year"]], was
    assert now == [False, ""] and times == 2, got


def the_year_before_is_put_away_while_another_is_on_its_way():
    got = node("""globalThis.URL.createObjectURL = () => 'blob:year'; ANSWERS['earth/frame.png'] = {}; await wake();
      const img = el('nx-place-year'), shown = img.hidden; let land; ANSWERS['earth/frame.png'] = () => new Promise(r => { land = r; });
      await press(pick('year')('2024')); const waiting = [img.hidden, el('nx-place-yearname').textContent];
      land({}); await settle(); const there = img.hidden; await press(pick('year')('2025'));
      out([shown, waiting, there, img.hidden]);""")
    assert got == [False, [True, "The satellite, 2024"], False, False], got


def a_newer_address_during_the_first_answer_is_the_one_that_opens():
    got = node("""const real = ANSWERS['place/kilometre'], land = []; ANSWERS['place/kilometre'] = () => new Promise(r => { land.push(() => r(real)); });
      await wake('#place/cell/1'); location.hash = '#place/cell/12'; await settle();
      const times = land.length; land.forEach(f => f()); await settle();
      out([times, el('nx-place-cell-1').focused || 0, el('nx-place-cell-12').focused || 0]);""")
    assert got[0] == 1 and not got[1] and got[2], got


def a_section_asked_for_during_the_first_answer_is_not_taken_back_to_the_cell():
    got = node("""const real = ANSWERS['place/kilometre'], land = []; ANSWERS['place/kilometre'] = () => new Promise(r => { land.push(() => r(real)); });
      await wake('#place/cell/12'); location.hash = '#place/years'; await settle(); land.forEach(f => f()); await settle();
      out([location.hash, el('nx-place-cell-12').focused || 0]);""")
    assert got == ["#place/years", 0], got


def a_newer_address_during_another_size_is_the_one_that_opens():
    got = node("""await wake(); const real = ANSWERS['place/kilometre'], land = []; ANSWERS['place/kilometre'] = () => new Promise(r => { land.push(() => r(real)); });
      location.hash = '#place/street/1'; await settle(); location.hash = '#place/street/12'; await settle();
      const times = land.length; land.forEach(f => f()); await settle();
      out([times, el('nx-place-cell-1').focused || 0, el('nx-place-cell-12').focused || 0]);""")
    assert got[0] == 1 and not got[1] and got[2], got


def the_ground_that_changed_is_told_without_yearly_rows_and_without_pictures():
    far = {"year_a": 2018, "year_b": 2025, "hectares_over_threshold": 91, "share_over_threshold": .29, "radius_m": 1000}
    page = node("ANSWERS.earth = %s; await wake(); out(html('years-in'));"
                % json.dumps({"imagery": {"sentinel": []}, "attribution": "made up", "changes": [far]}))
    told = plain_(page)
    assert "91 ha" in told and "between 2018 and 2025" in told and "made up" in told, told
    assert "No satellite pictures of the years are kept here yet." in told and "nx-pl-ybars" not in page, told
    assert "No satellite years are kept here yet." not in told and "since the year before" not in told, told


def a_link_that_answers_after_the_tab_was_left_changes_nothing():
    got = node("""await wake(); const real = ANSWERS['place/kilometre']; let send;
      ANSWERS['place/kilometre'] = () => new Promise(r => { send = () => r(real); });
      location.hash = '#place/street/1'; await settle(); const waiting = !!send;
      location.hash = '#now'; await settle(); send(); await settle();
      out([waiting, location.hash, el('nx-place-cell-1').focused || 0]);""")
    assert got[0] and got[1] == "#now" and not got[2], got


def the_kilometre_is_asked_for_with_the_key():
    got = node("await wake(); out(CALLS.filter(c => c[0].startsWith('place/kilometre')).map(c => ((c[1] || {}).headers || {}).authorization));")
    assert got and set(got) == {"Bearer t"}, got


def a_round_during_the_first_answer_waits_for_the_same_one():
    got = node("""const real = ANSWERS['place/kilometre'], land = []; ANSWERS['place/kilometre'] = () => new Promise(r => { land.push(() => r(real)); });
      await wake(); ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString()};
      await NX.load(); await settle(); const times = land.length; land.forEach(f => f()); await settle();
      const there = !el('nx-place-grid').hidden;
      ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString()};
      await NX.load(); await settle(); out([times, there, land.length]);""")
    assert got == [1, True, 2], got


def a_key_given_during_the_first_answer_asks_again_and_the_late_one_is_dropped():
    """The years a visitor asked for land after the key was typed: what the key brought stays, and the newer years with it."""
    got = node("""const real = ANSWERS.earth, land = []; ANSWERS.earth = () => new Promise(r => { land.push(r); });
      await wake(); const before = asked('place/kilometre'); STORE.planetai_act = 't'; await NX.load(); await settle();
      const times = [before, asked('place/kilometre'), land.length]; land[1](real); await settle();
      const shown = () => [!el('nx-place-grid').hidden, html('years-in').includes('2025')], there = shown();
      land[0](401); await settle(); out([times, there, shown(), land.length]);""", token=False)
    assert got == [[0, 1, 2], [True, True], [True, True], 2], got


def a_size_that_fails_says_nothing_of_the_other_one():
    got = node("""const real = ANSWERS['place/kilometre']; await wake('#place/cell/1'); let land;
      ANSWERS['place/kilometre'] = () => new Promise((_, no) => { land = no; });
      location.hash = '#place/street/12'; await settle(); location.hash = '#place/cell/1'; await settle();
      land(Object.assign(new Error('no'), {status: 503})); await settle(); const block = [el('nx-place-grid').hidden, el('nx-place-none').hidden];
      await press(pick('size')('street')); land(Object.assign(new Error('no'), {status: 503})); await settle();
      const street = [el('nx-place-grid').hidden, html('none')]; await press(pick('size')('small')); out([block, street, el('nx-place-grid').hidden]);""")
    block, street, back = got
    assert block == [False, True], block
    assert street[0] and "did not answer for the kilometre" in street[1], street
    assert back is False, back


def a_size_that_fails_leaves_the_way_back_to_the_one_that_is_held():
    got = node("""await wake(); ANSWERS['place/kilometre'] = 'down'; await press(pick('size')('street')); out(html('none'));""")
    assert 'data-size="small"' in got and 'data-size="street"' not in got, got


def a_size_refused_before_the_key_is_asked_again_when_it_is_pressed():
    got = node("""const real = ANSWERS['place/kilometre']; await wake(); ANSWERS['place/kilometre'] = 403; await press(pick('size')('street'));
      await press(pick('size')('small')); ANSWERS['place/kilometre'] = real; STORE.planetai_act = 't'; await NX.load(); await settle();
      await press(pick('size')('street')); out([el('nx-place-grid').hidden, el('nx-place-none').hidden]);""", token=False)
    assert got == [False, True], got


def an_older_round_that_lands_last_writes_nothing_over_the_newer_one():
    got = node("""const real = ANSWERS['place/kilometre/plan'], land = []; ANSWERS['place/kilometre/plan'] = () => new Promise(r => { land.push(r); });
      await wake(); ANSWERS['place/kilometre/plan'] = real;
      ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString()}; await NX.load(); await settle();
      const before = el('nx-place-meta').textContent; land[0](404); await settle();
      await press(pick('size')('small')); out([land.length, before, el('nx-place-meta').textContent]);""")
    assert got[0] == 1 and "own cell" in got[1] and got[2] == got[1], got


def a_refused_size_that_is_still_selected_is_asked_again_when_its_address_opens():
    """Its key is hidden with the drawing, so the address is what asks for it."""
    got = node("""const real = ANSWERS['place/kilometre']; await wake(); ANSWERS['place/kilometre'] = 404; location.hash = '#place/street'; await settle();
      const shut = el('nx-place-grid').hidden; ANSWERS['place/kilometre'] = real; const n = asked('place/kilometre');
      location.hash = '#place'; await settle(); location.hash = '#place/street'; await settle(); out([shut, asked('place/kilometre') - n, el('nx-place-grid').hidden]);""")
    assert got == [True, 1, False], got


UNLOCK = "el('nx-act').value = 'good'; el('nx-unlock').on.submit[0]({preventDefault() {}}); await settle();"
LANDS = "const real = ANSWERS['place/kilometre'], land = []; ANSWERS['place/kilometre'] = () => new Promise(yes => { land.push({yes: () => yes(real), no: status => yes(status)}); });"


def typing_the_key_brings_the_size_in_the_address_with_one_request_a_size():
    got = node("""const real = ANSWERS['place/kilometre']; ANSWERS['place/kilometre'] = o => (o.headers.authorization === 'Bearer good' ? real : 403);
      await wake('#place/street'); const shut = [el('nx-place-grid').hidden, asked('place/kilometre')], n = asked('place/kilometre');
      """ + UNLOCK + """ out([shut, asked('place/kilometre') - n, el('nx-place-grid').hidden, el('nx-place-none').hidden]);""", token=False)
    assert got[0] == [True, 0] and 1 <= got[1] <= 2 and got[2:] == [False, True], got


def a_refusal_of_an_old_key_is_asked_again_with_the_one_just_typed():
    """A screen with an old key: its refusals land after the right one was typed, and the kilometre still arrives."""
    got = node(LANDS + """await wake(); await press(pick('size')('street')); const old = land.length; """ + UNLOCK + """
      for (const l of land.slice(0, old)) l.no(401); await settle(); const again = land.length - old;
      for (const l of land.slice(old)) l.yes(); await settle(); await press(pick('n')(1)); await press(pick('n')(1), 0);
      out([old, again, !el('nx-place-grid').hidden, plain(html('hand')).includes('Cell 1'), el('nx-place-key').hidden]);""")
    assert got == [2, 2, True, True, True], got


def a_refusal_of_one_size_takes_the_drawing_of_the_other_down():
    got = node(LANDS + """await wake(); await press(pick('size')('street')); land[1].yes(); await settle(); const there = !el('nx-place-grid').hidden;
      land[0].no(403); await settle(); out([there, el('nx-place-grid').hidden, html('hand') + html('over'), el('nx-place-key').hidden, html('years-in').includes('2025')]);""")
    assert got == [True, True, "", False, True], got


def the_box_of_a_cell_shuts_empty_when_the_key_is_refused():
    got = node("""await wake(); await press(pick('n')(1), 0); let land;
      ANSWERS['place/kilometre/small/1/request'] = () => new Promise(r => { land = r; }); await press(pick('do')('use'));
      const open = el('nx-place-use').open; ANSWERS['place/kilometre'] = 403;
      ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString()};
      await NX.load(); await settle(); const shut = [el('nx-place-use').open, html('use')];
      el('nx-place-request').value = ''; land({text: 'curl CELL-AS-SENT'}); await settle(); out([open, shut, el('nx-place-request').value]);""")
    assert got == [True, [False, ""], ""], got


def an_answer_for_the_cell_before_does_not_land_in_the_box_of_the_next():
    got = node("""await wake(); await press(pick('n')(1), 0); let land;
      ANSWERS['place/kilometre/small/1/request'] = () => new Promise(r => { land = r; }); ANSWERS['place/kilometre/small/12/request'] = {text: 'twelve'};
      await press(pick('do')('use')); await key('Escape', null, true); await press(pick('n')(12), 0); await press(pick('do')('use'));
      land({text: 'one'}); await settle(); out(el('nx-place-request').value);""")
    assert got == "twelve", got


def a_cell_is_asked_for_with_the_radius_its_number_was_given_under():
    got = node("""await wake(); await press(pick('n')(1), 0); await press(pick('do')('use')); await press(pick('save')('svg')); await press(pick('save')('png'));
      out(CALLS.map(c => c[2]).filter(u => u.includes('kilometre/small/1')));""")
    assert len(got) == 3 and all("radius=1000" in u for u in got), got


def a_changed_radius_is_said_and_the_cells_are_asked_for_again():
    for asks in ("ANSWERS[one + '/request'] = 409; await press(pick('do')('use'));",
                 "await press(pick('do')('use')); ANSWERS[one + '.png'] = 409; await press(pick('save')('png'));"):
        got = node("""await wake(); await press(pick('n')(1), 0); const one = 'place/kilometre/small/1', n = asked('place/kilometre'), p = asked('place/kilometre/plan');
          ANSWERS['place/kilometre'] = {...ANSWERS['place/kilometre'], radius_m: 1500};
          """ + asks + """ const said = [el('nx-place-use').open, html('none'), el('nx-place-none').hidden, el('nx-place-grid').hidden, plain(html('hand')), location.hash];
          const times = [asked('place/kilometre') - n, asked('place/kilometre/plan') - p]; await press(pick('size')('street')); out([said, times, html('none')]);""")
        (open_, none, hidden, mods, hand, _), times, after = got
        assert not open_ and "radius" in none and not hidden and not mods and hand.startswith("Press any cell"), got
        assert times == [1, 1] and "radius" not in after, got


def cells_that_come_back_numbered_under_another_radius_take_the_one_in_hand_with_them():
    got = node("""await wake('#place/cell/12'); const held = [location.hash, plain(html('hand')).includes('Cell 12')];
      ANSWERS['place/kilometre'] = {...ANSWERS['place/kilometre'], radius_m: 1500};
      ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString()};
      await NX.load(); await settle(); out([held, plain(html('hand')).slice(0, 14), html('none').includes('radius')]);""")
    assert got == [["#place/cell/12", True], "Press any cell", True], got


def a_household_refusal_takes_the_other_size_off_the_page_too():
    got = node("""await wake(); await press(pick('size')('street')); ANSWERS['place/kilometre'] = 403;
      ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString()};
      await NX.load(); await settle(); const first = [el('nx-place-grid').hidden, html('over')], n = asked('place/kilometre');
      await press(pick('size')('small')); out([...first, el('nx-place-grid').hidden, asked('place/kilometre') - n]);""")
    assert got == [True, "", True, 0], got


def going_back_to_the_held_size_calls_off_the_cell_still_waited_for():
    got = node("""const real = ANSWERS['place/kilometre']; await wake(); let land;
      ANSWERS['place/kilometre'] = () => new Promise(r => { land = r; });
      location.hash = '#place/street/12'; await settle(); await press(pick('size')('small'));
      land(real); await settle(); out([plain(html('hand')), location.hash]);""")
    assert got[0].startswith("Press any cell") and "/12" not in got[1].replace("street/12", ""), got


def a_first_round_landing_last_under_the_same_key_state_writes_nothing():
    got = node("""const real = ANSWERS['place/kilometre/plan'], land = []; ANSWERS['place/kilometre/plan'] = () => new Promise(r => { land.push(r); });
      await wake(); ANSWERS['place/kilometre/plan'] = real; delete STORE.planetai_act; await NX.load(); await settle();
      STORE.planetai_act = 't'; await NX.load(); await settle(); const before = el('nx-place-meta').textContent;
      land[0](503); await settle(); await press(pick('size')('small')); out([before, el('nx-place-meta').textContent]);""")
    assert "own cell" in got[0] and got[1] == got[0], got


def a_year_pressed_twice_is_asked_for_once():
    got = node("""let made = 0; globalThis.URL.createObjectURL = () => 'blob:' + ++made; globalThis.URL.revokeObjectURL = () => {};
      ANSWERS['earth/frame.png'] = {}; await wake(); const n = asked('earth/frame.png'), was = made, land = [];
      ANSWERS['earth/frame.png'] = () => new Promise(r => { land.push(r); });
      await press(pick('year')('2024')); await press(pick('year')('2024')); const times = asked('earth/frame.png') - n;
      land.forEach(f => f({})); await settle(); out([times, made - was, el('nx-place-year').hidden]);""")
    assert got == [1, 1, False], got


def an_answer_under_the_old_radius_does_not_come_back_over_the_new_one():
    """Both sizes are on their way when the radius changes, and the one numbered under the old radius lands last."""
    got = node("""const real = ANSWERS['place/kilometre']; await wake(); let land;
      ANSWERS['place/kilometre'] = () => new Promise(r => { land = land || r; });
      ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(ANSWERS.layers.as_of) + 36e5).toISOString()}; NX.load(); await settle();
      ANSWERS['place/kilometre'] = {...real, radius_m: 1500}; await press(pick('size')('street')); await press(pick('n')(1), 0);
      const n = CALLS.length; land(real); await settle(); const hand = plain(html('hand')).slice(0, 14);
      await press(pick('do')('use')); out([hand, CALLS.slice(n).map(c => c[2]).filter(u => u.includes('/request'))]);""")
    assert got[0] != "Press any cell" and len(got[1]) == 1 and "radius=1500" in got[1][0], got


def cells_the_node_calls_old_do_not_stay_when_the_new_ones_do_not_come():
    got = node("""await wake(); await press(pick('size')('street')); await press(pick('size')('small')); await press(pick('n')(1), 0);
      ANSWERS['place/kilometre/small/1/request'] = 409; ANSWERS['place/kilometre'] = 503;
      await press(pick('do')('use')); const n = asked('place/kilometre'), hidden = el('nx-place-grid').hidden;
      await press(pick('size')('street')); out([hidden, el('nx-place-grid').hidden, asked('place/kilometre') - n]);""")
    assert got == [True, True, 1], got


def a_picture_whose_edge_did_not_come_is_asked_for_again():
    """The picture runs over every cell the node holds. With no drawing to say where they run, it is not put in the node's own cell."""
    other = "for (const l of ANSWERS.layers.layers) if (l.drawing.shape !== 'picture') ANSWERS['frame/' + l.drawing.shape] = %s;"
    for answer, want in (("503", 1), ("404", 0)):
        got = node("globalThis.createImageBitmap = async () => 'sat'; ANSWERS['frame/picture'] = {}; " + other % answer + """
          await wake(); await press(pick('lay')('heat')); const n = asked('frame/picture');
          await press(pick('lay')('plan')); await press(pick('lay')('heat')); out(asked('frame/picture') - n);""")
        assert got == want, (answer, got)


def a_picture_waits_for_a_drawing_already_on_its_way():
    outline = [square(0, 0, 200), square(400, 100, 200)]
    got = node("""const said = []; let land;
      globalThis.Path2D = class { constructor() { this.at = []; } moveTo(x, y) { this.at.push([x, y]); } lineTo(x, y) { this.at.push([x, y]); } closePath() {} };
      globalThis.getComputedStyle = () => ({getPropertyValue: () => '#000'}); globalThis.createImageBitmap = async () => 'sat';
      const pen = new Proxy({}, {get: (_, k) => (...a) => { if (k === 'drawImage') said.push(a); }, set: () => true});
      el('nx-place-cv').getContext = () => pen;
      ANSWERS['frame/picture'] = {}; ANSWERS['frame/streams'] = () => new Promise(r => { land = r; });
      await wake(); await press(pick('lay')('drainage')); await press(pick('lay')('heat')); const early = said.length;
      land({shape: 'streams', half: 600, outline: %s, polygons: [], lines: []}); await settle(); out([early, said.pop()]);""" % json.dumps(outline),
               plan=RIVERS, layers=[*LAYERS, STREAMS])
    assert got == [0, ["sat", -200, -300, 800, 500]], got


def the_box_stands_beside_the_wait_for_the_kilometre():
    got = node("""const kept = ANSWERS['place/kilometre']; let land; ANSWERS['place/kilometre'] = () => new Promise(r => { land = r; });
      await wake(); const a = el('nx-place-none').innerHTML; land(kept); await settle(); out([a, el('nx-place-none').innerHTML]);""")
    assert "working out" in got[0] and '<nx-pile data-v="box">' in got[0] and "nx-pile" not in got[1], got


def a_layer_asked_on_its_own_has_the_small_pile_until_it_is_in():
    got = node("""let land; ANSWERS['frame/green'] = () => new Promise(r => { land = r; }); await wake();
      const a = html('legend'); await press(pick('lay')('green')); const b = html('legend');
      land({ shapes: [] }); await settle(); const c = html('legend');
      ANSWERS['frame/picture'] = 'down'; await press(pick('lay')('heat')); await settle();
      out([a, b, c, html('legend')]);""", plan=PLAN | {"green": None})
    assert "nx-pile" not in got[0] and '<nx-pile data-v="one" data-layer="green">' in got[1] and "Asking the node for this layer." in got[1], got[1]
    assert "nx-pile" not in got[2] and "nx-pile" not in got[3], got[2:]


CLOSED = ("place/kilometre", "place/gaps", "place/cells", "place/maps", "frame/")


def each_reader_starts_with_what_they_came_for():
    home = node("await wake(); out([order(), plain(html('nav'))]);")
    admin = node("community(); await wake(); out([order(), plain(html('nav'))]);")
    visitor = node("community(); await wake(); out([order(), plain(html('nav'))]);", token=False)
    assert home[0] == ["years", "cells", "satellite", "gaps", "names"], home
    assert admin[0] == ["satellite", "gaps", "cells", "years", "names"], admin
    assert visitor[0] == ["reading", "years", "gaps"], visitor
    assert home[1].startswith("Years") and admin[1].startswith("Satellite") and visitor[1].startswith("Reading"), (home, admin, visitor)


def the_numbers_follow_the_order():
    got = node("await wake(); out(['years', 'cells', 'satellite', 'gaps', 'names'].map(x => el(`nx-place-${x}-ix`).textContent));")
    assert got == [f"// MOD-0{n}" for n in range(1, 6)], got


def a_visitor_asks_for_nothing_that_is_closed_to_them():
    for first in ("", "community();"):
        calls = node(first + "await wake(); await NX.load(); await settle(); location.hash = '#place/street/1'; await settle(); out(CALLS.map(c => c[0]));", token=False)
        assert not [c for c in calls if c.startswith(CLOSED)], calls
        assert ("place/reading" in calls) is bool(first), (first, calls)
        assert "earth" in calls


def a_visitor_reads_the_place_and_what_is_not_known_without_commands():
    read, gaps, shown = node("""community(); await wake(); out([html('reading-in'), html('gaps-in'),
      ['reading', 'years', 'gaps', 'cells', 'satellite', 'names'].map(x => !el('nx-place-' + x).hidden)]);""", token=False)
    assert "The ground" in read and "Most of it is open." in read, read
    assert "&lt;b&gt;crosses" in read and "<b>crosses" not in read, read
    assert "How hot the roofs get" in gaps and "planetai run" not in gaps and "30 days" not in gaps, gaps
    assert shown == [True, True, True, False, False, False], shown


def what_a_model_wrote_is_read_in_place_of_the_lines():
    got = node("""community(); Object.assign(ANSWERS['place/reading'], {written: {sections: {ground: 'The land is <i>open</i> and dry.'}}, by: {model: 'm-9', where: 'here'}});
      await wake(); out(html('reading-in'));""", token=False)
    assert "The land is &lt;i&gt;open&lt;/i&gt; and dry." in got and "Most of it is open." not in got, got
    assert "m-9" in got and "crosses" in got, got


def a_section_with_nothing_in_it_is_left_out_of_the_reading():
    """A heading with no words under it reads as a fault, and two credits side by side read as one."""
    got = node("""community(); ANSWERS['place/reading'] = {rules: {sections: [{id: 'a', heading: 'The land', lines: ['Dry.']}, {id: 'b', heading: 'The street', lines: []}], blind: []}, credits: ['One credit', 'Another']};
      await wake(); const t = html('reading-in'); out([t.includes('The land'), t.includes('The street'), plain(t).includes('One credit · Another')]);""", token=False)
    assert got == [True, False, True], got


def a_visitor_of_a_house_gets_its_years():
    got = node("""ANSWERS['place/reading'] = 403; await wake();
      out([['reading', 'years', 'gaps', 'cells', 'satellite', 'names'].map(x => !el('nx-place-' + x).hidden), html('find'), el('nx-place-key').textContent]);""", token=False)
    assert got[0] == [False, True, False, False, False, False], got
    assert "40 hectares" in got[1] and "key" in got[2], got


def one_part_alone_needs_no_key_to_jump_to_it():
    got = node("ANSWERS['place/reading'] = 403; await wake(); out(html('nav'));", token=False)
    assert got == "", got


def whoever_holds_the_key_sees_what_would_fill_each_gap():
    for first in ("", "community();"):
        got = node(first + "await wake(); out(html('gaps-in'));")
        assert "How hot the roofs get" in got and "planetai run heat fetch" in got and "The air outside" in got, got


def the_finding_says_what_changed_this_year():
    want = "40 hectares of ground changed here between 2024 and 2025, 12.7 % of it."
    assert want in plain_(node("await wake(); out(html('find'));"))
    assert want in plain_(node("community(); await wake(); out(html('find'));", token=False))
    assert "79 of every hundred buildings" in plain_(node("community(); await wake(); out(html('find'));"))


def a_place_without_years_says_so_at_the_top():
    got = node("ANSWERS.earth = {years: [], frames: []}; await wake(); out(html('find'));")
    assert "No satellite years" in plain_(got), got


def the_years_are_read_while_the_kilometre_is_still_out():
    got = node("""let land; const real = ANSWERS['place/kilometre']; ANSWERS['place/kilometre'] = () => new Promise(r => { land = () => r(real); });
      await wake(); const a = [html('years-in').includes('2025'), html('find'), html('compare-in'), html('none')]; land(); await settle();
      out([a, html('compare-in'), el('nx-place-none').hidden, el('nx-place-grid').hidden]);""")
    first, late, none, grid = got
    assert first[0] and "40 hectares" in first[1], first
    assert "nx-pile" in first[2] and "nx-pile" in first[3], first
    assert "nx-pile" not in late and none and not grid, got


def the_kilometre_is_drawn_while_the_years_are_still_out():
    got = node("""let land; const real = ANSWERS.earth; ANSWERS.earth = () => new Promise(r => { land = () => r(real); });
      await wake(); const a = [el('nx-place-grid').hidden, html('over').includes('data-n'), html('years-in')]; land(); await settle(); out([a, html('years-in')]);""")
    assert got[0][0] is False and got[0][1] and "nx-pile" in got[0][2] and "2025" in got[1], got


def every_reader_is_sent_on_to_their_own_next_question():
    said = [plain_(node(a + "await wake(); out(html('foot'));", token=t)) for a, t in (("", True), ("community();", True), ("community();", False))]
    assert "What did it do to the house?" in said[0] and "Is it good enough?" in said[1] and "Use this data" in said[2], said


def what_the_key_brought_leaves_with_it():
    got = node("""await wake(); await press(pick('n')(1)); const was = [html('over').length > 0, html('compare-in').length > 0, html('names-in').length > 0];
      for (const p of ['place/kilometre', 'place/kilometre/plan', 'place/gaps', 'place/reading']) ANSWERS[p] = 403;
      delete STORE.planetai_act; await NX.load(); await settle(); await NX.load(); await settle();
      out([was, ['over', 'hand', 'compare-in', 'names-in', 'gaps-in', 'reading-in', 'lays', 'tally'].map(html), html('years-in').includes('2025'), order()]);""")
    assert got[0] == [True, True, True], got
    assert not any(got[1]), got[1]
    assert got[2] and got[3] == ["reading", "years", "gaps"], got


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if callable(test) and not name.startswith("_") and name not in ("square", "cell", "node", "plain_", "named", "legend_"):
            test()
            print("ok", name)
