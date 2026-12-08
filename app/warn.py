"""Warnings ahead, the pure part: which day a moment belongs to, when two forecasts agree, which message a hazard
moves to next, how a hazard's record scores, and how a message reads.

No database, no environment and no clock: the caller passes `now`. A day runs from 06:00 to 06:00 local time, so the
night after an evening still belongs to that evening.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

DAY_STARTS = 6              # local hour a day begins
TODAY_UNTIL = 12            # today is still listed before this local hour
STILL_ON_WITHIN = timedelta(hours=12)   # the "still on" message is for the last 12 h before the day starts
OFF_GAP = timedelta(hours=6)            # two evaluations this far apart, both without agreement, take a heads-up back
MAX_MESSAGES = 3            # per hazard and day
LEADS = ("today", "tomorrow", "after")
COUNTS = ("hits", "misses", "false_alarms", "right_offs", "wrong_offs", "days_reached")


@dataclass(frozen=True)
class Hazard:
    """One thing the node warns about a day ahead, and the sources it compares.

    `line` and `half` are the default thresholds: one source at or above `line`, the other at or above `half`.
    `reach` is the level at which the day itself counts as reached (None: `line`). `per_source` replaces
    `line`/`half` for the sources it names, as `{source: (line, half)}`. `reads` maps a source to the sensor ids
    whose new readings make it worth evaluating.
    """
    id: str
    pack: str
    feed: str
    sources: tuple[str, ...]
    scored: tuple[str, ...]
    line: float
    half: float
    unit: str
    icon: str
    words: dict           # {state: {"en": str, "id": str}}
    reach: float | None = None
    per_source: dict = field(default_factory=dict, compare=False)
    reads: dict = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class Run:
    """What one source said at one moment about one hazard on one day."""
    hazard: str
    source: str
    day: date
    value: float | None
    peak_hour: int | None
    lead_h: float
    at: datetime


def day_of(ts: datetime, tz: ZoneInfo) -> date:
    """The local day (06:00 to 06:00) a moment belongs to."""
    return (ts.astimezone(tz) - timedelta(hours=DAY_STARTS)).date()


def days_ahead(now: datetime, tz: ZoneInfo) -> list[date]:
    """Today (only before 12:00 local), tomorrow and the day after."""
    local = now.astimezone(tz)
    today = day_of(local, tz)
    days = [today + timedelta(days=n) for n in (0, 1, 2)]
    return days if local.hour < TODAY_UNTIL else days[1:]


def agrees(h: Hazard, values: dict[str, float | None]) -> bool:
    """True when every source of the hazard has a value, one is at or above its line and the rest are at or above
    their half. A single source, or a missing or None value, never agrees."""
    if len(h.sources) < 2:
        return False
    marks = []
    for s in h.sources:
        v = values.get(s)
        if v is None:
            return False
        line, half = h.per_source.get(s, (h.line, h.half))
        marks.append((v >= line, v >= half))
    return any(top and all(low for j, (_, low) in enumerate(marks) if j != i) for i, (top, _) in enumerate(marks))


def step(state: str | None, agree: bool, now: datetime, day_start: datetime,
         last_eval: tuple[datetime, bool] | None, sent: int, back_on_used: bool) -> str | None:
    """The state to record and send for a hazard's day after one evaluation, or None when nothing is sent.

    possible: from nothing, when the sources agree. still_on: the first agreeing evaluation within 12 h of the day's
    start. off: the first evaluation without agreement that comes at least 6 h after a run of evaluations without
    agreement began. back_on: from off, once, when they agree again. At most three messages a day, so nothing comes
    after `sent` reaches three. `lapsed` is the caller's.

    `last_eval` is where the current run of identical results began: (the time of the first evaluation of the run,
    its result). While evaluations keep giving the same result the caller keeps the earlier time; when the result
    flips it replaces it with (now, the new result). None before the first evaluation.
    """
    if sent >= MAX_MESSAGES:
        return None
    if state is None:
        return "possible" if agree else None
    if state == "off":
        return "back_on" if agree and not back_on_used else None
    if state not in ("possible", "still_on"):
        return None
    if agree:
        return "still_on" if state == "possible" and now >= day_start - STILL_ON_WITHIN else None
    if last_eval and not last_eval[1] and now - last_eval[0] >= OFF_GAP:
        return "off"
    return None


def _zero() -> dict:
    return {k: 0 for k in COUNTS}


def _reached(row: dict, line: float) -> bool:
    return row["outcome"] >= line


def _count(card: dict, reached: bool, warned: bool, off: bool = False) -> None:
    if reached:
        card["days_reached"] += 1
        if warned and off:
            card["wrong_offs"] += 1
        elif warned:
            card["hits"] += 1
        else:
            card["misses"] += 1
    elif warned and off:
        card["right_offs"] += 1
    elif warned:
        card["false_alarms"] += 1


def scorecard(rows: list[dict], line: float, half: float) -> dict:
    """Counts per lead (today, tomorrow, after) and per source alone and `pair`.

    `line` is the level at which a day counts as reached, and a lone source would have warned at or above it. The
    pair is what the node itself did: its recorded heads-up and the state it ended in. `half` is the second part of
    that same rule, the one `proposals` recomputes with; recorded heads-ups already carry it. Days with no outcome
    are left out of every count, and a source with no value that day did not warn.
    """
    sources = sorted({s for r in rows for s in r["sources"]})
    card = {lead: {k: _zero() for k in ["pair", *sources]} for lead in LEADS}
    for r in rows:
        if r.get("outcome") is None or r.get("lead") not in card:
            continue
        reached = _reached(r, line)
        by = card[r["lead"]]
        for s in sources:
            v = r["sources"].get(s)
            _count(by[s], reached, v is not None and v >= line)
        off = r.get("final_state") == "off"
        _count(by["pair"], reached, bool(r.get("opened")), off)
    return card


def proposals(rows: list[dict], lines: list[float], half_rule) -> list[dict]:
    """For each candidate line, what the record would have done with it: the pair opens when one source is at or
    above the line and another at or above `half_rule(line)`, and the day is reached at or above the line. Recorded
    heads-ups and states are ignored. The caller passes the rows of one lead."""
    out = []
    for line in lines:
        half = half_rule(line)
        hits = misses = false_alarms = 0
        for r in rows:
            if r.get("outcome") is None:
                continue
            vals = [v for v in r["sources"].values() if v is not None]
            opened = any(v >= line and any(w >= half for j, w in enumerate(vals) if j != i) for i, v in enumerate(vals))
            reached = _reached(r, line)
            if reached and opened:
                hits += 1
            elif reached:
                misses += 1
            elif opened:
                false_alarms += 1
        out.append({"line": line, "hits": hits, "misses": misses, "false_alarms": false_alarms})
    return out


def bar_met(card: dict, days: int, warned: int, false_per_hit: float) -> bool:
    """The bar to go live, read from the pair at the day-before lead: at least `days` days reached, at least
    `warned` of them warned, and no more than `false_per_hit` false alarms for every hit."""
    c = card.get("tomorrow", {}).get("pair") or _zero()
    return (c["days_reached"] >= days and c["hits"] >= warned
            and c["false_alarms"] <= false_per_hit * c["hits"])


def render(h: Hazard, state: str, lang: str, fill: dict) -> str:
    """The hazard's words for a state in a language (English when the language has none), filled from `fill`; a None
    value reads as a dash. An unknown state is an empty string. A hole in the line raises KeyError."""
    import feeds    # imported here so this module stays light: feeds pulls in the database layer
    words = h.words.get(state)
    if not words:
        return ""
    return feeds._fill(words.get(lang) or words["en"], fill)
