"""What the Place door asks, answered with no database: a made-up kilometre over the open ocean, built with the node's
own cells, ranks and words. Read by tools/next_serve.py."""
import io
import math
import random

import h3
from PIL import Image, ImageDraw

import frame
import ground
import kilometre

SEA = (-21.5, 80.3)
MID = ground.middle(*SEA)
FRAME = frame.frame(SEA, [h3.latlng_to_cell(*SEA, 8)])
AS_OF, MAP_AT, SEEN_AT = "2026-10-06T06:00:00+00:00", "2026-09-06", "2026-09-07"
YEARS = (2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025)
def _named() -> list:
    """Forty made-up places with a name, each with where it stands: more of them where the roofs crowd."""
    groups = {"eating": (11, ("Warung", "Kopi", "Dapur")), "shops": (16, ("Toko", "Kios")), "staying": (6, ("Losmen",)),
              "services": (4, ("Bengkel",)), "worship": (3, ("Pura",))}
    words = ("Ombak", "Karang", "Teluk", "Layar", "Segara", "Arus", "Pasir", "Camar", "Perahu", "Jangkar", "Suar", "Mutiara",
             "Bintang", "Nyiur", "Rumput", "Kerang")
    rng, out = random.Random(11), []
    for group, (n, kinds) in groups.items():
        for i in range(n):
            x, y = rng.gauss(rng.choice((-90, 380, -430)), 210), rng.gauss(rng.choice((60, 320, -330)), 210)
            out.append({"name": f"{kinds[i % len(kinds)]} {words[(i * 3 + len(out)) % len(words)]}", "group": group,
                        "at": [round(max(-650, min(650, x))), round(max(-650, min(650, y)))]})
    out[0]["name"] = "Warung <b>Ombak</b>"
    return out


PLACES = _named()


def _bent(rng, x, y, heading, length: int) -> list:
    """A road that bends as it goes, a point every 20 m."""
    out = [(x, y)]
    turn = rng.uniform(-.03, .03)
    for i in range(length // 20):
        if i % 9 == 0:
            turn = rng.uniform(-.09, .09)
        heading += turn
        x, y = x + 20 * math.cos(heading), y + 20 * math.sin(heading)
        out.append((x, y))
    return out


def _blob(rng, x, y, r) -> list:
    ring = [(x + r * rng.uniform(.55, 1.35) * math.cos(i * math.pi / 6), y + r * rng.uniform(.55, 1.35) * math.sin(i * math.pi / 6))
            for i in range(12)]
    return ring + ring[:1]


def _within(ring: list, x: float, y: float) -> bool:
    return sum((a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) / (b[1] - a[1]) * (b[0] - a[0])
               for a, b in zip(ring, ring[1:])) % 2 == 1


def _ground() -> dict:
    """Invented shapes over the open ocean, in the frame's metres: bent roads, patches of green and water, and roofs of
    mixed sizes that crowd in some places and thin out in others. The same every run."""
    rng = random.Random(7)
    roads = [_bent(rng, -1250, y, rng.uniform(-.25, .25), 2500) for y in (-720, -260, 90, 520, 840)]
    roads += [_bent(rng, x, -1200, math.pi / 2 + rng.uniform(-.25, .25), 2400) for x in (-640, -130, 300, 760)]
    lanes = []
    for road in roads:
        for k in range(3, len(road) - 3, 5):
            x, y = road[k]
            dx, dy = road[k + 1][0] - x, road[k + 1][1] - y
            lanes.append(_bent(rng, x, y, math.atan2(dy, dx) + rng.choice((-1, 1)) * rng.uniform(1.2, 1.9), rng.randrange(100, 340, 20)))
    green = [_blob(rng, x, y, r) for x, y, r in ((-420, 330, 120), (230, -430, 150), (560, 250, 90), (-160, -120, 55),
                                                 (80, 340, 60), (-760, -380, 210), (690, -720, 190), (300, 820, 150),
                                                 (-520, 40, 110), (20, -520, 130), (740, 640, 170), (-280, 760, 140))]
    water = [_blob(rng, 430, -110, 60), _blob(rng, -680, 640, 100)]
    crowds = ((-90, 60, 330, 1.0), (380, 320, 240, .85), (-430, -330, 260, .75), (150, -760, 300, .5), (-720, 150, 260, .3))
    roofs, taken = [], {}
    for line in [*roads, *lanes]:
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            heading = math.atan2(y1 - y0, x1 - x0)
            for _ in range(34):
                t, off = rng.random(), rng.choice((-1, 1)) * rng.uniform(11, 74)
                x, y = x0 + (x1 - x0) * t - off * math.sin(heading), y0 + (y1 - y0) * t + off * math.cos(heading)
                crowd = .22 + sum(w * math.exp(-((x - a) ** 2 + (y - b) ** 2) / r ** 2) for a, b, r, w in crowds)
                if math.hypot(x, y) > 1150 or rng.random() > crowd or any(_within(g, x, y) for g in green + water):
                    continue
                big = rng.random() < .03
                w, h = (rng.uniform(22, 40), rng.uniform(14, 24)) if big else (rng.uniform(7, 17), rng.uniform(6, 12))
                reach = math.hypot(w, h) * .46
                spot = (int(x // 48), int(y // 48))
                near = [r for i in (-1, 0, 1) for j in (-1, 0, 1) for r in taken.get((spot[0] + i, spot[1] + j), ())]
                if any(math.hypot(x - a, y - b) < reach + c for a, b, c in near):
                    continue
                taken.setdefault(spot, []).append((x, y, reach))
                c, s = math.cos(heading), math.sin(heading)
                ring = [(x + a * c - b * s, y + a * s + b * c) for a, b in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
                roofs.append((x, y, w * h, ring + ring[:1]))
    return {"roofs": roofs, "roads": roads, "lanes": lanes, "green": green, "water": water}


GROUND = _ground()


def _cell_at(res: int):
    """Which cell a point in frame metres falls in: the frame is near enough flat over two kilometres."""
    x0, y0 = FRAME.metres(SEA[1], SEA[0])
    east, north = FRAME.metres(SEA[1] + .01, SEA[0])[0] - x0, FRAME.metres(SEA[1], SEA[0] + .01)[1] - y0
    return lambda x, y: h3.latlng_to_cell(SEA[0] + (y - y0) / north * .01, SEA[1] + (x - x0) / east * .01, res)


def _cells(size: str) -> list:
    res = kilometre.SIZES[size]
    ids, at = kilometre.touching(MID, 1000, res), _cell_at(res)
    sums = {cid: {"map": 0, "roof": 0, "green": 0, "water": 0, "road_m": 0, "path_m": 0} for cid in ids}

    def add(x, y, key, by):
        cid = at(x, y)
        if cid in sums:
            sums[cid][key] += by
    for x, y, area, _ in GROUND["roofs"]:
        add(x, y, "map", 1)
        add(x, y, "roof", area)
    for key, lines in (("road_m", GROUND["roads"]), ("path_m", GROUND["lanes"])):
        for line in lines:
            for a, b in zip(line, line[1:]):
                add((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, key, 20)
    for i in range(-110, 111):                                     # a point every 10 m for green and water
        for j in range(-110, 111):
            for key in ("green", "water"):
                if any(_within(g, i * 10, j * 10) for g in GROUND[key]):
                    add(i * 10, j * 10, key, 100)
    rows = []
    for n, cid in enumerate(ids, 1):
        ring = [[round(v) for v in FRAME.metres(lng, lat)] for lat, lng in h3.cell_to_boundary(cid)]
        far = max((x * x + y * y) ** .5 for x, y in ring)
        inside = 100 if far < 1000 else 70 if far < 1100 else 30
        have, area = sums[cid], h3.cell_area(cid, unit="m^2")
        roof = min(70, round(have["roof"] / area * 100))
        water = min(100 - roof, round(have["water"] / area * 100))
        road = min(100 - roof - water, round((have["road_m"] * 6 + have["path_m"] * 3) / area * 100))
        green = min(100 - roof - water - road, round(have["green"] / area * 100) + (n * 11) % 31 + 8)
        share = dict(zip(kilometre.SHARES, kilometre.hundred([roof, green, road, water, 100 - roof - green - road - water])))
        seen = have["map"] + round(have["map"] * ((n * 5) % 9) / 16) + n % 3
        rows.append({"n": n, "inside": inside, "outline": ring + ring[:1], "map": have["map"], "satellite": seen,
                     "only_satellite": seen - have["map"], "road_m": have["road_m"], "path_m": have["path_m"], "names": [],
                     "share": share, "area": 1})
    by = dict(zip(ids, rows))
    for place in PLACES:
        cid = at(*place["at"])
        if cid in by:
            by[cid]["names"].append({"name": place["name"], "group": place["group"]})
    SORTED[size] = kilometre.rank(rows)
    for r in rows:
        r.pop("area")
        key = kilometre.kind(r)
        r["kind"] = {"key": key, **kilometre.KINDS[key]}
    return rows


SORTED = {}
LIST = {size: _cells(size) for size in kilometre.SIZES}


def _kilometre(q: dict) -> dict:
    size = (q.get("cells") or ["small"])[0]
    rows = LIST[size]
    whole = {k: sum(r[k] for r in rows) for k in ("map", "satellite", "only_satellite", "road_m", "path_m")}
    whole["mapped_of_hundred"] = round(100 * (whole["satellite"] - whole["only_satellite"]) / whole["satellite"])
    names = [{"group": g, "word": w, "n": len(p), "places": p} for g, w in kilometre.GROUPS.items()
             if (p := [{"name": x["name"], "cell": r["n"]} for r in rows for x in r["names"] if x["group"] == g])]
    sides = {k: ground._edge_m(h3.latlng_to_cell(*MID, res)) for k, res in kilometre.SIZES.items()}
    return {"as_of": AS_OF, "cells": size, "edge_m": sides[size], "sides": sides,
            "kinds": kilometre.tally(rows), "sorted": SORTED[size],
            "radius_m": 1000, "map_at": MAP_AT, "satellite_at": SEEN_AT, "whole": whole, "list": rows, "names": names,
            "empty": [{"group": g, "word": kilometre.ONE[g]} for g in ("health", "school")]}


def _plan(q: dict) -> dict:
    """GET /place/kilometre/plan: the same invented ground over the whole circle, the lines cut where they leave it."""
    def inside(p):
        return math.hypot(*p) <= 1000

    def pts(ring):
        return [[round(x), round(y)] for x, y in ring]

    def lines(of):
        out = []
        for line in of:
            run = []
            for p in [*line, None]:
                if p is not None and inside(p):
                    run.append(p)
                    continue
                if len(run) > 1:
                    out.append(pts(run))
                run = []
        return out
    areas = {key: [[pts(r)] for r in GROUND[key] if all(map(inside, r))] for key in ("green", "water")}
    roofs = [ring for *_, ring in GROUND["roofs"] if all(map(inside, ring))]
    node_cell = h3.latlng_to_cell(*SEA, 8)
    ring = [[round(v) for v in FRAME.metres(lng, lat)] for lat, lng in h3.cell_to_boundary(node_cell)]
    return {"as_of": AS_OF, "radius_m": 1000, "map_at": MAP_AT, "satellite_at": SEEN_AT,
            "cell": {"edge_m": ground._edge_m(node_cell), "outline": ring + ring[:1]},
            "buildings": [[pts(r)] for i, r in enumerate(roofs) if i % 6], "only_satellite": [[pts(r)] for r in roofs[::6]],
            "roads": lines(GROUND["roads"]), "paths": lines(GROUND["lanes"]), **areas, "streams": [], "places": PLACES, "left_out": {}}


def _cell_file(size: str, n: int, kind: str):
    ring = LIST[size][n - 1]["outline"]
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, y1, w, h = min(xs), max(ys), max(xs) - min(xs), max(ys) - min(ys)
    at = [(x - x0, y1 - y) for x, y in ring]

    def path(points, close="Z"):
        return "M" + " ".join(f"{x - x0:.0f},{y1 - y:.0f}" for x, y in points) + close
    if kind == "svg":                                   # what stands in this cell, on paper as the node draws it
        roofs = [path(r) for x, y, _, r in GROUND["roofs"] if _within(ring, x, y)]
        lines = [path(part, "") for line in GROUND["roads"] + GROUND["lanes"]
                 if len(part := [p for p in line if _within(ring, *p)]) > 1]
        body = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
                f'<path fill="white" stroke="gray" d="M{" ".join(f"{x},{y}" for x, y in at)}Z"/>'
                f'<path fill="none" stroke="silver" stroke-width="5" d="{"".join(lines)}"/>'
                f'<path fill="gray" d="{"".join(roofs)}"/></svg>')
        return body.encode(), "image/svg+xml"
    img = Image.new("RGB", (w * 2, h * 2), "white")
    ImageDraw.Draw(img).polygon([(x * 2, y * 2) for x, y in at], outline="gray")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue(), "image/png"


def _year(q: dict):
    y = int((q.get("year") or [YEARS[-1]])[0])
    size = 360
    noise = Image.effect_noise((45, 45), 40).resize((size, size)).convert("RGB")
    pic = Image.blend(noise, Image.new("RGB", (size, size), (40, 70, 45)), .6)
    draw = ImageDraw.Draw(pic)
    for i in range((y - YEARS[0] + 2) * 22):
        x, z = (i * 97) % size, (i * 53 + i // 7 * 29) % size
        draw.rectangle([x, z, x + 7, z + 5], fill=(150, 140, 126))
    out = io.BytesIO()
    pic.save(out, "PNG")
    return out.getvalue(), "image/png"


def _earth(q: dict) -> dict:
    rows = [{"year_a": a, "year_b": a + 1, "hectares_over_threshold": float(60 + (i * 47) % 110)} for i, a in enumerate(YEARS[:-1])]
    rows.append({"year_a": YEARS[0], "year_b": YEARS[-1], "hectares_over_threshold": 214.5})
    for row in rows:                                   # of the circle's 314 hectares
        row.update(share_over_threshold=round(row["hectares_over_threshold"] / 314.16, 4), radius_m=1000)
    return {"enabled": True, "years": list(YEARS), "imagery": {"sentinel": list(YEARS), "landsat": [], "built": []},
            "changes": rows, "attribution": "Made-up years, for the browser check."}


def _gaps(q: dict) -> dict:
    whole = _kilometre(q)["whole"]
    return {"map": whole["map"], "satellite": whole["satellite"], "only_satellite": whole["only_satellite"], "untyped": 612,
            "no_hours": 4, "unnamed_places": 2, "unnamed_roads": 7, "empty": ["health", "school"], "map_at": MAP_AT, "satellite_at": SEEN_AT}


def _request(size: str, n: int):
    return lambda q: {"text": kilometre.request((q.get("pack") or [""])[0], q["layer"][0]).replace("{cell}", "made-up-cell")}


def _sheet(shape: str):
    """GET /frame/<shape>?sheet=1 for a node of one cell: the invented ground cut to the square the page draws on."""
    def answer(q: dict) -> dict:
        home = frame.frame(SEA, [h3.latlng_to_cell(*SEA, 8)], frame.SHEET_M)

        def inside(points):
            return all(abs(x) <= home.half and abs(y) <= home.half for x, y in points)

        def whole(rings):
            return [[[round(x), round(y)] for x, y in r] for r in rings if inside(r)]
        polygons = whole({"buildings": [r for *_, r in GROUND["roofs"]], "green": GROUND["green"], "water": GROUND["water"]}.get(shape, []))
        lines = [[[round(x), round(y)] for x, y in line if inside([(x, y)])] for line in GROUND["roads"] + GROUND["lanes"]] if shape == "roads" else []
        return frame._answer(home, shape, polygons, [p for p in lines if len(p) > 1], ["made-up ground, for the browser check"]) | {"half": home.half}
    return answer


ROUTES = {f"/frame/{shape}": _sheet(shape) for shape in ("buildings", "green", "water", "roads")} | {"/place/kilometre": _kilometre, "/place/kilometre/plan": _plan, "/place/gaps": _gaps, "/earth": _earth, "/earth/frame.png": _year}
for _size, _rows in LIST.items():
    for _r in _rows:
        for _kind in ("svg", "png"):
            ROUTES[f"/place/kilometre/{_size}/{_r['n']}.{_kind}"] = lambda q, s=_size, n=_r["n"], k=_kind: _cell_file(s, n, k)
        ROUTES[f"/place/kilometre/{_size}/{_r['n']}/request"] = _request(_size, _r["n"])
