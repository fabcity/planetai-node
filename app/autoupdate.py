"""A tarball node asks its host to update it, and says how the run went (AUTO_UPDATE).

The app never installs anything: it writes one request, out/requests/update.json, and the host's crontab line runs
`planetai update pending`, which checks the request again and runs update.sh. This module holds the rule for when
to ask, and the one message a finished run earns.

A version is asked for only when this node first saw it five days ago (the row `seen:<version>` in release_notices,
written every hour the release check finds it newer, whatever AUTO_UPDATE says), in the hour from 04:00 to 04:59 of
the node's own clock, on a tarball install, with no alert at warn or act in the last two hours, no update running,
and no earlier failed try of that version.

Nothing here imports main (importing it starts a second MQTT client): main passes in what the module needs with bind().
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException

import settings
from auth import _admin

WAIT_DAYS = 5          # each version waits its own days, counted from when this node first saw it
HOUR = 4               # asked only from 04:00 to 04:59, the node's local time
ALERT_WINDOW_H = 2     # an alert at warn or act in the last two hours holds the update to the next day
ALERT_WHY = f"an alert in the last {ALERT_WINDOW_H} hours"   # state keeps it whole; /health says only "held"
STALE_S = 7200         # the host refuses an automatic request older than this (the machine slept through the hour)
DEAD_RUN_S = 3600      # a status `running` older than this belongs to a run that died

REQUESTS = Path(os.getenv("PACK_OUT", "/app/out")) / "requests"
REQUEST, STATUS, FAILED, HOST = (REQUESTS / n for n in ("update.json", "update.status", "update.failed", "host.json"))

# What the keeper hears. `will` is the line added to the "a new release is out" message when AUTO_UPDATE is on.
UPDATE_WORDS = {
    "en": {
        "done": "This node updated itself to {latest}. What changed: https://planetai.fab.city/docs/changelog/",
        "failed": "This node tried to update itself to {latest} and it did not work. The last line was: {line} "
                  "To try by hand, on the node: planetai update. The backup is in {backups}.",
        "will": "This node will install it by itself from {date}.",
    },
    "es": {
        "done": "Este nodo se actualizó solo a {latest}. Qué cambia: https://planetai.fab.city/docs/changelog/",
        "failed": "Este nodo intentó actualizarse solo a {latest} y no funcionó. La última línea fue: {line} "
                  "Para probar a mano, en el nodo: planetai update. La copia está en {backups}.",
        "will": "Este nodo lo instalará solo a partir del {date}.",
    },
    "id": {
        "done": "Node ini memperbarui dirinya sendiri ke {latest}. Apa yang berubah: https://planetai.fab.city/docs/changelog/",
        "failed": "Node ini mencoba memperbarui dirinya sendiri ke {latest}, tetapi gagal. Baris terakhirnya: {line} "
                  "Untuk mencoba sendiri, di node: planetai update. Cadangannya ada di {backups}.",
        "will": "Node ini akan memasangnya sendiri mulai {date}.",
    },
}

# Where the backup is, in the words of each locale, when BACKUP_DIR is not set (or is the default folder).
BACKUP_PLACE = {
    "en": "the backups folder in the node's folder",
    "es": "la carpeta de copias (backups) dentro de la carpeta del nodo",
    "id": "folder backups di dalam folder node",
}

STUCK_S = 180          # a request older than this was not picked up: the crontab line is missing

router = APIRouter()
_w: dict = {}


def bind(*, db, notify, quiet, hour, state, to_local=lambda dt: dt) -> None:
    """What main hands over: the pool, Telegram, the quiet-hours check, the node's local hour, its state dict, and a
    function that puts a datetime on the node's own clock."""
    _w.update(db=db, notify=notify, quiet=quiet, hour=hour, state=state, to_local=to_local)


def _read(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def host_facts() -> dict:
    j = _read(HOST)
    return j if isinstance(j, dict) else {}


def failed_versions() -> set[str]:
    try:
        return {ln.strip() for ln in FAILED.read_text().splitlines() if ln.strip()}
    except OSError:
        return set()


def _status() -> dict | None:
    j = _read(STATUS)
    return j if isinstance(j, dict) else None


def busy() -> bool:
    """A request waiting for the host, or a run that began less than DEAD_RUN_S ago (the app may have restarted in it)."""
    if REQUEST.exists():
        return True
    s = _status()
    try:
        return bool(s and s.get("state") == "running" and time.time() - float(s.get("t", 0)) < DEAD_RUN_S)
    except (TypeError, ValueError):
        return False


def due_date(seen_at: datetime | None, to_local=lambda dt: dt) -> str | None:
    """The local date of the first update hour at or after seen_at + WAIT_DAYS: the day the node first installs it."""
    if not seen_at:
        return None
    t = to_local(seen_at + timedelta(days=WAIT_DAYS))
    return (t.date() + timedelta(days=1 if t > t.replace(hour=HOUR, minute=0, second=0, microsecond=0) else 0)).isoformat()


def why_not(release: dict, *, auto: str, check: str, facts: dict, seen_at: datetime | None, now_utc: datetime,
            local_hour: int, failed: set, recent_alert: bool, busy: bool, due: str | None = None,
            local_date: str | None = None) -> str | None:
    """None when the node should ask now, else the reason it does not. No I/O: everything comes in as an argument.
    `due` is the local date of the first update hour (due_date), `local_date` the node's local date today; the node
    waits while today is before `due`, so the date it names is the day it installs. Without them both are worked out
    on UTC."""
    if auto != "on":
        return "off"
    if check == "off":
        return "check off"
    if facts.get("install") != "tarball":
        return "git checkout"
    if not release.get("newer"):
        return "no newer release"
    if release.get("latest") in failed:
        return "failed before"
    due = due or due_date(seen_at)
    if due is None or (local_date or now_utc.date().isoformat()) < due:
        return f"waiting until {due or due_date(now_utc)}"
    if local_hour != HOUR:
        return "not the hour"
    if recent_alert:
        return ALERT_WHY
    if busy:
        return "an update is running"
    return None


def ask(version: str, actor: str) -> None:
    """Write the request the host picks up. Atomic: the host never reads half of it."""
    REQUESTS.mkdir(parents=True, exist_ok=True)
    tmp = REQUEST.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": version, "actor": actor, "at": int(time.time())}))
    tmp.replace(REQUEST)


def tick(release: dict) -> None:
    """Every hour, from check_release(): note when this version was first seen, and ask when the rule allows it.
    What it decided is kept in release["auto"], which /health shows as it is."""
    db, latest = _w["db"], release.get("latest")
    auto, check = settings.get("AUTO_UPDATE", "off"), settings.get("UPDATE_CHECK", "on")
    seen_at, recent = None, False
    if latest and release.get("newer"):
        with db() as con, con.cursor() as cur:
            # ON CONFLICT DO NOTHING keeps the first sighting's time: a later hour never restarts the wait.
            cur.execute("INSERT INTO release_notices (version) VALUES (%s) ON CONFLICT DO NOTHING", ("seen:" + latest,))
            cur.execute("SELECT told_at FROM release_notices WHERE version = %s", ("seen:" + latest,))
            row = cur.fetchone()
            seen_at = row[0] if isinstance(row, tuple) else (row or {}).get("told_at")
            if auto == "on":
                cur.execute("SELECT 1 FROM alerts WHERE ts > now() - interval '2 hours' "
                            "AND level IN ('warn','act') LIMIT 1")
                recent = cur.fetchone() is not None
    facts, due = host_facts(), due_date(seen_at, _w["to_local"])
    reason = why_not(release, auto=auto, check=check, facts=facts, seen_at=seen_at, now_utc=datetime.now(timezone.utc),
                     local_hour=_w["hour"](), failed=failed_versions(), recent_alert=recent, busy=busy(), due=due,
                     local_date=_w["to_local"](datetime.now(timezone.utc)).date().isoformat())
    if reason is None:
        ask(latest, "auto")
    release["auto"] = {"on": auto == "on", "from": due, "why": reason, "last": _status(),
                       "install": facts.get("install")}


def backup_place(locale: str) -> str:
    """Where the backup is: BACKUP_DIR when it points somewhere other than the default folder, else the node's own folder."""
    d = os.getenv("BACKUP_DIR", "").strip()
    return d if d and d.rstrip("/") not in ("./backups", "backups") else BACKUP_PLACE.get(locale, BACKUP_PLACE["en"])


def report() -> None:
    """Once per finished run: say how it went, and write the actions row. The row `told:<version>:<t>` is the lock, written
    only when the message goes out, so quiet hours hold it. A status `refused` (the host did not install anything, or
    update.sh left the node on its old version) says nothing: it is locked once so it is looked at once. Only `done`
    and `failed` are announced."""
    s = _status()
    if not s or s.get("state") not in ("done", "failed", "refused") or not s.get("version"):
        return
    version, state = str(s["version"]), s["state"]
    key = f"told:{version}:{s.get('t')}"
    db = _w["db"]
    real = state in ("done", "failed")
    level = "info" if state == "done" else "warn"
    if real and _w["quiet"](level):
        return
    with db() as con, con.cursor() as cur:
        cur.execute("INSERT INTO release_notices (version) VALUES (%s) ON CONFLICT DO NOTHING RETURNING version", (key,))
        first = cur.fetchone()
        if first and real:
            cur.execute("INSERT INTO actions (alert_id, stage, actor, note) VALUES (NULL, 'settings', %s, %s)",
                        (s.get("actor") or "auto", f"update to {version}: {state}"))
    if first and real:
        loc = settings.get("ALERT_LOCALE", "en")
        words = UPDATE_WORDS.get(loc, UPDATE_WORDS["en"])
        _w["notify"](level, words[state].format(latest=version, here=os.getenv("NODE_VERSION", ""),
                                                line=s.get("line") or "", backups=backup_place(loc), date=""))


def release_view(release: dict) -> dict:
    """The release as /health shows it: `auto` always whole, so the page never meets a missing key."""
    a = release.get("auto") if isinstance(release.get("auto"), dict) else {}
    last = a.get("last")
    # /health answers at every share level: the host's last output line stays behind the admin token. Who started the
    # run (auto or gui) is shown, so the page can say whether the node did it by itself.
    last = {k: last.get(k) for k in ("state", "version", "t", "actor")} if isinstance(last, dict) else None
    why = "held" if a.get("why") == ALERT_WHY else a.get("why")   # /health is public: it does not say an alert was raised
    return {**release, "auto": {"on": bool(a.get("on")), "from": a.get("from"), "why": why,
                                "last": last, "install": a.get("install")}}


@router.get("/update/status")
def update_status(authorization: str = Header("")):
    """How the last update is going: waiting (the host has not picked it up), running, done, failed, refused (the host installed
    nothing and says why in `line`), or idle."""
    _admin(authorization)
    req = _read(REQUEST)
    if isinstance(req, dict):
        age = time.time() - REQUEST.stat().st_mtime
        return {"state": "waiting", "version": req.get("version"), "actor": req.get("actor"), "line": "",
                "t": req.get("at"), "stuck": age > STUCK_S}
    s = _status()
    if not s:
        return {"state": "idle", "stuck": False}
    return {"state": s.get("state") or "idle", "version": s.get("version"), "actor": s.get("actor"),
            "line": s.get("line") or "", "t": s.get("t"), "stuck": False}


@router.post("/update")
def update_now(body: dict, authorization: str = Header(""), x_agent: str = Header("")):
    """Update now: asks the host to install the newer release. A person presses it: a call that says it is an agent
    is refused, and no MCP tool calls this."""
    _admin(authorization)
    if x_agent:
        raise HTTPException(403, "a person updates the node, from Set up; an agent does not")
    if host_facts().get("install") != "tarball":
        raise HTTPException(409, "This node runs from a git checkout, so it updates only by hand: planetai update")
    release = _w["state"].get("release") or {}
    latest = release.get("latest")
    if not latest or not release.get("newer"):
        raise HTTPException(409, "There is no newer release than this node")
    if busy():
        now = update_status(authorization)
        raise HTTPException(409, f"{now.get('version') or 'An update'} is being installed: {now.get('line') or now['state']}")
    ask(latest, "gui")
    with _w["db"]() as con, con.cursor() as cur:
        cur.execute("INSERT INTO actions (alert_id, stage, actor, note) VALUES (NULL, 'settings', 'gui', %s)",
                    (f"update asked: {latest}",))
    return {"state": "waiting", "version": latest}
