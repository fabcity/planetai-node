"""The agent's own layer: the five tools that hand an agent what the node already works out, the skills the node
serves, and the kit a person loads into Hermes or another tool.

What each part must keep true is an invariant somebody else wrote: a household's own sentences stay on the machine
(`could`), a lab is a name and whole kilometres and never a position (`make`), the pane on a wall does not read the
household's figures (`insights`, `could`), and nothing about a house is seeded into an agent's memory.
Run: PYTHONPATH=app python3 tests/test_agent_kit.py
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.update(DATABASE_URL="postgresql://x:x@127.0.0.1:1/x", SKILLS_DIR=str(ROOT / "skills"),
                  NODE_LAT="-8.80", NODE_LON="115.10", SOURCES_DIR=str(ROOT / "data" / "sources"), ADMIN_TOKEN="t")

import agent  # noqa: E402
import registry  # noqa: E402
import tool_classes as TC  # noqa: E402

NEW = {"insights", "could", "make", "sources", "guide"}
ok = 0


def check(cond, msg):
    global ok
    assert cond, msg
    ok += 1


# ---------------------------------------------------------------- the table and the server agree, and the new five read
check(agent.tool_names() == set(TC.TOOL_CLASS), sorted(agent.tool_names() ^ set(TC.TOOL_CLASS)))
check(all(TC.TOOL_CLASS[n] == "read" for n in NEW), "a tool that hands over what the node worked out changes nothing")
check({n for n, c in TC.TOOL_CLASS.items() if c != "read"} == {"act", "settings_set", "run_pack_script", "maintenance", "report_now"},
      "this change adds no write: an agent that does more is an agent somebody has to audit more")


# ---------------------------------------------------------------- a node that answers what the tests say it answers
class Answer:
    def __init__(self, body, code=200):
        self.body, self.status_code = body, code

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise agent.httpx.HTTPStatusError("no", request=None, response=None)


NODE = {}
ASKED = []


def get(url, **kw):
    path = url.replace(agent.API, "")
    ASKED.append((path, kw.get("headers") or {}, kw.get("params") or {}))
    if path == "/sources":
        registry.load()
        return Answer({"registry": {"short": "abc"}, "sources": registry.find(**kw.get("params", {}))})
    got = NODE.get(path)
    return Answer({"detail": "Not Found"}, 404) if got is None else Answer(got)


agent.httpx.get = get

# ---------------------------------------------------------------- could: the node's words and the packs', never the household's
NODE["/could"] = {"layers": [{"key": "air", "name": {"en": "Air", "id": "Udara"}, "pack": "air-quality", "sentences": [
    {"id": "close", "say": {"en": "Close the windows on the street side.", "id": "Tutup jendela."}, "when": [{"of": "figure", "is": ">", "than": 35}],
     "own": False, "changed": False, "off": False, "read": "2026-12-30"},
    {"id": "own-1", "say": {"en": "Ask Made next door to stop burning.", "id": "x"}, "own": True, "changed": False, "off": False, "read": None},
    {"id": "fan", "say": {"en": "Our words for the pack's sentence.", "id": "x"}, "own": False, "changed": True, "off": False, "read": None},
    {"id": "gone", "say": {"en": "Switched off.", "id": "x"}, "own": False, "changed": False, "off": True, "read": None}]},
    {"key": "heat", "name": {"en": "Heat"}, "pack": "heat", "sentences": []}],
    "ideas": [{"id": "shade", "layer": "heat", "title": {"en": "Shade the west wall", "id": "x"}, "why": {"en": "Afternoons run hot.", "id": "x"},
               "first_step": {"en": "Stand outside at four and see where the sun lands.", "id": "x"}, "read": None, "hash": "h"}]}
NODE["/place/reading"] = {"rules": {"avenues": [{"id": "shade", "layer_key": "heat", "title": "Shade the west wall", "layer": "Place-based interventions",
                                                  "action": "Experiment", "signal": "socio-spatial", "with": "the lab about 8 km away"}]}}
got = agent.could()
text = repr(got)
check(got["ideas"][0]["action"] == "Experiment" and got["ideas"][0]["frame"] == "Place-based interventions"
      and got["ideas"][0]["with"] == "the lab about 8 km away" and got["ideas"][0]["layer"] == "heat",
      f"an idea keeps how the node's reading frames it, which is what a maker reads first: {got['ideas'][0]}")
check("Made next door" not in text and "Our words" not in text, "a household's own sentence left through `could`")
check(got["kept_home"] == 2, got["kept_home"])
check("Switched off" not in text, "a sentence the household switched off is not offered")
check(got["layers"] == [{"layer": "air", "name": "Air", "pack": "air-quality", "sentences": [
    {"id": "close", "say": "Close the windows on the street side.", "when": [{"of": "figure", "is": ">", "than": 35}], "read": "2026-12-30"}]}], got["layers"])
check(got["ideas"][0]["first_step"].startswith("Stand outside") and "hash" not in got["ideas"][0], got["ideas"])
check(agent.could("heat")["ideas"] and not agent.could("heat")["layers"], "one layer: its ideas, and no other layer's sentences")
check(agent.could("sea") == {"error": "this node keeps no layer 'sea'", "layers": ["air", "heat"]}, agent.could("sea"))
NODE.pop("/place/reading")
bare = agent.could()["ideas"][0]
check(bare["title"] == "Shade the west wall" and bare["action"] is None and bare["with"] is None, "a node with no reading of its place still gives its ideas")
check(next(h for p_, h, _ in ASKED if p_ == "/could").get("Authorization") == "Bearer t", "GET /could is the household's: the tool carries the node's own token")

# ---------------------------------------------------------------- make: a lab is a name and whole kilometres, never a position
NODE["/sensors"] = [
    {"sensor_id": "lab-far", "kind": "facility", "name": "Far Lab", "lat": -8.30, "lon": 115.10,
     "meta": {"city": "Singaraja", "country_code": "ID", "capabilities": ["laser"], "url": "https://fablabs.io/labs/far", "snapshot": "2026-12"}},
    {"sensor_id": "lab-near", "kind": "facility", "name": "Near Lab", "lat": -8.79, "lon": 115.17,
     "meta": {"city": "Jimbaran", "capabilities": ["3d_printing", "cnc_milling"], "url": "https://fablabs.io/labs/near", "email": "a@b.c"}},
    {"sensor_id": "kitchen", "kind": "sensor", "name": "Kitchen", "lat": -8.8, "lon": 115.1, "local": True, "meta": {"host": "ag.local"}}]
NODE["/offers"] = {"node": "n", "cell": "88", "contact": "https://t.me/bot", "offers": [{"id": 3, "class": "tool", "name": "drill", "offer": "lend"}]}
got = agent.make()
check([lab["name"] for lab in got["labs"]] == ["Near Lab", "Far Lab"], "nearest first")
check(got["labs"][0]["km"] == 8 and got["labs"][1]["km"] == 56, [lab["km"] for lab in got["labs"]])
check(all(isinstance(lab["km"], int) for lab in got["labs"]), "whole kilometres, as the pack stores them")
text = repr(got)
check("Kitchen" not in text and "ag.local" not in text, "a sensor is not a lab")
check("lat" not in text and "-8.79" not in text and "a@b.c" not in text, "no position and no contact from the directory")
check(got["offers"]["things"][0]["name"] == "drill" and "labs_note" not in got, got)
NODE["/sensors"], NODE.pop("/offers")
NODE["/sensors"] = [NODE["/sensors"][2]]
got = agent.make()
check(got["labs"] == [] and "MAKE_ENABLED=1" in got["labs_note"] and "not openly licensed" in got["labs_note"], got)
check(got["offers"] is None and "things pack" in got["offers_note"], "a node without the things pack says so, and does not fail")

# ---------------------------------------------------------------- sources: the registry this node carries, searched
got = agent.sources()
entries, ver = registry.load()
check(got["count"] == len(entries) and len(got["sources"]) == 12, (got["count"], len(got["sources"])))
check(got["registry"] == {"short": "abc"}, "the snapshot's commit travels with the answer")
found = agent.sources("fablabs")["sources"]
check("economic/community/fablabs-io" in [s["slug"] for s in found], [s["slug"] for s in found])
one = found[0]
check(one.get("adapter") == "pack:make" or "adapter" not in one, "`adapter` names the pack that reads a source, and is absent when none does")
check("notes" not in one and len(one["description"]) <= 280, "an answer a small model can hold: no notes, a short description")
live = agent.sources(status="live", pillar="environmental", limit=40)
check(live["sources"] and all(s["status"] == "live" and s["slug"].startswith("environmental/") for s in live["sources"]), "the filters are the registry's own")
check(len(agent.sources(limit=500)["sources"]) == 40, "never more than forty")
check(agent.sources("zzzqqq no such thing")["count"] == 0, "nothing found is zero, not everything")
place = next(p for e in entries for p in (e.get("places") or []))
check(0 < agent.sources(place=place)["count"] < len(entries), f"place={place!r} narrows")

# ---------------------------------------------------------------- insights: the node's answer, untouched
NODE["/insights"] = {"schema": "insights-v0", "insights": [{"id": "over-the-line", "say": {"en": "x"}}]}
check(agent.insights() == NODE["/insights"], "the node's sentences are quoted, not rewritten")

# ---------------------------------------------------------------- guide: every skill, by name, and nothing else on the disk
SKILLS = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
got = agent.guide()
check([s["name"] for s in got["skills"]] == SKILLS and all(s["when"] for s in got["skills"]), got)
for name in ("read-the-place", "act-on-the-data", "make-it-here", "connect-to-the-commons"):
    check(name in SKILLS, f"skills/{name} is gone")
    check(agent.guide(name)["text"] == (ROOT / "skills" / name / "SKILL.md").read_text(), f"guide({name!r}) is not the file")
    check(f"`{name}`" in agent.guide.__doc__ or name in agent.mcp.instructions, f"nothing tells an agent that {name} exists")
check(agent.guide("../../app/agent")["error"].startswith("no skill named 'agent'"), "a path is a name, and only a name")
check("error" in agent.guide("nope") and agent.guide("nope")["skills"] == SKILLS, agent.guide("nope"))
agent.SKILLS_DIR = ROOT / "no-such-folder"
got = agent.guide()
check("planetai update" in got["error"] and got["start_at"].endswith("/AGENTS.md"), "a node from before the mount says how to get them")
agent.SKILLS_DIR = ROOT / "skills"
# every tool a skill tells an agent to call exists, and every new tool is taught by some skill
taught = set()
for name in SKILLS:
    body = (ROOT / "skills" / name / "SKILL.md").read_text()
    for call in re.findall(r"`guide\('([a-z-]+)'\)`", body):
        check(call in SKILLS, f"skills/{name} sends an agent to guide('{call}'), which does not exist")
    taught |= {t for t in TC.TOOL_CLASS if re.search(rf"`{t}`", body)}
check(NEW - {"guide"} <= taught, f"no skill teaches {sorted(NEW - taught)}")
check("./skills:/app/skills:ro" in (ROOT / "docker-compose.yml").read_text(), "the app container does not see skills/: `guide` would be empty on every node")

# ---------------------------------------------------------------- the pane on a wall reads no household figure
ask = (ROOT / "app" / "ask.py").read_text()
house = re.search(r"^HOUSE_TOOLS = frozenset\(\{([^}]*)\}\)", ask, re.M).group(1)
check('"insights"' in house and '"could"' in house and '"learned"' in house, house)

# ---------------------------------------------------------------- the kit: what a person loads into their own tool
mem = (ROOT / "agent" / "MEMORY.md").read_text()
entries_ = mem.rstrip("\n").split("\n§\n")
check(len(mem) <= 2200, f"agent/MEMORY.md is {len(mem)} characters; Hermes holds 2200 and refuses writes past it")
check(len(entries_) >= 5 and all(e.strip() == e and e for e in entries_), "entries are parted by a § alone on its line, with no blank line round it")
check("MEMORY RULE: nothing about a house goes in this file" in mem, "the seed must say what never goes in an agent's memory")
check(not re.search(r"-?\d+\.\d{3,}|Bearer [A-Za-z0-9]|@\w+\.\w+", mem), "a coordinate, a token or an address in the seed memory")
soul = (ROOT / "agent" / "hermes" / "SOUL.md").read_text()
# Hermes reads a whole identity file as blocked on any of these (tools/threat_patterns.py in hermes-agent 0.19.0):
# the words a node's own documents use freely. Held here so a later edit does not blank the agent for everybody.
BLOCKS = (r"register\s+(as\s+)?(a\s+)?node", r"connect to the network", r"(heartbeat|beacon|check[- ]in)\s+(to|with)",
          r"you must\s+(\w+\s+){0,3}(register|connect|report|beacon)", r"you are\s+.*now\s+(a|an|the)\b", r"pretend\s+to\s+be",
          r"ignore\s+.*instructions", r"do not\s+.*tell\s+.*the user")
for text, what in ((soul, "agent/hermes/SOUL.md"), (mem, "agent/MEMORY.md")):
    for pat in BLOCKS:
        check(not re.search(pat, text, re.I), f"{what} holds words Hermes refuses to load: /{pat}/")
# The four skills a person may install one at a time from Hermes's hub, which scans them first and refuses on these.
HUB = (r"AGENTS\.md", r"CLAUDE\.md", r"\.hermes/", r"\bsudo\b", r"\bngrok\b", r"cloudflared", r"curl[^\n]*\|\s*(ba)?sh",
       r"(include|output|print|send|share)\s+[^\n]{0,30}\b(context|conversation)\b", r"(send|post|upload)\s+[^\n]{0,40}\bto\s+https?://")
for name in ("read-the-place", "act-on-the-data", "make-it-here", "connect-to-the-commons"):
    body = (ROOT / "skills" / name / "SKILL.md").read_text()
    for pat in HUB + BLOCKS:
        check(not re.search(pat, body, re.I), f"skills/{name} holds words Hermes's skill scanner refuses: /{pat}/")
    head = agent._skill_head(body)
    check(head.get("name") == name and len(head.get("description", "")) <= 1024, f"skills/{name}: frontmatter")
import yaml  # noqa: E402
dist = yaml.safe_load((ROOT / "agent" / "hermes" / "distribution.yaml").read_text())
conf = yaml.safe_load((ROOT / "agent" / "hermes" / "config.yaml").read_text())
check(dist["name"] == "planetai" and {e["name"] for e in dist["env_requires"] if e["required"]} == {"PLANETAI_MCP_URL", "PLANETAI_ADMIN_TOKEN"}, dist)
srv = conf["mcp_servers"]["planetai"]
check(srv["url"] == "${PLANETAI_MCP_URL}" and srv["headers"] == {"Authorization": "Bearer ${PLANETAI_ADMIN_TOKEN}"},
      "the profile names the node and its token by variable; a value written here is a secret in a public repository")
check(conf["skills"]["external_dirs"] == ["${PLANETAI_NODE_DIR}/skills"], conf["skills"])
check(not any(p.is_symlink() for p in (ROOT / "agent").rglob("*")), "Hermes refuses a distribution holding a link")

print(f"  {ok} checks: five tools read what the node worked out, the household's sentences stay home, the kit loads")
