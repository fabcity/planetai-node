#!/usr/bin/env python3
"""Set up as its own document, /?layout=setup: it draws with the other scripts of the older page absent, every row it has
had is still there under the same key, one setting saved sends the same request, no secret is ever written in it, and
without the household's token it asks for the token and shows nothing else."""
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("DATABASE_URL", "postgresql://test@127.0.0.1:1/test")     # no database is read here
os.environ["PACKS_DIR"] = str(ROOT / "packs")
SECRETS = {k: "zz-secret-" + k.lower() for k in ("TELEGRAM_BOT_TOKEN", "AGENT_REMOTE_KEY", "AGENT_ONLINE_KEY", "AGGREGATE_TOKEN",
                                                  "BACKUP_TOKEN", "PARENT_TOKEN", "ACT_TOKEN", "ENERGY_HA_TOKEN", "GRAFANA_ADMIN_PASSWORD")}
os.environ.update(SECRETS)
import packs        # noqa: E402
import settings     # noqa: E402

STATIC = ROOT / "app" / "static"
HTML = (STATIC / "setup.html").read_text()
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

# The rows Set up had inside doors.html, read off that page in a browser on 27 Dec 2026, by section and by role. A setting is
# named by its key, so a label may be reworded; a row with no setting is named by its label.
KEPT = {"home": {
    "basics": "h:Basics | key:PLACE_NAME | key:NODE_ISSUES | key:ALERT_LOCALE | key:UI_MODE | h:Read at start | boot:NODE_NAME | boot:NODE_CITY | boot:NODE_LAT | boot:NODE_LON | boot:NODE_TZ | boot:NODE_KIND | boot:NODE_SCALE",
    "rooms": "h:Rooms",
    "sources": "h:Sources | key:SC_USER | key:SC_DEVICES | key:SC_EXCLUDE | key:AIRGRADIENT_HOSTS | key:PURPLEAIR_HOSTS | key:SENSOR_INDOOR | key:MESH_INDOOR_NODES | key:OPENMETEO_ENABLED | key:CKAN_PORTALS | h:Room for each of your sensors",
    "packs": "h:Packs | pack:air-quality | pack:airgradient | pack:bali-air-dispatch | key:BAD_ENABLED | key:BAD_RADIUS_KM | key:BAD_MIN_SEPARATION_M | key:BAD_EXCLUDE | key:BAD_INCLUDE_INDOOR | key:BAD_INCLUDE | pack:calibrate | key:CALIBRATE_PAIRS | pack:coast | key:COAST_MAX_KM | pack:cold-start | pack:earth | key:EARTH_RADIUS_M | key:EARTH_YEARS | pack:earth-engine | key:EE_PROJECT | key:EE_KEY_FILE | key:EE_SERVICE_ACCOUNT | key:GROUND_SAT_WIDE_KM | pack:energy | key:ENERGY_REFRESH_DAYS | key:ENERGY_POLL_HOURS | key:ENERGY_HA_URL | key:ENERGY_HA_TOKEN | key:ENERGY_HA_SOLAR | key:ENERGY_HA_GRID | key:ENERGY_HA_BATTERY | key:ENERGY_PANEL_KW | key:ENERGY_HOUSE_KWH_DAY | key:ENERGY_PANEL_PR | pack:example-cooking-hours | pack:eyes | pack:fire | key:FIRE_ENABLED | key:FIRE_LOCAL_KM | key:FIRE_REGION_KM | key:FIRE_POLL_HOURS | key:FIRE_SATELLITES | key:FIRMS_MAP_KEY | pack:forecast | key:FORECAST_BMKG | key:FORECAST_BMKG_ADM4 | key:FORECAST_OPENMETEO | key:FORECAST_POLL_HOURS | key:FORECAST_WIND_N | key:FORECAST_WIND_KM | pack:heat | pack:home-assistant | pack:hydro | key:HYDRO_RADIUS_KM | pack:index | key:INDEX_PLACE | key:INDEX_URL | key:INDEX_REFRESH_HOURS | pack:insight | pack:make | key:MAKE_ENABLED | key:MAKE_RADIUS_KM | key:MAKE_SOURCE | key:MAKE_SNAPSHOT | key:MAKE_REFRESH_DAYS | pack:nearby | pack:open-data-health | pack:place | key:PLACE_RADIUS_M | key:PLACE_REFRESH_DAYS | key:GROUND_RADIUS_KM | key:GROUND_DRONE_RADIUS_KM | key:GROUND_DRONE_MAXZ | pack:predict | pack:purpleair | pack:season | pack:smartcitizen | pack:supply | key:SUPPLY_SOURCES | key:SUPPLY_RADIUS_KM | key:SUPPLY_REFRESH_DAYS | pack:surface-heat | key:SURFACE_HEAT_RING_KM | key:SURFACE_HEAT_MIN_CLEAR | pack:terrain | key:TERRAIN_RADIUS_M | key:TERRAIN_DEM_PATH | key:TERRAIN_DEM_LICENCE | pack:thingdata | key:THINGDATA_INSTANCES | key:THINGDATA_SCALE | key:THINGDATA_MAX | pack:things | key:PACKS_ENABLED | key:PACKS_ALLOW_CODE | h:On the wild list, not here yet",
    "alerts": "h:Alerts | key:TELEGRAM_CHAT_IDS | key:TELEGRAM_BUTTONS | key:REPORT_EVERY | key:REPORT_ANCHOR | key:REPORT_SKIP_EMPTY | key:LEARN_PUSH | key:REPORT_DEPTH | key:ALERT_LEVEL | key:QUIET_HOURS | key:QUIET_FROM | key:QUIET_TO | key:ALERT_ENGINE | key:ALERT_MAX_PER_DAY | key:RAIN_HEAVY_MM | key:WARN_HEAT_FELT | key:WARN_SWELL_M | key:WARN_SWELL_S | key:WARN_SMOKE_PM25 | key:WARN_SMOKE_FIRES | key:WARN_BAR_DAYS | key:WARN_BAR_WARNED | key:WARN_BAR_FALSE_PER_HIT | key:WARN_LIVE | key:WARN_RUN_FRESH_H | key:WATER_ASK | key:HOME_HAS | key:MESH_ALERTS | key:MESH_GATEWAY_NODE_NUM | key:DECISION_REQUIRED",
    "model": "h:Model | key:AGENT_PREFER | key:AGENT_REMOTE_URL | key:AGENT_REMOTE_MODEL | key:AGENT_ONLINE_URL | key:AGENT_ONLINE_MODEL | key:EYES_MODEL | key:UI_ASK | h:Read at start | boot:PREDICT_MODEL",
    "sharing": "h:Sharing | row:This node’s ID | key:PUBLIC_URL | key:SHARE_LEVEL | key:MAP_TILES | key:UPDATE_CHECK | key:SPECIES_MATCH | key:RETICULUM_PRESENCE | key:RETICULUM_PRESENCE_RES | key:RETICULUM_PROPAGATION | key:RETICULUM_ALERT_DESTINATIONS | key:HA_DISCOVERY | key:SC_FORWARD | key:PARENT_API_URL | key:PARENT_INDOOR",
    "keys": "h:Keys | key:TELEGRAM_BOT_TOKEN | key:AGENT_REMOTE_KEY | key:AGENT_ONLINE_KEY | key:AGGREGATE_TOKEN | key:BACKUP_TOKEN | key:PARENT_TOKEN | key:ACT_TOKEN",
    "screen": "h:This screen | row:State | row:A phone | key:UI_PAGE",
    "system": "h:System | key:STATIONS_SHOWN | key:UI_GROUND | key:UI_LAYOUT | h:Grafana | row:State | row:Address | row:Password | row:Weekly report | row:Read more | h:Read at start | boot:APP_PORT | boot:COMPOSE_PROFILES | boot:MQTT_HOST | boot:BACKUP_DIR | boot:BACKUP_REMOTE | boot:BACKUP_KEEP | boot:DATA_DIR | boot:CAPTURES_DIR | boot:EXPORT_ENABLED | boot:IPFS_PUBLISH | boot:POLL_SECONDS",
    "machine": "h:Machine | row:Processor | row:Memory | row:Temperature | row:Up for | row:System | row:Database | row:The node | h:Storage | row:Growth | row:Backups | row:Maps and pictures | row:Open exports | row:Room left | row:Which disk",
    "updates": "h:Updates | key:AUTO_UPDATE | row:Running | row:Latest release | row:To update | row:Signatures",
},
        "community": {
    "basics": "h:Basics | key:PLACE_NAME | key:NODE_ISSUES | key:ALERT_LOCALE | key:UI_MODE | h:Read at start | boot:NODE_NAME | boot:NODE_CITY | boot:NODE_LAT | boot:NODE_LON | boot:NODE_TZ | boot:NODE_KIND | boot:NODE_SCALE",
    "sources": "h:Sources | key:SC_USER | key:SC_DEVICES | key:SC_EXCLUDE | key:AIRGRADIENT_HOSTS | key:PURPLEAIR_HOSTS | key:SENSOR_INDOOR | key:MESH_INDOOR_NODES | key:OPENMETEO_ENABLED | key:CKAN_PORTALS",
    "packs": "h:Packs | pack:air-quality | pack:airgradient | pack:bali-air-dispatch | key:BAD_ENABLED | key:BAD_RADIUS_KM | key:BAD_MIN_SEPARATION_M | key:BAD_EXCLUDE | key:BAD_INCLUDE_INDOOR | key:BAD_INCLUDE | pack:calibrate | key:CALIBRATE_PAIRS | pack:coast | key:COAST_MAX_KM | pack:cold-start | pack:earth | key:EARTH_RADIUS_M | key:EARTH_YEARS | pack:earth-engine | key:EE_PROJECT | key:EE_KEY_FILE | key:EE_SERVICE_ACCOUNT | key:GROUND_SAT_WIDE_KM | pack:energy | key:ENERGY_REFRESH_DAYS | key:ENERGY_POLL_HOURS | key:ENERGY_HA_URL | key:ENERGY_HA_TOKEN | key:ENERGY_HA_SOLAR | key:ENERGY_HA_GRID | key:ENERGY_HA_BATTERY | key:ENERGY_PANEL_KW | key:ENERGY_HOUSE_KWH_DAY | key:ENERGY_PANEL_PR | pack:example-cooking-hours | pack:eyes | pack:fire | key:FIRE_ENABLED | key:FIRE_LOCAL_KM | key:FIRE_REGION_KM | key:FIRE_POLL_HOURS | key:FIRE_SATELLITES | key:FIRMS_MAP_KEY | pack:forecast | key:FORECAST_BMKG | key:FORECAST_BMKG_ADM4 | key:FORECAST_OPENMETEO | key:FORECAST_POLL_HOURS | key:FORECAST_WIND_N | key:FORECAST_WIND_KM | pack:heat | pack:home-assistant | pack:hydro | key:HYDRO_RADIUS_KM | pack:index | key:INDEX_PLACE | key:INDEX_URL | key:INDEX_REFRESH_HOURS | pack:insight | pack:make | key:MAKE_ENABLED | key:MAKE_RADIUS_KM | key:MAKE_SOURCE | key:MAKE_SNAPSHOT | key:MAKE_REFRESH_DAYS | pack:nearby | pack:open-data-health | pack:place | key:PLACE_RADIUS_M | key:PLACE_REFRESH_DAYS | key:GROUND_RADIUS_KM | key:GROUND_DRONE_RADIUS_KM | key:GROUND_DRONE_MAXZ | pack:predict | pack:purpleair | pack:season | pack:smartcitizen | pack:supply | key:SUPPLY_SOURCES | key:SUPPLY_RADIUS_KM | key:SUPPLY_REFRESH_DAYS | pack:surface-heat | key:SURFACE_HEAT_RING_KM | key:SURFACE_HEAT_MIN_CLEAR | pack:terrain | key:TERRAIN_RADIUS_M | key:TERRAIN_DEM_PATH | key:TERRAIN_DEM_LICENCE | pack:thingdata | key:THINGDATA_INSTANCES | key:THINGDATA_SCALE | key:THINGDATA_MAX | pack:things | key:PACKS_ENABLED | key:PACKS_ALLOW_CODE | h:On the wild list, not here yet",
    "alerts": "h:Alerts | key:TELEGRAM_CHAT_IDS | key:TELEGRAM_BUTTONS | key:REPORT_EVERY | key:REPORT_ANCHOR | key:REPORT_SKIP_EMPTY | key:LEARN_PUSH | key:REPORT_DEPTH | key:ALERT_LEVEL | key:QUIET_HOURS | key:QUIET_FROM | key:QUIET_TO | key:ALERT_ENGINE | key:ALERT_MAX_PER_DAY | key:RAIN_HEAVY_MM | key:WARN_HEAT_FELT | key:WARN_SWELL_M | key:WARN_SWELL_S | key:WARN_SMOKE_PM25 | key:WARN_SMOKE_FIRES | key:WARN_BAR_DAYS | key:WARN_BAR_WARNED | key:WARN_BAR_FALSE_PER_HIT | key:WARN_LIVE | key:WARN_RUN_FRESH_H | key:WATER_ASK | key:HOME_HAS | key:MESH_ALERTS | key:MESH_GATEWAY_NODE_NUM | key:DECISION_REQUIRED",
    "model": "h:Model | key:AGENT_PREFER | key:AGENT_REMOTE_URL | key:AGENT_REMOTE_MODEL | key:AGENT_ONLINE_URL | key:AGENT_ONLINE_MODEL | key:EYES_MODEL | key:UI_ASK | h:Read at start | boot:PREDICT_MODEL",
    "subscribers": "h:Subscribers",
    "sharing": "h:Sharing | row:This node’s ID | key:PUBLIC_URL | key:SHARE_LEVEL | key:MAP_TILES | key:UPDATE_CHECK | key:SPECIES_MATCH | key:RETICULUM_PRESENCE | key:RETICULUM_PRESENCE_RES | key:RETICULUM_PROPAGATION | key:RETICULUM_ALERT_DESTINATIONS | key:HA_DISCOVERY | key:SC_FORWARD | key:PARENT_API_URL | key:PARENT_INDOOR",
    "keys": "h:Keys | key:TELEGRAM_BOT_TOKEN | key:AGENT_REMOTE_KEY | key:AGENT_ONLINE_KEY | key:AGGREGATE_TOKEN | key:BACKUP_TOKEN | key:PARENT_TOKEN | key:ACT_TOKEN",
    "screen": "h:This screen | row:State | row:A phone | key:UI_PAGE",
    "system": "h:System | key:STATIONS_SHOWN | key:UI_GROUND | key:UI_LAYOUT | h:Grafana | row:State | row:Address | row:Password | row:Weekly report | row:Read more | h:The Place report as a PDF | row:Prints at | row:Newest | h:Read at start | boot:APP_PORT | boot:COMPOSE_PROFILES | boot:MQTT_HOST | boot:BACKUP_DIR | boot:BACKUP_REMOTE | boot:BACKUP_KEEP | boot:DATA_DIR | boot:CAPTURES_DIR | boot:EXPORT_ENABLED | boot:IPFS_PUBLISH | boot:POLL_SECONDS",
    "machine": "h:Machine | row:Processor | row:Memory | row:Temperature | row:Up for | row:System | row:Database | row:The node | h:Storage | row:Growth | row:Backups | row:Maps and pictures | row:Open exports | row:Room left | row:Which disk",
    "updates": "h:Updates | key:AUTO_UPDATE | row:Running | row:Latest release | row:To update | row:Signatures",
}}


def fixture(kind, unlocked=True):
    os.environ["NODE_KIND"] = kind
    listed = [{"id": m["id"], "name": m.get("name", m["id"]), "kind": m.get("kind", "data"), "installed": True,
               "version": str(m.get("version", "")), "description": m.get("description", "")} for m in packs.manifests()]
    return {"health": {"node": "Test node", "city": "Nowhere", "tz": "UTC", "kind": kind, "version": "0.0", "release": {}},
            "settings": settings.describe(unlocked=unlocked), "sensors": [{"id": "sc-1", "name": "Sensor 1", "source": "smartcitizen"}],
            "packs/all": {"packs": listed, "list": {"read": True}},
            "storage": {"disk": {"total_bytes": 64e9, "used_bytes": 30e9, "free_bytes": 34e9}, "database_bytes": 2e8, "out_bytes": 1e8,
                        "exports_bytes": 2e7, "backups": {"bytes": 4e8, "dumps": 7, "keep_days": 14, "bytes_when_full": 8e8},
                        "days_left": 900, "readings": 1, "bytes_per_reading": 1, "growth_bytes_per_day": 1, "readings_last_7_days": 1},
            "machine": {"arch": "arm64", "cores": 4, "memory": {"total_bytes": 8e9, "available_bytes": 5e9}, "temperatures": [],
                        "uptime_s": 9, "system": "Linux", "python": "3", "database": {"version": "16", "since": "2026-10-05T00:00:00Z", "connections": 4}},
            "packs/install": {"state": "none"}, "actions": [], "health/sources": {"sources": []}, "children": [],
            "subscribers/counts": {"total": 0, "feeds": {}, "labels": {}}, "update/status": {"state": "idle"}}


def node(answers, steps, token="made-up-token", before=""):
    prog = STUB + """
const out = v => console.log(JSON.stringify(v));
const SUB = {};
globalThis.NodeFilter = { SHOW_ELEMENT: 1, SHOW_TEXT: 4 }; globalThis.Node = { TEXT_NODE: 3, ELEMENT_NODE: 1 };   /* a community node has its words watched */
globalThis.MutationObserver = class { observe() {} };
document.createTreeWalker = () => ({ nextNode: () => null }); document.body = document.body || { nodeType: 0, dataset: {} };
const q = document.querySelector;
document.querySelector = s => (/^#setupv2 #[\\w-]+$/.test(s) ? (SUB[s] = SUB[s] || new El()) : q(s));
globalThis.history = { replaceState(a, b, to) { HISTORY[STEP] = to; } };
globalThis.confirm = () => true;
location.search = '?layout=setup';
if (""" + json.dumps(token) + """) STORE.planetai_admin = """ + json.dumps(token) + """;
ANSWERS = """ + json.dumps(answers, default=str) + """;
""" + before + """
use('next-bar.js', 'setup-core.js', 'doors-setup.js');
const settle = () => new Promise(r => setTimeout(r, 30));
const page = () => Object.values(ELS).concat(Object.values(SUB)).map(e => e.innerHTML + ' ' + e.textContent).join('\\n');
(async () => { await fire('DOMContentLoaded'); await settle();
""" + steps + """
process.stdout.write('', () => process.exit(0)); })().catch(e => { console.error(e); process.exit(1); });"""
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


DRAW_ALL = """const seen = {}; let whole = page();
for (const s of SECTIONS()) { SETUP.group = s; setupDraw(); await settle(); seen[s] = ELS.setupv2.innerHTML; whole += page(); }
out([seen, whole]);"""


def keys(html):
    pane = html.split('<section class="spane"', 1)[1]
    found = set()
    for k in ("key", "pack"):
        found |= {f"{k}:{v}" for v in re.findall(rf'data-{k}="([^"]*)"', pane)}
    found |= {"h:" + v for v in re.findall(r"<h[23][^>]*>([^<]*)</h[23]>", pane)}
    found |= {"row:" + v for v in re.findall(r'<div class="sl"><label[^>]*>([^<]*)</label>', pane)}
    found |= {"boot:" + v for v in re.findall(r'<td class="hide mono">([^<]*)</td>', pane)}
    return found


def test_the_document_reads_its_own_scripts_only():
    assert re.findall(r'<script src="([^"]+)"', HTML) == ["static/next-bar.js", "static/setup-core.js", "static/doors-setup.js"]
    assert re.findall(r'<link rel="stylesheet" href="([^"]+)"', HTML) == ["static/planetai-theme.css", "static/next-bar.css", "static/setup.css"]
    for i in ("setupv2", "relnote", "nx-nodename", "nx-age", "foot"):
        assert f'id="{i}"' in HTML, i


def test_every_row_is_there_under_its_key():
    for kind, role in (("home", "home"), ("community", "community")):
        seen, whole = node(fixture(kind), DRAW_ALL)
        assert set(seen) == set(KEPT[role]) | {"could"}, (role, sorted(set(seen) ^ set(KEPT[role])))   # Suggestions is newer
        seen.pop("could")
        for section, html in seen.items():
            missing = set(KEPT[role][section].split(" | ")) - keys(html)
            assert not missing, (role, section, sorted(missing))
        for value in SECRETS.values():
            assert value not in whole, "a secret's value is in the document: " + value


def test_the_bar_and_the_foot_are_there():
    name, city, foot = node(fixture("home"), "out([ELS['nx-nodename'].textContent, ELS['nx-city'].textContent, ELS.foot.innerHTML]);")
    assert name == "Test node" and "Nowhere" in city, (name, city)
    assert 'href="?layout=setup#screen"' in foot and "Apache-2.0" in foot, foot


def test_without_a_token_it_asks_for_the_token_and_shows_nothing_else():
    html, asked_for = node(fixture("home", unlocked=False), "out([ELS.setupv2.innerHTML, CALLS.map(c => c[0])]);", token="")
    assert 'id="sunlock"' in html and 'id="stok"' in html, html
    assert "snav" not in html and "data-key" not in html and "data-pack" not in html and "layout=next" not in html, html
    assert "sbar" not in html, html
    assert not {"storage", "machine", "packs/all", "health/sources", "children"} & set(asked_for), asked_for


def test_a_node_that_does_not_answer_is_said():
    a = fixture("home")
    a["settings"] = "down"
    html = node(a, "out(ELS.setupv2.innerHTML);", token="")
    assert "belongs to whoever keeps this node" in html and 'href="?#now"' in html, html


def test_an_answer_that_breaks_off_does_not_stop_the_page():
    broken = "ANSWERS['health'] = () => Promise.reject(new SyntaxError('cut')); "
    html = node(fixture("home"), "out(ELS.setupv2.innerHTML);", before=broken)
    assert 'class="spane"' in html, html[:300]


def test_what_the_node_did_not_say_is_not_guessed():
    a = fixture("community")
    a["health"] = 503
    steps = "const has = SECTIONS(); SETUP.group = 'node'; setupDraw(); await settle(); out([sIdentity(), ELS.foot.innerHTML, ELS['nx-nodedoor'].textContent, has]);"
    identity, foot, last, has = node(a, steps)
    assert "did not answer" in identity and "no key" not in identity, identity
    assert "home monitor" not in foot and "A node for air" in foot, foot
    a["health"] = fixture("community")["health"]
    there = node(a, "out(SECTIONS());")
    assert set(there) <= set(has), "a part of Set up went missing with one answer"
    a["health"] = fixture("home")["health"]
    identity, foot, last = node(a, steps)[:3]
    assert "This node has no key" in identity and "home monitor" in foot and last == "node", (foot, last)


def test_one_setting_saved_sends_what_it_sent():
    sent = node(fixture("home"), """const box = new El(); box.dataset.key = 'PLACE_NAME'; box.value = 'Old';
LISTS['#setupv2 [data-key]'] = [box]; SETUP.group = 'basics'; setupDraw(); box.value = 'New';
ANSWERS.settings = o => (o.method === 'PUT' ? { ok: true } : ANSWERS.first);
ANSWERS.first = SETUP.desc; CALLS.length = 0; await sSave(); await settle();
out(CALLS.filter(c => c[1].method === 'PUT').map(c => [c[2], c[1].headers, JSON.parse(c[1].body)]));""")
    assert sent == [["/settings", {"content-type": "application/json", "authorization": "Bearer made-up-token", "X-Agent": "doors"},
                     {"PLACE_NAME": "New"}]], sent


def test_the_address_opens_its_section():
    on = node(fixture("home"), "location.hash = '#keys'; fire('hashchange'); await settle(); out([SETUP.group, HISTORY[STEP]]);")
    assert on == ["keys", "#keys"], on


def test_helpers_are_the_older_page_s_own():
    core = (STATIC / "setup-core.js").read_text()
    blocks = re.findall(r"/\* copied from (doors[\w-]*\.js) \*/\n(.*?)\n/\* end of copy \*/", core, re.S)
    assert len(blocks) >= 8, len(blocks)
    for name, text in blocks:
        assert text in (STATIC / name).read_text(), f"setup-core.js no longer matches {name}:\n{text[:200]}"


def test_served():
    import main
    from fastapi.testclient import TestClient
    c = TestClient(main.app)
    assert main.ui("setup").body.decode() == HTML
    for name in ("next-bar.js", "next-bar.css", "setup-core.js", "setup.css", "doors-setup.js"):
        assert c.get(f"/static/{name}").status_code == 200, name


def test_old_addresses_go_there():
    head = re.search(r"<script>(.*?)</script>", (STATIC / "doors.html").read_text(), re.S).group(1)
    for hash_, to in (("#setup", "/?layout=setup"), ("#setup/packs", "/?layout=setup#packs")):
        prog = STUB + "const out = v => console.log(JSON.stringify(v));" + f"\nHISTORY[0] = '{hash_}'; location.search = ''; {head}\nout(GONE);"
        r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
        assert r.returncode == 0, r.stderr[-800:]
        assert json.loads(r.stdout.strip().splitlines()[-1]) == [["replace", to]], (hash_, r.stdout)
    prog = STUB + """\nconst out = v => console.log(JSON.stringify(v)); use('next-core.js'); ANSWERS = {health: {locale: 'en'}, layers: {layers: []}, issues: {issues: []}};
(async () => { HISTORY[0] = '#setup/screen'; await fire('DOMContentLoaded'); NX.go('setup/packs'); NX.go('setup'); out(GONE); })();"""
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    assert json.loads(r.stdout.strip().splitlines()[-1]) == [["replace", "/?layout=setup#screen"], ["assign", "/?layout=setup#packs"],
                                                             ["assign", "/?layout=setup"]], r.stdout
    for f in list(STATIC.glob("doors*")) + list(STATIC.glob("next*")):
        assert not re.search(r"""href=(\\?["'])/?#setup""", f.read_text()), f.name + " still links into the older page's Set up"


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name)
