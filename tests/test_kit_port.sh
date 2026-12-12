#!/usr/bin/env bash
# The broker's kit port, against a real Mosquitto running the shipped config/mosquitto/mosquitto.conf and kit.acl
# (only the ports and paths rewritten). A Smart Citizen Kit connects the way its firmware does — client id = token, no
# username, no password, QoS 0 (fablabbcn/smartcitizen-kit-2x esp/src/SckESP.cpp) — and what the node subscribes to
# (packs/smartcitizen MQTT_TOPICS) is handed to the pack's on_mqtt, as app/main.py does.
#   the kit's readings/raw arrives under kit/, and the pack stores it only once SC_KITS lists the token
#   a kit cannot write another kit's topic, any other topic, or read anything; a username grants it nothing more
#   the password port still refuses an anonymous client
# Run: bash tests/test_kit_port.sh    (needs mosquitto on PATH and paho-mqtt)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
command -v mosquitto >/dev/null || { echo "kit port: skipped (no mosquitto on PATH)"; exit 0; }
command -v mosquitto_passwd >/dev/null || { echo "kit port: skipped (no mosquitto_passwd on PATH)"; exit 0; }
python3 -c 'import paho.mqtt' 2>/dev/null || { echo "kit port: skipped (no paho-mqtt package)"; exit 0; }
T=$(mktemp -d); trap 'kill $(cat $T/pid 2>/dev/null) 2>/dev/null; rm -rf $T' EXIT
free() { python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])'; }
P=$(free); K=$(free)
cp config/mosquitto/kit.acl $T/kit.acl
mosquitto_passwd -b -c $T/passwd planetai secret >/dev/null 2>&1
chmod 600 $T/passwd $T/kit.acl
# the shipped file, with this run's ports and paths; every rule in it is the one a node runs
sed -e "s|^listener 1883 0.0.0.0|listener $P 127.0.0.1|" -e "s|^listener 1884 0.0.0.0|listener $K 127.0.0.1|" \
    -e "s|/mosquitto/config/|$T/|g" -e "s|^persistence true|persistence false|" -e "/^persistence_location/d" \
    config/mosquitto/mosquitto.conf > $T/m.conf
# run as root (a container, CI), mosquitto drops to its own user and cannot read the files above
printf 'user %s\n' "$(id -un)" >> $T/m.conf
grep -q "^listener $P " $T/m.conf && grep -q "^listener $K " $T/m.conf || { echo "kit port: the shipped listeners moved; update this test"; exit 1; }
mosquitto -c $T/m.conf >$T/m.log 2>&1 & echo $! > $T/pid; sleep 1
kill -0 "$(cat $T/pid)" 2>/dev/null || { echo "kit port: mosquitto refused the shipped config"; cat $T/m.log; exit 1; }

P=$P K=$K PYTHONPATH=app python3 - <<'EOF'
import importlib.util, os, sys, time
import paho.mqtt.client as mqtt
import settings
ROWS = {"SC_FORWARD": "", "SC_KITS": ""}
settings._cache = {"at": time.time() + 1e9, "rows": ROWS}
spec = importlib.util.spec_from_file_location("sc_hooks", "packs/smartcitizen/hooks.py")
hooks = importlib.util.module_from_spec(spec); spec.loader.exec_module(hooks)
P, K = int(os.environ["P"]), int(os.environ["K"])
V = mqtt.CallbackAPIVersion.VERSION2

got = []
node = mqtt.Client(V, client_id="planetai-test"); node.username_pw_set("planetai", "secret")
node.on_message = lambda c, u, m: got.append((m.topic, m.payload))
node.connect("127.0.0.1", P); node.subscribe(hooks.MQTT_TOPICS); node.loop_start(); time.sleep(0.5)

def kit(cid, user=None):
    c = mqtt.Client(V, client_id=cid, protocol=mqtt.MQTTv311)
    if user: c.username_pw_set(*user)
    rc = []; c.on_connect = lambda c_, u, f, r, p=None: rc.append(str(r))
    seen = []; c.on_message = lambda c_, u, m: seen.append(m.topic)
    c.connect("127.0.0.1", K); c.loop_start(); time.sleep(0.4)
    return c, rc, seen

RAW = b"{t:2026-12-12T05:00:00Z,55:28.3,56:66,87:12}"
TOKEN = "kittoken1"
k, rc, seen = kit(TOKEN)
assert rc == ["Success"], f"a kit sends no password and must still connect: {rc}"
k.subscribe("#")
k.publish(f"device/sck/{TOKEN}/readings/raw", RAW)            # its own readings: allowed
k.publish(f"device/sck/{TOKEN}/hello", b"x")                  # the rest of what the firmware writes: dropped
k.publish(f"device/sck/{TOKEN}/readings", b"{}")
k.publish("device/sck/someoneelse/readings/raw", RAW)         # another kit's token
for t in ("msh/2/json/LongFast/!a1", "planetai/sensors/a/pm25", "homeassistant/sensor/x/config", "fabcity/alerts"):
    k.publish(t, b"x")
# a client that sends a username to the kit port gets no more than a kit
u, urc, useen = kit("withuser", ("planetai", "wrong"))
u.subscribe("#"); u.publish("msh/2/json/LongFast/!a1", b"x"); u.publish("device/sck/kittoken1/readings/raw", RAW)
node.publish("msh/2/json/LongFast/!a1", b"from-node")         # something a kit would see if it could read
time.sleep(0.8)
topics = [t for t, _ in got]
assert topics == [f"kit/device/sck/{TOKEN}/readings/raw"], topics
assert seen == [] and useen == [], f"the kit port reads nothing: {seen} {useen}"

# what the node does with it: dropped while the token is unlisted, stored once it is
t, payload = got[0]
assert hooks.on_mqtt(t, payload) == ([], []) and hooks.state["refused"] == 1
ROWS["SC_KITS"] = TOKEN
sensors, readings = hooks.on_mqtt(t, payload)
assert sensors[0]["sensor_id"] == hooks.sc_sensor_id(TOKEN) and sensors[0]["local"] is True
assert {m: v for _, _, m, v in readings} == {"temp": 28.3, "humidity": 66.0, "pm25": 12.0}
assert readings[0][0].isoformat() == "2026-12-12T05:00:00+00:00", "the kit's own time"

# the password port is still the password port
a = mqtt.Client(V, client_id="anon"); arc = []
a.on_connect = lambda c, u, f, r, p=None: arc.append(str(r)); a.connect("127.0.0.1", P); a.loop_start(); time.sleep(0.5)
assert arc and arc[0] != "Success", f"an anonymous client on the password port: {arc}"
print("kit port: a kit writes only its own readings, reads nothing, and is stored only when SC_KITS lists it")
EOF
