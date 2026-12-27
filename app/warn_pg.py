"""Warnings ahead, the database side: the run of each forecast source written after every poll, the heads-ups that
follow from them, and each day's outcome once it has closed.

A heads-up is recorded in `warn_heads` with its words in English and Indonesian, and `sent` stays false: nothing here
writes `feed_queue` or messages anybody. Community nodes only; on a private node every function returns 0.

`after_poll` and `outcomes_job` never raise. A failure is logged by its type, never its message, as `packs.collect`
does. The pure rules (days, agreement, the next state, the words) are in app/warn.py; what a source says about a day
and what a day turned out to be come from each pack's own warn.py.
"""
from __future__ import annotations

import inspect
import json
import logging
import math
import os
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import feeds
import packs
import placewords
import warn

log = logging.getLogger("planetai.warn")

FRESH_H = 12.0          # a source's run older than this (setting WARN_RUN_FRESH_H) no longer counts for an evaluation
REPEAT = timedelta(hours=1)   # an unchanged value is written again only when the last row is this old
DAY_WORDS = (("today", "hari ini"), ("tomorrow", "besok"), ("the day after", "lusa"))


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(os.getenv("NODE_TZ", "").strip() or "UTC")
    except Exception:  # noqa: BLE001 — an unknown zone name reads as UTC, as main._local_now does
        return ZoneInfo("UTC")


def _fresh() -> timedelta:
    import settings
    try:
        hours = float(settings.get("WARN_RUN_FRESH_H", str(FRESH_H)) or FRESH_H)
    except ValueError:
        hours = FRESH_H
    if not math.isfinite(hours) or hours <= 0:
        hours = FRESH_H
    try:
        return timedelta(hours=hours)
    except OverflowError:       # a number too big for a timedelta is no more usable than an infinite one
        return timedelta(hours=FRESH_H)


def _tod(hour: int) -> tuple[str, str]:
    """The English and the Indonesian word for a local hour: morning (06-12), afternoon (12-18), evening (18-22),
    night (22-06); pagi (06-11), siang (11-15), sore (15-18), malam (18-06)."""
    en = "morning" if 6 <= hour < 12 else "afternoon" if 12 <= hour < 18 else "evening" if 18 <= hour < 22 else "night"
    idn = "pagi" if 6 <= hour < 11 else "siang" if 11 <= hour < 15 else "sore" if 15 <= hour < 18 else "malam"
    return en, idn


def _when(today: date, day: date, hour: int | None) -> dict:
    """The day and the time of day as a phrase in each language, for `{when[en]}` and `{when[id]}`. With no hour
    it is the day alone."""
    off = min(max((day - today).days, 0), 2)
    en_day, id_day = DAY_WORDS[off]
    if hour is None:
        return {"en": en_day, "id": id_day}
    en, idn = _tod(hour)
    if off == 0:
        return {"en": "tonight" if en == "night" else f"this {en}", "id": f"{idn} ini"}
    return {"en": f"{en_day} {en}" if off == 1 else f"{en_day}, in the {en}", "id": f"{id_day} {idn}"}


def _fmt(v: float, unit: str) -> str:
    """A day's value as a person reads it: a metre to one decimal, everything else whole."""
    return f"{v:.1f}" if unit == "m" else f"{v:.0f}"


def _fill(h: warn.Hazard, day: date, today: date, runs: dict) -> dict:
    """What a hazard's words may name. `runs` is {source: (value, peak hour)} for the day, fresh runs of the sources
    that are compared. The time of day is the peak hour of the source with the highest value, or of the other when
    that one has no hour."""
    vals = {s: v for s, (v, _) in runs.items() if v is not None}
    hour = None
    for s in sorted(vals, key=lambda s: -vals[s]):
        if runs[s][1] is not None:
            hour = runs[s][1]
            break
    lo, hi = (min(vals.values()), max(vals.values())) if vals else (None, None)
    return {"icon": h.icon, "when": _when(today, day, hour),
            "lo": None if lo is None else _fmt(lo, h.unit), "hi": None if hi is None else _fmt(hi, h.unit)}


def _texts(h: warn.Hazard, state: str, fill: dict) -> dict:
    out = {}
    for lang in ("en", "id"):
        try:
            out[lang] = warn.render(h, state, lang, fill)
        except (KeyError, IndexError, ValueError, TypeError) as e:
            log.warning("warnings ahead: %s/%s words (%s) do not fill, left empty (%s)", h.id, state, lang, type(e).__name__)
            out[lang] = ""
    return out


def _day_values(mod, cur, h: warn.Hazard, source: str, days: list, tz: ZoneInfo, now: datetime) -> dict:
    """The pack's values for the days; a pack whose function takes `now` is given it."""
    fn = mod.day_values
    if "now" in inspect.signature(fn).parameters:
        return fn(cur, h.id, source, days, tz, now=now)
    return fn(cur, h.id, source, days, tz)


def _write_runs(cur, h: warn.Hazard, now: datetime, tz: ZoneInfo, got: dict, latest: dict) -> None:
    """Write each triggered source's runs, unless the last row of that source and day says the same and is under an
    hour old, and keep `latest` ({(source, day): (value, peak, at)}) up to date for the evaluation."""
    for src, values in got.items():
        for day, (value, peak) in values.items():
            old = latest.get((src, day))
            if old and old[0] == value and old[1] == peak and now - old[2] < REPEAT:
                continue
            start = datetime.combine(day, time(warn.DAY_STARTS), tzinfo=tz)
            lead = max(0.0, (start - now).total_seconds() / 3600)
            cur.execute("INSERT INTO warn_runs (hazard, source, day, value, peak_hour, lead_h, at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                        (h.id, src, day, value, peak, round(lead, 2), now))
            latest[(src, day)] = (value, peak, now)


def _evaluate(cur, h: warn.Hazard, day: date, now: datetime, tz: ZoneInfo, today: date, latest: dict) -> int:
    runs = {s: (latest[(s, day)][0], latest[(s, day)][1]) for s in h.sources if (s, day) in latest}
    agree = warn.agrees(h, {s: v for s, (v, _) in runs.items()})
    cur.execute("SELECT id, state, messages, back_on_used, last_eval_at, last_eval_agree, updated_at FROM warn_heads "
                "WHERE hazard = %s AND day = %s", (h.id, day))
    head = cur.fetchone()
    if head is None and not agree:
        return 0
    if head is not None and len(runs) < len(h.sources):
        # a source that has stopped answering (switched off, or older than the fresh window) is no forecast that the
        # hazard has gone: the heads-up stays as it is, and its clock of disagreement does not start
        return 0
    # where the current run of identical results began: kept while the result repeats, replaced when it flips
    prev = (head["last_eval_at"], head["last_eval_agree"]) if head and head["last_eval_at"] is not None else None
    flipped = prev is None or prev[1] != agree
    last = (now, agree) if flipped else prev
    day_start = datetime.combine(day, time(warn.DAY_STARTS), tzinfo=tz)
    state = warn.step(head["state"] if head else None, agree, now, day_start, last,
                      head["messages"] if head else 0, bool(head and head["back_on_used"]),
                      head["updated_at"] if head else None)
    if state is None:
        if head and flipped:
            cur.execute("UPDATE warn_heads SET last_eval_at = %s, last_eval_agree = %s WHERE id = %s",
                        (now, agree, head["id"]))
        return 0
    texts = json.dumps(_texts(h, state, _fill(h, day, today, runs)), ensure_ascii=False)
    if head is None:
        cur.execute("INSERT INTO warn_heads (hazard, day, state, texts, opened_at, updated_at, last_eval_at, "
                    "last_eval_agree, messages) VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, %s, 1) "
                    "ON CONFLICT (hazard, day) DO NOTHING", (h.id, day, state, texts, now, now, last[0], last[1]))
    else:
        cur.execute("UPDATE warn_heads SET state = %s, texts = %s::jsonb, updated_at = %s, messages = messages + 1, "
                    "back_on_used = back_on_used OR %s, last_eval_at = %s, last_eval_agree = %s WHERE id = %s",
                    (state, texts, now, state == "back_on", last[0], last[1], head["id"]))
    return 1


def _hazard_after_poll(cur, h: warn.Hazard, ids: set, now: datetime, tz: ZoneInfo, days: list, since: datetime) -> int:
    triggered = [s for s in dict.fromkeys(h.sources + h.scored) if ids & set(h.reads.get(s, (s,)))]
    if not triggered:
        return 0
    mod = packs.module(h.pack, "warn")
    if mod is None:
        return 0
    got = {}
    for src in triggered:
        try:
            got[src] = _day_values(mod, cur, h, src, days, tz, now)
        except Exception as e:  # noqa: BLE001 — one source failing leaves the others
            log.warning("warnings ahead: %s/%s day values failed (%s)", h.id, src, type(e).__name__)
    if not got:
        return 0
    cur.execute("SELECT DISTINCT ON (source, day) source, day, value, peak_hour, at FROM warn_runs "
                "WHERE hazard = %s AND day = ANY(%s) AND at >= %s ORDER BY source, day, at DESC",
                (h.id, days, since))
    latest = {(r["source"], r["day"]): (r["value"], r["peak_hour"], r["at"]) for r in cur.fetchall()}
    _write_runs(cur, h, now, tz, got, latest)
    today = warn.day_of(now, tz)
    changes = 0
    for day in days:
        try:
            changes += _evaluate(cur, h, day, now, tz, today, latest)
        except Exception as e:  # noqa: BLE001 — one day failing leaves the others
            log.warning("warnings ahead: %s %s failed (%s)", h.id, day, type(e).__name__)
    return changes


def after_poll(cur, readings: list, now: datetime) -> int:
    """After one source's readings are stored: for each hazard that source triggers, write its runs for the days
    ahead, then evaluate the hazard on each source's latest fresh run and record any change of state in `warn_heads`
    (`sent` false, texts in English and Indonesian). Returns the number of state changes. Nothing on a private node,
    and never an exception."""
    try:
        if placewords.is_house():
            return 0
        hazards = warn.hazards()
        if not hazards:
            return 0
        ids = {r[1] for r in readings}
        tz = _tz()
        days = warn.days_ahead(now, tz)
        since = now - _fresh()
    except Exception as e:  # noqa: BLE001
        log.warning("warnings ahead: after_poll failed (%s)", type(e).__name__)
        return 0
    changes = 0
    for h in hazards:
        try:
            changes += _hazard_after_poll(cur, h, ids, now, tz, days, since)
        except Exception as e:  # noqa: BLE001 — one hazard never stops the next
            log.warning("warnings ahead: %s failed (%s)", h.id, type(e).__name__)
    return changes


def _outcomes(cur, now: datetime) -> int:
    tz = _tz()
    local = now.astimezone(tz)
    if local.hour < 7:
        return 0
    yesterday = warn.day_of(local, tz) - timedelta(days=1)
    written = 0
    for h in warn.hazards():
        try:
            cur.execute("SELECT 1 FROM warn_outcomes WHERE hazard = %s AND day = %s", (h.id, yesterday))
            if cur.fetchone():
                continue
            mod = packs.module(h.pack, "warn")
            got = mod.outcome(cur, h.id, yesterday, tz) if mod else None
            if got is None:
                continue
            cur.execute("INSERT INTO warn_outcomes (hazard, day, value, src, made_at) VALUES (%s, %s, %s, %s, %s) "
                        "ON CONFLICT DO NOTHING", (h.id, yesterday, got[0], got[1], now))
            written += 1
        except Exception as e:  # noqa: BLE001
            log.warning("warnings ahead: %s outcome failed (%s)", h.id, type(e).__name__)
    cur.execute("UPDATE warn_heads SET state = 'lapsed', updated_at = %s WHERE day <= %s "
                "AND state IN ('possible', 'still_on', 'back_on')", (now, yesterday))
    return written


def outcomes_job(now: datetime | None = None, cur=None) -> int:
    """Once a local day has closed (from 07:00 the next morning): write its outcome for each hazard whose pack can
    say what happened, once, and mark the open heads-ups of that day and any earlier one `lapsed`. Returns the
    outcomes written. Nothing on a private node, and never an exception. Called every hour; `cur` is for a caller
    that has one."""
    try:
        if placewords.is_house():
            return 0
        now = now or datetime.now(_tz())
        if cur is not None:
            return _outcomes(cur, now)
        from db import db
        with db() as con, con.cursor() as c:
            return _outcomes(c, now)
    except Exception as e:  # noqa: BLE001
        log.warning("warnings ahead: outcomes failed (%s)", type(e).__name__)
        return 0


# ---------------------------------------------------------------------------------------- what the keeper sees
WINDOW_DAYS = 120       # the scorecard counts the last this many days of the record
OPEN_DAYS = 14          # the heads-ups listed as open reach back this far
BAR = (("WARN_BAR_DAYS", 3), ("WARN_BAR_WARNED", 2), ("WARN_BAR_FALSE_PER_HIT", 1.0))
OPEN_STATES = ("possible", "still_on", "off", "back_on")     # a heads-up not yet lapsed, an off one included
UNLAPSED = ("possible", "still_on", "back_on")                 # what a day already gone may still be showing before it lapses


def _bar() -> tuple:
    """(days reached, days warned, false alarms per hit) from the settings; a blank, unreadable or negative one is the
    default."""
    import settings
    out = []
    for key, default in BAR:
        try:
            v = float(settings.get(key, "") or default)
            v = v if math.isfinite(v) and v >= 0 else default
            out.append(int(v) if isinstance(default, int) else float(v))
        except (ValueError, OverflowError):
            out.append(default)
    return tuple(out)


def _live() -> set:
    import settings
    return {x.strip() for x in (settings.get("WARN_LIVE", "") or "").split(",") if x.strip()}


def keeper_view(cur, now: datetime | None = None) -> dict:
    """What `GET /warn` answers: for each hazard its open heads-ups, the scorecard of its record over the last
    WINDOW_DAYS, the bar and the proposals (app/warn.py::view). Reads the three tables and writes nothing. A private
    node has no record: `{"hazards": []}` and no SQL."""
    if placewords.is_house():
        return {"hazards": []}
    tz = _tz()
    now = now or datetime.now(tz)
    today = warn.day_of(now, tz)
    bar, live = _bar(), _live()
    since = today - timedelta(days=WINDOW_DAYS)
    out = []
    for h in warn.hazards():
        cur.execute("SELECT source, day, value, at FROM warn_runs WHERE hazard = %s AND day >= %s ORDER BY at", (h.id, since))
        runs = cur.fetchall()
        cur.execute("SELECT day, state, sent, texts, opened_at FROM warn_heads WHERE hazard = %s AND day >= %s ORDER BY day",
                    (h.id, since))
        heads = cur.fetchall()
        cur.execute("SELECT day, value, src FROM warn_outcomes WHERE hazard = %s AND day >= %s ORDER BY day", (h.id, since))
        outcomes = cur.fetchall()
        rows = warn.build_rows(h, runs, heads, {o["day"]: o["value"] for o in outcomes}, tz)
        listed = [{"day": x["day"].isoformat(), "state": x["state"], "sent": bool(x["sent"]), "texts": x["texts"] or {}}
                  for x in heads
                  if x["day"] >= today - timedelta(days=OPEN_DAYS)
                  and x["state"] in (OPEN_STATES if x["day"] >= today else UNLAPSED)]
        out.append(warn.view(h, rows, bar, h.id in live, listed, outcomes[-1]["src"] if outcomes else None))
    return {"hazards": out}


def watching(days: list, now: datetime, cur=None, off=frozenset()) -> list[dict]:
    """Each warning rule with a forecast behind it, for a page: `{key, label, line, unit, sources, crosses}`, where
    `crosses` are the days on which the rule's own agreement holds on the latest runs. It reads what `after_poll` kept
    and decides nothing of its own; a run of a source in `off` (its switch was turned off since) is left out.
    A home runs no rules and gets none; a fault gives none and never raises."""
    if placewords.is_house() or not days:
        return []
    if cur is None:
        try:
            from db import db
            with db() as con, con.cursor() as own:
                return watching(days, now, own, off)
        except Exception as e:  # noqa: BLE001
            log.warning("warnings ahead: what the node watches for could not be read (%s)", type(e).__name__)
            return []
    try:
        labels = {lang: {f["name"]: f["label"] for f in feeds.catalogue(lang)} for lang in feeds.LANGS}
        out = []
        for h in warn.hazards():
            cur.execute("SELECT DISTINCT ON (source, day) source, day, value, peak_hour, at FROM warn_runs "
                        "WHERE hazard = %s AND day = ANY(%s) AND at >= %s ORDER BY source, day, at DESC",
                        (h.id, list(days), now - _fresh()))
            runs = {(r["source"], r["day"]): r["value"] for r in cur.fetchall() if r["source"] not in off}
            heard = [s for s in h.sources if any(src == s for src, _ in runs)]
            if heard:
                out.append({"key": h.id, "label": {lang: at.get(h.feed, h.id) for lang, at in labels.items()},
                            "line": h.line, "unit": h.unit, "sources": heard, "day_starts": warn.DAY_STARTS,
                            "crosses": [d.isoformat() for d in days if warn.agrees(h, {s: runs.get((s, d)) for s in h.sources})]})
        return out
    except Exception as e:  # noqa: BLE001 — Next days draws without them
        log.warning("warnings ahead: what the node watches for could not be read (%s)", type(e).__name__)
        return []


def heads_by_day(cur, days: list) -> dict:
    """The heads-ups Next days draws: `{day: [{hazard, state, sent, live, texts}]}` for the given days, a lapsed one
    left out, a day with none left out. `live` is whether the hazard is in WARN_LIVE, so the page can say a heads-up
    was not sent while it is not."""
    if placewords.is_house() or not days:
        return {}
    live = _live()
    cur.execute("SELECT hazard, day, state, sent, texts FROM warn_heads WHERE day = ANY(%s) ORDER BY hazard, day", (list(days),))
    out: dict = {}
    for r in cur.fetchall():
        if r["state"] not in OPEN_STATES:
            continue
        out.setdefault(r["day"].isoformat(), []).append(
            {"hazard": r["hazard"], "state": r["state"], "sent": bool(r["sent"]), "live": r["hazard"] in live,
             "texts": r["texts"] or {}})
    return out


def open_heads(days: list) -> dict:
    """`heads_by_day` on the node's own database, for a route; never raises (Next days draws without them)."""
    try:
        if placewords.is_house():
            return {}
        from db import db
        with db() as con, con.cursor() as cur:
            return heads_by_day(cur, days)
    except Exception as e:  # noqa: BLE001
        log.warning("warnings ahead: the heads-ups for Next days could not be read (%s)", type(e).__name__)
        return {}
