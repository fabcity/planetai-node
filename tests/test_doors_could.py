#!/usr/bin/env python3
"""Set up's Suggestions: every layer's sentences with the pack's name, which ones nobody has read, and the keeper's four
changes (other words, one more, one off, the list read), each sent to the node's own route. No reader's name is asked."""
import json
import os
import pathlib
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
use('setup-core.js', 'doors-setup.js');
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


def test_the_keeper_adds_one_under_the_next_free_name():
    got = node("""type('could-coast-new-en', 'Look at the tide.'); type('could-coast-new-id', 'Lihat pasang.'); await press('add', 'coast', 'new');
type('could-air-new-en', 'Hang a cloth.'); type('could-air-new-id', 'Jemur kain.'); await press('add', 'air', 'new'); out(writes().map(w => [w[1], w[2].say.en]));""")
    assert got == [["could/coast/own-1", "Look at the tide."], ["could/air/own-2", "Hang a cloth."]], got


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
