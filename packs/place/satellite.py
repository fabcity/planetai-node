"""Google Open Buildings, from Earth Engine, for the place pack.

Two datasets, both open (CC BY 4.0), both behind the Earth Engine credentials the earth-engine pack already uses:
  V3 polygons   GOOGLE/Research/open-buildings/v3/polygons        footprints detected from imagery, with a confidence
  Temporal v1   GOOGLE/Research/open-buildings-temporal/v1        yearly presence, count and height, 2016-2023, 0.5 m pixels (4 m effective)

Footprints go into PostGIS beside the OpenStreetMap ones, so the node can say how many buildings the satellite sees
and how many the map has. The yearly series becomes readings dated 1 July of each year: the place's growth, in numbers.
"""
from __future__ import annotations

import json
import logging
import math
import os
from datetime import datetime, timezone

log = logging.getLogger("planetai.place.satellite")

V3 = "GOOGLE/Research/open-buildings/v3/polygons"
TEMPORAL = "GOOGLE/Research/open-buildings-temporal/v1"

DDL = """
CREATE TABLE IF NOT EXISTS place_buildings_sat (
  id BIGSERIAL PRIMARY KEY, source TEXT NOT NULL, confidence REAL, area_m2 REAL,
  geom geometry(Geometry, 4326) NOT NULL, counted BOOLEAN NOT NULL DEFAULT TRUE, fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- a building's outline can have several parts; until 24 Dec 2026 the column took one, and a running node still has it
ALTER TABLE place_buildings_sat ALTER COLUMN geom TYPE geometry(Geometry, 4326);
-- inside PLACE_RADIUS_M; the rest is there to be drawn (adapter.py, SHAPES_M)
ALTER TABLE place_buildings_sat ADD COLUMN IF NOT EXISTS counted BOOLEAN NOT NULL DEFAULT TRUE;
CREATE INDEX IF NOT EXISTS place_buildings_sat_geom ON place_buildings_sat USING GIST (geom);
"""


def init_ee():
    try:
        import ee
    except ImportError:              # a pack's libraries arrive with `planetai packs install`, not `planetai update`
        raise SystemExit(
            "place: the satellite half of this pack needs earthengine-api, which the app image does not have.\n"
            "      planetai packs install     # rebuilds the image, a few minutes\n"
            "      planetai restart")
    key = os.getenv("EE_KEY_FILE")
    if not (key and os.path.exists(key)):
        raise RuntimeError("EE_KEY_FILE must point at a readable service-account key (config/ee-key.json); the earth-engine pack's README explains")
    kj = json.load(open(key))
    proj = os.getenv("EE_PROJECT") or ""
    if not proj or proj.isdigit():
        proj = kj.get("project_id") or proj
    sa = os.getenv("EE_SERVICE_ACCOUNT") or kj.get("client_email")
    ee.Initialize(ee.ServiceAccountCredentials(sa, key), project=proj)
    return ee


def _quadrants(ee, lat, lon, radius_m):
    """getInfo() on a FeatureCollection is capped near 5,000 features; a dense kilometre has more. Fetch by quadrant."""
    dlat = radius_m / 111_320
    dlon = radius_m / (111_320 * math.cos(math.radians(lat)))
    circle = ee.Geometry.Point([lon, lat]).buffer(radius_m)
    quads = []
    for (y0, y1) in ((lat - dlat, lat), (lat, lat + dlat)):
        for (x0, x1) in ((lon - dlon, lon), (lon, lon + dlon)):
            quads.append(ee.Geometry.Rectangle([x0, y0, x1, y1]).intersection(circle, 1))
    return circle, quads


def footprints(ee, con, lat, lon, radius_m, shapes_m, min_confidence=0.65):
    """Open Buildings V3 footprints as far as `shapes_m` → place_buildings_sat, the ones that touch the circle of
    `radius_m` as counted. Returns (count, mean_confidence) of those."""
    inner, quads = _quadrants(ee, lat, lon, radius_m)
    circle, asked = inner, [(q, True) for q in quads]
    # What is left of the wider circle, to draw: two rings of the same area. In one, a quadrant of it is larger than a
    # quadrant of the default 1000 m, and a dense place would be refused over buildings nobody counts.
    for r in (math.sqrt((radius_m ** 2 + shapes_m ** 2) / 2), shapes_m) if shapes_m > radius_m else ():
        past = circle
        circle, wider = _quadrants(ee, lat, lon, r)
        asked += [(q.difference(past, 1), False) for q in wider]
    fc = ee.FeatureCollection(V3).filterBounds(circle).filter(ee.Filter.gte("confidence", min_confidence))
    # Whole buildings: cut on the quadrant's sides, the pieces would point at the house. One on a side comes back from
    # each quadrant it touches, with the same outline, so the outline is the key and the building is kept once.
    # The counted circle is asked first: a building on its edge touches what is left as well, and stays counted.
    seen = {}
    for q, counted in asked:
        for f in fc.filterBounds(q).getInfo().get("features", []):
            g = f.get("geometry") or {}
            if g.get("type") in ("Polygon", "MultiPolygon"):
                seen.setdefault(json.dumps(g), (float(f["properties"].get("confidence") or 0), float(f["properties"].get("area_in_meters") or 0), counted))
    rows = [("open_buildings_v3", conf, area, g, counted) for g, (conf, area, counted) in seen.items()]
    with con.cursor() as cur:
        cur.execute(DDL)
        cur.execute("DELETE FROM place_buildings_sat WHERE source='open_buildings_v3'")
        cur.executemany("INSERT INTO place_buildings_sat (source, confidence, area_m2, geom, counted) VALUES (%s,%s,%s, ST_SetSRID(ST_GeomFromGeoJSON(%s),4326), %s)", rows)
    con.commit()
    confs = [r[1] for r in rows if r[4]]
    n, conf = len(confs), sum(confs) / len(confs) if confs else 0.0
    log.info("place: %d Open Buildings footprints within %d m (mean confidence %.2f), and %d more to draw, to %d m", n, radius_m, conf, len(rows) - n, shapes_m)
    return n, conf


def cell_footprints(ee, corners, min_confidence=0.65):
    """The footprints meeting one cell, `corners` as (lat, lon). A dense cell holds more than one request brings back,
    so it is asked in two halves. Buildings come back whole, and one on the cut comes once."""
    ring = [[lon, lat] for lat, lon in corners]
    rows = {}
    for half in (ring[:4], ring[3:] + ring[:1]):
        fc = ee.FeatureCollection(V3).filterBounds(ee.Geometry.Polygon([half + half[:1]])).filter(ee.Filter.gte("confidence", min_confidence))
        for f in fc.getInfo().get("features", []):
            g, p = f.get("geometry") or {}, f.get("properties") or {}
            if g.get("type") in ("Polygon", "MultiPolygon"):
                rows[json.dumps(g)] = ("open_buildings_v3", float(p.get("confidence") or 0), float(p.get("area_in_meters") or 0), json.dumps(g))
    return list(rows.values())


NATIVE_M2 = 0.25    # every band of the Temporal dataset is a 0.5 m pixel; 4 m is what the model resolves, not the grid


def yearly(ee, lat, lon, radius_m):
    """Open Buildings Temporal: per year, the building count and the mean height where presence > 0.5, inside the
    radius. Returns [(year, count, height_m)].

    The count band holds a fraction of a building on each 0.5 m pixel, and Earth Engine's pyramid for it is the mean:
    read at 4 m, one pixel carries the mean of the 64 under it, and a bare sum is 64 times low. Google's example
    script ("How to compute building count for a given AOI", on the catalog page) multiplies the sum by
    (scale × 2)², "to recover sum at original 50cm resolution". Here each pixel is multiplied by its own area over
    0.25 m² before the sum, which is the same count on a square 4 m pixel and holds on the pixel Earth Engine really
    reduces on: a mosaic is read in EPSG:4326, whose pixels narrow with latitude. Until 18 Nov 2026 this was the bare
    sum, and node #1 read 128 buildings in the circle where the footprints count 5994. A series whose last year is
    several times off the footprints is this band misread, and must not be shown: `verify` says so, and app/reading.py
    does not hold it."""
    circle = ee.Geometry.Point([lon, lat]).buffer(radius_m)
    coll = ee.ImageCollection(TEMPORAL).filterBounds(circle)
    out = []
    epochs = coll.aggregate_array("inference_time_epoch_s").distinct().getInfo()
    for ep in sorted(epochs):
        img = coll.filter(ee.Filter.eq("inference_time_epoch_s", ep)).mosaic()
        count = img.select("building_fractional_count").multiply(ee.Image.pixelArea()).divide(NATIVE_M2).reduceRegion(ee.Reducer.sum(), circle, 4, maxPixels=1e9).getInfo().get("building_fractional_count")
        h = img.select("building_height").updateMask(img.select("building_presence").gt(0.5)).reduceRegion(ee.Reducer.mean(), circle, 4, maxPixels=1e9).getInfo().get("building_height")
        year = datetime.fromtimestamp(int(ep), timezone.utc).year
        if count is not None:
            out.append((year, float(count), float(h) if h is not None else None))
    log.info("place: Open Buildings Temporal %s", [(y, round(c)) for y, c, _ in out])
    return out

