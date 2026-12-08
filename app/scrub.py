"""What a model outside this house may never be told: this node's position and the names and ids of the things in it.

One scrubber, used by the dashboard's ask pane and Wall (ask.py) and by the Telegram bot's loop (agent_loop.py)
for any rung that leaves the network. Standard library only, so the bot's loop can import it.
"""
from __future__ import annotations

import json
import re

# Keys that name a place, a device or a household's own words about its kit. Dropped wherever they occur.
DROP = frozenset({"lat", "lon", "latitude", "longitude", "centroid", "center", "position", "sensor_id", "sensor_ids",
                  "sensors", "name", "source", "meta", "stations", "geometry", "host", "hostname", "mesh_node",
                  "gateway", "topic", "root_topic", "actor", "note", "provenance", "series", "buckets"})


class Scrub:
    """What the model may never be told: this node's position and the names and ids of the things in it.

    Built once per request from what the node knows about itself, so a sensor renamed this morning is
    scrubbed this afternoon. Keys in DROP are removed at any depth; in every string left, each known name and
    id becomes "a sensor", and the node's own coordinates, to two decimals or finer, become "here".
    """

    def __init__(self, names=(), lat=None, lon=None):
        pats = sorted({str(n).strip() for n in names if n and len(str(n).strip()) >= 3}, key=len, reverse=True)
        self.names = re.compile("|".join(re.escape(n) for n in pats), re.I) if pats else None
        coords = []
        for v in (lat, lon):
            if v:
                # rounded and cut: -8.6472 rounds to -8.65, and "-8.6472" in a text starts -8.64
                for head in {f"{float(v):.2f}", f"{int(float(v) * 100) / 100:.2f}"}:
                    coords.append(re.escape(head) + r"\d*")
        self.coords = re.compile("|".join(coords)) if coords else None

    def text(self, s: str) -> str:
        if self.names:
            s = self.names.sub("a sensor", s)
        if self.coords:
            s = self.coords.sub("here", s)
        return s

    def value(self, v):
        if isinstance(v, dict):
            # keys too: the Wall's facts are labelled by a pack's own words, and a label can carry a room
            return {self.text(k) if isinstance(k, str) else k: self.value(x) for k, x in v.items() if k not in DROP}
        if isinstance(v, list):
            return [self.value(x) for x in v]
        if isinstance(v, str):
            return self.text(v)
        return v

    def __call__(self, text: str) -> str:
        """A tool's result, which arrives as JSON text; anything that is not JSON is scrubbed as a string."""
        try:
            return json.dumps(self.value(json.loads(text)), ensure_ascii=False)
        except (TypeError, ValueError):
            return self.text(str(text))


def scrub_for(doc: dict, sensor_names=(), lat=None, lon=None) -> Scrub:
    names = list(sensor_names)
    ids = []
    for s in doc.get("stations") or []:
        names.append(s.get("name")); ids.append(s.get("sensor_id"))
    for iss in (doc.get("issues") or {}).values():
        for cell in (iss.get("stack") or {}).values():
            if cell:
                ids += cell.get("sensors") or []
                if cell.get("source") and not re.fullmatch(r"\d+ sensors", str(cell["source"])):
                    names.append(cell["source"])
    return Scrub(names + ids, lat, lon)
