"""app/kilometre.py without a database: which cells touch the circle, the five shares, the kind of a cell and how it
stands among the others.

The place is made up, in the open sea.
Run: PYTHONPATH=app PACKS_DIR=packs python3 tests/test_kilometre.py
"""
import math
import sys

sys.path.insert(0, "app")
import h3                  # noqa: E402
import ground              # noqa: E402
import kilometre           # noqa: E402

LAT, LON = -34.21137, -23.77713
MID = ground.middle(LAT, LON)
KY = 6371007.2 * math.pi / 180
KX = KY * math.cos(math.radians(MID[0]))


def metres(lat, lon):
    return (lon - MID[1]) * KX, (lat - MID[0]) * KY


def reach(cell):
    """How near the cell comes to the middle, by points along its sides."""
    ring = [metres(*p) for p in h3.cell_to_boundary(cell)]
    return min(math.hypot(a[0] + (b[0] - a[0]) * i / 200, a[1] + (b[1] - a[1]) * i / 200)
               for a, b in zip(ring, ring[1:] + ring[:1]) for i in range(201))


# ---------------------------------------------------------------- every cell that touches the circle, middle first
for res in (9, 10):
    got = kilometre.touching(MID, 1000, res)
    assert len(got) == len(set(got)) and all(h3.get_resolution(c) == res for c in got)
    middle = h3.latlng_to_cell(*MID, res)
    assert got[0] == middle, "numbered from the middle outwards"
    far = [math.hypot(*metres(*h3.cell_to_latlng(c))) for c in got]
    assert all(b >= a - 1 for a, b in zip(far, far[1:]))
    for c in h3.grid_disk(middle, 25):
        d = 0 if c == middle else reach(c)
        if d < 995:
            assert c in got, "a cell that touches the circle is missing"
        if d > 1005:
            assert c not in got, "a cell outside the circle is in"

# ---------------------------------------------------------------- five whole numbers that make 100
for counts in ([1, 1, 1, 0, 0], [1, 1, 1, 1, 1], [997, 1, 1, 1, 0], [333, 333, 333, 0, 1], [0, 0, 0, 0, 7]):
    got = kilometre.hundred(counts)
    assert len(got) == 5 and sum(got) == 100 and all(isinstance(v, int) and v >= 0 for v in got)
    assert all(abs(v - 100 * n / sum(counts)) < 1 for v, n in zip(got, counts))
assert kilometre.hundred([1, 1, 1, 0, 0]) == [34, 33, 33, 0, 0]


# ---------------------------------------------------------------- the kind, in three languages
def row(inside=100, roof=0, green=0, road=0, water=0, **more):
    return {"inside": inside, "share": {"roof": roof, "green": green, "road": road, "water": water,
                                        "open": 100 - roof - green - road - water}, **more}


for made, key in ((row(inside=40, roof=60), "outside"), (row(water=55), "water"), (row(roof=40), "built"),
                  (row(roof=18, green=44), "houses"), (row(roof=18, green=10), "mixed"), (row(green=70), "green"),
                  (row(roof=2, green=3), "open")):
    assert kilometre.kind(made) == key, (key, kilometre.kind(made))
assert kilometre.kind(row(roof=18, green=44) | {"held": False}) == "part", "not fetched in whole says so"
for words in [*kilometre.KINDS.values(), *kilometre.GROUPS.values(), *kilometre.ONE.values()]:
    assert set(words) == {"en", "id", "es"} and all(words.values())
assert set(kilometre.ONE) <= set(kilometre.GROUPS)


# ---------------------------------------------------------------- how many of the other cells have less
def cell(n, inside, map_, road_m, roof, green):
    return row(inside=inside, roof=roof, green=green, n=n, map=map_, road_m=road_m) | {
        "only_satellite": None, "path_m": n, "names": [{"name": "x", "group": "eating"}] * (n % 3)}


rows = [cell(1, 100, 5, 40, 10, 50), cell(2, 100, 5, 40, 10, 50), cell(3, 100, 2, 0, 0, 80),
        cell(4, 100, 9, 90, 30, 10), cell(5, 40, 0, 0, 0, 0), cell(6, 50, 1, 500, 1, 1),
        cell(7, 100, 0, 0, 0, 0) | {"held": False}]
had = kilometre.rank(rows)
base = lambda r: {k: r["less"][k] for k in ("map", "road_m", "roof", "green")}
assert had["map"] == [1, 2, 5, 5, 9] and had["road_m"] == [0, 40, 40, 90, 500], "the ranked cells, in order"
assert "only_satellite" not in had and "only_satellite" not in rows[0]["less"], "no count, no rank by it"
assert had["names"] == [0, 0, 1, 1, 2] and had["path_m"] == [1, 2, 3, 4, 6]
assert rows[0]["less"]["names"] == 2 and rows[1]["less"]["path_m"] == 1
assert base(rows[0]) == base(rows[1]) == {"map": 2, "road_m": 1, "roof": 2, "green": 2}, rows[0]["less"]
assert base(rows[3]) == {"map": 4, "road_m": 3, "roof": 4, "green": 1}
assert base(rows[5]) == {"map": 0, "road_m": 4, "roof": 1, "green": 0}, "half inside is counted"
assert rows[4]["less"] is None, "a cell less than half inside is not ranked"
assert rows[6]["less"] is None, "nor one the node does not hold in whole"
print("test_kilometre ok")
