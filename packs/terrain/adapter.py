"""Where the rain goes around this node: its own square of elevation, filled and routed here, and the rain the
forecast puts on the ground that drains through it.

The elevation is Copernicus DEM GLO-30 (or GLO-90 where the 30 m tile is not public, or a GeoTIFF the operator
supplies), range-read once on command around the node and kept under out/terrain/. Two numbers come out of it for
the node's own pixel: how much ground drains through it, and how deep water would stand there before it runs on.
Every poll then sums the next 24 hours of `fc_rain` from ONE forecast source and multiplies.

kind='model', scale='city'. Region distance only: at 30 m a pixel is a street block, and the model is a SURFACE
model (roofs and canopy are in the heights). Never an Index cell, never an alert.

No wetness index and no percentile, on purpose. TWI is ln(a / tan b), and on a filled pixel tan b is clipped to
near zero, so the index is mostly the clip: at node #1 ln(1/0.001) was 6.9 of 12.74. A percentile ranks the square
against itself, so every square has a "wettest tenth". The two physical numbers TWI is made from need neither.

numpy and rasterio are imported lazily, so a node without them loads the pack, logs once and idles.
"""
from __future__ import annotations

import heapq
import importlib.util
import json
import logging
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("planetai.pack.terrain")

BUCKETS = {"glo30": ("https://copernicus-dem-30m.s3.amazonaws.com", 10),
           "glo90": ("https://copernicus-dem-90m.s3.amazonaws.com", 30)}
RELEASE = "2021 (the AWS copy; objects last modified 9 May 2022)"
# Art. 6b and 6c of the COP-DEM-GLO-30-F licence: the notice for derived data and the no-liability sentence, both
# required wherever a number derived from it is shown, and both binding on whoever we pass it to (Art. 6e).
ATTRIBUTION = ("produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
               "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. "
               "The organisations in charge of the Copernicus programme by law or by delegation do not incur any "
               "liability for any use of the Copernicus WorldDEM-30.")
EPS = 1e-4            # metres a filled flat falls per cell, so that it still drains
LOW_MAX, LOW_APART_M, LOW_MIN_HA, LOW_CHANNEL_M = 5, 150, 0.5, 500     # low points: how many, spacing, least ground, one channel
NEAR_M = 60           # the "flow passing near" radius: about two GLO-30 pixels, past the error of a typed address
SQUARE_M = 600         # the lines also fill the square this far each way from the cell's middle: the node's own page
SOURCES = ("forecast-bmkg", "forecast-om")      # one only, in this order: the official forecast first (as app/ask.py)
_state = {"warned": False, "line_warned": False}


# ---------------------------------------------------------------- where

def node() -> str:
    return os.getenv("NODE_NAME", "node")


def aoi() -> tuple[float, float, int]:
    """The node's point, and the half-width of the square around it. 5000 is a 10 km square, earth's own."""
    return float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"]), int(os.getenv("TERRAIN_RADIUS_M") or 5000)


def metres(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    dy = (lat_b - lat_a) * 111320.0
    dx = (lon_b - lon_a) * 111320.0 * math.cos(math.radians((lat_a + lat_b) / 2))
    return math.hypot(dx, dy)


def cache() -> Path:
    return Path(os.getenv("PACK_OUT", "/app/out")) / "terrain" / node()


def result_file() -> Path:
    return cache() / "terrain.json"


def result() -> dict:
    """What `planetai run terrain fetch` computed, or {} when it has not, or when it was computed around a point
    or a square this node no longer is (same tolerance as earth: 1 % of the radius, never under 25 m)."""
    try:
        r = json.loads(result_file().read_text())
    except (OSError, ValueError):
        return {}
    lat, lon, radius = aoi()
    if r.get("radius_m") != radius or metres(r["lat"], r["lon"], lat, lon) > max(radius * 0.01, 25.0):
        return {}
    # Nor a result from another DEM: a file computed before TERRAIN_DEM_PATH changed (or was cleared) must not be
    # shown under the licence typed for the current one, and Copernicus must not stand in for a file.
    path = os.getenv("TERRAIN_DEM_PATH") or ""
    dem = r.get("dem") or {}
    if (dem.get("kind") == "file") != bool(path) or (path and dem.get("path") != path):
        return {}
    return r


# ---------------------------------------------------------------- coverage

def tile_name(lat: float, lon: float, arcsec: int) -> str:
    """Copernicus_DSM_COG_<10|30>_<S09_00>_<E115_00>_DEM: the one-degree tile whose south-west corner is under
    the point."""
    la, lo = math.floor(lat), math.floor(lon)
    return (f"Copernicus_DSM_COG_{arcsec}_{'N' if la >= 0 else 'S'}{abs(la):02d}_00_"
            f"{'E' if lo >= 0 else 'W'}{abs(lo):03d}_00_DEM")


def tile_url(kind: str, name: str) -> str:
    return f"{BUCKETS[kind][0]}/{name}/{name}.tif"


def degrees(lat: float, radius_m: int) -> tuple[float, float]:
    return radius_m / 111320.0, radius_m / (111320.0 * math.cos(math.radians(lat)))


def tiles_for(lat: float, lon: float, radius_m: int, arcsec: int) -> list[str]:
    """Every tile the square touches. One at node #1; up to four at a corner."""
    dlat, dlon = degrees(lat, radius_m)
    return sorted({tile_name(a, b, arcsec) for a in (lat - dlat, lat + dlat) for b in (lon - dlon, lon + dlon)})


def coverage(hc=None) -> dict:
    """Which elevation this node would use, in the order the README gives, before anything is downloaded.

    {"kind": "file"|"glo30"|"glo90"|"none", "tiles": [...], "missing": [...], "why": "..."}. A tile missing from
    the 30 m bucket and present at 90 m is one of the 25 Caucasus tiles; missing from both is open sea or nothing
    published, and the two cannot be told apart from here.
    """
    path = os.getenv("TERRAIN_DEM_PATH") or ""
    if path:
        ok = Path(path).is_file()
        return {"kind": "file" if ok else "none", "path": path, "tiles": [], "missing": [] if ok else [path],
                "why": "the operator's own DEM" if ok else f"TERRAIN_DEM_PATH names {path}, which is not a file"}
    import httpx
    hc = hc or httpx.Client(timeout=30)
    lat, lon, radius = aoi()
    seen = {}
    for kind in ("glo30", "glo90"):
        names = tiles_for(lat, lon, radius, BUCKETS[kind][1])
        found = [n for n in names if hc.head(tile_url(kind, n)).status_code == 200]
        seen[kind] = (names, found)
        # The node's own tile must exist; a neighbour missing is sea (the pack reads it as 0, as the README says).
        if tile_name(lat, lon, BUCKETS[kind][1]) in found:
            return {"kind": kind, "tiles": found, "missing": sorted(set(names) - set(found)),
                    "why": "public 30 m tile" if kind == "glo30" else
                           "no public 30 m tile here (the Caucasus tiles are 90 m only on AWS)"}
    return {"kind": "none", "tiles": [], "missing": seen["glo30"][0],
            "why": "no tile in either bucket: open sea, or nothing published"}


# ---------------------------------------------------------------- reading

def require(*mods: str) -> None:
    missing = [m for m in mods if importlib.util.find_spec(m) is None]
    if missing:
        raise SystemExit(f"terrain: the app image has no {', '.join(missing)}. It is declared in "
                         f"packs/terrain/pack.yaml; `planetai update` does not install a pack's libraries.\n\n"
                         f"      planetai packs install\n      planetai restart\n\nThen run this again.")


def read(cov: dict, at: tuple[float, float, int] | None = None):
    """(z, transform-free geometry) for the square: z in metres as float64, `sea` True where nothing drains in,
    pixel size in metres, and the node's (row, col). Tiles are mosaicked by rasterio.merge with the window as
    bounds, so a square across a tile edge is one array; a missing neighbour tile reads 0, the sea. `at` is another
    (lat, lon, half-width) to read in place of the node's own square, inside it; the (row, col) is then that middle."""
    return raster(cov, at)[:5]


def raster(cov: dict, at: tuple[float, float, int] | None = None):
    """What `read` answers, and after it the grid's own transform and CRS, which say where each pixel really is."""
    import numpy as np
    import rasterio
    from rasterio.merge import merge
    from rasterio.warp import transform, transform_bounds
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")
    lat, lon, radius = at or aoi()
    dlat, dlon = degrees(lat, radius)
    tiles = cov["tiles"]
    if at and cov["kind"] != "file":       # merge takes its grid from the first tile: only those this square touches
        tiles = [n for n in tiles if n in tiles_for(lat, lon, radius, BUCKETS[cov["kind"]][1])]
    srcs = ([cov["path"]] if cov["kind"] == "file" else ["/vsicurl/" + tile_url(cov["kind"], n) for n in tiles])
    dss = [rasterio.open(s) for s in srcs]
    try:
        crs = dss[0].crs
        bounds = transform_bounds("EPSG:4326", crs, lon - dlon, lat - dlat, lon + dlon, lat + dlat)
        nodata = dss[0].nodata
        if cov["kind"] == "file":       # outside the file is missing, never ground at 0 m: float, NaN-filled
            arr, tr = merge(dss, bounds=bounds, nodata=nodata if nodata is not None else float("nan"), dtype="float64")
        else:                           # a missing Copernicus neighbour tile is the sea, which GLO writes as 0
            arr, tr = merge(dss, bounds=bounds, nodata=0)
    finally:
        for d in dss:
            d.close()
    z = arr[0].astype("float64")
    # GLO stores the sea as exactly 0 and has no nodata. An operator's file marks outside with its own nodata, NaN
    # included (NaN never equals NaN), and a 0 in it is ground at sea level. Land below sea level (a polder) is
    # negative and stays land either way.
    if cov["kind"] == "file":
        sea = np.isnan(z) | ((z == nodata) if nodata is not None and not math.isnan(nodata) else False)
        z[sea] = 0.0
    else:
        sea = z == 0
    if crs.is_geographic:
        dx = abs(tr.a) * 111320.0 * math.cos(math.radians(lat))
        dy = abs(tr.e) * 111320.0
    else:
        unit = crs.linear_units_factor[1]  # metres per CRS unit: 1 for UTM, 0.3048 for a state plane in feet
        dx, dy = abs(tr.a) * unit, abs(tr.e) * unit
    xs, ys = transform("EPSG:4326", crs, [lon], [lat])
    col, row = ~tr * (xs[0], ys[0])
    # (row, col) is fractional: the point inside its pixel, for the 60 m circle
    return z, np.asarray(sea), dx, dy, (row, col), tr, crs


# ---------------------------------------------------------------- the arithmetic, numpy and heapq only

N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def fill(z, sea):
    """Priority-flood (Barnes, Lehman & Mulla 2014). The window's edge and the sea are outlets; every other cell
    is raised to at least the cell it is reached from plus EPS, so after this every land cell has a strictly
    lower neighbour. `filled - z` is how deep water would stand before it overflows.
    ponytail: a pure-Python heap, ~0.2 s for 10 km at 30 m; a 20 km square is about 2 s. numba if it ever matters."""
    import numpy as np
    H, W = z.shape
    f = z.copy()
    done = np.zeros(z.shape, dtype=bool)
    pq = []
    for r in range(H):
        for c in range(W):
            if sea[r, c] or r in (0, H - 1) or c in (0, W - 1):
                heapq.heappush(pq, (f[r, c], r, c))
                done[r, c] = True
    while pq:
        e, r, c = heapq.heappop(pq)
        for a, b in N8:
            rr, cc = r + a, c + b
            if 0 <= rr < H and 0 <= cc < W and not done[rr, cc]:
                done[rr, cc] = True
                if f[rr, cc] < e + EPS:
                    f[rr, cc] = e + EPS
                heapq.heappush(pq, (f[rr, cc], rr, cc))
    return f


def steepest(f, dx: float, dy: float):
    """(direction index into N8, drop per metre) for every cell, on the filled surface. Off the window's edge is
    a drop of 1e9: an edge cell always leaves."""
    import numpy as np
    H, W = f.shape
    pad = np.pad(f, 1, constant_values=-1e9)
    drops = np.stack([(f - pad[1 + a:1 + a + H, 1 + b:1 + b + W]) / math.hypot(a * dy, b * dx) for a, b in N8])
    return drops.argmax(0), drops.max(0)


def accumulate(f, sea, k):
    """D8 upslope count, including the cell itself: highest first, each cell hands its count downhill."""
    import numpy as np
    H, W = f.shape
    acc = np.ones(f.shape)
    acc[sea] = 0
    for i in np.argsort(-f, axis=None, kind="stable"):
        r, c = divmod(int(i), W)
        if sea[r, c]:
            continue
        a, b = N8[k[r, c]]
        rr, cc = r + a, c + b
        if 0 <= rr < H and 0 <= cc < W:
            acc[rr, cc] += acc[r, c]
    return acc


def stuck(f, sea, drop) -> int:
    """Land cells off the edge with no lower neighbour. Zero after a correct fill; verify and the test hold it."""
    inner = ~sea
    inner[0, :] = inner[-1, :] = inner[:, 0] = inner[:, -1] = False
    return int((inner & (drop <= 0)).sum())


def compute(z, sea, dx: float, dy: float, rc: tuple[float, float]) -> dict:
    """Everything the pack keeps: the node's pixel, the largest flow within NEAR_M, and the square's shape."""
    import numpy as np
    f = fill(z, sea)
    k, drop = steepest(f, dx, dy)
    acc = accumulate(f, sea, k)
    depth = f - z
    rf, cf = rc                                     # the point, in pixel units (row, col) from the window's corner
    r, c = int(rf), int(cf)                         # the pixel it falls in
    H, W = z.shape
    if not (0 <= r < H and 0 <= c < W) or sea[r, c]:
        raise RuntimeError("the node's point is outside the square or on the sea")
    n = math.ceil(NEAR_M / min(dx, dy)) + 1
    r0, c0 = max(0, r - n), max(0, c - n)
    rows, cols = np.ogrid[r0:min(H, r + n + 1), c0:min(W, c + n + 1)]
    # A circle from the point itself to each pixel's centre; the point's own pixel always counts.
    within = np.hypot((rows + 0.5 - rf) * dy, (cols + 0.5 - cf) * dx) <= NEAR_M
    within[r - r0, c - c0] = True
    near = acc[r0:r + n + 1, c0:c + n + 1][within]
    land = ~sea
    px = dx * dy
    return {
        "upslope_m2": float(acc[r, c] * px), "upslope_near_m2": float(near.max() * px),
        "hollow_m": float(depth[r, c]), "height_m": float(z[r, c]),
        "pixel_m": [round(dx, 1), round(dy, 1)], "shape": [H, W], "near_m": NEAR_M,
        "sea_frac": float(sea.mean()), "filled_frac": float((depth[land] > 0.05).mean()) if land.any() else 0.0,
        "max_fill_m": float(depth.max()), "z_min": float(z[land].min()), "z_max": float(z[land].max()),
        "stuck": stuck(f, sea, drop),
    }


def cells_mask(shape, tr, crs, cells: set[str]):
    """True for the pixels whose centre lies in one of `cells` (res-8 ids), each placed by the grid's own transform and
    CRS. Only pixels inside the cells' bounding box are looked up."""
    import h3
    import numpy as np
    from rasterio.warp import transform
    H, W = shape
    mask = np.zeros(shape, dtype=bool)
    if not cells:
        return mask
    pts = [p for c in cells for p in h3.cell_to_boundary(c)]
    cols, rows = zip(*(~tr * xy for xy in zip(*transform("EPSG:4326", crs, [p[1] for p in pts], [p[0] for p in pts]))))
    box = [(r, c) for r in range(max(0, int(min(rows)) - 1), min(H, int(max(rows)) + 2))
           for c in range(max(0, int(min(cols)) - 1), min(W, int(max(cols)) + 2))]
    for (r, c), (lo, la) in zip(box, placed(tr, crs, box)):
        mask[r, c] = h3.latlng_to_cell(la, lo, 8) in cells
    return mask


def node_cells() -> set[str]:
    """The node's own cells: home plus the neighbours it has claimed, read as app/cells.py reads them
    (cells.own(cells.home(lat, lon), claims)) and never written. If the database does not answer, the home cell
    alone, with one warning line. Called by fetch and verify, never by the poll or the tests."""
    sys.path.insert(0, "/app")
    import cells  # noqa: PLC0415
    lat, lon, _ = aoi()
    home = cells.home(lat, lon)
    try:
        from db import db  # noqa: PLC0415
        with db() as con, con.cursor() as cur:
            cur.execute("SELECT cell FROM node_cells")
            return cells.own(home, {r["cell"] for r in cur.fetchall()})
    except Exception as e:  # noqa: BLE001 — the fetch still runs, on the home cell
        print(f"terrain: the node's claimed cells could not be read ({type(e).__name__}); using the home cell alone")
        return {home}


def lows(z, sea, dx: float, dy: float, tr, crs, own: set[str]) -> list[dict]:
    """The low points of this square inside `own`, from the same fill, routing and accumulation `compute` does, each
    with the `lat` and `lon` its pixel has in the grid."""
    f = fill(z, sea)
    k, _ = steepest(f, dx, dy)
    acc = accumulate(f, sea, k)
    low = low_points(acc, f - z, k, sea, cells_mask(z.shape, tr, crs, own), dx, dy)
    for q, (lo, la) in zip(low, placed(tr, crs, [(q["row"], q["col"]) for q in low])):
        q["lat"], q["lon"] = la, lo
    return low


def _downhill(k, sea, r: int, c: int, dx: float, dy: float) -> set[tuple[int, int]]:
    """The pixels water leaving (r, c) crosses within LOW_CHANNEL_M of it, the pixel itself included."""
    H, W = k.shape
    seen = {(r, c)}
    r0, c0 = r, c
    while not sea[r, c]:
        a, b = N8[k[r, c]]
        r, c = r + a, c + b
        if not (0 <= r < H and 0 <= c < W) or sea[r, c] or math.hypot((r - r0) * dy, (c - c0) * dx) > LOW_CHANNEL_M:
            break
        seen.add((r, c))
    return seen


def _reaches(path: set[tuple[int, int]], r: int, c: int) -> bool:
    """The path passes through (r, c) or the pixel beside it: two channels that meet one pixel apart are one."""
    return any((r + a, c + b) in path for a in (-1, 0, 1) for b in (-1, 0, 1))


def low_points(acc, depth, k, sea, inside, dx: float, dy: float) -> list[dict]:
    """Up to LOW_MAX places inside the mask where the most ground drains, largest first. A candidate is land in the
    mask with at least LOW_MIN_HA draining through it; it is skipped when a picked point is within LOW_APART_M, or
    when the water from one reaches the other within LOW_CHANNEL_M (one channel is one point)."""
    import numpy as np
    px = dx * dy
    ok = inside & ~sea & (acc * px >= LOW_MIN_HA * 1e4)
    rows, cols = np.nonzero(ok)
    order = np.argsort(-acc[rows, cols], kind="stable")
    out: list[dict] = []
    for i in order:
        r, c = int(rows[i]), int(cols[i])
        if any(math.hypot((r - p["row"]) * dy, (c - p["col"]) * dx) < LOW_APART_M for p in out):
            continue
        down = _downhill(k, sea, r, c, dx, dy)
        if any(_reaches(down, p["row"], p["col"]) or _reaches(_downhill(k, sea, p["row"], p["col"], dx, dy), r, c)
               for p in out):
            continue
        out.append({"id": f"lp{len(out) + 1}", "row": r, "col": c,
                    "upslope_m2": float(acc[r, c] * px), "hollow_m": float(depth[r, c])})
        if len(out) == LOW_MAX:
            break
    return out


def keep_ids(new: list[dict], old: list[dict]) -> list[str]:
    """The ids for `new` low points ({lat, lon}, largest first) given the `old` ones ({id, lat, lon}) of a result
    being replaced. A new point within LOW_APART_M of a not yet matched old point takes its id (the nearest first, in
    the new points' order); the rest take the smallest `lp<n>` that neither this run nor the old file used. With no
    old points the ids are the ranks, lp1, lp2, and so on. So a confirmation kept against an id stays at its place."""
    used = {str(o["id"]) for o in old if isinstance(o, dict) and "id" in o}
    free = [o for o in old if isinstance(o, dict) and all(k in o for k in ("id", "lat", "lon"))]
    out: list[str | None] = []
    for q in new:
        best = min(free, key=lambda o: metres(q["lat"], q["lon"], o["lat"], o["lon"]), default=None)
        if best is not None and metres(q["lat"], q["lon"], best["lat"], best["lon"]) <= LOW_APART_M:
            free.remove(best)
            out.append(str(best["id"]))
        else:
            out.append(None)
    taken, n = {i for i in out if i}, 0
    for i, v in enumerate(out):
        if v is None:
            n += 1
            while f"lp{n}" in used or f"lp{n}" in taken:
                n += 1
            out[i] = f"lp{n}"
            taken.add(out[i])
    return out  # type: ignore[return-value]


# ---------------------------------------------------------------- the drawing: contour lines and streams

def contours(z, sea, step: float) -> list[dict]:
    """[{"m": height, "line": [(row, col), …]}] at every multiple of `step`, by marching squares over the pixel
    centres. A pixel exactly on a level counts as above it, and the pieces are joined by the grid edge they cross,
    not by where they land, so no height breaks a line. A line that reaches neither the window's edge nor the sea
    ends where it began. No square with a sea corner is drawn in."""
    import numpy as np
    out: list[dict] = []
    land = ~sea
    if min(z.shape) < 2 or not land.any():
        return out
    dry = land[:-1, :-1] & land[:-1, 1:] & land[1:, :-1] & land[1:, 1:]
    for n in range(math.floor(z[land].min() / step) + 1, math.floor(z[land].max() / step) + 1):
        level = n * step
        up = (z >= level).astype(int)
        count = up[:-1, :-1] + up[:-1, 1:] + up[1:, :-1] + up[1:, 1:]
        joins: dict[tuple, list] = {}
        for r, c in np.argwhere(dry & (count > 0) & (count < 4)).tolist():
            top, right, bottom, left = (0, r, c), (1, r, c + 1), (0, r + 1, c), (1, r, c)   # 0 along a row, 1 down
            a, b, d, e = up[r, c], up[r, c + 1], up[r + 1, c + 1], up[r + 1, c]
            crossed = [edge for edge, differ in ((top, a != b), (right, b != d), (bottom, e != d), (left, a != e))
                       if differ]
            if len(crossed) == 4:       # a saddle: the middle of the square says which two corners are joined
                middle = z[r:r + 2, c:c + 2].mean() >= level
                pairs = [(top, right), (bottom, left)] if middle == bool(a) else [(top, left), (right, bottom)]
            else:
                pairs = [tuple(crossed)]
            for p, q in pairs:
                joins.setdefault(p, []).append(q)
                joins.setdefault(q, []).append(p)

        def at(edge):
            down, r, c = edge
            r2, c2 = r + down, c + 1 - down
            t = float((level - z[r, c]) / (z[r2, c2] - z[r, c]))
            return (r + t * (r2 - r), c + t * (c2 - c))

        # open lines first, from their ends; what is left is closed
        for start in sorted(joins, key=lambda e: (len(joins[e]), e)):
            if not joins[start]:
                continue
            walk = [start]
            while joins[walk[-1]]:
                here = walk[-1]
                after = joins[here].pop()
                joins[after].remove(here)
                walk.append(after)
            line: list = []
            for p in map(at, walk):
                if not line or p != line[-1]:
                    line.append(p)
            if len(line) > 1:
                out.append({"m": level, "line": line})
    return out


def streams(acc, k, sea, px_m2: float, least_ha: float = 1.0) -> list[list[tuple[int, int]]]:
    """Pixel paths along the flow directions, from where `least_ha` drains through down to the sea or the window's
    edge. The longest are walked first, and one that meets a drawn one ends on the pixel where it joins."""
    import numpy as np
    H, W = acc.shape
    wet = ~sea & (acc * px_m2 >= least_ha * 1e4)

    def after(p):
        a, b = N8[k[p]]
        q = (p[0] + a, p[1] + b)
        return q if 0 <= q[0] < H and 0 <= q[1] < W and not sea[q] else None

    pixels = [tuple(p) for p in np.argwhere(wet).tolist()]
    fed = {after(p) for p in pixels}
    paths = []
    for head in (p for p in pixels if p not in fed):
        path, seen, q = [head], {head}, after(head)     # `seen` is the path again, to ask of without walking it
        while q is not None and q not in seen:
            path.append(q)
            seen.add(q)
            q = after(q)
        paths.append(path)
    drawn: set = set()
    out = []
    for path in sorted(paths, key=len, reverse=True):
        join = next((i for i, p in enumerate(path) if p in drawn), len(path) - 1)
        drawn.update(path[:join + 1])
        if join > 0:
            out.append(path[:join + 1])
    return out


def drawing_window() -> tuple[float, float, int] | None:
    """(lat, lon, half-width) of the square the lines are drawn from: round the middle of the node's cell, so that no
    point of a line says where in the cell the house is, and 600 m narrower than the node's own square, so that it
    lies inside it. None when the square is too small to leave one."""
    import h3
    lat, lon, radius = aoi()
    mid = h3.cell_to_latlng(h3.latlng_to_cell(lat, lon, 8))
    return (mid[0], mid[1], radius - 600) if radius > 600 else None


def placed(tr, crs, points) -> list[tuple[float, float]]:
    """(lon, lat) of the centres of these (row, col) pixels, fractions of a pixel included. By the grid itself: it
    keeps its own pixel size, so it ends a part of a pixel past the square asked for or short of it, and a grid in
    metres is turned against north."""
    from rasterio.warp import transform
    xy = [tr * (c + 0.5, r + 0.5) for r, c in points]
    return list(zip(*transform(crs, "EPSG:4326", [x for x, _ in xy], [y for _, y in xy])))


def drawing(cov: dict, own: set[str]) -> dict | None:
    """Contour lines and streams as GeoJSON, for the square around the node's cells and 100 m more. The heights are
    read again in drawing_window(), and the water is routed over the whole of it, so a stream enters the square with
    the ground it has drained outside. `cells` names those the window covers wholly; None when it covers none.
    `half_m` is SQUARE_M when the lines also fill the square that far each way from the middle of the home cell, and
    None when the window ends too near for it or a height file has no height in a part of it. `step_m` comes from the
    ground round the cells alone, so it is the same with the square and without it."""
    import h3
    from rasterio.warp import transform_bounds
    at = drawing_window()
    if not at:
        return None
    lat, lon, radius = at
    dlat, dlon = degrees(lat, radius)
    cells = sorted(c for c in own
                   if all(abs(a - lat) <= dlat and abs(o - lon) <= dlon for a, o in h3.cell_to_boundary(c)))
    if not cells:
        return None
    z, sea, dx, dy, _, tr, crs = raster(cov, at)

    def around(points, more):
        """The pixels whose centres lie in the square round these (lat, lon) and `more` metres past it."""
        mlat, mlon = degrees(lat, more)
        s_, n_ = min(p[0] for p in points) - mlat, max(p[0] for p in points) + mlat
        w_, e_ = min(p[1] for p in points) - mlon, max(p[1] for p in points) + mlon
        x0, y0, x1, y1 = transform_bounds("EPSG:4326", crs, w_, s_, e_, n_)
        (left, top), (right, foot) = ~tr * (x0, y1), ~tr * (x1, y0)
        r0, r1 = max(0, math.ceil(top - 0.5)), min(z.shape[0], math.floor(foot - 0.5) + 1)
        c0, c1 = max(0, math.ceil(left - 0.5)), min(z.shape[1], math.floor(right - 0.5) + 1)
        return slice(r0, max(r0, r1)), slice(c0, max(c0, c1))

    pts = [p for c in cells for p in h3.cell_to_boundary(c)]
    near = part = around(pts, 100)
    up, side = degrees(lat, SQUARE_M)
    square = [(lat - up, lon - side), (lat + up, lon + side)]
    # a line ends on the centre of a pixel, so it reaches the square's side only with a height one pixel past it
    missing = cov["kind"] == "file" and sea[around(square, max(dx, dy))].any()
    half = SQUARE_M if radius >= SQUARE_M + 100 and not missing else None
    if half:
        part = around(pts + square, 100)
    r0, c0 = part[0].start, part[1].start
    f = fill(z, sea)
    k, _ = steepest(f, dx, dy)
    acc = accumulate(f, sea, k)
    land = z[near][~sea[near]]
    step = 5 if land.size and land.max() - land.min() > 60 else 2

    def feature(line, **props):
        return {"type": "Feature", "properties": props,
                "geometry": {"type": "LineString", "coordinates": [
                    [round(float(o), 6), round(float(a), 6)]
                    for o, a in placed(tr, crs, [(r0 + r, c0 + c) for r, c in line])]}}

    return {"cells": cells, "half_m": half, "step_m": step,
            "contours": {"type": "FeatureCollection",
                         "features": [feature(q["line"], m=q["m"]) for q in contours(z[part], sea[part], step)]},
            "streams": {"type": "FeatureCollection",
                        "features": [feature(p) for p in streams(acc[part], k[part], sea[part], dx * dy)]}}


# ---------------------------------------------------------------- the rain

RAIN_SQL = """SELECT sensor_id, sum(value), count(*), max(ts) FROM readings
              WHERE metric = 'fc_rain' AND sensor_id = ANY(%s)
                AND ts > now() AND ts <= now() + interval '24 hours'
              GROUP BY sensor_id"""


def pick(rows) -> dict | None:
    """One source's next 24 hours, never two added: BMKG and Open-Meteo step at 3 h and 1 h, and a sum over both
    would double the rain. `rows` is (sensor_id, mm, steps, last ts) per source."""
    by = {r[0]: r for r in rows if r[1] is not None}
    sid = next((s for s in SOURCES if s in by), None)
    if sid is None:
        return None
    _, mm, steps, last = by[sid]
    return {"source": sid, "mm": float(mm), "steps": int(steps), "until": last}


def rain() -> dict | None:
    try:
        import psycopg
        with psycopg.connect(os.environ["DATABASE_URL"]) as con, con.cursor() as cur:
            cur.execute(RAIN_SQL, (list(SOURCES),))
            return pick(cur.fetchall())
    except Exception as e:  # noqa: BLE001 — no forecast means no water figure, never no terrain
        log.info("terrain: no forecast rain to read (%s)", type(e).__name__)
        return None


def storm_line() -> dict | None:
    """The low point whose line speaks, from the node's own water answers: {"id", "line_mm", "days", "sector", "m"},
    the place as one of 8 sectors and whole hundreds of metres from the middle of the node's cell. None when no point
    has a line yet, when app/water.py cannot be imported, or when the database cannot be read (said once at info)."""
    try:
        for d in ("/app", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app")):
            if d not in sys.path:            # in the container the app is /app, otherwise a checkout's app/
                sys.path.insert(0, d)
        import psycopg
        from psycopg.rows import dict_row    # water.py reads its rows by column name
        import water
        with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as con, con.cursor() as cur:
            lines = water.lines(cur)
        pid = water.speaks(lines)
        point = next((p for p in water._low_points() if str(p["id"]) == pid), None) if pid else None
        got = water.where(point) if point else None
        if got is None:
            return None
        return {"id": pid, "line_mm": float(lines[pid]["line_mm"]), "days": int(lines[pid]["yes_days"]),
                "sector": got[0], "m": got[1]}
    except Exception as e:  # noqa: BLE001 — no line means no line readings, never fewer terrain readings
        if not _state["line_warned"]:
            log.info("terrain: no water line to read (%s)", type(e).__name__)
            _state["line_warned"] = True
        return None


# ---------------------------------------------------------------- the node's contract

def fetch(hc):                                                                  # noqa: ARG001  (the DEM is read on command)
    """Contract: (sensors, readings). Reads what `planetai run terrain fetch` computed, and joins the forecast.

    The terrain rows carry the computation's own timestamp, so a poll re-sends them and the database keeps one.
    The rain and the water are stamped on the hour: one row an hour, and a forecast that stops leaves an hour that
    stops moving, which the page shows as age."""
    r = result()
    if not r:
        if not _state["warned"]:
            log.info("terrain: nothing computed for this point yet: planetai run terrain fetch")
            _state["warned"] = True
        return [], []
    if r["dem"]["kind"] == "file" and not os.getenv("TERRAIN_DEM_LICENCE"):
        return [], []           # an operator's DEM with no licence typed in now: computed, never shown
    lat, lon, radius = aoi()
    t = datetime.fromisoformat(r["computed_at"])
    p = r["point"]
    readings = [(t, "terrain-point", "terrain_upslope_ha", round(p["upslope_m2"] / 1e4, 2)),
                (t, "terrain-point", "terrain_upslope_near_ha", round(p["upslope_near_m2"] / 1e4, 2)),
                (t, "terrain-point", "terrain_hollow_m", round(p["hollow_m"], 2))]
    fc = rain()
    meta = {"dem": r["dem"], "radius_m": radius, "pixel_m": p["pixel_m"], "near_m": p["near_m"],
            "release": r.get("release"),
            "attribution": os.getenv("TERRAIN_DEM_LICENCE") if r["dem"]["kind"] == "file" else ATTRIBUTION}
    if fc:
        hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        readings += [(hour, "terrain-point", "rain_24h_mm", round(fc["mm"], 1)),
                     # an upper bound: as if none of it soaks in, which the sentence says
                     (hour, "terrain-point", "water_24h_m3", round(fc["mm"] / 1000 * p["upslope_m2"]))]
        line = storm_line()
        if line:                       # where the rain has to reach for water to stand at the low point that speaks
            readings += [(hour, "terrain-point", "water_line_mm", round(line["line_mm"], 1)),
                         (hour, "terrain-point", "water_line_days", line["days"]),
                         (hour, "terrain-point", "water_line_sector", line["sector"]),
                         (hour, "terrain-point", "water_line_m", line["m"])]
        meta["rain"] = {"source": fc["source"], "steps": fc["steps"],
                        "until": fc["until"].isoformat() if hasattr(fc["until"], "isoformat") else fc["until"]}
    kind = {"glo30": "Copernicus DEM GLO-30", "glo90": "Copernicus DEM GLO-90"}.get(r["dem"]["kind"], "the operator's DEM")
    sensor = {"sensor_id": "terrain-point", "source": "terrain",
              "name": f"Ground within {radius // 1000} km ({kind}, {p['pixel_m'][0]:.0f} m)",
              "lat": lat, "lon": lon, "indoor": False, "local": False,
              "kind": "model", "scale": "city", "cadence": "PT1H", "meta": meta}
    return [sensor], readings
