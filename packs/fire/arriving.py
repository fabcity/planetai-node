"""Smoke arriving at the cell as one derived sensor's readings (standard library only).

arriving_core says why smoke may be arriving; this half turns that answer into rows for the store and describes
the sensor that writes them. Every row names a sector and a distance band, and never a station.
"""
from datetime import datetime

from smoke_core import SECTORS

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
    out = [(ts, SENSOR, "smoke_local", 1.0 if decision is not None else 0.0)]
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
