# terrain — where the rain goes

The node reads its own square of elevation once, fills the hollows, and routes water downhill across it. Two
numbers come out for the node's point: how much ground drains through it, and how deep water would stand there
before it runs on. Every poll multiplies the first by the rain the forecast puts on the next day. The household
decides what to clear, lift or move before tonight. The pack only says where the water is likely to go.

```
planetai run terrain coverage    # which elevation this point would use, before anything is downloaded
planetai run terrain fetch       # read the square (about half a megabyte), fill, route, keep the result
planetai run terrain verify      # six checks, and the one that fails if the fill breaks
```

Then add `water` to `NODE_ISSUES` to see it on the page.

## The elevation, and its licence

**Copernicus DEM GLO-30**, one-degree Cloud-Optimized GeoTIFFs in `s3://copernicus-dem-30m`, read anonymously over
HTTPS. The AWS copy is the 2021 release. Newer releases are only on the Copernicus Data Space, and the Data Space
instance (GLO-30-R) is licensed for non-commercial use only. This pack reads the AWS files and nothing else.

The AWS files are **COP-DEM-GLO-30-F**, under the *Licence for the use of the Copernicus WorldDEM-30*: reproduction,
distribution and adaptation, free, worldwide, no time limit. In return, every number this pack shows carries the
derived-data notice and the no-liability sentence (`attribution` in `pack.yaml`), and anyone the node passes it
to is bound by the same two (Art. 6e). The registry entry is `environmental/planet/copernicus-dem-glo30`.

Where the 30 m tile is not public, the pack uses **GLO-90**. On 23 October 2026 the 90 m bucket had 25 tiles the
30 m one lacked, all in the Caucasus (Georgia, Armenia, Azerbaijan). Where neither bucket has the node's tile, it is
open sea or nothing was published, and the pack says so.

**Your own DEM** (a drone survey, a national LiDAR) goes in `TERRAIN_DEM_PATH`, and its licence, in words, in
`TERRAIN_DEM_LICENCE`. With the licence blank the node computes from the file and sends no rows: a survey you paid
for is not automatically yours to publish. The licence is read on every poll, so clearing it stops new rows at the
next one. Changing `TERRAIN_DEM_PATH` does too, until `fetch` runs on the new file. Rows already stored stay in this node's database, like any source's, and the issue keeps showing the last
one with its age.

## The arithmetic

numpy and a heap, no hydrology library. pysheds and richdem are GPL-3, which does not go into an Apache-2.0 node.

1. **Fill** by priority-flood (Barnes, Lehman & Mulla 2014). The window's edge and the sea are outlets. Every
   other cell is raised to at least the cell it is reached from, plus 0.1 mm, so that flats still drain.
   `filled − original` is the hollow depth.
2. **Route** with D8 on the filled surface: each cell drains to its steepest neighbour, with distances in metres
   at the node's latitude.
3. **Accumulate** from the highest cell down. Upslope area = cells × pixel area.

At the node's point the pack keeps the upslope area, the hollow depth, and the largest upslope area within 60 m.
The last one is there because a typed address is rarely right to the pixel, and a flow line one pixel away is the
street.

`fetch` also keeps up to five low points in `terrain.json` (`low_points`, with `low_cells`, the node's own cells, read from the node's database without writing; the home cell alone if it
cannot be reached):
the places inside those cells where the most ground drains, largest first, each at least 150 m from the others, and
never two on one channel within 500 m. Each has its position (the middle of its pixel in the grid of the height data),
the hectares draining through it and its hollow depth; an empty list means no ground in the cells drains half a hectare.
Run `fetch` again when the node moves, the radius changes, the DEM changes or the cells the node claims change. A low
point keeps its id (`lp1`, `lp2`, and so on) when `fetch` runs again: a new point within 150 m of an old one takes the
old one's id, and the others take an id that no earlier file used, so what people said about `lp2` stays with that place.

`water_24h_m3` = next-24-hour rain × upslope area, **as if none of it soaked in**. It is an upper bound, and the
sentence says so. The rain is `fc_rain` from the forecast pack, summed over rows timestamped in the next 24 hours,
from one source only: BMKG if it has rows, else Open-Meteo. Adding both would double it.

## The line of a low point

A low point gets a line in mm once water was confirmed there on 3 days: two different people, or the node's keeper, said
Yes for it that day. The line is the smallest measured 24 h rain among those days. It is not set while more than 1 day
with more rain than that was answered No. Each hour, beside `rain_24h_mm`, the adapter writes the line of one low point
on `terrain-point`: `water_line_mm`, `water_line_days`, `water_line_sector` (0 to 7 from north, clockwise) and
`water_line_m` (whole hundreds of metres from the middle of the node's cell). With several lines it writes the lowest,
then the point with the most confirmed days.

The rule `terrain/water_before_storm` reads those readings. When the forecast rain for the next 24 hours is at or above
the line, a community node's `rain` feed gets one line, once per storm. It names the low point by distance and
direction and says on how many days water stood there. Its last sentence is "Worth clearing the drain before it
rains." It has no buttons and never runs on a house node. The question to neighbours stays off until `WATER_ASK=1`.

## What it is not

- **Not bare ground.** GLO-30 is a surface model: "including buildings, infrastructure and vegetation". A roof
  is a hill and a row of trees is a ridge. At 30 m a pixel is a street block. The pack speaks at region
  distance only, never yard or room.
- **Not a flood forecast.** It does not know the soil, the drains, the gutters, or the river. It knows the
  shape of a surface and a forecast's millimetres.
- **Not a wetness index.** TWI is ln(a / tan β). On a filled pixel tan β is clipped to almost nothing, so the
  index is mostly the clip. A percentile ranks the square against itself, so every square has a "wettest tenth",
  even a dry ridge. The pack publishes the two physical numbers TWI is made from instead.
- **The `water` issue has no line.** It stays a context issue. The line belongs to a low point (above), and the
  rain feed carries its alert.
- **Water from beyond the square is not counted.** The window's edge is an outlet. At the default 10 km, that only
  matters for a node near the edge of a large catchment.

## Where it was written

Node #1, Ungasan, Bali, 23 October 2026: one tile, 323 × 327 pixels of 30.6 × 30.9 m, read in 5–25 s over HTTPS
and computed in under a second. At the node's own point, 0.09 ha drains through it and there is no hollow: the
house's pixel is a local high. The largest flow within 60 m drains 0.6 ha. Nothing here was tuned for that place.
There is no threshold to tune.
