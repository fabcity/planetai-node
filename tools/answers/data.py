"""What the Data tab asks that the preview does not answer: the week, a metric's last day and the forecast, worked out
from the capture by the node's own code. A capture holds one day, so the six before it are that day moved back, with a
few hours taken out of one of them: a week with a hole in it, as a week has."""
from __future__ import annotations

from datetime import datetime, timedelta

import preview

TZ = "Asia/Makassar"
SCALE = (1.0, 0.8, 1.25, 0.7, 1.1, 0.9, 1.35)           # how much of today's value each earlier day keeps
HOLE = (2, range(8, 14))                                 # two days back, six hours with nothing


def rows() -> list[dict]:
    """The capture's hours and six made days before them."""
    said = preview.snapshot(preview.DEFAULT)["readings_1h"]
    now = [{**r, "bucket": datetime.fromisoformat(r["bucket"]) if isinstance(r["bucket"], str) else r["bucket"]} for r in said]
    last = sorted({r["bucket"] for r in now})[-24:]
    out = list(now)
    for back in range(1, 7):
        for r in now:
            if r["bucket"] not in last or (back == HOLE[0] and last.index(r["bucket"]) in HOLE[1]):
                continue
            steady = r["metric"] in ("temp", "humidity", "pressure")        # these move by a little, the rest by a share
            out.append({**r, "bucket": r["bucket"] - timedelta(days=back),
                        "mean": r["mean"] and (r["mean"] + 4 * (SCALE[back] - 1) if steady else r["mean"] * SCALE[back])})
    return out


class Week(preview.engine.Replay):
    """The capture as a cursor, with the two questions only the week asks."""

    def execute(self, sql: str, args=()):
        if "current_setting" in sql:
            self.rows = [{"tz": TZ}]
        elif "FROM alert_events" in sql:
            self.rows = []
        elif "FROM readings_1h" in sql:
            self.rows = [{**r, "may_leave": True} for r in self.snapshot["readings_1h"]]
        else:
            super().execute(sql, args)

    def fetchone(self):
        return self.rows[0] if self.rows else None


def days(q: dict) -> dict:
    snap = preview.snapshot(preview.DEFAULT)
    n = int((q.get("days") or ["7"])[0])
    return preview.engine.days(Week({**snap, "readings_1h": rows()}), preview.settings, preview.load(), n,
                               datetime.fromisoformat(snap["as_of"]))


def series(q: dict) -> dict:
    metric, n = (q.get("metric") or ["pm25"])[0], int((q.get("hours") or ["24"])[0])
    said = [r for r in rows() if r["metric"] == metric and r["mean"] is not None]
    last = max((r["bucket"] for r in rows()), default=None)
    buckets = [last - timedelta(hours=k) for k in reversed(range(n))] if last else []      # an hour nobody read is an empty hour

    def mean(bucket, want):
        got = [r["mean"] for r in said if r["bucket"] == bucket and want(r)]
        return round(sum(got) / len(got), 2) if got else None

    return {"metric": metric, "hours": n, "buckets": [b.isoformat() for b in buckets],
            "indoor": [mean(b, lambda r: r.get("indoor")) for b in buckets],
            "outdoor": [mean(b, lambda r: not r.get("indoor") and r.get("kind") != "model") for b in buckets],
            "model": [mean(b, lambda r: r.get("kind") == "model") for b in buckets]}


def predict(q: dict) -> dict:
    return {"state": "off", "model": None, "origin": None, "rows": []}


ROUTES = {"/issues/days": days, "/series": series, "/predict": predict}


def said(name: str):
    """A list the capture holds, with the words the node's own code adds to it."""
    def answer(q: dict):
        rows = preview.snapshot(preview.DEFAULT).get(name) or []
        return preview.MAIN.issues.worded(rows) if name == "observations" else preview.MAIN.learn.named(rows)
    return answer


def effect(q: dict) -> dict:
    out = preview.snapshot(preview.DEFAULT).get("effect") or {"days": 365, "window_hours": 48, "rules": []}
    return {**out, "rules": preview.MAIN.learn.named(out.get("rules") or [])}


ROUTES.update({"/observations": said("observations"), "/alerts": said("alerts"), "/effect": effect})
