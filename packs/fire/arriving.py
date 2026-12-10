"""Smoke arriving at the cell as one derived sensor's readings (standard library only).

arriving_core says why smoke may be arriving; this half turns that answer into rows for the store and describes
the sensor that writes them. Every row names a sector and a distance band, and never a station.
"""
from datetime import datetime, timedelta, timezone

from arriving_core import decide
from smoke_core import RULE, SECTORS

SENSOR, SOURCE = "smoke-local", "smoke-local"


def stations_of(rows: list[dict], lat: float, lon: float, buckets: list, km, bearing) -> list[dict]:
    """One entry per placed sensor, its series aligned with `buckets` and None where an hour has no row.

    Rows whose bucket is not one of `buckets`, and sensors without coordinates, are left out. An entry carries the
    distance and the bearing to the cell only -- no sensor id, name or coordinate -- and they come nearest first.
    """
    where = {b: i for i, b in enumerate(buckets)}
    by_id = {}
    for row in rows:
        if row.get("lat") is None or row.get("lon") is None:
            continue
        i = where.get(row["bucket"])
        if i is None:
            continue
        st = by_id.setdefault(row["sensor_id"],
                              {"lat": row["lat"], "lon": row["lon"], "series": [None] * len(buckets)})
        st["series"][i] = row["mean"]
    out = [{"km": km(lat, lon, st["lat"], st["lon"]),
            "bearing": bearing(lat, lon, st["lat"], st["lon"]),
            "series": st["series"]} for st in by_id.values()]
    out.sort(key=lambda st: st["km"])
    return out


def readings(decision: dict | None, at: datetime) -> list[tuple]:
    """Rows for one instant: the flag always, and with a decision the sector, the cell's pm25 and the band."""
    ts = at.replace(second=0, microsecond=0)
    out = [(ts, SENSOR, "smoke_local", float(decision is not None))]
    if decision is None:
        return out
    sec = decision.get("sector")
    out.append((ts, SENSOR, "smoke_local_sector", float(SECTORS.index(sec)) if sec is not None else -1.0))
    pm25 = decision.get("pm25")
    if pm25 is not None:
        out.append((ts, SENSOR, "smoke_local_pm25", float(pm25)))
    band = decision.get("band")
    if band is not None:
        out.append((ts, SENSOR, "smoke_local_km_from", float(band[0])))
        out.append((ts, SENSOR, "smoke_local_km_to", float(band[1])))
    return out


def sensor() -> dict:
    """The sensor behind the rows: one model, hourly, over the community, naming a sector and a band, no place."""
    return {"sensor_id": SENSOR, "source": SOURCE, "kind": "model", "local": False, "indoor": False,
            "lat": None, "lon": None, "scale": "community", "cadence": "PT1H",
            "name": "Smoke arriving, from the public stations around the cell"}


STATIONS_SQL = ("select h.bucket, h.sensor_id, h.mean, s.lat, s.lon from readings_1h h "
                "join sensors s using (sensor_id) where h.metric = 'pm25' and s.kind = 'sensor' "
                "and not s.indoor and s.lat is not null and s.lon is not null "
                "and h.bucket >= %s and h.bucket <= %s "
                "and NOT EXISTS (SELECT 1 FROM channel_roles pc WHERE pc.source = s.source "
                "AND pc.metric = h.metric AND pc.role = 'private')")


def look(cur, lat: float, lon: float, smoke, km, bearing, upwind,
         now: datetime | None = None) -> tuple[list[dict], list[tuple]]:
    """Whether smoke may be arriving now, read from the cell's own outdoor air and the public stations around it.
    A station is counted, and pointed to by sector and distance band, but never named.
    """
    now = now or datetime.now(timezone.utc)
    import issues
    out = smoke.engine.outdoor(cur, issues.load(), RULE["usual_days"] + 1, now=now)
    if out["distance"] is None:
        return [], []                          # nothing outdoor to judge on, so nothing is written
    buckets = out["buckets"]
    cell = {"series": out["series"], "counts": out["counts"]}
    cur.execute(STATIONS_SQL, (buckets[0], buckets[-1]))
    rows = cur.fetchall()
    for r in rows:
        r["bucket"] = r["bucket"].astimezone(timezone.utc)    # UTC, so a repeated hour stays two keys
    stations = stations_of(rows, lat, lon, [b.astimezone(timezone.utc) for b in buckets], km, bearing)
    w = smoke.wind_rows(cur, buckets[-1] - timedelta(hours=2), buckets[-1] + timedelta(hours=1))
    wind_from = None
    for b in reversed(buckets[-3:]):                          # the newest of the last three hours that has a wind
        if w.get(b) is not None:
            wind_from = w[b][0]
            break
    return [sensor()], readings(decide(cell, stations, wind_from, buckets, upwind), now)
