"""Warnings ahead, the pure part: which day a moment belongs to, when two forecasts agree, which message a hazard
moves to next, how a hazard's record scores, and how a message reads.

No database, no environment and no clock: the caller passes `now`. A day runs from 06:00 to 06:00 local time, so the
night after an evening still belongs to that evening.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

log = logging.getLogger("planetai.warn")

DAY_STARTS = 6              # local hour a day begins
TODAY_UNTIL = 12            # today is still listed before this local hour
STILL_ON_WITHIN = timedelta(hours=12)   # the "still on" message is for the last 12 h before the day starts
STILL_ON_GAP = timedelta(hours=6)       # a still-on follows a heads-up only after this long since its state last changed
OFF_GAP = timedelta(hours=6)            # two evaluations this far apart, both without agreement, take a heads-up back
MAX_MESSAGES = 3            # per hazard and day
LEADS = ("today", "tomorrow", "after")
LEAD_RANK = {"today": 0, "tomorrow": 1, "after": 2}    # how many days ahead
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
    half_rule: str | None = field(default=None, compare=False)       # the name `half:` was declared with, for the proposals
    source_rules: dict = field(default_factory=dict, compare=False)  # {source: the name its own `half:` was declared with}
    measured: bool = field(default=True, compare=False)              # False: nothing on the node measures what happened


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
         last_eval: tuple[datetime, bool] | None, sent: int, back_on_used: bool,
         changed_at: datetime | None = None) -> str | None:
    """The state to record and send for a hazard's day after one evaluation, or None when nothing is sent.

    possible: from nothing, when the sources agree. still_on: the first agreeing evaluation within 12 h of the day's
    start (and, given `changed_at`, 6 h after the last change). off: the first evaluation without agreement that comes
    at least 6 h after a run of evaluations without agreement began. back_on: from off, once, when they agree again.
    At most three messages a day, so nothing comes after `sent` reaches three. `lapsed` is the caller's.

    `last_eval` is where the current run of identical results began: (the time of the first evaluation of the run,
    its result). While evaluations keep giving the same result the caller keeps the earlier time; when the result
    flips it replaces it with (now, the new result). None before the first evaluation.

    `changed_at` is when the state last changed. With it, still_on also waits until STILL_ON_GAP (6 h) has passed since
    then, so a heads-up that opens inside the last 6 h before its day gets no still_on and ends quietly. None means no
    such wait.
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
        if state != "possible" or now < day_start - STILL_ON_WITHIN:
            return None
        return None if changed_at is not None and now - changed_at < STILL_ON_GAP else "still_on"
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


def scorecard(rows: list[dict], line: float, half: float, source_lines: dict | None = None) -> dict:
    """Counts per lead (today, tomorrow, after) and per source alone and `pair`.

    `line` is the level at which a day counts as reached, and a lone source would have warned at or above it unless
    `source_lines` ({source: line}) gives that source a line of its own: smoke's fires are counted in places and its
    air in µg/m³, while the day is reached at 1. A source with no entry takes `line`. The pair is what the node
    itself did: its recorded heads-up and the state it ended in. `half` is the second part of that same rule, the one
    `proposals` recomputes with; recorded heads-ups already carry it. Days with no outcome are left out of every
    count, and a source with no value that day did not warn.
    """
    sources = sorted({s for r in rows for s in r["sources"]})
    own = source_lines or {}
    card = {lead: {k: _zero() for k in ["pair", *sources]} for lead in LEADS}
    for r in rows:
        if r.get("outcome") is None or r.get("lead") not in card:
            continue
        reached = _reached(r, line)
        by = card[r["lead"]]
        for s in sources:
            v = r["sources"].get(s)
            _count(by[s], reached, v is not None and v >= own.get(s, line))
        off = r.get("final_state") == "off"
        _count(by["pair"], reached, bool(r.get("opened")), off)
    return card


def proposals(rows: list[dict], lines: list[float], half_rule, reach: float | None = None,
              source_rules: dict | None = None, base: float | None = None) -> list[dict]:
    """For each candidate line, what the record would have done with it: the pair opens when one source is at or
    above the line and another at or above `half_rule(line)`, and the day is reached at or above the line, or at
    `reach` when the hazard has one. Recorded heads-ups and states are ignored. The caller passes the rows of one lead.

    A hazard whose sources have lines of their own passes `source_rules` ({source: (its line now, its half rule)})
    and `base`, the hazard's line now: a candidate line then moves every source's line by the same factor
    (candidate / base), and each answer says the lines it used."""
    out = []
    for line in lines:
        scale = line / base if source_rules and base else None

        def marks(s, line=line, scale=scale):
            if source_rules and s in source_rules:
                own, rule = source_rules[s]
                own = round(own * scale, 6)
                return own, rule(own)
            return line, half_rule(line)

        hits = misses = false_alarms = 0
        for r in rows:
            if r.get("outcome") is None:
                continue
            vals = [(v, *marks(s)) for s, v in r["sources"].items() if v is not None]
            opened = any(v >= top and any(w >= low for j, (w, _, low) in enumerate(vals) if j != i)
                         for i, (v, top, _) in enumerate(vals))
            reached = r["outcome"] >= (line if reach is None else reach)
            if reached and opened:
                hits += 1
            elif reached:
                misses += 1
            elif opened:
                false_alarms += 1
        item = {"line": line, "hits": hits, "misses": misses, "false_alarms": false_alarms}
        if source_rules:
            item["source_lines"] = {s: _tidy(marks(s)[0]) for s in source_rules}
        out.append(item)
    return out


def bar_met(card: dict, days: int, warned: int, false_per_hit: float) -> bool:
    """The bar to go live, read from the pair at the day-before lead: at least `days` days reached, at least
    `warned` of them warned, and no more than `false_per_hit` false alarms for every hit."""
    c = card.get("tomorrow", {}).get("pair") or _zero()
    return (c["days_reached"] >= days and c["hits"] >= warned
            and c["false_alarms"] <= false_per_hit * c["hits"])


def _tidy(x: float):
    """A line as a person writes it: a whole number when it is one, else at most two decimals."""
    x = round(x, 2)
    return int(x) if x == int(x) else x


def candidate_lines(line: float) -> list:
    """The line a hazard has now and the lines 20 % and 40 % either side of it, lowest first."""
    return [_tidy(line * f) if f != 1.0 else _tidy(line) for f in (0.6, 0.8, 1.0, 1.2, 1.4)]


def half_fn(h: Hazard, source: str | None = None):
    """The function that gives the second source's line from the first's, for the hazard or for one of its sources.
    A hazard built without a rule name keeps the ratio it was built with."""
    name = h.source_rules.get(source) if source else None
    name = name or h.half_rule
    if name in HALF_RULES:
        return HALF_RULES[name]
    ratio = h.half / h.line if h.line else 0.5
    return lambda line: line * ratio


def lead_of(day: date, at: datetime, tz: ZoneInfo) -> str:
    """How far ahead of `day` a moment was: today, tomorrow or after (the day after tomorrow, or earlier still).
    A moment on the day itself, or later, is today."""
    n = (day - day_of(at, tz)).days
    return "today" if n <= 0 else "tomorrow" if n == 1 else "after"


def build_rows(h: Hazard, runs: list[dict], heads: list[dict], outcomes: dict, tz: ZoneInfo) -> list[dict]:
    """One row for each day and lead the record holds a value for, the shape `scorecard` and `proposals` read.

    `runs` are {source, day, value, at}, `heads` are {day, state, opened_at}, `outcomes` is {day: value}. A source's
    value at a lead is its latest run written while the day was that far ahead. `opened` is true when the day's
    heads-up was opened at that lead or earlier, so a heads-up opened two days ahead counts as open the day before
    and on the day. A day with no value from any source at a lead is not a row, and one with no outcome has `outcome`
    None, which the counts leave out."""
    latest: dict = {}
    for r in runs:
        key = (r["day"], lead_of(r["day"], r["at"], tz), r["source"])
        if key not in latest or r["at"] >= latest[key][0]:
            latest[key] = (r["at"], r["value"])
    head = {x["day"]: x for x in heads}
    groups: dict = {}
    for (day, lead, source), (_, value) in latest.items():
        groups.setdefault((day, lead), {})[source] = value
    rows = []
    for (day, lead), sources in sorted(groups.items(), key=lambda kv: (kv[0][0], -LEAD_RANK[kv[0][1]])):
        if all(v is None for v in sources.values()):
            continue
        hd = head.get(day)
        opened = hd is not None and LEAD_RANK[lead_of(day, hd["opened_at"], tz)] >= LEAD_RANK[lead]
        rows.append({"day": day, "lead": lead, "sources": sources, "outcome": outcomes.get(day), "opened": opened,
                     "final_state": hd["state"] if hd else None})
    return rows


def view(h: Hazard, rows: list[dict], bar: tuple, live: bool, open_heads: list[dict], outcome_source: str | None) -> dict:
    """What the keeper reads for one hazard: its open heads-ups, the scorecard of its record, the bar it must meet to
    send and where it stands, and what other lines would have done on the day before.

    `bar` is (days reached, days warned, false alarms per hit). A hazard nothing here measures has no hits or misses
    to count, so its card says only on how many days both sources could be read and how often they agreed, and it never
    meets the bar."""
    days, warned, fph = bar
    out = {"id": h.id, "feed": h.feed, "line": h.line, "unit": h.unit, "live": live, "open": open_heads,
           "outcome_source": outcome_source}
    if not h.measured:
        seen = [r for r in rows if r["lead"] == "tomorrow" and all(r["sources"].get(s) is not None for s in h.sources)]
        out["card"] = {"agreed_days": sum(1 for r in seen if agrees(h, r["sources"])), "days_seen": len(seen)}
        out["bar"] = {"met": False, "days": days, "warned": warned, "false_per_hit": fph}
        out["proposals"] = []
        return out
    reach = h.line if h.reach is None else h.reach
    own = {s: h.line if h.reach is None else h.reach for r in rows for s in r["sources"]}    # scored-only flags read at the day's level
    own.update({s: h.line for s in h.sources})
    own.update({s: line for s, (line, _) in h.per_source.items()})
    card = scorecard(rows, reach, h.half, source_lines=own)
    tomorrow = [{**r, "sources": {s: v for s, v in r["sources"].items() if s in h.sources}}
                for r in rows if r["lead"] == "tomorrow"]
    rules = {s: (line, half_fn(h, s)) for s, (line, _) in h.per_source.items()} or None
    out["card"] = card
    out["bar"] = {"met": bar_met(card, days, warned, fph), "days": days, "warned": warned, "false_per_hit": fph}
    out["proposals"] = proposals(tomorrow, candidate_lines(h.line), half_fn(h), h.reach, rules, h.line)
    return out


_STATE_SAYS = {"possible": "possible", "still_on": "still on", "off": "off", "back_on": "back on", "lapsed": "over"}


def as_text(body: dict) -> str:
    """The keeper's view as plain lines for a terminal, the same figures `GET /warn` gives."""
    lines = []
    for hz in body.get("hazards", []):
        lines.append(f"{hz['id']}  line {_tidy(hz['line'])}  feed {hz['feed']}  "
                     + ("named in WARN_LIVE, and nothing sends yet" if hz["live"] else "in shadow: it records the heads-up it would send, and sends nothing"))
        for o in hz["open"]:
            say = _STATE_SAYS.get(o["state"], o["state"])
            lines.append(f"  {o['day']}  {say:<9} {'sent' if o['sent'] else 'not sent':<8}"
                         + (f" {(o.get('texts') or {}).get('en', '').splitlines()[0]}" if (o.get('texts') or {}).get('en') else ""))
        if not hz["open"]:
            lines.append("  no heads-up open")
        card, bar = hz["card"], hz["bar"]
        if "agreed_days" in card:
            lines.append("  nothing measures this here, so no day can be called a hit or a miss.")
            lines.append(f"  the two models agreed on {card['agreed_days']} of {card['days_seen']} days seen the day before.")
            continue
        for lead, name in (("after", "two days before"), ("tomorrow", "the day before"), ("today", "on the day")):
            c = card[lead]["pair"]
            lines.append(f"  {name:<16} reached {c['days_reached']}, hits {c['hits']}, misses {c['misses']}, "
                         f"false alarms {c['false_alarms']}, right offs {c['right_offs']}, wrong offs {c['wrong_offs']}")
        c = card["tomorrow"]["pair"]
        lines.append(f"  bar {'met' if bar['met'] else 'not met'}: reached {c['days_reached']} of {bar['days']}, "
                     f"warned {c['hits']} of {bar['warned']}, false alarms {c['false_alarms']} "
                     f"(at most {_tidy(bar['false_per_hit'])} for each hit)")
        if hz["outcome_source"]:
            lines.append(f"  what happened is read from {hz['outcome_source']}")
        for p in hz["proposals"]:
            lines.append(f"  a line of {p['line']} on the day before: hits {p['hits']}, misses {p['misses']}, "
                         f"false alarms {p['false_alarms']}")
    return "\n".join(lines) + ("\n" if lines else "")


def render(h: Hazard, state: str, lang: str, fill: dict) -> str:
    """The hazard's words for a state in a language (English when the language has none), filled from `fill`; a None
    value reads as a dash. An unknown state is an empty string. A hole in the line raises KeyError."""
    import feeds    # imported here so this module stays light: feeds pulls in the database layer
    words = h.words.get(state)
    if not words:
        return ""
    return feeds._fill(words.get(lang) or words["en"], fill)


# ---------------------------------------------------------------------------------------- what packs declare
HALF_RULES = {
    "half": lambda line: line / 2,
    "minus2": lambda line: line - 2,
    "swell": lambda line: line / 2,
    "fires": lambda line: math.ceil(line / 2),
}
STATES = ("possible", "still_on", "off", "back_on")


def number(spec, get) -> float:
    """A threshold as a pack declares it: a plain number, or `{setting: KEY, default: N}`, where the setting wins
    when it holds a number and a blank or unreadable one is the default."""
    if isinstance(spec, dict):
        raw = str(get(spec["setting"], "") or "").strip()
        try:
            return float(raw)
        except ValueError:
            if raw:
                log.warning("warnings ahead: setting %s holds %r, which is not a number; using %s",
                            spec["setting"], raw, spec["default"])
            return float(spec["default"])
    return float(spec)


def _half(spec, line: float) -> float:
    """`half:` is the name of a rule applied to the line, or a number to use as it is."""
    if isinstance(spec, str):
        return HALF_RULES[spec](line)
    return float(spec)


def _hazard(pack: str, b: dict, get) -> Hazard:
    line = number(b["line"], get)
    raw = b["words"]
    if False in raw and "off" not in raw:        # YAML reads a bare `off:` as false
        raw = {**raw, "off": raw[False]}
    words = {st: {lang: str(t) for lang, t in (raw[st] or {}).items()} for st in STATES}
    for st, w in words.items():
        if "en" not in w:
            raise KeyError(f"words.{st}.en")
    per_source = {src: (number(v["line"], get), _half(v["half"], number(v["line"], get)))
                  for src, v in (b.get("source_lines") or {}).items()}
    reach = b.get("reach")
    names = lambda spec: spec if isinstance(spec, str) else None  # noqa: E731 — a numeric `half:` has no rule to scale
    return Hazard(
        id=str(b["id"]), pack=pack, feed=str(b["feed"]), sources=tuple(b["sources"]),
        scored=tuple(b.get("scored") or ()), line=line, half=_half(b["half"], line),
        unit=str(b["unit"]), icon=str(b["icon"]), words=words,
        reach=None if reach is None else number(reach, get),
        per_source=per_source,
        reads={src: tuple(ids) for src, ids in (b.get("reads") or {}).items()},
        half_rule=names(b["half"]),
        source_rules={src: names(v["half"]) for src, v in (b.get("source_lines") or {}).items() if names(v["half"])},
        measured=b.get("measured", True) is not False)


def hazards(get=None) -> list[Hazard]:
    """What the packs on this node declare under `warn:` in pack.yaml, one Hazard each.

    A hazard is left out, with one line in the log, when its feed is not one of the node's feeds, when its pack has no
    warn.py to read its days and outcomes, or when its block does not read. `get(key, default)` reads a setting; it
    is `settings.get` unless a caller passes another.
    """
    import feeds
    import packs
    import settings
    get = get or settings.get
    out = []
    feed_names = feeds.names()
    for m in packs.manifests():
        blocks = m.get("warn") or []
        if not blocks:
            continue
        pack = m["id"]
        if packs.module(pack, "warn") is None:
            log.warning("warnings ahead: pack %s declares %d hazard(s) and has no warn.py, left out", pack, len(blocks))
            continue
        for b in blocks:
            hid = (b or {}).get("id", "?")
            if (b or {}).get("feed") not in feed_names:
                log.warning("warnings ahead: %s/%s names feed %r, which this node does not have, left out",
                            pack, hid, (b or {}).get("feed"))
                continue
            try:
                out.append(_hazard(pack, b, get))
            except (KeyError, ValueError, TypeError, AttributeError) as e:
                log.warning("warnings ahead: %s/%s does not read (%s: %s), left out", pack, hid, type(e).__name__, e)
    return out
