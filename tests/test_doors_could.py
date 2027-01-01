#!/usr/bin/env python3
"""Set up's Suggestions: every layer's sentences with the pack's name, which ones nobody has read, and the keeper's four
changes (other words, one more, one off, the list read), each sent to the node's own route. No reader's name is asked."""
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STATIC = ROOT / "app" / "static"
STUB = (ROOT / "tests" / "nx_stub.js").read_text()


def s(sid, en, read=None, off=False, own=False, changed=False, when=()):
    return {"id": sid, "say": {"en": en, "id": "dalam " + en}, "when": list(when), "own": own, "changed": changed,
            "off": off, "read": read, "hash": "h-" + sid}


COULD = {"layers": [
    {"key": "air", "name": {"en": "Air", "id": "Udara"}, "pack": "pack-a",
     "sentences": [s("over", "Close the windows <b>now</b>.", when=[{"of": "figure", "is": ">", "than": 15}]),
                   s("calm", "Open the windows.", read="2026-12-20", changed=True),
                   s("gone", "Never shown.", off=True), s("own-1", "Water the yard.", own=True)]},
    {"key": "coast", "name": {"en": "Coast", "id": "Pantai"}, "pack": "pack-b", "sentences": []},
    {"key": "soil", "name": {"en": "Soil", "id": "Tanah"}, "pack": None, "sentences": []}],
    "ideas": [{"id": "idea-1", "layer": "air", "title": {"en": "Keep a sensor", "id": "x"}, "why": {"en": "Nobody measures there.", "id": "x"},
               "first_step": {"en": "Ask one family.", "id": "x"}, "read": None, "hash": "h-idea"}]}
ANSWERS = {"health": {"node": "Test node", "tz": "UTC", "kind": "home", "version": "0.0", "release": {}},
           "settings": {"unlocked": True, "runtime": [], "bootstrap": []},
           "packs/all": {"packs": [{"id": "pack-a", "name": "Clean air", "installed": True}], "list": {"read": True}},
           "could": COULD, "could/read": {"read": 3}, "could/air/over": {"ok": True}, "could/air/calm": {"ok": True},
           "could/air/gone": {"ok": True}, "could/air/own-1": {"ok": True}, "could/air/own-2": {"ok": True}, "could/coast/own-1": {"ok": True}}


def node(steps, answers=None):
    prog = STUB + """
const out = v => console.log(JSON.stringify(v));
const SUB = {};
globalThis.NodeFilter = { SHOW_ELEMENT: 1, SHOW_TEXT: 4 }; globalThis.Node = { TEXT_NODE: 3, ELEMENT_NODE: 1 };
globalThis.MutationObserver = class { observe() {} };
document.createTreeWalker = () => ({ nextNode: () => null }); document.body = document.body || { nodeType: 0, dataset: {} };
const q = document.querySelector;
document.querySelector = x => (/^#setupv2 (#[\\w-]+|\\.spane)$/.test(x) ? (SUB[x] = SUB[x] || new El()) : q(x));
globalThis.history = { replaceState() {} }; globalThis.confirm = () => true;
location.search = '?layout=setup';
STORE.planetai_admin = 'made-up-token';
ANSWERS = """ + json.dumps(answers or ANSWERS) + """;
use('next-bar.js', 'setup-core.js', 'doors-setup.js');
const settle = () => new Promise(r => setTimeout(r, 30));
const pane = () => (SUB['#setupv2 .spane'] || {}).innerHTML || '';
const type = (id, v) => { document.querySelector('#setupv2 #' + id).value = v; };
const press = (act, layer, sid) => sCouldDo({ dataset: { couldDo: act, layer, sid } });
const writes = () => CALLS.filter(c => c[1].method && c[1].method !== 'GET').map(c => [c[1].method, c[0], c[1].body ? JSON.parse(c[1].body) : null, c[1].headers.authorization]);
(async () => { await fire('DOMContentLoaded'); await settle(); SETUP.group = 'could'; setupDraw(); await settle(); CALLS.length = 0;
""" + steps + """
process.stdout.write('', () => process.exit(0)); })().catch(e => { console.error(e); process.exit(1); });"""
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_it_is_a_section_of_set_up():
    menu = node("out(ELS.setupv2.innerHTML);")
    assert 'data-s="could"' in menu and "<span>Suggestions</span>" in menu, menu


def test_each_layer_s_sentences_with_the_pack_s_name():
    html = node("out(pane());")
    for words in ("Air", "Coast", "Clean air", "pack-b", "Open the windows.", "dalam Open the windows.", "Water the yard.",
                  "Never shown.", "Keep a sensor", "Ask one family.", "Nobody measures there."):
        assert words in html, words
    assert "From the node itself" in html, "a layer no pack declares says so"
    assert "&lt;b&gt;now&lt;/b&gt;" in html and "<b>now</b>" not in html, "a sentence is text"


def test_it_marks_what_nobody_has_read_and_says_to_read_it_all_first():
    html = node("out(pane());")
    assert html.count(">not read<") == 3, html.count(">not read<")      # over, own-1 and the idea; one that is off is not counted
    assert "read 2026-12-20" in html and "3 not read" in html, html
    assert "Somebody who lives here should read all of them" in html, html
    assert 'type="text"' not in html and "your name" not in html.lower(), "no reader's name is asked"


def test_the_keeper_changes_one():
    got = node("""type('could-air-calm-en', 'Open both doors.'); type('could-air-calm-id', 'Buka pintu.'); await press('save', 'air', 'calm'); out(writes());""")
    assert got == [["PUT", "could/air/calm", {"say": {"en": "Open both doors.", "id": "Buka pintu."}}, "Bearer made-up-token"]], got


ADD = """globalThis.fetch = async (u, o = {}) => { const p = String(u).split('?')[0].replace(/^[/]+/, ''); CALLS.push([p, o]);
  if (o.method && o.method !== 'GET') { if (typeof HELD !== 'undefined' && HELD) await HELD; if (globalThis.LOST) { LOST = false; throw new Error('lost'); } }
  return { ok: true, status: 200, json: async () => ANSWERS[p] || { ok: true } }; };
"""


def test_the_keeper_adds_one_under_a_name_nobody_else_has():
    got = node(ADD + """type('could-coast-new-en', 'Look at the tide.'); type('could-coast-new-id', 'Lihat pasang.'); await press('add', 'coast', 'new');
type('could-air-new-en', 'Hang a cloth.'); type('could-air-new-id', 'Jemur kain.'); await press('add', 'air', 'new');
await press('add', 'air', 'new'); out(writes().map(w => [w[1], w[2].say.en]));""")
    assert [w[1] for w in got] == ["Look at the tide.", "Hang a cloth.", "Hang a cloth."], got
    assert all(re.fullmatch(r"could/(coast|air)/own-[0-9a-f]{8}", w[0]) for w in got), got
    assert len({w[0] for w in got}) == 3, got


def test_adding_again_after_a_lost_answer_writes_the_same_sentence():
    got = node(ADD + """globalThis.LOST = true; type('could-air-new-en', 'Hang a cloth.'); type('could-air-new-id', 'Jemur kain.');
await press('add', 'air', 'new'); await press('add', 'air', 'new'); await press('add', 'air', 'new'); out(writes().map(w => w[1]));""")
    assert got[0] == got[1] and got[2] != got[1], got


def test_a_second_press_waits_for_the_first():
    got = node(ADD + """let go; globalThis.HELD = new Promise(r => { go = r; }); type('could-air-new-en', 'Hang a cloth.'); type('could-air-new-id', 'Jemur kain.');
const one = press('add', 'air', 'new'), two = press('add', 'air', 'new'); go(); await one; await two; out(writes().length);""")
    assert got == 1, got


def test_words_typed_while_one_is_added_become_another_sentence():
    got = node(ADD + """let go; globalThis.HELD = new Promise(r => { go = r; }); type('could-air-new-en', 'Hang a cloth.'); type('could-air-new-id', 'Jemur kain.');
const one = press('add', 'air', 'new'); type('could-air-new-en', 'Open both doors.'); COULD_DRAFT['could-air-new-en'] = 'Open both doors.'; go(); await one;
const kept = [COULD_DRAFT['could-air-new-en'], pane().includes('Open both doors.')];
await press('add', 'air', 'new'); out({ kept, sent: writes().map(w => [w[1], w[2].say.en]) });""")
    assert got["kept"] == ["Open both doors.", True], got
    sent = got["sent"]
    assert [w[1] for w in sent] == ["Hang a cloth.", "Open both doors."] and sent[0][0] != sent[1][0], got


def test_words_typed_while_a_save_is_on_its_way_stay():
    got = node(ADD + """let go; globalThis.HELD = new Promise(r => { go = r; });
for (const [l, v] of [['en', 'Open both.'], ['id', 'Buka.']]) { type('could-air-calm-' + l, v); COULD_DRAFT['could-air-calm-' + l] = v; }
const one = press('save', 'air', 'calm'); COULD_DRAFT['could-air-calm-en'] = 'Open both doors.'; go(); await one; out(COULD_DRAFT);""")
    assert got == {"could-air-calm-en": "Open both doors."}, got


def test_words_not_saved_yet_are_not_marked_as_read():
    got = node(ADD + """COULD_DRAFT['could-air-over-en'] = 'Something else.'; await press('read');
const first = [writes().length, document.querySelector('#setupv2 #could-say--').textContent, pane().includes('data-could-do="drop" data-layer="air" data-sid="over"')];
await press('drop', 'air', 'over'); const kept = { ...COULD_DRAFT }; await press('read'); out([first, kept, writes().map(w => w[1]), pane().includes('data-could-do="drop"')]);""")
    assert got[0][0] == 0 and "not saved" in got[0][1] and got[0][2], got
    assert got[1:] == [{}, ["could/read"], False], got


def test_the_keeper_switches_one_off_and_on_and_takes_a_change_back():
    got = node("""for (const [a, sid] of [['off', 'over'], ['on', 'gone'], ['restore', 'calm'], ['remove', 'own-1']]) await press(a, 'air', sid);
out(writes().map(w => [w[0], w[1], w[2]]));""")
    assert got == [["PUT", "could/air/over", {"off": True}], ["PUT", "could/air/gone", {"off": False}],
                   ["DELETE", "could/air/calm", None], ["DELETE", "could/air/own-1", None]], got


def test_the_list_is_marked_as_read_with_what_was_shown():
    got = node("await press('read'); out(writes().map(w => [w[1], w[2]]));")
    assert got == [["could/read", {"seen": {"air/over": "h-over", "air/own-1": "h-own-1", "ideas/idea-1": "h-idea"}}]], got


def test_a_refusal_is_said_in_the_node_s_words():
    a = dict(ANSWERS, **{"could/air/calm": 409})
    got = node("""ANSWERS.detail = 'out/could.yml could not be read'; type('could-air-calm-en', 'x'); type('could-air-calm-id', 'y');
await press('save', 'air', 'calm'); out(document.querySelector('#setupv2 #could-say-air-calm').textContent);""", a)
    assert "out/could.yml could not be read" in got, got


def test_the_buttons_and_fields_it_listens_to_are_drawn():
    html = node("out(pane());")
    for act in ("save", "off", "on", "restore", "remove", "add", "read"):
        assert f'data-could-do="{act}"' in html, act
    src = (STATIC / "doors-setup.js").read_text()
    assert "[data-could-do]" in src and "[data-could-draft]" in src


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name)
