"""What the node tells its Reticulum bridge about the mailbox (docs/SPEC_hub.md, "Mailbox"): GET /presence carries
`propagation` (this node keeps mail for others: a hub only) and `hub_propagation` (the hub's mailbox address, read from
the registry), in the answer where presence is off as well. The bridge reads exactly eight environment variables, so
these two facts travel in the answer it already asks for every minute.

Runs the real presence() and check_registry()'s validation, with fastapi, channels, settings, sources, identity and main
stubbed, since the point is what the node says.
"""
import sys
import types

sys.path.insert(0, "app")
stub = lambda name, **kw: sys.modules.setdefault(name, types.SimpleNamespace(**kw))
stub("fastapi", APIRouter=lambda *a, **k: types.SimpleNamespace(get=lambda *a, **k: (lambda f: f)))
stub("channels", RETICULUM_TO=lambda: [])
current = {}
stub("settings", get=lambda k, d=None: current.get(k, d)); stub("sources", km=lambda *a: 0)
stub("identity", node_id=lambda: "lfzfhebv76r45tfr")
state = {}
stub("main", _cell=lambda: None, state=state)
stub("httpx", get=lambda *a, **k: None)
import presence  # noqa: E402

fails = 0
def chk(name, cond):
    global fails
    print(f"  {'ok  ' if cond else 'FAIL'} {name}")
    fails += 0 if cond else 1

def presence_with(setting=None, registry=None):
    current.clear(); current.update(setting or {})
    state.clear()
    if registry is not None:
        state["registry"] = registry
    return presence.presence()

chk("presence off still tells the bridge the hub's mailbox",
    presence_with(setting={"RETICULUM_PRESENCE": "0"}, registry={"propagation": "ab" * 16})
    == {"enabled": False, "side_km": None, "km2": None, "propagation": False, "hub_propagation": "ab" * 16})
chk("a hub with the setting on asks for the mailbox", presence_with(setting={"RETICULUM_PROPAGATION": "1"})["propagation"] is True)
chk("and any other value does not", presence_with(setting={"RETICULUM_PROPAGATION": "yes"})["propagation"] is False)
chk("a malformed registry value reaches nobody", presence_with(registry={"propagation": "nope"})["hub_propagation"] is None)
chk("a node that never read the registry says None", presence_with(registry=None)["hub_propagation"] is None)
p = presence_with(setting={"RETICULUM_PRESENCE": "1", "RETICULUM_PROPAGATION": "1"}, registry={"propagation": "cd" * 16})
chk("with presence on, the same two facts ride along", p["enabled"] is True and p["propagation"] is True and p["hub_propagation"] == "cd" * 16)
chk("the registry's address is taken in any case, whitespace out",
    presence.mailbox_address(" " + "AB" * 8 + "\n" + "AB" * 8 + " ") == "ab" * 16)
chk("and a wrong length, a non-string or a non-hex value is no address",
    all(presence.mailbox_address(v) is None for v in ("ab" * 15, "zz" * 16, None, 42, "")))

# /health's reticulum block: the mailbox's counts and address go to a reader the node trusts, anyone else sees only
# whether it is on and whether a hub keeps this node's mail (docs/SPEC_hub.md; the screen says the same, doors-node.js)
presence.reticulum_state["mailbox"] = {"on": True, "address": "ab" * 16, "hub": "cd" * 16, "messages": 3, "bytes": 1200000, "peers": 2}
chk("a trusted reader of /health gets the mailbox in full", presence.reticulum_view(True)["mailbox"] == presence.reticulum_state["mailbox"])
chk("anyone else gets on and whether a hub keeps the mail, nothing more",
    presence.reticulum_view(False)["mailbox"] == {"on": True, "hub": True})
presence.reticulum_state["mailbox"] = None
chk("a bridge without a mailbox stays None for both", presence.reticulum_view(False)["mailbox"] is None and presence.reticulum_view(True)["mailbox"] is None)
chk("the view is a copy: trimming it leaves the node's own state whole",
    (presence.reticulum_state.update(mailbox={"on": False, "address": None, "hub": None, "messages": 0, "bytes": 0, "peers": 0}) or True)
    and (presence.reticulum_view(False), presence.reticulum_state["mailbox"]["peers"])[1] == 0)

print("presence carries the mailbox facts" if not fails else f"{fails} failed")
raise SystemExit(1 if fails else 0)
