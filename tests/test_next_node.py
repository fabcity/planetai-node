"""The Node tab (app/static/next-node.js): what the node says about itself, drawn.

Run with node against a stand-in for the page. Every answer here is made up.
"""
import re
import json
import os
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

SETUP = """
const plain = s => s.replace(/<[^>]*>/g, ' ').replace(/&#39;/g, "'").replace(/\\s+/g, ' ').trim();
const HEALTH = {node:'Test node', ok:true, stale:false, locale:'en', tz:'Asia/Makassar', version:'9.9.9', kind:'home',
  last_poll:'2026-11-03T06:00:00Z', uptime_s:7200, polls:12, ingested:340, errors:0, release:{newer:false}, parent:null,
  reticulum:{peers:[{}, {}], address:'aaaabbbbccccdddd', announcing:true}, mesh:{gateway:'!abcd1234'}};
const SOURCES = {ok:true, missing:[], kept:{hours:24, readings:18658}, sources:[
  {id:'a', name:'Sensors in <b>here</b>', state:'ok', age:'2 min ago', detail:'3 sensors heard', why:'What is around you.'}]};
const row = (key, value, set = true) => ({key, value, set, choices:null});
let SHARE = 'open', UNLOCKED = true;
const settings = () => ({unlocked:UNLOCKED, runtime:[row('SHARE_LEVEL', SHARE), row('RETICULUM_PRESENCE', '1'), row('HA_DISCOVERY', '0'),
  row('MESH_ALERTS', '0'), row('TELEGRAM_CHAT_IDS', '•••• set')], bootstrap:[row('EXPORT_ENABLED', '1')]});
const PACKS = {packs:[{id:'one', name:'One <b>pack</b>', installed:true, on:true, loaded:true, why:null, shows:[{door:'data', at:'#data/one'}],
  says:{en:'It shows on Data.'}}, {id:'two', name:'Two', installed:true, on:false, loaded:false, why:'switched off', shows:[],
  says:{en:'It is switched off on this node.'}}]};
const INDEX = {chosen:'', place:null, read:{at:null, ok:false}, score:null, indicators:[], links:null};
Object.assign(ANSWERS, {health: HEALTH, layers: {layers: [], as_of:'2026-11-03T06:10:00Z'}, issues: {issues: []}, alerts: [], actions: [],
  'health/sources': SOURCES, settings: opt => (opt.method === 'PUT' ? {changed:[]} : settings()),
  sensors: [{sensor_id:'s1', name:'Porch <b>', indoor:false, local:true, kind:'sensor'}], trust: [{sensor_id:'s1', coverage_7d:50, frozen_channels:0}],
  stats: [{sensor_id:'s1', metric:'m', last_ts:'2026-11-03T05:58:00Z'}], 'packs/all': PACKS, 'index/place': INDEX,
  presence: {enabled:true, side_km:0.5, km2:0.7}, nodes: {nodes:[{name:'Elsewhere'}]}, reach: [], earth: {years:[], imagery:{credit:[]}}, exports: [],
  household: {people:{older:true, lungs:false}, choices:{older:'someone over 65', lungs:'someone with a lung condition'}},
  things: {things:[{name:'Drill', count:1, condition:'works', used:'never'}]}, children: [{name:'Garden node', last_seen:'2026-11-03T05:00:00Z'}]});
const html = id => document.getElementById(id).innerHTML;
const text = id => plain(html(id));
const press = (attr, value) => { const el = {dataset: {[attr]: value}, classList:{toggle(){}, remove(){}}, closest:()=>null, setAttribute(){}};
  const name = 'data-' + attr.replace(/[A-Z]/g, c => '-' + c.toLowerCase());
  return Promise.all((document.getElementById('nx-node').on.click || []).map(f => f({target: {closest: s => (s.includes(name) ? el : null)}, preventDefault() {}}))); };
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(r => setTimeout(r, 0)); };
const wake = async (token = true) => { if (token) STORE.planetai_admin = 't'; fire('DOMContentLoaded'); await settle(); location.hash = '#node'; await settle(); };
const out = v => console.log(JSON.stringify(v));
const PARTS = ['nx-node-h', 'nx-node-lead', 'nx-node-flow', 'nx-node-read', 'nx-node-sensors', 'nx-node-packs', 'nx-node-pack', 'nx-node-index', 'nx-node-reach', 'nx-node-around', 'nx-node-home', 'nx-node-take', 'nx-node-run', 'nx-node-limits'];
const all = () => PARTS.map(id => html(id) + ' ' + document.getElementById(id).textContent).join(' ');
"""


def node(steps):
    prog = (STUB + "\n(async () => {" + SETUP + "use('next-core.js', 'next-pile.js', 'next-stack.js', 'next-node.js');" + steps
            + "})().catch(e => { console.error(e); process.exit(1); });")
    ran = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert ran.returncode == 0, ran.stderr[-1500:]
    return json.loads(ran.stdout.strip().splitlines()[-1])


def every_part_is_drawn():
    got = node("await wake(); out([document.getElementById('nx-node-h').textContent, all()]);")
    assert got[0] == "Working.", got[0]
    for want in ("18,658", "Test node", "Porch &lt;b&gt;", "One &lt;b&gt;pack&lt;/b&gt;", "Sensors in &lt;b&gt;here"):
        assert want in got[1], want
    assert "<b>here" not in got[1] and "Porch <b>" not in got[1] and "<b>pack" not in got[1]
    assert node("ANSWERS.health = {...HEALTH, stale:true}; await wake(); out(document.getElementById('nx-node-h').textContent);") == "It needs a look."


def a_way_out_is_open_only_when_the_node_would_send():
    """The node sends on "1" alone, and a value it hides from this screen says nothing about the switch."""
    set_ = """const all_ = settings(); const put_ = (k, v) => { all_.runtime.find(r => r.key === k).value = v; };
      const gate = id => html('nx-node-flow').split('data-gate="').find(g => g.startsWith(id)).split('"')[2];
      ANSWERS.settings = () => all_;"""
    assert node(set_ + "put_('RETICULUM_PRESENCE', 'false'); put_('HA_DISCOVERY', 'yes'); put_('MESH_ALERTS', '1'); await wake();"
                + "out(['radio', 'ha', 'mesh'].map(gate));") == ["shut", "unset", "open"]
    assert node(set_ + "put_('RETICULUM_PRESENCE', ' 1 '); await wake(); out(gate('radio'));") == "shut"
    hidden = node(set_ + "SHARE = 'off'; put_('SHARE_LEVEL', 'off'); for (const k of ['RETICULUM_PRESENCE', 'HA_DISCOVERY', 'MESH_ALERTS'])"
                  + " put_(k, '•••• set'); all_.unlocked = false; await wake(false); out(['radio', 'ha', 'mesh'].map(gate));")
    assert hidden == ["unknown"] * 3, hidden


def raw_readings_are_said_to_leave_when_they_do():
    """With Home Assistant on, each sensor's latest value goes to the broker, so the page may not say it never leaves."""
    ask = "await wake(); const flow_ = text('nx-node-flow'); await press('nodeStays', '1'); out([flow_, text('nx-node-read'), text('nx-node-limits')]);"
    shut = node(ask)
    assert "never leave" in shut[0] and "Home Assistant" not in shut[2], shut
    on = node("const all_ = settings(); all_.runtime.find(r => r.key === 'HA_DISCOVERY').value = '1'; ANSWERS.settings = () => all_;" + ask)
    assert "Raw readings never leave" not in on[0], on[0]
    assert all("Home Assistant" in part for part in on) and "Raw readings stay on this machine." not in on[1] + on[2], on
    said = node("await wake(); await press('nodeGate', 'ha'); out(text('nx-node-read'));")
    assert "latest value" in said and "keeps" in said, said


def share_unknown_shuts_every_gate():
    got = node("ANSWERS.settings = 'down'; await wake(); out(text('nx-node-flow'));")
    assert "Not known" in got, got
    assert " Open " not in f" {got} " and "Pause" not in got, got


def pause_shows_what_the_node_answered():
    held = node("""await wake(); await press('nodePause', 'SHARE_LEVEL'); await settle();
      const put = CALLS.find(c => c[0] === 'settings' && c[1].method === 'PUT'); out([put[1].body, text('nx-node-flow'), text('nx-node-read')]);""")
    assert json.loads(held[0]) == {"SHARE_LEVEL": "off"}
    assert "This page on your network Open" in held[1] and "still open" in held[2], held
    shut = node("""ANSWERS.settings = opt => { if (opt.method === 'PUT') { SHARE = 'off'; return {changed:['SHARE_LEVEL']}; } return settings(); };
      await wake(); await press('nodePause', 'SHARE_LEVEL'); await settle(); out([text('nx-node-flow'), text('nx-node-read')]);""")
    assert "This page on your network Shut" in shut[0] and "Resume" in shut[0], shut
    refused = node("""ANSWERS.body = {detail:'that <b> was refused'}; ANSWERS.settings = opt => (opt.method === 'PUT' ? 400 : settings());
      await wake(); await press('nodePause', 'SHARE_LEVEL'); await settle(); out([html('nx-node-flow'), html('nx-node-read')]);""")
    assert "that &lt;b&gt; was refused" in refused[1], refused[1]
    locked = node("UNLOCKED = false; await wake(); out(text('nx-node-flow'));")
    assert "Pause" not in locked


def nothing_to_stop_when_nothing_moves():
    """With less motion asked for the drawing is still already, so there is no key that says it moves."""
    for less, keys in ((False, 1), (True, 0)):
        got = node("globalThis.matchMedia = q => ({matches: %s && q.includes('reduced-motion'), addEventListener() {}}); await wake();"
                   " out(html('nx-node-flow').split('data-node-motion').length - 1);" % str(less).lower())
        assert got == keys, f"less motion {less}: {got} keys to stop the drawing"


def a_sensor_half_heard():
    got = node("await wake(); out(text('nx-node-sensors'));")
    assert "50 % of the week" in got, got
    none = node("ANSWERS.trust = []; await wake(); out(text('nx-node-sensors'));")
    assert "hours not counted" in none and "%" not in none, none


def the_index_in_three_states():
    no = node("await wake(); out(text('nx-node-index'));")
    assert "No place is chosen" in no, no
    never = node("""ANSWERS['index/place'] = {...INDEX, chosen:'x', place:{name:'Somewhere'}}; await wake(); out(text('nx-node-index'));""")
    assert "Somewhere" in never and "has not been read yet" in never, never
    failed = node("""ANSWERS['index/place'] = {chosen:'x', place:{name:'Somewhere'}, read:{at:'2026-11-01T04:00:00Z', ok:false},
      score:{status_label:'Partial', fci:0.454, cells_measured:1, cells_total:20}, indicators:[{label:'Waste <b>', unit:'kg', source:'S', latest:{year:2022, value:91.3}}], links:null};
      await wake(); out([text('nx-node-index'), html('nx-node-index')]);""")
    assert "last read failed" in failed[0] and "Sun 1 Nov" in failed[0] and "91.3" in failed[0] and "0.454" in failed[0], failed
    assert "Waste <b>" not in failed[1]


def what_can_be_taken():
    got = node("""await wake(); const rows = html('nx-node-take').split('class="nx-nd-row').slice(1); out(rows.map(r => [plain(r), /data-node-copy|download/.test(r)]));""")
    assert len(got) >= 3 and all(acts for _, acts in got), got
    private = [words for words, _ in got if "household's key" in words]
    assert len(private) == 2, got
    copied = node("await wake(); await press('nodeCopy', 'area'); await settle(); out(text('nx-node-take'));")
    assert "/area" in copied and "Bearer" in copied and "'t'" not in copied and "Bearer t" not in copied
    saved = node("ANSWERS.exports = [{node:'n', name:'2026-11-02.json', bytes:10}]; await wake(); out(html('nx-node-take'));")
    assert 'href="/exports/n/2026-11-02.json"' in saved and "download" in saved


def a_stranger():
    got = node("await wake(false); out([all(), asked('household') + asked('things') + asked('children')]);")
    for secret in ("over 65", "Drill", "Garden node", "!abcd1234", "aaaabbbb"):
        assert secret not in got[0], secret
    assert got[1] == 0
    mine = node("await wake(); out(text('nx-node-home'));")
    assert "someone over 65" in mine and "Drill" in mine and "Garden node" in mine, mine


def around_without_presence():
    got = node("ANSWERS.presence = {enabled:false, side_km:null, km2:null}; await wake(); out(html('nx-node-around'));")
    assert "does not announce" in got and "<svg" not in got, got


def a_pack_pressed():
    got = node("await wake(); await press('nodePack', 'one'); await settle(); out([html('nx-node-pack'), html('nx-node-packs')]);")
    assert "It shows on Data." in got[0] and 'href="#data/one"' in got[0], got[0]
    assert 'data-state="off"' in got[1]


def the_packs_in_words_and_round():
    got = node("await wake(); out([text('nx-node-packs'), html('nx-node-packs')]);")
    n = got[1].count('class="nx-nd-pack"')
    assert f"{n} packs on this node, each one a folder." in got[0], got[0][:200]
    assert "takes its place here by itself" in got[0] and "nx-screen" not in got[1], got[1][:200]
    # one middle cell, then rings round it: no two at one place, none further out than the ring it fills
    at = re.findall(r'data-x="([-0-9.]+)" data-y="([-0-9.]+)"', got[1])
    assert len(at) == n == len(set(at)) and float(at[0][0]) == 0 == float(at[0][1]), at
    phone = node("NARROW = true; await wake(); out(html('nx-node-packs'));")
    assert "data-x" not in phone and "nx-nd-comb-row" in phone, phone[:200]


def a_community_node_has_no_house():
    got = node("ANSWERS.health.kind = 'community'; await wake(); out(all() + ' ' + text('nx-node-home-sum') + ' ' + text('nx-node-take-sum'));")
    assert not re.search(r"\b(house|household|home(?! Assistant))\b", got, re.I), re.findall(r".{40}\b(?:house|household|home(?! Assistant))\b.{20}", got, re.I)


def a_key_that_answers_and_may_not_see_the_household():
    """The key that answers alerts is not the holder's. The node keeps the household from it, and it goes on answering."""
    got = node("""for (const p of ['household', 'things', 'children']) ANSWERS[p] = 401;
      STORE.planetai_act = 't'; await wake(false); out([NX.state.viewOnly, !!NX.auth().authorization, text('nx-node-home')]);""")
    assert got[:2] == [False, True] and "key shows these" in got[2], got


def a_round_that_fails_keeps_what_was_drawn():
    got = node("""await wake(); const parts = ['flow', 'sensors', 'packs', 'index', 'reach', 'around', 'home'].map(k => 'nx-node-' + k), a = parts.map(html);
      for (const k of Object.keys(ANSWERS)) if (!['health', 'layers', 'issues', 'alerts', 'actions'].includes(k)) ANSWERS[k] = 'down';
      await NX.load(); await settle(); out([a, parts.map(html), document.getElementById('nx-node-lead').textContent]);""")
    assert got[0] == got[1], [b[:300] for a, b in zip(*got[:2]) if a != b]
    assert "did not answer everything" in got[2], got[2]


def a_first_round_that_fails_says_nothing_of_the_node():
    got = node("""for (const k of Object.keys(ANSWERS)) if (!['health', 'layers', 'issues', 'alerts', 'actions'].includes(k)) ANSWERS[k] = 'down';
      await wake(); out([all(), document.getElementById('nx-node-lead').textContent]);""")
    for lie in ("No sensor of its own", "The key of this node shows", "Nothing is held yet", "does not announce itself", "key shows these", "0 packs"):
        assert lie not in got[0], lie
    assert "did not answer everything" in got[1], got[1]


def what_a_pause_read_back_is_not_undone_by_an_older_round():
    got = node("""await wake(); const old = settings(); let land;
      ANSWERS.settings = () => new Promise(r => { land = r; }); NX.load(); await settle();
      ANSWERS.settings = opt => { if (opt.method === 'PUT') { SHARE = 'off'; return {changed:['SHARE_LEVEL']}; } return settings(); };
      await press('nodePause', 'SHARE_LEVEL'); await settle(); const was = text('nx-node-flow');
      land(old); await settle(); out([was, text('nx-node-flow')]);""")
    for flow in got:
        assert "This page on your network Shut" in flow and "Resume" in flow, flow


def a_pause_that_went_through_can_be_taken_back_whatever_came_after():
    """The node took the pause and then did not say how it stands, or its answer was lost on the way."""
    quiet = node("""let down = false; ANSWERS.settings = opt => { if (opt.method === 'PUT') { SHARE = 'off'; down = true; return {changed:['SHARE_LEVEL']}; }
        if (down) throw new TypeError('gone'); return settings(); };
      await wake(); await press('nodePause', 'SHARE_LEVEL'); await settle(); const said = text('nx-node-read');
      down = false; await NX.load(); await settle(); out([said, text('nx-node-flow')]);""")
    assert "did not say how it stands" in quiet[0] and "Resume" in quiet[1], quiet
    lost = node("""ANSWERS.settings = opt => { if (opt.method === 'PUT') { SHARE = 'off'; throw new TypeError('gone'); } return settings(); };
      await wake(); await press('nodePause', 'SHARE_LEVEL'); await settle(); out([text('nx-node-read'), text('nx-node-flow')]);""")
    assert "is shut, as the node answers" in lost[0] and "refused" not in lost[0] and "Resume" in lost[1], lost


def a_switch_someone_else_shut_is_not_this_screens_to_open():
    got = node("""ANSWERS.settings = opt => { if (opt.method === 'PUT') { SHARE = 'off'; return {changed:['SHARE_LEVEL']}; } return settings(); };
      await wake(); await press('nodePause', 'SHARE_LEVEL'); await settle(); const mine = text('nx-node-flow');
      SHARE = 'open'; await NX.load(); await settle(); SHARE = 'off'; await NX.load(); await settle(); out([mine, text('nx-node-flow')]);""")
    assert "Resume" in got[0] and "Resume" not in got[1], got


def a_pause_changes_what_the_limits_say_too():
    got = node("""const s = settings(), ha = s.runtime.find(r => r.key === 'HA_DISCOVERY'); ha.value = '1';
      ANSWERS.settings = opt => { if (opt.method === 'PUT') { ha.value = '0'; return {changed:['HA_DISCOVERY']}; } return s; };
      await wake(); const was = text('nx-node-limits'); await press('nodePause', 'HA_DISCOVERY'); await settle(); out([was, text('nx-node-limits')]);""")
    assert got[0] != got[1] and "Home Assistant" in got[0], got


def a_pack_stays_in_hand_when_the_list_moves():
    got = node("""await wake(); await press('nodePack', 'two'); const was = text('nx-node-pack');
      ANSWERS['packs/all'] = {packs:[{...PACKS.packs[0], id:'zero', name:'Zero'}, ...PACKS.packs]}; await NX.load(); await settle();
      const after = text('nx-node-pack'); await press('nodePack', 'two'); out([was, after, text('nx-node-pack')]);""")
    assert got[0].startswith("Two") and got[1] == got[0] and got[2] == "", got


def a_source_is_heard_in_the_words_the_node_answers():
    """The ages come from the node's own function, so this fails if either side changes its words."""
    import sys
    sys.path.insert(0, str(ROOT / "app"))
    import fundamentals
    for minutes, said in ((0, "Heard just now"), (8, "Heard 8 min ago"), (180, "Heard 3 h ago")):
        flow = node("ANSWERS['health/sources'].sources[0].age = %s; await wake(); out(text('nx-node-flow'));"
                    % json.dumps(fundamentals._age(minutes)))
        assert said in flow and "ago ago" not in flow and "now ago" not in flow, (minutes, flow)


def every_kind_of_source_has_a_name():
    kinds = ["child", "facility", "map", "model", "peer", "portal", "sensor", "survey"]
    rows = [{"kind": k, "oldest": "2026-01-01T00:00:00Z", "sources": 1, "days": 9} for k in kinds]
    names, said = node("ANSWERS.reach = %s; await wake(); const h = html('nx-node-reach');"
                       "out([[...h.matchAll(/<li><b>([^<]*)/g)].map(m => m[1]), text('nx-node-reach')]);" % json.dumps(rows))
    assert len(set(names)) == len(kinds) and not set(names) & set(kinds), names
    assert said.upper().count("MEASURED") == 2, said    # sensors, here and on the nodes that report here


def a_pack_that_left_the_list_is_not_in_hand_when_it_comes_back():
    for gone in ("PACKS.packs.filter(p => p.id !== 'two')", "[]"):
        got = node("""await wake(); await press('nodePack', 'two'); const was = text('nx-node-pack');
          ANSWERS['packs/all'] = {packs: %s}; await NX.load(); await settle(); const without = text('nx-node-pack');
          ANSWERS['packs/all'] = {packs: PACKS.packs}; await NX.load(); await settle(); out([was, without, text('nx-node-pack')]);""" % gone)
        assert got[0].startswith("Two") and got[1:] == ["", ""], (gone, got)


def what_did_not_arrive_from_the_house_is_never_said_to_be_empty():
    for part, empty in (("things", "Nothing is listed yet"), ("household", "Nobody has said yet"), ("children", "No node is linked below")):
        for answer, want in (("'down'", "did not send this just now"), ("403", "key shows")):
            got = node(f"ANSWERS['{part}'] = {answer}; await wake(); out(text('nx-node-home'));")
            assert empty not in got and want in got, (part, answer, got)


KINDS = """ANSWERS.issues = {issues: {air: {name: {en: 'Air'}}}, metrics: {k1: {issue: 'air', label: 'Dust <i>'}, k2: {issue: 'air', label: 'Fine dust'},
  k3: {issue: null, label: 'pressure'}, k4: {issue: null, label: 'noise'}}};
  ANSWERS.layers = {layers: [{key: 'x', issue: 'air', colour: 'air'}], as_of: '2026-11-03T06:10:00Z'};
  ANSWERS.sensors = [{sensor_id:'s1', name:'One', indoor:true, local:true, kind:'sensor'}, {sensor_id:'s2', name:'Two', indoor:false, local:true, kind:'sensor'}];
  const at_ = '2026-11-03T05:58:00Z', sent = (id, ...ks) => ks.map(metric => ({sensor_id: id, metric, last_ts: at_}));
  ANSWERS.stats = [...sent('s1', 'k1', 'k2', 'k3', 'k4', 'odd_one', 'k6', 'k7', 'k8'), ...sent('s2', 'k3')];"""


def each_kind_a_sensor_sends_is_a_cell_in_its_own_colour():
    """All of them, however many, and each in the same place on every sensor. A kind only another sensor has is left faint."""
    got = node(KINDS + "await wake(); out(html('nx-node-sensors').split('data-node-sensor=').slice(1));")
    petals = [re.findall(r'nx-nd-petal" data-colour="(\w+)" d="([^"]+)"><title>([^<]*)', one) for one in got]
    assert len(petals[0]) == 8 and len(petals[1]) == 1, [len(p) for p in petals]
    assert len({d for _, d, _ in petals[0]}) == 8, "two kinds stand on one place"
    named = {title: (hue, d) for hue, d, title in petals[0]}
    assert named["Dust &lt;i&gt;"][0] == named["Fine dust"][0] == "air" and named["odd one"][0] == "ground", named
    assert named["pressure"][0] != named["noise"][0], named
    assert petals[1][0][1] == named["pressure"][1], "the same kind stands elsewhere on the other sensor"
    assert [one.count("nx-nd-empty") for one in got] == [0, 7], got[1]


def the_colours_of_the_sensors_are_named():
    got = node(KINDS + "await wake(); out(html('nx-node-sensors'));")
    legend = got.split('nx-nd-kinds')[1].split("</ul>")[0]
    assert re.findall(r'data-colour="(\w+)"', legend) == ["air", "sky", "built", "ground"], legend
    assert all(word in legend for word in ("Air", "pressure", "noise", "other kinds")), legend
    assert "nx-nd-kinds" not in node("ANSWERS.stats = []; await wake(); out(html('nx-node-sensors'));")


def the_node_is_drawn_as_the_cell_it_speaks_for():
    got = node("ANSWERS.health = {...HEALTH, cell: {res: 8, edge_m: 497}}; await wake(); out([html('nx-node-flow'), text('nx-node-flow')]);")
    assert got[0].count('class="nx-nd-cell"') == 19 and "resolution 8, 497 m a side" in got[1], got[1]
    assert "resolution" not in node("await wake(); out(text('nx-node-flow'));")


def ways_out_stand_under_what_they_do():
    """What goes out or could, then what nobody set up, then what stays. Only the first have a line from the node."""
    got = node("ANSWERS['health/sources'].sources.push({id:'b', name:'B', state:'missing'}, {id:'c', name:'C', state:'quiet'}); await wake(); out(html('nx-node-flow'));")
    out_, unset = got.split("GOES OUT")[1].split("NOT SET UP")
    unset, stays = unset.split("STAYS IN THE HOUSE")
    assert re.findall(r'data-gate="(\w+)"', out_) == ["page", "radio", "phone", "file"], out_
    assert re.findall(r'data-gate="(\w+)"', unset) == ["ha", "mesh", "parent"] and "Raw readings" in stays
    assert re.findall(r'<g class="nx-nd-wire" data-side="(\w+)" data-i="(\d)" data-state="(\w+)"', got) == [
        ("in", "0", "ok"), ("in", "1", "missing"), ("in", "2", "quiet"), ("out", "0", "open"), ("out", "1", "open"), ("out", "2", "open"), ("out", "3", "open")]
    assert "nx-nd-wall" in got, "nothing shows the raw readings stopping at the wall"
    leaves = node("const all_ = settings(); all_.runtime.find(r => r.key === 'HA_DISCOVERY').value = '1'; ANSWERS.settings = () => all_; await wake(); out(html('nx-node-flow'));")
    assert "nx-nd-wall" not in leaves, "raw readings leave for Home Assistant and the drawing says they stop"


def each_line_meets_the_node_at_a_point_of_its_own():
    """The lines are laid once the page has a size, from the edge of each row to the side of the hexagon."""
    got = node("""let lay; globalThis.ResizeObserver = class { constructor(f) { lay = f; } observe() {} };
      ANSWERS['health/sources'].sources.push({id:'b', name:'B', state:'quiet'});
      await wake();
      const rect = (left, top, width, height) => ({getBoundingClientRect: () => ({left, top, width, height, right: left + width, bottom: top + height})});
      const wire = (side, i) => { const w = new El(); w.dataset = {side, i: String(i)}; w.paths = [new El(), new El()]; w.querySelectorAll = () => w.paths; return w; };
      const wires = [wire('in', 0), wire('in', 1), wire('out', 0)], svg = new El(), field = {...rect(10, 20, 900, 400)};
      const box = document.getElementById('nx-node-flow');
      const one = {'.nx-nd-flow': field, '.nx-nd-big': rect(310, 100, 260, 300), '.nx-nd-wires': svg}, many = {'.nx-nd-wire': wires, '.nx-nd-in': [rect(10, 40, 200, 50), rect(10, 300, 200, 50)], '.nx-nd-gate[data-wired]': [rect(700, 40, 200, 50)]};
      box.querySelector = s => one[s] || null; box.querySelectorAll = s => many[s] || [];
      lay(); out([svg.attrs.viewBox, wires.map(w => w.paths.map(p => p.attrs.d))]);""")
    assert got[0] == "0 0 900 400", got
    ends = [[float(n) for n in re.findall(r"-?[\d.]+", w[0])] for w in got[1]]
    assert ends[0][:2] == [200, 45] and ends[1][:2] == [200, 305], ends
    assert ends[0][-2] == ends[1][-2] == 300 and ends[0][-1] < ends[1][-1], "two sources meet the node at one point"
    assert ends[2][0] == 560 and ends[2][-2:] == [690, 45], ends


def on_a_narrow_page_the_lines_pass_beside_the_name():
    """Down the left edge to the hexagon's own side: the name stands above it, and a line that ended there would be cut by it."""
    got = node("""let lay; globalThis.ResizeObserver = class { constructor(f) { lay = f; } observe() {} };
      ANSWERS['health/sources'].sources.push({id:'b', name:'B', state:'quiet'}); ANSWERS.health = {...HEALTH, cell: {res: 8, edge_m: 497}};
      await wake(); globalThis.matchMedia = q => ({matches: q.includes('max-width'), addEventListener() {}});
      const rect = (left, top, width, height) => ({getBoundingClientRect: () => ({left, top, width, height, right: left + width, bottom: top + height})});
      const wire = (side, i) => { const w = new El(); w.dataset = {side, i: String(i)}; w.paths = [new El(), new El()]; w.querySelectorAll = () => w.paths; return w; };
      const wires = [wire('in', 0), wire('in', 1), wire('out', 0), wire('out', 1)], box = document.getElementById('nx-node-flow');
      const one = {'.nx-nd-flow': rect(0, 0, 320, 900), '.nx-nd-big': rect(90, 300, 180, 200), '.nx-nd-wires': new El()}, many = {'.nx-nd-wire': wires,
        '.nx-nd-in': [rect(50, 40, 260, 50), rect(50, 100, 260, 50)], '.nx-nd-gate[data-wired]': [rect(50, 600, 260, 50), rect(50, 660, 260, 50)]};
      box.querySelector = s => one[s] || null; box.querySelectorAll = s => many[s] || [];
      lay(); out([wires.map(w => w.paths[0].attrs.d), html('nx-node-flow')]);""")
    runs = [re.fullmatch(r"M([\d.]+) ([\d.]+)H([\d.]+)V([\d.]+)H([\d.]+)", d) for d in got[0]]
    assert all(runs), got[0]
    a, b, c, d = [[float(n) for n in r.groups()] for r in runs]
    assert a[4] == b[4] == 90 and c[0] == d[0] == 90, "a line ends off the hexagon's side"
    assert 350 <= b[3] < a[3] < 400 < d[1] < c[1] <= 450, "the lines cross, or leave the straight part of the side"
    assert a[2] < b[2] < 50 and d[2] < c[2] < 50, "the lines cross on their way down"
    assert re.search(r"nx-nd-name\">[^<]+ <span>resolution", got[1]), "the name runs into the words under it"


def what_moves_can_be_stopped():
    got = node("await wake(); const a = html('nx-node-flow'); await press('nodeMotion', '1'); out([a, html('nx-node-flow')]);")
    assert "nx-nd-sent" in got[0] and "data-lit" in got[0], "nothing moves"
    assert "nx-nd-sent" not in got[1] and "data-lit" not in got[1], "it moves after a person stopped it"
    assert "<animate" not in got[0], "a motion the machine's own setting for less of it cannot stop"


if __name__ == "__main__":
    for t in (each_kind_a_sensor_sends_is_a_cell_in_its_own_colour, the_colours_of_the_sensors_are_named, the_node_is_drawn_as_the_cell_it_speaks_for,
              ways_out_stand_under_what_they_do, each_line_meets_the_node_at_a_point_of_its_own, on_a_narrow_page_the_lines_pass_beside_the_name, what_moves_can_be_stopped,
              a_key_that_answers_and_may_not_see_the_household, a_round_that_fails_keeps_what_was_drawn, a_first_round_that_fails_says_nothing_of_the_node,
              every_part_is_drawn, a_way_out_is_open_only_when_the_node_would_send, raw_readings_are_said_to_leave_when_they_do,
              share_unknown_shuts_every_gate, pause_shows_what_the_node_answered, nothing_to_stop_when_nothing_moves, a_sensor_half_heard,
              the_index_in_three_states, what_can_be_taken, a_stranger, around_without_presence, a_pack_pressed, the_packs_in_words_and_round, a_community_node_has_no_house,
              what_a_pause_read_back_is_not_undone_by_an_older_round, a_pause_that_went_through_can_be_taken_back_whatever_came_after,
              a_switch_someone_else_shut_is_not_this_screens_to_open, a_pause_changes_what_the_limits_say_too,
              a_source_is_heard_in_the_words_the_node_answers, every_kind_of_source_has_a_name,
              a_pack_stays_in_hand_when_the_list_moves, a_pack_that_left_the_list_is_not_in_hand_when_it_comes_back,
              what_did_not_arrive_from_the_house_is_never_said_to_be_empty):
        t()
        print(f"  ok  {t.__name__}")
    print("test_next_node: ok")
