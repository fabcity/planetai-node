"""What the map lacks round the node, as counts. `planetai run place gaps` writes them up and GET /place/gaps sends
them, so the two cannot disagree. Every figure is of what lies within PLACE_RADIUS_M (the rows marked `counted`).
No name and no coordinate is returned."""

# what the place pack calls a use, and the group the answer files it under
GROUPS = {"food": "eating", "market": "market", "retail": "shops", "education": "school", "health": "health",
          "worship": "worship", "services": "services", "lodging": "staying"}


def counts(cur, radius_m: int) -> dict:
    """The figures, from a cursor on the node's database. `radius_m` is the circle the place pack counted in: the rows
    carry the mark already. A figure with nothing behind it is None, never 0."""
    def row(sql):
        cur.execute(sql)
        got = cur.fetchone()
        return list(got.values()) if isinstance(got, dict) else list(got)

    def held(table):
        return row(f"SELECT to_regclass('{table}') IS NOT NULL")[0]

    out = dict.fromkeys(("map", "satellite", "only_satellite", "untyped", "no_hours", "unnamed_places",
                         "unnamed_roads"))
    out.update(empty=[], map_at=None, satellite_at=None)
    if held("place_features"):
        at = row("SELECT max(fetched_at) FROM place_features")[0]
        if at is None and held("place_runs"):          # a fetch that found nothing is still a fetch
            at = row("SELECT max(run_at) FROM place_runs")[0]
        if at is not None:
            out["map_at"] = at.date().isoformat()
            (out["map"], out["untyped"], out["no_hours"], out["unnamed_places"], out["unnamed_roads"]) = row("""
                SELECT count(*) FILTER (WHERE kind='building') AS a,
                       count(*) FILTER (WHERE kind='building' AND coalesce(tags->>'building','yes')='yes') AS b,
                       count(*) FILTER (WHERE kind='poi' AND name IS NOT NULL AND NOT (tags ? 'opening_hours')) AS c,
                       count(*) FILTER (WHERE kind='poi' AND name IS NULL) AS d,
                       count(*) FILTER (WHERE kind='road' AND name IS NULL AND tags->>'highway'
                                        IN ('residential','tertiary','secondary','primary','unclassified')) AS e
                FROM place_features WHERE counted""")
            # a school drawn as a building with no point of its own is on the map too
            cur.execute("SELECT DISTINCT category FROM place_features WHERE counted AND category IS NOT NULL")
            there = {(r["category"] if isinstance(r, dict) else r[0]) for r in cur.fetchall()}
            out["empty"] = [group for category, group in GROUPS.items() if category not in there]
    if held("place_buildings_sat"):
        n, at = row("SELECT count(*), max(fetched_at) FROM place_buildings_sat "
                    "WHERE counted AND source='open_buildings_v3'")
        if n:
            out["satellite"], out["satellite_at"] = n, at.date().isoformat()
            if out["map"] is not None:
                # no map building within 3 m. geometry, not geography: a cast would skip the spatial index
                out["only_satellite"] = row("""
                    SELECT count(*) FROM place_buildings_sat s WHERE s.counted AND source='open_buildings_v3'
                      AND NOT EXISTS (SELECT 1 FROM place_features f WHERE f.counted AND f.kind='building'
                                      AND ST_DWithin(f.geom, s.geom, 0.00003))""")[0]
    return out
