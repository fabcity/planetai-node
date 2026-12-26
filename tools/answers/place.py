"""What the Place door asks, answered with no database: a made-up kilometre over the open ocean, built with the node's
own cells, ranks and words. Read by tools/next_serve.py."""
import io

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
NAMES = {"eating": ["Warung <b>Ombak</b>", "Kopi Karang", "Dapur Teluk"], "shops": ["Toko Layar"], "worship": ["Pura Segara"],
         "services": ["Bengkel Arus"]}


def _cells(size: str) -> list:
    rows = []
    for n, cid in enumerate(kilometre.touching(MID, 1000, kilometre.SIZES[size]), 1):
        ring = [[round(v) for v in FRAME.metres(lng, lat)] for lat, lng in h3.cell_to_boundary(cid)]
        far = max((x * x + y * y) ** .5 for x, y in ring)
        inside = 100 if far < 1000 else 70 if far < 1100 else 30
        built = (n * 7) % 41 + (3 if size == "small" else 1)
        share = dict(zip(kilometre.SHARES, kilometre.hundred([built, (n * 11) % 47 + 8, 4 + n % 9, n % 5, 20 + n % 13])))
        seen = built + (n * 5) % 19
        rows.append({"n": n, "inside": inside, "outline": ring + ring[:1], "map": built, "satellite": seen,
                     "only_satellite": seen - built, "road_m": (n * 83) % 900, "path_m": (n * 37) % 120, "names": [],
                     "share": share, "area": 1})
    for i, (group, names) in enumerate(NAMES.items()):
        for j, name in enumerate(names):
            rows[(i * 5 + j * 3) % len(rows)]["names"].append({"name": name, "group": group})
    kilometre.rank(rows)
    for r in rows:
        r.pop("area")
        key = kilometre.kind(r)
        r["kind"] = {"key": key, **kilometre.KINDS[key]}
    return rows


LIST = {size: _cells(size) for size in kilometre.SIZES}


def _kilometre(q: dict) -> dict:
    size = (q.get("cells") or ["small"])[0]
    rows = LIST[size]
    whole = {k: sum(r[k] for r in rows) for k in ("map", "satellite", "only_satellite", "road_m", "path_m")}
    whole["mapped_of_hundred"] = round(100 * (whole["satellite"] - whole["only_satellite"]) / whole["satellite"])
    names = [{"group": g, "word": w, "n": len(p), "places": p} for g, w in kilometre.GROUPS.items()
             if (p := [{"name": x["name"], "cell": r["n"]} for r in rows for x in r["names"] if x["group"] == g])]
    return {"as_of": AS_OF, "cells": size, "edge_m": ground._edge_m(h3.latlng_to_cell(*MID, kilometre.SIZES[size])),
            "radius_m": 1000, "map_at": MAP_AT, "satellite_at": SEEN_AT, "whole": whole, "list": rows, "names": names,
            "empty": [{"group": g, "word": kilometre.ONE[g]} for g in ("health", "school")]}


def _cell_file(size: str, n: int, kind: str):
    ring = LIST[size][n - 1]["outline"]
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, y1, w, h = min(xs), max(ys), max(xs) - min(xs), max(ys) - min(ys)
    at = [(x - x0, y1 - y) for x, y in ring]
    roofs = [(w * (.2 + .15 * (i % 4)), h * (.25 + .17 * (i % 3))) for i in range(3 + n % 9)]
    if kind == "svg":
        body = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
                f'<path fill="none" stroke="gray" d="M{" ".join(f"{x},{y}" for x, y in at)}Z"/>'
                + "".join(f'<path fill="gray" d="M{x:.0f},{y:.0f}h{w / 14:.0f}v{h / 16:.0f}h-{w / 14:.0f}Z"/>' for x, y in roofs) + "</svg>")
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
    return {"enabled": True, "years": list(YEARS), "imagery": {"sentinel": list(YEARS), "landsat": [], "built": []},
            "changes": rows, "attribution": "Made-up years, for the browser check."}


def _gaps(q: dict) -> dict:
    whole = _kilometre(q)["whole"]
    return {"map": whole["map"], "satellite": whole["satellite"], "only_satellite": whole["only_satellite"], "untyped": 612,
            "no_hours": 4, "unnamed_places": 2, "unnamed_roads": 7, "empty": ["health", "school"], "map_at": MAP_AT, "satellite_at": SEEN_AT}


def _request(size: str, n: int):
    return lambda q: {"text": kilometre.request((q.get("pack") or [""])[0], q["layer"][0]).replace("{cell}", "made-up-cell")}


ROUTES = {"/place/kilometre": _kilometre, "/place/gaps": _gaps, "/earth": _earth, "/earth/frame.png": _year}
for _size, _rows in LIST.items():
    for _r in _rows:
        for _kind in ("svg", "png"):
            ROUTES[f"/place/kilometre/{_size}/{_r['n']}.{_kind}"] = lambda q, s=_size, n=_r["n"], k=_kind: _cell_file(s, n, k)
        ROUTES[f"/place/kilometre/{_size}/{_r['n']}/request"] = _request(_size, _r["n"])
