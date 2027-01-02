# HTTP API
<!-- checked: v0.94.0 -->

Every node exposes the same API on port 8080. The dashboard, the `planetai` command, the MCP tools, a NAS pulling backups, Home Assistant and a parent node are all clients of it, and none of them has a private path in. A request carries a token as `Authorization: Bearer <token>` or carries nothing, and the `SHARE_LEVEL` setting decides what a request with nothing may read.

The port is published on every interface of the host (`APP_PORT`, default 8080); Postgres listens on `127.0.0.1:5432` only. The node speaks plain HTTP, the tailnet encrypts the hop, and the [sharing page](sharing.md) says what to do on a network that is not a tailnet. Answers are JSON unless a route says otherwise. A request that asks for gzip, as every browser does, gets JSON, scripts and styles above 1 kB compressed; `/mcp`, the `/ask` stream, the backups, the images and the PDF are sent as they are.

## Access rules

A request is trusted when it comes from loopback or carries a household token: `ADMIN_TOKEN`, `BACKUP_TOKEN` or `ACT_TOKEN`. An untrusted request is checked against the allowlist for the current `SHARE_LEVEL` and gets 403 when its path is not on it. The handler then makes its own token check, if it has one. Each route below names its class.

| Class | Who is answered |
|---|---|
| `public` | Anyone, at every `SHARE_LEVEL`. |
| `open` | Loopback or a household token; anyone else only at `SHARE_LEVEL=open`. |
| `token` | Loopback or a household token. |
| `admin` | `ADMIN_TOKEN` only, from loopback too. |
| `pull` | `ADMIN_TOKEN` or `BACKUP_TOKEN`, the read-only token for a NAS. |
| `act` | Loopback with no token; from anywhere else `ACT_TOKEN` or `ADMIN_TOKEN`. |
| `telegram` | Anyone whose request carries a valid, fresh Telegram signature, from anywhere. No token opens it and loopback does not either. |
| `children` | `AGGREGATE_TOKEN`, which a parent gives its children. It opens `POST /aggregates`, `POST /events`, `POST /place/maps/received` and `POST /place/photos/received` and nothing else. |

The `off` allowlist, the default, is `/`, `/ui`, `/workbench`, `/tester`, `/health`, `/llms.txt`, `/settings`, `/export`, `/presence`, `/nodes`, `/offers`, `/tg` and anything under `/static/` or `/tg/`. The `open` allowlist adds `/stats`, `/sensors`, `/observations`, `/alerts`, `/series`, `/sparks`, `/rho`, `/cells`, `/packs`, `/packs/all`, `/trust`, `/nearby`, `/forecast`, `/index/place`, `/energy`, `/smoke`, `/terrain/low`, `/earth`, `/earth/change.png`, `/earth/year.png`, `/earth/wall.png`, `/earth/frame.png`, `/report/latest`, `/readings`, `/reach`, `/shape`, `/effect`, `/history`, `/exports`, `/sources`, `/ask`, `/ask/status`, `/docs/search`, `/geo/cell`, `/learned/place`, `/wall`, `/weekly`, `/layers`, `/insights`, and anything under `/exports/`, `/issues`, `/sources/`, `/ground/`, `/layers/` or `/tg/`. The pack routes among them (`/offers`, `/nearby`, `/forecast`, `/index/place`, `/energy`, `/supply`, `/smoke`, `/terrain/low` and the `/earth` paths) are put there by their pack's `pack.yaml` (`share:`). Any other value counts as `off`. The lists match the path whatever the method, so at `open` an anonymous `POST /readings` reaches the handler and gets 401. A path with no route also gets 403.

Tokens travel in the `Authorization` header only, never in a query string, and are compared in constant time. `ADMIN_TOKEN` is in `.env`, the other three in settings, and `planetai ui` prints them. An optional `X-Agent` header names the caller; `PUT /settings` writes it to the ledger.

Loopback is the socket's peer address, never a header: `X-Forwarded-For` is not read, so a proxy in front of the node does not make its clients loopback. Inside Docker that is the node's own MCP tools and a shell in the container. A browser on the machine hosting the node arrives from the Docker bridge and is treated like any other client on the network.

An untrusted caller gets less, in these ways:

- Room names: each local sensor's `room`, `name` and `source_name` become `Room A`, `Room B`, `Sensor 1` and so on, in every field and sentence. Alert sentences written under older names are left out: `/alerts` answers `text: null` and `buttons: null`, and so do the alert texts in `/issues`.
- Ids of the node's own sensors: they follow the kind of node. A private node answers with a stand-in, `sensor-` and eight characters, the same on every route that gives an id and from one day to the next, and with no link to the sensor's own page (`url` is null). `/readings`, `/history` and `/weekly` take the stand-in where they take a sensor id. A community node gives its outdoor sensors with their real ids and links, on every route that lists sensors.
- Positions: nothing finer than the node's resolution-8 cell: `/health` and `/export` carry its centre, the household's own sensors in `/sensors`, `/stats` and `/issues` stand there (a child's at its own cell's centre), and other sensors are rounded to 3 decimals. `/earth` gives the cell's centre too, and cuts its pictures and numbers around it. `/forecast` carries the exact point and is `open`, while `/place/geojson` and most `/geo/` routes are `token`.
- Private values: a channel a pack declares `private`, such as the counts of what a home keeps, is in `/readings`, `/history`, `/series`, `/sparks` and `/observations` only for `ADMIN_TOKEN`, and in `/stats`, `/issues` (pack readouts included) and `/issues/days` for `ADMIN_TOKEN`, `ACT_TOKEN` or loopback. A request carrying `X-Agent` never gets one. Where one of the node's own sensors has a private `temp`, `humidity`, `pm25` or `apparent`, both `/issues` routes also leave its alerts, their answers and its events out for everyone else, `sent_24h` does not count them, and `/issues` sends the other alerts and messages with no sentence.
- Who answered: the `actor` and `note` of every answer in `/issues` are null.
- Indoor sensors on a community node: a request with no token and not from this machine never reads a room. Every JSON answer drops the indoor sensors.
- While it starts: such a request gets 503 `{"error": "the node is starting; try again in a moment"}`, `/health` and the page's own files under `/static/` aside, until the node has read its own sensors once.

At `SHARE_LEVEL=open` a community node also opens to such a request `GET /place/reading`, `GET /supply`, `GET /aggregates` and `GET` or `HEAD /place/report.pdf`, which a house keeps to its own screens.

Timestamps are ISO 8601 with an offset: `NODE_TZ` for what comes from the database, UTC for what the node stamps itself (`last_poll`, `generated`, `as_of`, `observed_at`).

## Errors

The middlewares answer `{"error": "..."}`. A share-level 403 names the level and the path, and says the fix when there is one:

```json
{"error": "this node is set to SHARE_LEVEL=off, so /alerts answers only this machine or a request carrying a token. Set SHARE_LEVEL to open in the dashboard's Set up view to let anything on your network read it."}
```

For a path no level opens it ends "No share level opens this one, so it always needs a token from anywhere but the node itself." `/mcp` without the admin token is 401 `{"error": "the agent surface needs Authorization: Bearer <ADMIN_TOKEN>"}`.

Some routes are a pack's, served from `packs/<id>/routes.py`: `/forecast` (forecast), `/nearby` (nearby), `/index/place` (index), `/energy` (energy), `/predict` (predict), `/earth`, `/earth/change.png`, `/earth/year.png` and `/earth/wall.png` (earth), `/earth/frame.png` (earth-engine), `/hydro` (hydro), `/terrain/low` (terrain), `/supply` (supply), `/place/gaps` (place), `/calibrate` (calibrate), `/smoke` (fire), every `/captures` route and `/species` (eyes), and `/things` and `/offers` (things). While its pack is off on the node, such a route answers 404 `{"detail": "the <pack> pack is off on this node"}`.

Handlers answer `{"detail": "..."}`. The token checks:

| Check | Token not set on the node | Wrong or missing in the request |
|---|---|---|
| `admin` | 403 ``ADMIN_TOKEN is not set in .env; run `planetai ui` to create one`` | 401 `bad or missing admin token` |
| `pull` | 403 `no BACKUP_TOKEN or ADMIN_TOKEN set on this node` | 401 `bad or missing token` |
| `act` | 403 ``no ACT_TOKEN or ADMIN_TOKEN set on this node; run `planetai ui` to create one`` | 401 `closing a loop from off this machine needs Authorization: Bearer <ACT_TOKEN>` |
| `children` | 403 `this node accepts no children: set AGGREGATE_TOKEN in .env and give it to them` | 401 `bad or missing Authorization: Bearer <AGGREGATE_TOKEN>` |

## Status

The routes a screen asks first, to know whether the node is up and which version and cell it is.

### GET /health
Access: public

What every screen in the house polls. Answers at every `SHARE_LEVEL` and never makes an outbound request of its own.

Returns `ok` (true once a poll has run), `stale` (true when no poll has finished in three `POLL_SECONDS`, which the app container's healthcheck reads), `node`, `node_id` (the short hash of this node's key, null without `NODE_KEY`), `node_key` (its public key, base64), `version`, `schema`, `uptime_s`, `lat`, `lon`, `position` (`cell` or `point`), `city`, `place` (`PLACE_NAME`, the node's name when it is empty), `kind` (`NODE_KIND`, `home` when unset), `polls`, `last_poll`, `last_error`, `ingested`, `errors` (each loop's last error), `locale`, `tz`, `cell` (`{id, res, edge_m, caption}`, null before setup), `docs`, `mcp` and `llms`. With their features on it adds `mesh` (`MQTT_HOST`: `{root_topic, gateway, packets, last}`, with `gateway`, the gateway radio's id, null for a reader without a token, as in `GET /issues`), `direct` (`MQTT_HOST` with the smartcitizen pack on), `reticulum` (`RETICULUM_URL`; its `mailbox` is `{on, hub}` for anyone, and for a reader this node trusts also the mailbox `address`, `messages`, `bytes` and `peers`), `parent` (`PARENT_API_URL`: `{node, at, sensors}`, the node this one's hourly means went to, when, and how many sensors; `node` is the parent's own name, given only to a reader this node trusts and null before the first push) and `release` (`{latest, current, newer, checked, asked, auto}` from the hourly check, with `UPDATE_CHECK=on`). `auto` is `{on, from, why, last, install}`: whether `AUTO_UPDATE` is on, the date the node first installs the release that is out (`from`), why it is not asking now (`why`; an alert in the last 2 hours reads `held`), how the last run went (`last`, `{state, version, t, actor}` or null, with `state` `running`, `done`, `failed` or `refused` and `actor` `auto` for the node by itself or `gui` for Update now), and `tarball` or `git` for how the node was installed. The line the host printed for that run is behind the admin token, at `GET /update/status`. `schema` starts with `unreachable` when the database refuses the app, usually a wrong password after a reinstall; `planetai doctor` says why.

```json
{"ok": true, "node": "bayu-ungasan", "node_id": "cc5gqlek2e2rhfy6", "version": "v0.94.0", "schema": "0.74", "uptime_s": 86121,
 "lat": -8.825, "lon": 115.159, "position": "cell", "city": "bali", "polls": 287,
 "last_poll": "2026-10-20T08:35:02+00:00", "errors": {}, "locale": "id", "tz": "Asia/Makassar",
 "cell": {"id": "...", "res": 8}, "docs": "https://planetai.fab.city/docs/", "mcp": "/mcp", "llms": "/llms.txt"}
```

### GET /health/sources
Access: token

The sources every node needs, each running or not, and for each that is not, the one thing to do. `planetai doctor`, Set up and the MCP `health_check` all show it. The rows are `own-sensors`, `alerts` (Telegram), `nearby-stations`, `weather`, `satellite-air`, `backup` and `map`. `?backup_age=` passes the minutes since the newest dump where the backups really are (`-1` for none), as `planetai doctor` measures it on the host.

Returns `{ok, missing, sources: [{id, name, state, ok, minutes, age, time, detail, fix, setup, command, why}], kept: {hours, readings}}`. `time` is `{at, due}`: the newest reading, and when the last of the sensors behind the row is [due again](concepts.md#how-old-a-figure-is-and-whether-you-can-use-it). Both are null where nothing was read in two days, and for `alerts`, `backup` and `map`. `kept.readings` counts the readings timed in the last `kept.hours` (24) hours, none ahead of the clock. `state` is judged on the row's own window, so a row can still be `ok` after its `due`. `state` is `ok`, `missing`, `quiet` (nothing inside its window), `waiting` (no poll finished yet), `na` or `elsewhere` (backups the container cannot see). A row with `ok: false` carries a `fix`, the Set up section it is in (`setup`) and the `planetai` command that does it.

### GET /llms.txt
Access: public

Plain text for an agent handed the node's address: the purpose, the version, the read routes, `/mcp` and what it needs, and the documentation's URLs. It says nothing about the house.

### GET /presence
Access: public

What the node announces about itself on Reticulum, read by the bridge container, which has no token. `{enabled: false, side_km: null, km2: null}` unless `RETICULUM_PRESENCE=1`, then `{enabled: true, node, cell, res, side_km, km2, version, kind, id}`, with `cell` coarsened to `RETICULUM_PRESENCE_RES` (default 3, never finer than 6). `side_km` is the mean length of a side at that resolution and `km2` the area of the announced cell, both null while the node has no place. The bridge does not announce either. Either answer also carries `propagation` (whether this node keeps mail for others, `RETICULUM_PROPAGATION`) and `hub_propagation` (the hub's mailbox address from `registry.json`, or null), which the bridge uses and never announces.

### GET /nodes
Access: public

The nodes the programme lists, from `registry.json` on the repository's `main`, read every hour. Returns `{read, from, nodes, error?}`, and each node has `name`, `id` (when it is listed with a key), `place`, `scale`, `operator`, `since`, `cell` and `ll` (`[lon, lat]` to one decimal). `UPDATE_CHECK=off` reads nothing and serves an empty list.

### GET /machine
Access: token

The machine under the node, read from `/proc` and `/sys`: `arch`, `system`, `cores`, `load`, `cpu_busy_pct`, `memory`, `container_memory`, `temperatures`, `uptime_s`, `python` and `database`. On macOS that is the container engine's virtual machine, and `seen_as` says so.

### GET /storage
Access: token

How much room the node takes: `database_bytes`, `readings`, `readings_last_7_days`, `bytes_per_reading`, `growth_bytes_per_day`, `out_bytes`, `exports_bytes`, `backups` (with `keep_days` from `BACKUP_KEEP`), `disk` and `days_left`, the free space less what backups will take, divided by the daily growth. Nothing is pruned, so the readings are what grows.

## Pages and files

The dashboard and the files it loads, sent with `cache-control: no-cache` so a screen follows the new version after `planetai update`.

### GET /
Access: public

The dashboard, the same as `/ui`.

### GET /ui
Access: public

The dashboard: the new page by default, the earlier one with `?layout=doors`, the classic dashboard with `?layout=classic`, the phone page with `?layout=mobile` (or `walk`). All of them read the same routes with the same token.

### GET /workbench
Access: public

On a community or district node, the sensors workbench; on a private node (`home` or `business`) it redirects to `planetai.fab.city/sensors/` (308). It is a reduced copy of `planetai.fab.city/sensors/` that the dashboard shows as the Data door's Workbench tab (`/#data/workbench`, with `/flash`, `/test` or `/network` after it for one view). It flashes the Bayu and the Meshtastic radios, tests a board over USB, and draws the network this node hears from its `/health`, `/sensors`, `/readings` and `/nodes`, asking for the token when a read is refused. It runs with no internet: the flasher comes from `/static/vendor/esp-web-tools/`, and the firmware from the node's own copy under `/static/firmware/`, which the node refreshes every six hours while it is online. Until the first copy is made, the firmware comes from where the site reads it. Opened on its own, as the site's Connect button opens it, the page goes to `/#data/workbench` at the same view. Browsers only open a USB port where they count the page as secure, so flashing and USB tests work at `http://localhost:8080/` on the node machine. From another laptop on the LAN they work once that laptop's Chrome trusts the node's address: open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, paste the address exactly as the browser shows it (`http://192.168.1.20:8080`), choose Enabled and relaunch. The page shows this step with its own address filled in. Why this and not https: `docs/decisions/2026-10-27-serial-on-the-lan.md`. 404 when the build does not ship it.

### GET /tester
Access: public

The old address of the sensor bench. It redirects to `/workbench` (308).

### GET /static/{name}
Access: public

The files the dashboard cannot inline, by name only; any other name is 404 `no such asset`. The names are `node-ground.svg`, `jetbrains-mono-latin.woff2`, `FunnelSans-VariableFont_wght.ttf`, `Figtree-VariableFont_wght.ttf`, `Figtree-Italic-VariableFont_wght.ttf`, `dashboard.js`, `dashboard.css`, `next-bar.js`, `next-bar.css`, `next.css`, `report.js`, `report-place.js`, `report-week.js`, `report.css`, `setup-core.js`, `setup.css`, `d3.min.js`, `plot.umd.min.js`, `planetai-theme.css`, `tokens.css`, `signs.svg`, `kilometre-cells.json`, `learn.json`, `maplibre-gl.js`, `maplibre-gl.css`, `deck.gl.min.js`, `qrcode.js`, `mobile.html`, `mobile.js`, `walk.js`, `world-land-110m.json`, `docs_site.json`, and `board-catalog.json`, and `doors-<name>.js` for `load`, `nodegeo`, `core`, `fig`, `now`, `cake`, `draw`, `sheet`, `placemap`, `place`, `data`, `flow`, `wallmap`, `wall`, `node` and `setup`. The new page adds `next-<name>.js` for `first`, `core`, `stack`, `packs`, `now`, `ahead`, `place`, `map`, `notes`, `node`, `cells`, `data`, `wall`, `pages`, `pile` and `loading`, and `next-<name>.css` for `ahead`, `place`, `map`, `notes`, `node`, `cells`, `data`, `wall`, `pages` and `loading`. `node-ground.svg` is drawn from `NODE_LAT` and `NODE_LON` when they are set, and `?variant=paper` draws it in the paper register.

### GET /static/vendor/esp-web-tools/{name}
Access: public

ESP Web Tools 10.4.0 (Apache-2.0), the workbench's flasher, kept in the node so it flashes offline. A private node answers 404. A flat file name in that one folder; anything else is 404.

### GET /static/firmware/{path:path}
Access: public

On a community or district node (a private node answers 404), the node's copy of the firmware the workbench flashes: `meshtastic/` as `planetai.fab.city/sensors/firmware/meshtastic/` publishes it, each binary checked against that release's `SHA256SUMS`, and `bayu/` as Making Sense Bali publishes it. Refreshed every six hours while a community node is online (a private node keeps no copy, and `UPDATE_CHECK=off` stops it everywhere), and an old build is deleted once nothing names it. A path outside the copy is 404.

### GET /static/fonts/jetbrains-mono-latin.woff2
Access: public

The mono font, at the fixed path `planetai-theme.css` asks for.

## Sensors and readings

These routes read what the node has measured, from the sensor list down to raw readings and hourly means.

### GET /sensors
Access: open

Every sensor this node reads, its position, and where its numbers come from: `sensor_id`, `source`, `name`, `room`, `source_name`, `lat`, `lon`, `indoor`, `local`, `custody`, `kind`, `scale`, `cadence`, `meta`. An untrusted caller gets no `room` or `source_name`, a lab or a station only where every point of the node's res-8 cell would have kept it, with a lab's `distance_km` measured from the cell's middle, and `meta` cut to `licence`, `attribution`, `model`, `dataset`, `network`, `note` and `corrected`. A `model` or `map` row stands, for that caller, at the centre of its own res-8 cell, which for a row taken at the node's own point is the point `/health` publishes. A `facility` row, a fab lab, keeps its public description too. An untrusted caller reads a child's sensors as `home-1/outdoor-1`, named `a home nearby · outdoor 1`, never the child's name or a kit number, and `/observations` names them the same way.

### PATCH /sensors/{sid}
Access: admin

Names the room a sensor is in: `{"room": "Kids"}`, at most 40 characters, or `null` to get the platform's own name back. The room becomes the sensor's `name` everywhere, the platform's name stays in `source_name`, and alerts already sent keep their words. Returns `{ok, sensor: {sensor_id, name, room, source_name}}`.

### GET /readings
Access: open

Raw readings, newest first, as `{ts, sensor_id, metric, value}`. Filters `?sensor_id=` and `?metric=`; `?limit=` 1 to 10000, default 200.

### POST /readings
Access: admin

A phone or a DIY pod on the LAN posts raw readings. The sensor becomes a local sensor, so its values can fire act-level alerts and enter live cells, and that is why this needs the admin token.

```json
{"sensor": {"sensor_id": "phone-abc", "source": "mobile", "name": "kitchen phone",
            "lat": -8.828, "lon": 115.154, "indoor": true, "meta": {}},
 "readings": [{"ts": "2026-10-20T08:30:00+00:00", "metric": "pm25", "value": 12.3}]}
```

Only `sensor.sensor_id` is required. `source` defaults to `contributor`, `indoor` to false, `ts` to now, and a duplicate `(sensor_id, metric, ts)` is ignored. Returns `{"accepted": <n>}`.

### GET /stats
Access: open

Rolling statistics per sensor and metric over 24 hours, for sensors only: `last`, `last_ts`, `silent_minutes`, `mean_15m`, `mean_1h` and `mean_24h`, with the sensor's `indoor`, `local`, `kind`, `scale`, `lat`, `lon` and `name`. Local first; slow sources are in `/observations`.

### GET /observations
Access: open

The latest value of each slow source and metric, up to now (a forecast hour still ahead is not one), such as a city statistic, a model point or a survey: `sensor_id`, `metric`, `value`, `ts`, `name`, `kind`, `scale`, `local`, `cadence`, `meta`. A reader without a token gets `meta` cut as `/sensors` cuts it. The distances a pack keeps here are measured from the middle of the node's res-8 cell: whole km for fires, stations, labs and the sea, the nearest 100 m for `nearest_*_m` and `river_m`. Where a pack's readout names that sensor and metric, the row also carries its `label`, `unit` and `shown`, the figure scaled and rounded as the pack declares it, so a share comes as per cent. Otherwise a channel's `unit` is added when there is one.

### GET /trust
Access: open

One row per local sensor for the trust card: `{sensor_id, name, coverage_7d, frozen_channels, age_hours}`. `coverage_7d` is the share of the last 168 hours it reported in, and `frozen_channels` is how many of its channels the core rule `trust/channel_dead` names right now, from that rule's own SQL (a full day flat while the kit still talks, see [Alerts](alerts.md#trust)).

### GET /history
Access: open

Every reading of one metric from one sensor, oldest first, for series that are not hourly. `?sensor_id=` and `?metric=` are required, `?limit=` 1 to 5000 (default 500). Returns `[{ts, value}]`.

### GET /series
Access: open

Hourly means as aligned arrays: local indoor, everything outdoor, and the model (`cams-point`). `?metric=` (default `pm25`) and `?hours=` 1 to 168 (default 24). Returns `{metric, hours, buckets, indoor, outdoor, model}`, null where there is no data.

### GET /sparks
Access: open

Hourly means per sensor, on the same buckets and parameters as `/series`. Returns `{hours: [bucket, ...], series: {sensor_id: [mean or null, ...]}}`.

### GET /weekly
Access: open

The weekly sensor report, the same as the one in Grafana, for the Report tab in Data. `?metric=` (the node's own
when left out, `pm25` first), `?sensors=` up to twelve ids separated by commas, `?bad=` and `?high=` the two lines
(PM2.5 starts at 15 and 55, PM10 at 45 and 150: the WHO guideline and where ISPU turns unhealthy; any other metric at 15
and 55), `?weeks=` 1 to 12 (8), `?wk=` the start of the week to summarise (the last complete week when left out or
not in the window), `?lang=` `en` or `id`. Every answer has `{metric, metrics, sensors: [{id, label, source}], picked,
bad, high, weeks, words, full_day, t0, t1, week_starts, wk, wk_complete, shareable, index, area, node, parts}`.
`index` is the metric's ISPU breakpoints (PM2.5 and PM10) or null; `shareable` is true for a complete week of PM2.5 or
PM10, and `unit` is the metric's unit where the node knows it (` µg/m³` for those two). `parts` is empty until a sensor is picked; then it holds `weeks`, `badweeks`, `daily`, `baddays`, `hours` and
`days`, each as `{cols, rows}`, and the answer adds `summary` (each sensor's seven days of the chosen week, counted, bad,
band and edge, its bad days, days counted, verdict, highest hour and worst day, and an overview) and `bad_source`
(`who` when the bad line is the WHO's guideline for the metric, else `reader`). Without `ADMIN_TOKEN` only outdoor sensors are offered, by their
names, and a sensor that is not offered gets 400 with the same answer whether it exists or not.

### GET /reach
Access: open

How far back the node's own record goes, per kind of source: `[{kind, oldest, newest, buckets, sources, days}]`, from `readings_1h`.

### GET /shape
Access: open

The day this place usually has: one mean per local hour of day, over the whole record, indoor apart from outdoor. Only this node's own sensors (`local`) count.

`?metric=` (default `pm25`). Returns `{metric, days, first, last, hours, windows}`, each hour `{hour, indoor, outdoor, n}`. `windows` says what the record can support: `day` from 7 days, `week` from 14, `month` from 60, `year` from 365.

> **Careful.** At `SHARE_LEVEL=open` anyone on the network reads this house's indoor hours here.

## Issues

The one document a client draws. A page, a Telegram handler or a wall screen reads `/issues` and does no arithmetic of its own. The whole `/issues` prefix is on the `open` list and not on `off`, because it carries 15-minute means and alert texts.

### GET /issues
Access: open

Every issue this node declares, computed: state, values by distance, the line, attribution, a sentence in each locale, open alerts and series. Nothing in it came from a model. The order is `NODE_ISSUES`, and an issue the node does not watch appears with `watched: false`.

Returns `{schema: "issues-v0", order, undeclared, dropped, headline, as_of, lead, headline_rule, distances, labels, issues, stations, stations_silent, metrics, asks, digest, mesh, geometry, sections, events}`. The full key set is in `app/issues/engine.py`.

Each entry of `metrics` carries `unit`, `dp` (decimals to show), `issue`, `label`, `short` (the name beside a figure, such
as `PM2.5` or `RH`) and `words` (the same in plain words, such as `fine dust`).

- `headline` is the issue of an open alert event, or else the one with the highest state; `lead.by` says which step picked it (`event`, `state`, `moved` or `order`).
- Each issue carries `state`, `reason`, `name`, `metric`, `unit`, `line`, `stack`, `series`, `buckets`, `readouts`, `provenance`, `trend`, `open_asks`, `sentence`, `title` and `tagline` (by locale), `asking` (what the house is asked about it now), `hero` (what the page draws when it leads), `about`, `care` (who feels it first, by locale, or null), and `usual` with `usual_absent`.
- `stations` is every station with a position: its `read` (the 15-minute mean per metric) and its hourly `series`, both only for the metrics in `metrics`, at two decimals.
- `asks` is the act ledger: `acts` (every act-level alert, first line, with its `level`), `actions`, `levels` and `where`.
- `digest` holds a sentence per stage and locale, the ask pane's `prompts` and the `simple` paragraph.
- `sections` are the readouts enabled packs declare under `sections:`, such as the shipped `fire` and `surface-heat`. A readout from an indoor sensor, here or on an issue, is sent only with a node token or from loopback.
- `events` is the alert events (see [Alerts](alerts.md)): the engine (`rules`, `shadow` or `events`), the button labels, the `open` events with `asking`, the `recent` ones and `sent_24h`.
- Each issue also carries `pack`, the pack that declares it or null, and `time` and `usable`, both about its headline figure. `time` is `{at, from, to, grain, beat, status, due, this_hour, word}`. `due` is the last moment the figure is on time, or null when it has no date or was read once, and `status` is `on_time`, `due`, `history`, `once` or `none`, and `usable` is `{word, dated, on_time, free, whole, agrees}`, as [the words](concepts.md#how-old-a-figure-is-and-whether-you-can-use-it) say. `from` and `to` are filled only for a yearly figure. `agrees` compares the sensors outside with the region's model over the last seven days, and is true when their correlation over the hours they share is at least 0.6. It is null under 48 shared hours, when either side never moves, and when the headline figure comes from neither of the two. A figure measured in a room is one of those, so it is `usable` only when its own week is whole.

### GET /layers
Access: open

Every layer the node holds, with what it is, its figure, how old it is and whether you can use it. Packs declare their layers ([how](packs-reference.md#a-packs-layers)), and an issue no pack declared a layer for gets one too. At `SHARE_LEVEL=off` it answers only with a token or from this machine.

Returns `{schema: "layers-v0", as_of, tz, kind, layers}`, where `kind` is `home` or `community`. The layers come by group (sky, air, plants, built, water, soil, ground), then by their order.

```json
{
  "key": "well", "pack": "well", "issue": null,
  "name": {"en": "Well", "id": "Sumur", "es": "Pozo"},
  "group": "water", "colour": "water", "more": false,
  "state": "live", "reason": null,
  "figure": {"value": 1.8, "unit": "m", "dp": 1, "model": false,
             "label": {"en": "water in the well", "id": "air di sumur", "es": "agua en el pozo"}},
  "lines": [{"en": "The well holds 1.8 m of water.", "id": "Air di sumur setinggi 1.8 m.", "es": "El pozo tiene 1.8 m de agua."}],
  "time": {"at": "2026-05-04T09:00:00+00:00", "from": null, "to": null, "grain": "hour", "beat": "PT1H",
           "status": "on_time", "due": "2026-05-04T12:00:00+00:00", "this_hour": true, "word": {"en": "today", "id": "hari ini", "es": "hoy"}},
  "usable": {"word": "usable", "dated": true, "on_time": true, "free": true, "whole": true, "agrees": null},
  "licence": {"name": "CC BY 4.0", "credit": "The people who keep the well"},
  "drawing": {"kind": "rings", "shape": null, "href": null, "values": {"depth": 1.8}},
  "could": null
}
```

- `state` is `live`, `partial` or `absent`. An absent layer has no `figure` and no `lines`, and `reason` says why in three languages.
- `partial`, on a layer tied to an issue, means the headline figure does not come from the room or the yard. On a layer with a figure of its own it means the figure does not come from a sensor (it is a model's, a portal's or the map's), or does not cover the node's whole ground, or is no longer on time.
- `more` is true for the issues without a declared layer after the first six.
- `?quiet=` answers as if every source had gone silent that long ago, so you can see what the node would still stand behind. It takes `PT90M`, `PT5H`, `P1D`, `P30D` or `P365D`, and anything else is a 422. The figures stay the last ones read, while `as_of`, `time` and `usable` are worked out at that later moment. A layer's `due` does not move with it. Nothing is written.
- `time` and `usable` read as in `/issues`. A layer tied to an issue takes its figure, date and verdict from there, and where its file says something about `time`, `whole` or `licence`, the file wins, so the two can give different verdicts. `licence.open` in the file can close a figure the reading leaves open, and cannot open a closed one.
- `licence.name` is what the layer's file names, or empty. `credit` is the pack's `attribution`.
- `drawing.values` is null when no value has arrived, and `href` is the address of the shape's own frame on a node that can draw it, else null. `could` is null.

Without the household's token no indoor sensor stands behind a layer's own figure. A layer tied to an issue says what `/issues` tells that reader, so on a community node it holds nothing from indoors, and in a house it can carry a room's figure, with the room's name swapped the same way. A layer's own figure never comes from a private channel.

### GET /layers/{key}/hours
Access: open

The last 24 hours of one layer, hour by hour, on the node's own clock. `key` is the layer's `key` in `/layers`. At `SHARE_LEVEL=off` it answers only with a token or from this machine.

Returns `{key, unit, dp, model, line, hours, low, high, heard, of}`, and `why` when `hours` is empty:

```json
{
  "key": "well", "unit": "m", "dp": 1, "model": false, "line": null,
  "hours": [{"at": "2026-05-04T06:00:00+08:00", "value": 1.8, "over": false},
            {"at": "2026-05-04T08:00:00+08:00", "value": 1.7, "over": false}],
  "low": 1.7, "high": 1.8, "heard": 2, "of": 24
}
```

- `hours` starts with the oldest and ends with the hour it is now. An hour nobody heard is missing from the list, like 07:00 above, so leave a gap there when you draw it.
- `low` and `high` are the lowest and the highest of those hours, or `null` when there are none.
- `heard` counts the hours in the list. `of` is how many there could be: 24, or 0 for a layer read once a day or less.
- `line` is the layer's line, or null. `over` says whether that hour was over it.
- `why` is one sentence in English, Indonesian and Spanish. Either the layer is read once a day or less, or nobody heard it in the last 24 hours.

A layer tied to an issue gives the hours of the distance its figure is shown at. Without the household's token it gives the nearest distance outside the house that has hours.

A community node leaves its own rooms out of this answer, with the token too. A layer that only they read gives an empty `hours` there, and a `why`.

A key the node does not know answers 404. A layer that only reads from inside the house gives a reader without the token the same 404.

### GET /insights
Access: open

What the node's numbers say when they are read together, one sentence each, with the figure the sentence was made from. At `SHARE_LEVEL=off` it answers only with a token or from this machine.

Returns `{schema: "insights-v0", as_of, insights}`. One of them, with its series cut short:

```json
{
  "key": "over-the-line", "pack": null, "at": "ahead",
  "figure": {"value": 14, "unit": "h", "dp": 0, "model": false},
  "says": {"en": "Dust passed the line for 14 hours this week, 7 of them at night.",
           "id": "Debu melewati batas selama 14 jam minggu ini, 7 di antaranya pada malam hari.",
           "es": "El polvo pasó la línea durante 14 horas esta semana, 7 de ellas de noche."},
  "from": {"since": "2026-04-27", "to": "2026-05-04", "status": "on_time",
           "word": {"en": "this week", "id": "minggu ini", "es": "esta semana"}},
  "opens": {"door": "data", "at": "week/air"},
  "draw": {"shape": "over", "line": 15, "start": "2026-04-27T10:00:00+08:00",
           "series": {"dust": [10.0, 18.0, null, 16.0]}}
}
```

| `key` | what it says | what it needs |
|---|---|---|
| `over-the-line` | how many hours this week the dust outdoors was over the line, and how many of them at night | a line, and 100 hours heard in the week |
| `street-against-house` | the street's hottest hour, and what the house read in that hour | 3 days heard in both, and the household's token |
| `cooler-inside` | how much cooler or warmer the house was than the street in the afternoons | 3 afternoons heard in both, and the household's token |
| `asks-answered` | how many of the last 30 days' asks were answered within a day | 3 asks |
| `windows-worked` | how often the alert stayed quiet for two days after the windows were opened, over the last year | 3 times they were opened |
| `roofs-missing` | how many roofs the satellite sees that are not on the map | a map of buildings on the node |
| `dust-by-hour` | the dustiest hour of the day, over the whole record | 14 days |

- An insight without enough behind it is left out, so the list can be empty.
- `figure` holds `value`, `unit`, `dp` and `model`, which is true when a model worked the figure out. Some also carry `of`, the total that `value` is counted from.
- `says` is the sentence in the three languages. `from` gives the days it covers, whether that data is on time, and a word for the period.
- `opens` names the door and the place on the page where the numbers are.
- `draw` holds the numbers the sentence was made from: a `shape`, its `series`, the `line` and the hour the series starts. An hour nobody heard is null there.
- `pack` is the name of the pack that wrote the sentence, or null for the node's own. A pack's insight has no `draw`. How to write one is in [Packs](packs.md#what-your-numbers-say).

`street-against-house` and `cooler-inside` read the rooms of a home, and `asks-answered` and `windows-worked` say what a household did about an ask, so a community node never has any of the four, with its token or without. No insight holds a sensor's id or a position.

### GET /issues/days
Access: open

Each issue hour by hour over several local days, by the same engine. `?days=` 1 to 90 (default 7) and `?locale=` `en`, `id` or `es`. For each issue: `distance`, `series` (room, yard, ring and region), `hours` (a title and tagline per hour), `provenance`, `per_day` (`date`, `over`, `read`, `of`), `window` and `line`, plus the `events` of the window. Wire format `days-v0`. On a community node `distance`, the counts and the words are always about outside, also with the key.

`window` sums up the whole span at each distance, from the same hourly values as `series`: `past`, the hours strictly over
the line (null when the issue has no line); `high`, the highest hourly value; and `at`, the first hour it fell in. A
distance where nothing was heard is null. It follows the same access rules as `series`, so a caller who may not read a
private value gets figures counted without it.

### GET /issues/fixtures
Access: open

The snapshots this node ships: `{"fixtures": ["name", ...]}`.

### GET /issues/fixtures/{name}
Access: open

One shipped snapshot recomputed at the hour it was captured, which the dashboard reads with `?fixture=<name>`. 404 lists the names.

## Alerts and answers

The node asks and a person answers. Every client uses the same two routes, `GET /alerts` and `POST /actions`. Each answer is a row in the `actions` ledger, and ρ is counted from it.

### GET /alerts
Access: open

Alerts newest first, with the id `planetai act <id>` needs: `[{id, ts, rule_id, sensor_id, level, text, buttons, acted_at, forecast}]`. `buttons` is null, or the rows of buttons the rule asked with (`{text, value, stage, ask}` each, `text` and `ask` by locale). `?limit=` 0 to 1000 (default 50) and `?since_hours=` up to 2160 (0 is no bound). `acted_at` is the time of the first `acknowledged` or `acted` answer. `forecast` is true when the alert is its pack's own daily forecast, the one the pack also shows in Next days (`ahead:` in its `pack.yaml`), so nobody has to answer it. A row has a `name` when its rule declares one. A reader without a token gets every alert with `text` and `buttons` null.

### GET /actions
Access: token

Every answer a person gave, newest first: `[{ts, alert_id, stage, actor, note, choice}]`, where `choice` is the value of the button pressed, or null. `?limit=` up to 5000 (default 500), `?stage=` one stage (`settings` gives the node's own settings rows), and `?events=1` adds the answers to alert events with their `event_id`.

> **Careful.** The handler checks no token of its own, so `BACKUP_TOKEN` and `ACT_TOKEN` read the household's notes too.

### POST /actions
Access: act

A person closes the loop. From loopback it needs no token; from anywhere else `ACT_TOKEN` or `ADMIN_TOKEN`, so someone in the house can answer without the admin key and a NAS's token cannot write ρ.

```json
{"alert_id": 12, "stage": "acted", "actor": "ibu wayan", "note": "closed windows"}
```

| `stage` | What the row does |
|---|---|
| `acknowledged` | Somebody saw it. Counts for ρ |
| `acted` | Somebody did the thing. Counts for ρ and closes the alert |
| `decided` | Somebody said what they would do. Moves nothing |

An alert event is answered with `event_id` in place of `alert_id`: `{"event_id": 3, "stage": "dismissed", "actor": "made", "note": "ran the AC instead"}`. Done is `acted`, Not now `acknowledged`, Doesn't fit `dismissed`. Any other stage, or both ids, is 400, and an unknown alert or event is 404. A community node records no answer: a button, an event or any stage but `decided` is 409 `This is a community node: it sends feeds, and nobody answers its alerts here.`

An alert that asked with buttons takes `{"alert_id": 12, "choice": "good", "actor": "ibu wayan", "note": ""}`, where `choice` is the `value` of one of its buttons. The button sets the stage, and a `stage` sent beside it is ignored. A `choice` the alert did not offer is 400, and an alert older than 72 hours is 409 `this question has closed`. Each person's choice on an alert is one row: a repeat press writes nothing, and a later note from the same person replaces the earlier one. The node derives `measured` itself (see [`/rho`](#get-rho)). With `DECISION_REQUIRED=1`, an `acted` post is 409 until the alert has a `decided` row. `actor` is cut to 80 characters and `note` to 500. Returns `{"ok": true}`.

### POST /test-alert
Access: admin

Fires one act-level alert now through every channel, as `planetai test-alert` does. Returns `{"ok": true, "alert_id": <id>}`.

## Whether it worked

Only the node holds both the alert and the answer, so ρ is measured here.

### GET /rho
Access: open

The share of act-level alerts in the last 30 days that got an `acknowledged` or `acted` answer within 24 hours, over this node's alerts and its children's. See [rho](rho.md). Returns `{window_days, days_ago, alerts_act, acted, rho, median_minutes, counts, funnel}`. `counts` says whose alerts are in the figure, `own`, `members` or both, without naming any member. A community node counts `members` only. `funnel` counts this node's own alerts by stage (`asked`, `acknowledged`, `acted`, `measured`), where an `acted` alert whose rule stayed silent for the next 48 hours counts as `measured`.

### GET /effect
Access: open

Per rule, how many acts were followed by the condition stopping, and how long recovery took. `?days=` up to 3650 (default 365). Returns `{window_hours: 48, days, rules: [{rule_id, acted, cleared, watch, hours, measured, already, name}]}`, with `name` only where the rule declares one. `hours` is elapsed time and says nothing about cause.

## Reports

### GET /report/latest
Access: open

The last report the node wrote, sent or held: `{schema: "report-v0", id, ts, due_local, window_hours, depth, rung, text, sent, held_quiet, fallback_reason, note}`. Before the first, every key but `schema` and `note` is null. A reader without a token gets `text` null for a report written before the one-time cut recorded in `data_cuts`, or while none is recorded.

### GET /report/bundle
Access: pull

Every number the node has about a window, the document a report is written from. `?hours=` up to 168 (0, the default, means `REPORT_EVERY`). Returns `meta`, `series`, `observations`, `now`, `alerts`, `open_act`, `sensors_quiet`, `rho`, `previous`, `cells`, `rules`, `facility`, `health` and a key per pack that adds a block.

### POST /report/now
Access: admin

Writes and sends a report now; the next scheduled one still happens. Returns `{id, text, depth, rung, sent}`.

### POST /report/write
Access: admin

Writes a full report of the place from what the node holds now, sends it to nobody and keeps no copy. This is the long report a page or a printer shows, and the one the chat gets is [the other one](report.md). The route needs the household's token and is on no share list.

The body is `{"rooms": true, "lang": "en"}`, and both keys can be left out. `lang` is `en` or `id`. Left out it is the node's own language, and English while that is Spanish. `rooms` counts only in a house: `false` writes the report without the rooms, which can be passed on, and only `true` keeps them. A report written without the rooms, a community node's included, has no private value in it, whatever token asks for it. A report without the rooms, and a community node's, takes its distances and satellite figures the way `GET /layers` gives them to a reader without the token. A node writes one kind of report, the one `NODE_KIND` sets, and a `kind` in the body that is not the node's own answers 409 with a sentence.

Returns `{schema: "report-v1", kind, lang, rooms, written_at, tz, title, where, now, last24, do, ask, layers, around, hours, ideas, missing, figures, credits, unread, unread_text, text}`. `text` is the whole report as plain text. `where` is `{cells, reached, outline, drawing, text}`, and `outline` counts metres from the middle of the node's own cell. A community's `where` also has `places` and `ground`. `places` is one entry for each ring of `outline`, in the same order: `{state: "map", roof, green, model}`, or `{state: "waiting", text}` for a cell whose map is still being fetched. `roof` and `green` are parts of a hundred of that cell's ground, and one the node has no map for is left out. `ground` is `{roof, green, model}` for all the cells with a map, total over total ground. `model` is there only when a roof figure counts roofs a model found. No sensor reading is in either. Both are empty while there is no map. `do` is one thing for today, `{text, layer}`. `ask` is a house's one question to a neighbour, null on a community node. `layers` are the ones `GET /layers` lists, each with its `colour`, its sentences and `could`, `{id, text, read}`, or null. `ideas` are what could be started. `figures` lists every number in the report with its unit and time. `unread` says that nobody who lives there has read the suggestions yet, and `unread_text` is the sentence saying so. A layer with no figure says it has no figure yet, and a modelled figure says it is one.

No coordinate, cell id or tile number is in the answer.

### GET /could
Access: act

The sentences about what could be done, for every layer, as they stand on this node: the pack's, with the household's changes and its own. Returns `{layers: [{key, name, pack, sentences}], ideas}`, where each sentence is `{id, say, when, own, changed, off, read, hash}`. `read` is the date somebody marked these words as read, or null, and `hash` is what [marking them](#post-couldread) takes. See [how a pack writes them](../PACKS.md#what-could-be-done).

`ideas` are what could be started, up to six of them, worked out from what the node holds now: `{id, layer, title, why, first_step, read, hash}`, each tied to one layer, with `title`, `why` and `first_step` in English and Indonesian. An idea counts as read while its title and first step stay the same, and the figures in `why` can move without undoing that. The list is empty when the node cannot work them out.

### PUT /could/{layer}/{sid}
Access: admin

Changes a sentence for this node: `{"say": {"en": …, "id": …}}` gives it other words, `{"off": true}` switches it off and `{"off": false}` back on. `sid` is the sentence's `id`, and one starting `own-` adds one of the household's own, which is tried before the pack's and may take a `when`. A pack's sentence keeps the pack's `when`. The changes are kept in `out/could.yml`, which a pack update does not touch and the node rewrites, so comments in it are not kept. 409 while that file cannot be read, and the file is left as it is.

### DELETE /could/{layer}/{sid}
Access: admin

Takes the household's change away: a pack's sentence comes back with the pack's words and switched on, and one of the household's own is removed.

### POST /could/read
Access: admin

Marks sentences as read by somebody who lives there, with today's date and no name. The body is `{"seen": {"<layer>/<id>": "<hash>"}}`, with `ideas/<id>` for an idea, and the hashes `GET /could` gave, so words that changed in between stay unread. Returns `{read}`, how many were marked.

## Context

What surrounds the node's own numbers: other people's stations, the forecast, the satellite record, the buildings around the address.

### GET /nearby
Access: open

The ring of other people's stations around this node, from what is stored, so the page never waits on someone else's server. The stations come from every enabled pack that declares `stations:` (here `bali-air-dispatch`, within `BAD_RADIUS_KM`) and reported in the last 24 hours. Returns `{ring, stations, lowest, p25, median, p75, highest, nearest_km, mine, mine_sensors, radius_km, attribution, mine_minus_ring}`, each `ring` row with its `km`, `pm25` and `reporting`. Every `km` is whole km from the middle of the node's res-8 cell. `?audit=1` also asks each pack's archive for a verdict per station. A reader without a token gets only the stations every point of the node's cell would keep, each at three decimals, with the ring's figures worked out from those, and `?audit=1` answers it 403.

### GET /calibrate
Access: token

Each sensor a keeper put beside a better one in `CALIBRATE_PAIRS`, and whether the corrected number is shown. Returns `{state, rows, could}`. `state` is `off` while the setting is blank, with `rows` and `could` empty, and `ok` otherwise. Each row has `entry`, `sensor` and `reference` (`id`, `name`; the reference also has `own`, and `network`, `official` and `from_index` when it is a station), `metric`, `unit`, `metres` (null when either side has no coordinates), `since`, `until`, `measured` and `hour` (the sensor's latest finished hourly mean), `corrected`, `line` (`a`, `b`, `hours`), `paired_hours`, `last_paired`, `checked` (`days`, and the mean distance of the `measured` and the `corrected` hours over them), `shown`, `why` and `stuck` (`sensor` or `reference` while that side of an open pair has read one value for 24 hourly readings in a row, else null; such hours are not paired). `corrected` is filled only while `shown` is true. Otherwise `why.reason` is `refused` (with `test`: `unknown`, `not-a-sensor`, `sensor-is-station`, `no-channel` with the `source` that declares none, `indoor-outdoor` or `apart` with `metres`, and `side` when one side is at fault), `young`, `flat`, `measured-closer`, `not-a-tenth`, `withdrawn` (with `since`, the last day the two read together) or `no-hours`. An entry that does not parse is a row with only `entry`, `shown` and `why` (`malformed`, with `problem`). `could` lists pairs of this node's own outdoor sensors within 50 m of each other that nobody has named. Nothing is stored: it is worked out again on each call, it writes nothing, and a node that leaves the pack out of `PACKS_ENABLED` answers 404. [Corrections](calibrate.md) says what the numbers mean.

### GET /index/place
Access: open

What the Fab City Index says about the place this node belongs to (`INDEX_PLACE`), from the copy the `index` pack read once a day, so the page never waits on index.fab.city. Returns `{chosen, place, read, score, indicators, links, registry}`. The route answers whenever the `index` pack is loaded, so with `INDEX_PLACE` empty it is a 200 with `chosen` empty and `place` null, and a node that leaves the pack out of `PACKS_ENABLED` answers 404. A slug the Index does not track gives a `place` of null and a `read.error` of `not an Index place: <slug>`. `read` is `{at, ok, error, tried}`: `at` is the date of the Index's own file, `tried` is the node's last attempt, and a failed read keeps the last file and says why in `error`. `score` is the file's own, with `fci` empty and `fci_range` set while no cell is measured. `indicators` are each `{label, unit, latest: {year, value}, source}`. `registry` says which source registry was counted, `from` `live` or `pinned`, and `filed_here` is how many of its sources name this place. Nothing is stored for a place other than `chosen`. A field of the stored file that is not the shape the Index sent before is left out.

### GET /forecast
Access: open

Official and model weather for this point, from `forecast-bmkg`, `forecast-om`, `forecast-cams`, `forecast-marine` and `forecast-gap`. `?hours=` 1 to 72 (default 24). Returns `{point, sources, hours, attribution, far_from_node, days, figures, watches, lines, openmeteo, schema}`, where `far_from_node` lists any source more than 10 km away (the sea is left out), `days` and `lines` are what [Next days](next-days.md) draws, and `schema` is `forecast-v0`. `figures` is the same forecast by the hour, as far as `hours` goes: heat, air, rain, wind and sea, each from one source, as `{key, label, unit, dp, draw, line, step, source, hours}`. Each of its hours is `{at, value}`, with `over` where the figure has a line and `from` in degrees for the wind. `watches` are the lines the node checks these days against, as `{key, label, line, unit, sources, day_starts, crosses}`. `crosses` lists the dates that go over, and `day_starts` is the local hour those dates begin: `0` for an issue's line, `6` for a warning rule, whose day runs from 06:00 to 06:00. Before 06:00 a rule can list yesterday's date, because that day is still running. Without a token they are the heat and air lines of the issues. A community node adds its own warning rules for a reader with a token. A reader with a token also gets `warnings` in each day, the open heads-ups of [Warnings ahead](warnings.md) for that date, as `{hazard, state, sent, live, texts}`. Without a token `point` is the middle of the node's res-8 cell (null before the node has a place) and each source's `km_from_node` is whole kilometres from that middle, so `far_from_node` is judged from it too; this machine and a token get the node's own point and distances from it.

### GET /predict
Access: token

This node's own ambient series, forecast by the model the `predict` pack runs in its container, beside how often that beat repeating yesterday. Returns `{state, model: {name, revision, adapted}, origin, rows}`. `state` is `ok`, `off` (`PREDICT_MODEL` is blank, so no container is asked), `no-answer` (the container does not answer), `no-model` (none is pulled) or `young` (no series to show yet). `adapted` is always false. Each row is `{sensor, indoor, metric, unit, today, tomorrow, why}`, where `today` and `tomorrow` are `{low, high, model, naive, days, shown}`: `model` and `naive` are the mean absolute error of the model and of yesterday repeated over the `days` scored, the last 28 at most, a day counting with at least 12 measured hours; both are null when no day is scored. `low` and `high` are null unless the day is shown, which takes today's forecast, at least 7 scored days and `model` strictly below `naive`. `why` is null when a day is shown, otherwise `{reason: "naive-closer"}`, `{reason: "young", have, need}`, `{reason: "sparse"}` (old enough, but too many hours missing to forecast from) or `{reason: "waiting"}` (today's forecast is not made yet). In no share list: it answers only a node token or this machine. 404 when `PACKS_ENABLED` lists packs and `predict` is not one of them.

### GET /smoke
Access: open

The place's smoke days, one row for each local day since the record could begin. An hour is a smoke hour when the outdoor particle reading is at least `rule.line` and at least `rule.ratio` times what it usually reads at that hour of the day over the 14 days before, with at least `rule.stations` outdoor sensors reporting. A day is `smoke` with `rule.hours` smoke hours or more, `unheard` when too few of its hours could be judged, and `clear` otherwise. Returns `{schema, rule, from, to, distance, days, months, hours, sectors, high, arriving}`. Each of `days` has `day`, `state`, `arriving` (true when the node said that day that smoke was arriving), `smoke_hours`, `peak` (the highest reading in a smoke hour, a whole number, or null), `first_hour` (local hour of day, or null), `sector` (`N`, `NE`, `E`, `SE`, `S`, `SW`, `W` or `NW`, or null) and `wind` (`measured` or `forecast` when a direction was known, else `calm`, `mixed` or `none`). `months` counts the three states for each month, `hours` is 24 counts of the smoke days that had a smoke hour at each local hour, and `sectors` counts the smoke days by sector, plus `calm`, `mixed` and `none`. `high` counts the days, `unheard` ones left out, on which more than half of the hours judged were at or over `rule.line`. `arriving` is the side smoke is arriving from now, `{sector, from, to}` as in `/wall`'s `smoke`, or null. A record with no days answers `{schema, days: [], starts, arriving}`, `starts` being the date it can begin, or null while the node has no outdoor air yet. Each call first brings the record up to yesterday, unless yesterday's row was made in the last hour: with rows under the current rule it reads the last three days again, and with none it writes from the day the record starts. If that fails it answers with what is stored. The answer holds no sensor, station, place or bearing. A node that leaves the `fire` pack out of `PACKS_ENABLED` answers 404, and so does a private node: the record is a community node's. It does not need `FIRE_ENABLED`, which switches on the fire download only.

### GET /energy
Access: open

The synchronous grid behind this node's cells, as the `energy` pack last computed it: `{grid, kind, method, months, share: {low, high, value, now, stale, as_of}, bar, sources, today: {sun_kwh_m2, roof_kwh, use_kwh, measured, panel_kw}, household, attribution, counts: {plants, substations}, cells}`. `sources` lists the nearest substation, each plant of at least 1 MW and each link, on this grid only. Without the admin or act token (and for `X-Agent`) each source's `km` is whole kilometres from the middle of the node's res-8 cell, as `/wall` measures it, the substation is the one nearest that middle (none while the pack's result was computed for another res-8 cell, until its next poll), the sources are ranked by their distance from it before it is made whole, a source with no point has no `km`, sources carry no `lat`/`lon`, and `cells` is null; with it they are as measured and `cells` holds the node's seven res-8 cells with their outlines and the MW made in each. `household`, the house's latest W from Home Assistant, needs `ADMIN_TOKEN` itself. `today.sun_kwh_m2` is null when the forecast pack has no Open-Meteo sun for today, and then there is no roof. 404 while the `energy` pack is off.

### GET /supply
Access: open (on a house's own WiFi at `SHARE_LEVEL=open`; anyone at that level on a community node)

Where this place's water comes from, as its keeper states it beside the water works on the public map: `{state, sources, works, counts, radius_km, attribution, fetched_at, hint}`. `state` is `none`, `stated` (sources, no works), `mapped` (works, no valid source) or `both`. A source is `{id, name, kind, holds, origin}`, where `origin` is null or `{how, name, km, basin}` and `how` is `stated` for a point the keeper typed (its `name` is null) or `mapped` for a water work found by its name, the one nearest the middle of the node's res-8 cell where several share it. `basin` is `same` when the origin lies in the basin that holds the middle of that cell, `other` in another basin the hydro pack holds, `beyond` outside them all, and null without the hydro pack or a cell centre. An entry that did not parse is `{entry, problem}` and only the keeper sees it. A work is `{kind, name, operator, km}`, nearest first, at most 40. `attribution` holds the map credit when works are kept and `Water supply as stated by the keeper of this node` when a valid source is stated. `hint` is `not stated: set SUPPLY_SOURCES on Set up` when nothing is stated, else null. Empty until the pack has fetched, never an error. 404 while the `supply` pack is off.

Who gets which points. With the admin or act token, or from this machine, each `km` is measured from the node's own point with one decimal, and every work and origin carries its `lat` and `lon`; a request carrying `X-Agent` gets the answer below even with a token, and so does any request with `?reader=1`, which is how the printed report asks. Anyone else gets each `km` from the middle of the node's res-8 cell, as `/wall` measures it, in whole kilometres (null while the node has no place). On a community node that reader still gets the `lat` and `lon` of mapped works and mapped origins, never the point of a typed origin, which has no name either. On a house the points of works and origins go to the keeper alone. The keeper also sees an entry that did not parse, and when no entry parses `hint` is `not read: see the entries`. The pack reads the map around the middle of that cell, and its `supply_origin_km` figure on `/readings` is in whole kilometres from it, one a day. With no cell centre it reads no map and finds no named origin.

### GET /earth
Access: open

What the earth packs hold for this node's square: `{node, enabled, years, bytes, latest, changes, frames, dir, imagery, png, lat, lon, radius_m, attribution, hint}`, from the AlphaEarth years, the land-change comparisons and the Sentinel-2 or Landsat frames. Empty until `planetai run earth fetch`, never an error; `hint` names the next command. Without the admin or act token (and for `X-Agent`), `lat`/`lon` are the res-8 cell's centre with `position: "cell"`, and each comparison is computed again over a smaller square centred on that cell, 1 km in from each side of the cached one, with its own `bounds`, `px` and numbers and no `lat`, `lon` or `node_rc`. With the token they are the square as it was read, `position: "point"`.

### GET /terrain/low
Access: open

The places inside this node's own cells where the most ground drains, and the water the next 24 hours of forecast rain would put on each: `{schema, computed_at, model, rain, points, alert, attribution}`. `schema` is `low-points-v0`. `rain` is `{mm, source, until}` from the forecast pack, or null without a forecast. `alert` is null, or `{point, mm, line_mm, days}` while the forecast rain is at or above the line of a point: the point's id, the forecast millimetres, the line and the days of water behind it. A point is `{id, lat, lon, upslope_ha, hollow_m, water_24h_m3, yes_days, needed, line_mm, no_above}`: up to five, largest first. `water_24h_m3` is rain in millimetres over a thousand times the ground that drains to the point, in whole cubic metres and as if none of it soaks in, or null when there is no forecast. `yes_days` is the number of days people confirmed water at the point, 0 until that is kept. `needed` is how many such days a line needs, 3. `line_mm` is the smallest 24 h rain measured on those days, or null until the point has 3 of them and while more than 1 day with more rain than that was answered No. `no_above` is the number of such dry days with more rain than the smallest confirmed day. `model` says what the ground is: a 30 m surface model that sees the street, not the yard. `attribution` is the Copernicus notice, or the licence typed for an operator's own DEM. When the fetch found no point, `points` is empty and `none` is true. `{schema, state: "not fetched"}` before `planetai run terrain fetch` has run on this version, and `{schema, state: "not shown"}` for an operator's own DEM with no `TERRAIN_DEM_LICENCE`. The node's own point and its cell list are not in the body. Open to a household on `SHARE_LEVEL=open`, a token otherwise; 404 while the `terrain` pack is off.

### GET /hydro
Access: token

What the hydro pack kept for this node's square: `{lat, lon, radius_km, region, fetched_at, release, attribution, nearest, largest, basin, rivers, basins, node, sentence, largest_sentence}`. `rivers` and `basins` are GeoJSON FeatureCollections (HydroRIVERS reaches with their distance to the node, level-12 basins with `here` on the node's own), `basin` holds the node's basin at levels 12 and 4. Before `planetai run hydro fetch` it returns `{node, rivers: null, basins: null, hint, attribution}`, never an error. Token-only, like `/place/geojson`: the nearest river's distance gives away the point.

### GET /earth/change.png
Access: open

A land-change map, `?pair=YYYY_YYYY` (default the latest). 404 `no such land-change map: planetai run earth change`. Without the admin or act token it is cut to the square `/earth` describes for that reader, with no ring at the node's point.

### GET /earth/year.png
Access: open

One year drawn from the embeddings in grey, `?year=` required. 404 `no frame for <year>: planetai run earth frames`. Without the admin or act token it is cut the same way, with no ring.

### GET /earth/wall.png
Access: open

The Wall's land-change image, for the pair `/wall` picks (the newest year-over-year pair, else the newest): the pixels that changed, inside the community's res-7 cells that fit a square centred on the node's res-8 cell, transparent elsewhere, with no ring and no scale bar. `/wall`'s `change.corners` place it, and `/wall` asks for it as `/earth/wall.png?pair=<a>_<b>`, so a new pair is a new URL; the route serves that pair's image and never another's, so a comparison that lands between the two reads cannot put a new image in the old corners. Without `pair` it serves the pair `/wall` picks. Either way it answers 204, as `/wall` shows no `change`, unless the pair's `wall` names the node's res-8 cell now (a crop from before crops named their cell is not served). It answers `Cache-Control: no-cache`, on a 204 too. 204 until `planetai run earth change` has drawn it for that pair. A pair computed before this image existed gets it on the next plain `planetai run earth change`, no `--force` needed. The pair's JSON then holds `wall`, `{bounds, ha, cell}`, or null when no community cell fits the square, a tile edge clipped the square read, or the node has no place, and then this route answers 204. A pair whose crop was cut round another res-8 cell than the node's now, or whose image is missing, is computed again on the next plain run, and `/wall` shows no `change` until it is.

### GET /earth/frame.png
Access: open

One year of real imagery, `?year=` required and `?source=` `sentinel` (default), `landsat` or `built` (Sentinel-2 with the buildings that are new since Open Buildings' first year outlined, from `planetai run earth-engine timelapse --outline`). `/earth`'s `imagery` lists the years of each. 404 names the years the node has.

### GET /place/kilometre
Access: act

What each small cell of the node's kilometre holds, from the map and the satellite the place pack keeps. `?cells=small` (default, about 190 m on a side) or `street` (about 70 m). It takes every cell that touches the circle of `PLACE_RADIUS_M`, numbered from the middle outwards. The number is the only name a cell has: no cell id and no coordinate is in the answer. Outlines are metres from the middle of the node's own 497 m cell, as in `/frame/`.

`{as_of, cells, edge_m, sides, radius_m, map_at, satellite_at, whole, list, names, empty, kinds, sorted}`. `sides` is `{small, street}`, the side of a cell of each size in metres. `whole` is `{map, satellite, only_satellite, road_m, path_m, mapped_of_hundred}` for all the cells together; `mapped_of_hundred` is how many of every hundred buildings the satellite counts are on the map too, null with no count. Each row of `list` is `{n, kind, inside, outline, map, satellite, only_satellite, road_m, path_m, names, share, less}`:

- `map`, `satellite`, `only_satellite`: buildings whose middle falls in the cell, so the cells add up.
- `share`: `{roof, green, road, water, open}`, whole percent of the cell's area, adding up to 100. A road takes 6 m of ground, a footway or a track takes none.
- `inside`: percent of the cell inside the circle. `kind`: `{key, en, id, es}`.
- `less`: `{map, only_satellite, road_m, path_m, names, roof, green}`, how many of the other cells have less, counting the cells at least half inside. `only_satellite` is left out with no satellite count. It is null for a cell that is less than half inside, or that the node's fetch did not cover in whole.

`sorted` holds, for each figure in `less`, the values of the ranked cells from least to most, so a cell's `less` is also its place in that line.

`kinds` lists the kinds that occur in `list`, each `{key, en, id, es, n}`, `n` being how many cells are of that kind. `names` groups the named places, each with the number of its cell. `empty` lists the groups the map has nothing of. With no satellite count the satellite figures are null, and with no map for this kilometre `map_at` is null and the lists are empty. The answer is read once and kept ten minutes, or until the map or the satellite is fetched again.

### GET /place/kilometre/plan
Access: act

The shapes of the node's kilometre, to draw it whole. Same token and same `no-store` as `GET /place/kilometre`, and read once and kept the same way. Every point is `[x, y]` in whole metres from the middle of the node's own 497 m cell, x to the east and y to the north, and everything is cut to the circle of `PLACE_RADIUS_M`. There is no coordinate, cell id or tile number in it.

`{as_of, radius_m, map_at, satellite_at, cell, buildings, only_satellite, roads, paths, green, water, streams, places, left_out}`

- `cell`: `{edge_m, outline}` of the node's own cell.
- `buildings`, `green`, `water`: areas from the public map, each a list of rings, the outer one first.
- `only_satellite`: the outlines of the buildings the satellite sees and the map lacks, as areas. Null with no satellite count.
- `roads`, `paths`: lines from the public map. Footways, tracks and the like are in `paths`.
- `streams`: river lines, when the hydro pack keeps them.
- `places`: the named places, `{name, group, at}`, nearest first. `group` is one of the groups of `names` above.
- `left_out`: how many shapes of a list are not sent, `{}` when all are. An answer carries at most 8,000 buildings of the map and 8,000 of the satellite, 6,000 roads and 6,000 paths, 3,000 green areas, 2,000 water areas, 2,000 streams and 600 places, the nearest the middle first.

Outlines are simplified to about a metre. With no map for this kilometre `map_at` is null and the lists are empty.

### GET /place/kilometre/{size}/{n}.svg
Access: act

`size` is `small` or `street`. Cell `n` of the list above, alone, as a file to save: `cell-12-188m.svg`, the number and the side in metres. It is drawn as `/frame/cell.svg` and `/frame/cell.png` are, with a scale bar under it and the credits under that. There is no figure, no name and no id in the file. A shape the node's fetch did not reach is left out and the file says so. 404 for a number with no cell, or a cell the node keeps nothing over.

The numbers depend on the node's radius. Send the `radius_m` the list came with as `?radius=1000` and the node answers 409 if its radius has changed since, so you never save another cell by mistake. Leave it out and the number is read with today's radius. The two calls below take it too.

### GET /place/kilometre/{size}/{n}.png
Access: act

The same drawing as a PNG.

### GET /place/kilometre/{size}/{n}/request
Access: act

`GET /place/kilometre/{size}/{n}/request?layer=streams&pack=hydro` answers `{"text"}`: the `curl` call a program would send for that layer in cell `n`, with the cell's id already in it. `layer` and `pack` are keys; leave `pack` out for a layer of the node's own. The text names the cell, so the node never keeps it or logs it. 404 for a number with no cell.


### GET /place/gaps
Access: token

The place pack's counts of what the map lacks within `PLACE_RADIUS_M` of the node. It is on no sharing list, so at every `SHARE_LEVEL` it answers only this machine or a request carrying a token. The figures are the ones `planetai run place gaps` writes to its file. It names no place and gives no coordinate.

```json
{"map": 214, "satellite": 260, "only_satellite": 71, "untyped": 190, "no_hours": 12, "unnamed_places": 3,
 "unnamed_roads": 9, "empty": ["worship", "staying"], "map_at": "2026-12-01", "satellite_at": "2026-11-28"}
```

`map` and `satellite` count buildings. `only_satellite` counts satellite footprints with no building drawn within 3 m. `untyped` counts buildings the map does not say the use of, `no_hours` named places without opening hours. `empty` lists the groups with nothing on the map at all, by the same keys as `/place/kilometre`: `eating`, `market`, `shops`, `school`, `health`, `worship`, `services`, `staying`. With no satellite count, `satellite`, `only_satellite` and `satellite_at` are null, never 0. With no map yet, every figure is null and `empty` is `[]`.

### GET /place/geojson
Access: token

The buildings, uses, green and roads the place pack counts, the ones within `PLACE_RADIUS_M`, plus the satellite footprints in the same circle (`sat`), as `{type: "FeatureCollection", features, diag, center, radius_m}`. `?kinds=` (default `building,poi,green,road,sat`) and `?tolerance=` in degrees. Token only, because these are the exact footprints around the address.

## Maps and cells

H3 cells and the node's own map tiles, so a browser map computes no H3 and asks nobody else. Every `/geo/` route but `/geo/cell` is `token`, since a fine cell or a ring centred on the node gives away its point.

### GET /geo/grid
Access: token

The cells covering `?bbox=west,south,east,north` at `?res=`, one ring wider, and the node's own cell: `{res, may_leave, edge_m, node, cells_ll}`. A box of more than 2,500 cells is 422.

### GET /geo/cell
Access: open

One cell's facts, by `?id=` or by `?lat=`, `?lon=` and `?res=`. `?children=` adds finer rings and `?polar=1` distances and bearings from the node. Returns `{id, res, area_m2, edge_m, parent, may_leave, is_node, cells_from_node, ring}`; an untrusted caller gets none of the fields relative to the node.

### GET /geo/measure
Access: token

Great-circle metres along `?path=lon,lat;lon,lat;…` (2 to 200 points), with `?from_node=` and `?each=`. Returns `{legs_m, total_m, points}`.

### GET /geo/planet
Access: token

Every cell on the planet at `?res=` 0, 1 or 2 (default 2), as `{res, cells_ll}`.

### GET /geo/rings
Access: token

Circles round the node, `?km=` up to eight distances (default `2,5,15`). Returns `{rings: [{km, ring}]}`.

### GET /place/cells
Access: act

The resolution-8 cells the node covers, each `home`, `held`, `claimed` or `open`. A private node answers seven, the one it stands in and the six touching it, `open` where it has not taken one. A community node answers every cell it covers, its own first and then nearest first. It covers nineteen at least, the cell it stands in and the two rings round it, and 500 at most; one that holds fewer takes the rest when it starts, as `start`, with one line in the ledger. Returns `{home, res, cells: [{cell, state, ring}], held, of, community_ready}`. `ring` is a `cells_ll` row, the id and then the corners as latitude, longitude. `held` counts home and the held cells, `of` is how many cells are in the list, and `community_ready` is true when nineteen or more are held. `km2` is the ground of the covered cells. `outside` is `{map, satellite, days, seconds}`: whether a new cell is sent to the map server and to Earth Engine on this node, how often it is asked again, and how long a poll is. A covered cell also has `map`, which is `here`, `coming` while the pack has not fetched it yet or `failed` after a try that did not work, and `stays`, the sentence saying why it cannot be taken away, or `null` when it can. A community node adds `beside`, the cells that touch its own, as `{cell, ring}`. It also adds `grown: [{at, count, added, removed, removed_rows}]`, oldest first: how it came to its cells, step by step, with the outlines of the cells a step took away in `removed_rows`. What it covered before the ledger started counting its cells is the first step, with `at` null; a node that starts fresh as a community node has no such step. A claimed cell is `held` while one of the node's own sensors has a reading in it from the last 24 hours, worked out on every read and never stored. The first time a node reads its cells it claims, as `adopted`, each neighbour where one of its `local` sensors stood within 500 m of it. The place pack fetches the map of each cell of a node that covers more than one, one a poll, nearest first, so a community node's nineteen take about an hour and a half at the default five minutes a poll. On no allowlist, so at every `SHARE_LEVEL` only loopback, `ACT_TOKEN` and `ADMIN_TOKEN` are answered, and `BACKUP_TOKEN` gets 401 `The node's cells need the household's token.` 404 when the node has no place yet.

### POST /place/cells/look
Access: act

What a change would add, and nothing is changed. Send `{"polygon": GeoJSON, "rule": "middle"|"touch"}`, where `middle` (the default) takes the cells whose middle is inside the limit and `touch` every cell it meets, or `{"cells": [id]}`. Returns `{add, rows, before, already, refused: [{cell, why}], seen}`, where `rows` has the outline of each cell in `add`. `add` also names cells claimed before that come back once the new ones join them, and `before` lists those. One you then name in `remove` is dropped for good. `seen` goes back with the change. 403 on a private node that sends a limit. 400 with a sentence for a body that sends both or neither, an unknown rule, a limit with fewer than three corners or one that crosses itself, or more than 500 cells.

### POST /place/cells
Access: act

Adds and takes away together, or changes nothing: `{"add": [id], "remove": [id], "aside": [id], "seen": from the look}`, with `?actor=<who>`. Returns `{added, removed, rejoined, seen}`; `rejoined` are the added cells the node had stored from before without counting them. To undo an addition, send its `rejoined` cells in `aside`, where they stop counting and stay stored, and the rest of its `added` in `remove`. To undo a removal, send its `removed` in `add`. One `place` row in `actions` with `choice` `cells:changed` names the cells and who. A private node takes only the six cells that touch its own (403 for any other). A community node takes any cell joined to the ones it has, and never goes below nineteen. A cell named in `remove` is dropped even if it was not counted, so it does not come back later. On a community node an addition that would bring back a stored cell you named in neither list is answered 400, and the look names those cells. There a request with `X-Agent` is answered 403: an agent can ask for the look, a person chooses. 409 with `{detail, added, removed, seen}` when the cells changed since `seen`. 400 with a sentence for the cell the node stands in, a removal that would cut the area in two, more than 500 cells, or a `seen` the node cannot read.

### POST /place/cells/{cell}/claim
Access: act

Claims one cell, `?actor=<who>`, and returns the same body as `GET /place/cells`. On a private node it is one of the six touching its own; the claim is the `keeper`'s, or `agent:<name>` with `X-Agent`, and it is a `place` row in `actions` with `choice` `claimed`; `X-Agent` wins over `?actor=`. On a community node it is any cell joined to its cells, and `X-Agent` gets 403. A sensor in the cell counts as `local` from its next poll. 400 for the node's own cell or one out of reach, 409 when the cell is already the node's.

### DELETE /place/cells/{cell}/claim
Access: act

Releases a claimed or held cell, `?actor=<who>`, and returns the same body as `GET /place/cells`. A private node files a `place` row in `actions` with `choice` `released`. A community node follows the rules of `POST /place/cells`: not below nineteen, the area in one piece, and no `X-Agent`. Its sensors stop counting as `local` at their next poll. The place pack deletes its map at its next pass over the cells' maps, which may be later than that. 400 for the node's own cell, 404 when the cell is not claimed.

### GET /frame/{shape}
Access: act

One shape of the place, cut to the node's own cells: `buildings`, `green`, `roads`, `water`, `contours`, `streams` or `picture`. On no allowlist, so at every `SHARE_LEVEL` only loopback, `ACT_TOKEN` and `ADMIN_TOKEN` are answered, and `BACKUP_TOKEN` gets 401 `The node's cells need the household's token.`. The first six come as JSON with `schema` (`frame-v0`), `shape`, `unit` (`m`), `cells` (how many cells the node has), `outline`, `polygons`, `lines`, `note` and `credit`. Every position is in whole metres, east then north, from the middle of the node's own cell. The answer holds no coordinate and no cell id. A node with more than seven cells has its shapes simplified to 2 m before the cut. `note` says in English, Indonesian and Spanish that somebody who knows these streets can still recognise the drawing, and how many of the cells have shapes when some have none. `partly` is in the answer only when some have none, and holds that last sentence by itself in the same three languages. `picture` is the satellite picture as a PNG, 1600 pixels on its longer side, with everything outside the cells painted over and its credit percent-encoded in the `X-Credit` header. What this route answers is `no-store`, its refusals too. Anywhere but on the node itself, a request with no token or a wrong one is stopped before it gets here, with the same 403 every closed path gives: that one has no such header, and it names only the share level and the path you asked for. 404 for a name that is not a shape, and for a shape the node has no data for, with the command to run, such as `planetai run place refresh`. 503 when the drawing could not be made, and the node's log then gets the kind of error without its text.

The node's own page draws on a whole sheet, so it asks with `?sheet=1` and gets the ground around the cell too: the shape is cut to a square of 1,200 m, 600 m each way from the middle of the node's own cell, wherever in it the house is. `half` is then `600`. It is `null` when you get the usual cut to the cells: the node holds more than one cell, or what it keeps does not reach the whole square, as when a height file of your own ends inside it. `outline` is the node's cells either way. For `picture` the header `X-Half: 600` says it is the square, 1600 pixels a side with nothing painted over, and without that header it is cut to the cells. To fill the square, the node has to hold the buildings, green and roads 1,500 m around it, and a terrain drawing made by an older version needs `planetai run terrain fetch` once more. The two files below are never made from the square.

### GET /frame/cell.svg
Access: act

The node's cells as a drawing to save, `cell.svg`: every shape the node holds except the satellite, in lines and areas, with the credits of the sources under it. It asks for the same token as `GET /frame/{shape}` and uses the same metres. The node writes no coordinate in the file, no cell id, and no name of its own or of the place. The credits are printed as they were written, and the one for a height file of your own is the text in `TERRAIN_DEM_LICENCE`, which can name a place. A shape the node does not have is left out and named under the drawing, and 404 comes when it has none at all.

### GET /frame/cell.png
Access: act

The same drawing as a picture to save, `cell.png`, over the satellite when the node has a picture of its cells. The token and the errors are those of `GET /frame/cell.svg`. The node draws one picture at a time, so a second request waits for the first.

### GET /place/reading
Access: act

The Place report's reading: what kind of place this is, and what is worth doing here. A community node at `SHARE_LEVEL=open` answers it to anyone, with `can_write` false; a house never does. Returns `{facts_at, rules, written, written_at, by, state, refused, credits, can_write}`. `rules` is the node's own reading, worked out on every read: `{sections: [{id, heading, lines}], avenues: [{title, why, first_step, layer, action, signal, with}], blind: [{what, command, facts}]}`. An avenue's `layer` is one of the seven layers of the Fab City Full Stack, and its `action` is `Map and research`, `Experiment` or `Rethink`. `written` is the last text a model wrote that held, `{sections: {id: paragraph}, avenues}`, with `by` as `{model, where}`; with none, `written` is null and `by` is `"node"`. `state` is `none`, `writing`, `written` or `refused`, with the reason in `refused`. `credits` has one line for each source behind a figure the node holds, as the pack gives it. `can_write` is true for the admin token when a model on the house's network can write. Distances are whole kilometres and nothing in the answer is closer than the res-8 cell. Same access as `GET /place/cells`.

### POST /place/reading
Access: admin

Asks a model on the house's network for the fuller text. Answers 202 with `{state: "writing", id}` at once and writes in the background, and `GET /place/reading` says when the text is written or refused. A second call while one is writing returns the same `id`. 409 with a sentence when no model on the house's network can write it. An online model is never asked, and neither is the small local one. The text is kept only when it has the five sections, four to six avenues in the frame, each resting on a figure, no person named, no quantity in words, no figure the node does not hold, no grade the findings do not give (dense, sparse, unplanned, unmet) and no section that repeats the node's own reading.

### GET /place/report.pdf
Access: open on a community node (`SHARE_LEVEL=open`), a token otherwise; a house has none

The Place report printed to a PDF, the file the node's printer container wrote at `PRINT_AT` (06:00 by default, `planetai printer on`). `GET` and `HEAD`, sent as `application/pdf` inline, with a file name of the place's name, `place-report` and the date it was printed. 404 `This node has not printed its Place report yet.` on a house and until the first print. A copy asked for with `?v=` the print's own version (the first 14 digits of the print time) is cached for a year, any other for no longer than it takes to ask again. [Place](place.md#the-pdf-a-community-node-prints) says how the printing works.

### POST /area
Access: act

What the node can say about an area. The body is one of `{"cells": [...]}`, H3 ids at resolution 5 to 10, `{"polygon": <GeoJSON Polygon or MultiPolygon>}` in longitude, latitude, or `{"mark_id": <n>}`, an area drawn on one of the household's own maps (not an agent's or a child's). The node covers it at resolution 8, up to 500 cells, about 370 km². Returns `{cells, res, own, peers, open}`.

- `own` is the node's own sensors in the selection, read only in its home and held cells: `{cells, sensors, metrics, unplaced, children_unplaced}`. A sensor with no point is counted in `unplaced` and never put in a cell.
- `peers` is the sensors of neighbouring nodes (`kind = 'peer'`) with a point in the selection, `{sensors, metrics, unplaced}`. Nothing writes `peer` rows yet, so today it is empty.
- `metrics` maps each metric to `{latest, latest_at, mean_24h, n}`, from readings of the last 24 hours and never a forecast hour. A block with nothing carries `why`, a sentence.
- `open` has one entry for each pack with an `area` hook: `{pack, source, licence, rows, as_of}` and sometimes a `note`, or `{pack, off: true, why}` when the pack is off on this node, `{pack, off: false, why}` when it has nothing for the area, or `{pack, error}`. `hydro` gives the rivers and level-12 basins it keeps that touch the area, with no call out. `eyes`, with `SPECIES_MATCH=on`, gives GBIF's open record counts per species, sending GBIF the area's outline and caching it a day. `forecast`, with `FORECAST_OPENMETEO=1`, gives Open-Meteo's next 24 hours at the area's centre, sending only that point and caching it an hour.

A request with `X-Agent` gets no pack's private channels. Same access as `GET /place/cells`. 400 with a sentence for a selection the node cannot cover or one over 500 cells, 404 for a `mark_id` that is not one of the household's drawn areas.

### GET /place/maps
Access: act

The household's maps, which `BACKUP_TOKEN` does not open (401 `Maps need the household's token.`), each with how many drawings it holds and which of the colours they use, and the six drawing colours: `{maps: [{id, name, owner, agent, pack, shared, held, share_error, from_node, marks, colours, updated_at}], palette}`. `colours` lists keys of `palette`, and is empty while the map has no drawing. `pack` is the id of the pack that made the map, read from the `actor` it posted the map with (`mobility-pack` gives `mobility`), and is null for a map a person, an agent or another node made; the household can change a pack's map like its own. A map with `from_node` set came from a child node and is read-only here. `share_error` says why a shared map has not gone up, and `held` is true while a drawing on the house keeps it here.

### GET /place/maps/{map_id}/marks
Access: act

A map's drawings as the Place screen draws them: `{marks: [{id, map_id, kind, colour, label, note, capture_id, length_m, area_m2, drawn_by, alert_id, event_id, created_at, updated_at, geometry}]}`, `geometry` as GeoJSON in WGS84 and the measures PostGIS's. A drawing keeps its `id` and its `created_at` through every change. While the map is shared, a drawing that touches the house's own res-10 cell also has `on_house: true`; the others have no such key. Any map may be read, an agent's or a child's too. Reading writes nothing to the ledger.

### GET /place/maps/{map_id:int}/notes.csv
Access: act

The map's drawings as a spreadsheet, for carrying away. `?actor=<who>` goes in the ledger. The file is named `<node>-<map>-<date>.csv` and has one row for each drawing, with these columns:

| column | what it holds |
|---|---|
| `number` | the drawing's `id`, which a change keeps |
| `day` | the day it was first drawn, in `NODE_TZ` |
| `kind` | `marker`, `line`, `area` or `note` |
| `words` | the label, then the note on a new line |
| `east_m`, `north_m` | metres east and north of the middle of the node's res-8 cell; a line or an area is placed at its middle |
| `length_m` | a line's length, else empty |
| `area_m2` | an area's surface, else empty |

No column holds a latitude, a longitude or a cell id. A drawing that touches the cell the house stands in keeps its number, day, kind and words, and its four measures are empty, so the file does not show where the house is. Words that start with `=`, `+`, `-`, `@` or a tab get a `'` in front, so a spreadsheet shows them and runs nothing. 409 without `NODE_LAT` and `NODE_LON`, 404 for no such map.

### POST /place/maps
Access: act

A new map, `{"name": "Garden plan", "owner"?: "Tomas", "actor": "Tomas"}`. Returns `{map}`.

### PATCH /place/maps/{map_id}
Access: act

Rename it, change its owner, or share it: `{"shared": true, "confirm": "exact"}`. Without `confirm` the answer is 409 with `detail` `{"code": "share_warning", "text": …}`, the warning the page shows before the second press. With no `PARENT_API_URL` it is 409 too, with only a sentence. `{"shared": false}` takes it back off the node upstream. 403 for an agent's map or one from a child.

### DELETE /place/maps/{map_id}
Access: act

`?confirm=<the map's name>&actor=<who>`. The map goes with its drawings, and from the node upstream too if it was shared.

### GET /place/maps/{map_id:int}.{ext}
Access: act

The map as `.geojson`, `.kml` or `.dxf` (R12, in metres of the UTM zone the node stands in), as a file named `<node>-<map>-<date>`.

### POST /place/maps/{map_id}/marks
Access: act

A drawing, as a GeoJSON Feature whose `properties` are `{kind: marker | line | area | note, label?, note?, colour?: 1-6, image?}`. Returns `{mark}` with the keys of the list above, measured by PostGIS. On a shared map, a drawing on the house's own res-10 cell also returns `warn` and holds the map until it is shared again.

### PATCH /place/marks/{mark_id}
Access: act

Any of `geometry`, `label`, `note`, `colour`, `image`, and `issue` with `words` to tie the drawing to an open issue as its acted step. Tying it again to the same issue keeps the act's time. Returns `{mark}`, and `warn` when a new geometry on a shared map touches the house's own res-10 cell.

`seen`, when sent, is the `updated_at` the caller had. If the drawing was changed since, nothing is written and the answer is 409 with `detail: {say: {en, es, id}, mark}`, `mark` being the drawing as it is now. Send the change again with its `updated_at` to keep yours. 422 for a `seen` that is not a time with its zone. Without `seen` the change is written as before.

### DELETE /place/marks/{mark_id}
Access: act

`?actor=<who>`. A tie to an issue stays in the ledger.

`&seen=<updated_at>` may be added, the `updated_at` the caller had. If the drawing was changed since, it is kept and the answer is the same 409 as for a change. Without `seen` it is deleted as before.

### POST /place/marks/{mark_id}/ask
Access: act

On a parent, ask a child for the photo on one of its drawings: `{"actor": "Ana"}`. Returns `{ask}`, whose `state` is `asked`, `sent`, `no` or `gone`. There is one ask per photo. Asking again while it waits, or after the photo came, changes nothing, and after a No or a `gone` it opens again. 409 for a drawing of this node's own, or one with no photo. The child hears it in the answer to its next hourly push.

### GET /place/marks/{mark_id}/photo
Access: act

On a parent, the file a child sent for the photo on this drawing. 404 until somebody at the child presses Send, and again once the photo is no longer on a map the child shares.

### GET /place/photos/asks
Access: act

On a child, what the node upstream asked for and nobody here has answered: `{asks: [{id, node, asked_by, asked_at, capture_id, drawings: [{mark, label, kind, map}]}]}`. Only a photo on a drawing in a map shared right now is listed.

### POST /place/photos/asks/{ask_id}
Access: act

On a child, the answer: `{"answer": "send" | "no", "actor": "Tomas"}`. Only a person answers, so a request with `X-Agent` gets 403. The answer goes up within the minute, once, with the file on a Send. 409 when it is answered already or the photo is no longer shared.

### GET /ground/meta
Access: open

Which of the node's map layers (`vector`, `drone`, `imagery`, glyphs, wind) are in `out/ground/`, with source, licence, size and the command that fetches each. A base map that is on the disk also says `reach_km`: how many kilometres it holds in full detail, each way from the middle of the node's cell.

### GET /questions
Access: token

The questions the node can answer about its ground. It takes `ADMIN_TOKEN`, `ACT_TOKEN` or a request from the node itself, at every `SHARE_LEVEL`: an answer says how far it is to the nearest school.

Returns `{schema: "questions-v0", questions}`:

```json
{
  "key": "walk-to",
  "ask": { "en": "How far is it to walk to a shop or a school?", "es": "...", "id": "..." },
  "state": "works",
  "reads": ["built"],
  "lacks": null,
  "answer": { "en": "In a straight line, the nearest school on the map is 340 m away and the nearest shop for food 1210 m.", "es": "...", "id": "..." }
}
```

`reads` are keys of layers in [`GET /layers`](#get-layers). `state` comes from their verdicts: `works` when every one is `usable`, `part` when some are, `waits` when none is. `lacks` is the key of the first layer it reads that is not usable, or null. `answer` is a sentence in the three languages, or null when the question waits or the node holds no figure for it.

The node asks `in-the-cells`, `trees-near-homes`, `roofed-or-paved`, `walk-to`, `where-the-rain-goes` and `missing-from-the-map`. A pack [adds its own](packs-reference.md#a-packs-layers).

### POST /place/redraw
Access: token

Brings the public map in again. It runs `planetai run place refresh` (the map around the node, from OpenStreetMap) and then the street tiles where Protomaps has a newer build than the node holds, plus the wider cut when `GROUND_WIDE_KM` is set. It takes `ADMIN_TOKEN`, `ACT_TOKEN` or a request from the node itself. Answers 202 with the same keys as the GET. One run at a time: 409 while one runs. A run can start at most every ten minutes: 429 with `Retry-After`. 409 too when the place pack is off. The refusals carry `detail: {say: {en, es, id}}`, and the 429 also `detail.again_at`.

### GET /place/redraw
Access: token

```json
{ "state": "done", "at": "2026-12-26T09:14:02+00:00", "took_s": 74,
  "changed": { "buildings": 3, "roads": 0, "names": 1 }, "why": null,
  "again_at": "2026-12-26T09:22:48+00:00", "editor": "https://www.openstreetmap.org/edit#map=17/.../..." }
```

- `state`: `idle`, `running`, `done` or `failed`. It is kept in memory, so it reads `idle` after a restart.
- `at`: when the run started while it runs, and when it ended after. Null while idle.
- `took_s`: seconds the last run took, or null.
- `changed`: how many buildings, roads and names were added, taken away or changed. 0 when nothing did, null before a run ends.
- `why`: `{en, es, id}`, one sentence, when `failed`. The parts that finished stay, and the part that failed leaves what the node had.
- `again_at`: when a new run may start, or null when it may now.
- `editor`: OpenStreetMap's editor, framed on the middle of the node's cell and never on the house. Null without `NODE_LAT` and `NODE_LON`. Edits there are public and are made in the person's own name.

A node with `GROUND_WIDE_KM` and `GROUND_WIDE_NAME` set, once fetched, also has `layers.wide` (with `name` and `reach_km`), `on_disk.wide` and `fetch.wide` in [`GET /ground/meta`](#get-groundmeta), and its tiles at `/ground/wide/{z}/{x}/{y}`.

### GET /ground/{layer}/{z}/{x}/{y}
Access: open

One tile of the node's own map: `vector` (OpenStreetMap, gzipped), `wide` (the same, over a larger square, when the node has one), `drone` (OpenAerialMap) or `imagery` (Sentinel-2). 204 where there is no tile.

### GET /ground/glyphs/{font}/{span}
Access: open

Label fonts for the vector map, as MapLibre asks for them: `/ground/glyphs/Noto Sans Regular/0-255.pbf`.

### GET /ground/wind
Access: open

The forecast pack's Open-Meteo wind field over the node's square, hourly for the next day: `{source, licence, attribution, fetched, n, km, lats, lons, times, speed_kmh, from_deg, at_node}`. `speed_kmh[t][row][column]` runs south to north and west to east, and `from_deg` is where the wind comes from. 204 with `FORECAST_OPENMETEO=0`.


### GET /wall
Access: open

Everything the Wall's map draws, in one read: `{home, centre, house, own, scales, hours, stations, island, roofs, lab, rivers, basin, river, grid, change, smoke, fires, scenes}`. `home` is the node's res-8 cell and `centre` its middle, `[lon, lat]`. `house` is false on a `community` or `district` node (`NODE_KIND`), and `own` is the size the node is, `community`, `city` for a district, or `base`, and the Wall opens there.

- `scales`: the three node sizes, base, community and city, each `{k, res, km2, cells}`: the res-8 cell the node stands in and the six touching it, then the same at res 7 and res 6. Each cell is `{id, own, ring}`: `own` is true on the cell that holds the node, and `ring` is closed, its first point repeated at the end.
- `hours`: the 24 hours `/issues` draws, as `buckets`, and for each hour the Open-Meteo wind (`wind_kmh`, `wind_from`) and the sea's wave direction and swell (`wave_from`, `swell_m`, `swell_s`). A direction is where it comes from, in degrees. `buckets` holds only the hours the node has rows for, so an hour with no row at all is missing from it, and the next value belongs to the hour after: read the timestamps, never count one slot per elapsed hour. A null is an hour that is in `buckets` with no reading of that series.
- `stations`: the outdoor stations the station packs read (their `stations: source:`), each `{lat, lon, pm25, now}`: `pm25` the 24 hourly PM2.5 values, and `now` the newest hour that has one, or null when that hour is more than three hours old. A Meshtastic radio or the household's own kit away from home is not one.
- `island`: Bali Air Dispatch's island-wide list as it reads now, `{at, items}`, each item `{lat, lon, pm25, at, network, official, place}`. Null when the list is over 3 hours old, and a station over 3 hours old is left out.
- `roofs`: `{osm_in_cells, mapped_radius_m}`, the OpenStreetMap buildings counted within that radius of the cell's middle, in whole 100 m (the place pack). The radius is the one the place pack counted in at its last fetch, less the farthest a point of the cell can be from its middle, so it is the same wherever in the cell the house stands and wherever in the cell the fetch was made; null when that fetch was made from outside the house's cell, or did not record where it was made (the place pack fetches again when it finds one).
- `lab`: the nearest fab lab, `{name, lat, lon, km}` (the make pack).
- `rivers`, `basin` and `river` (the hydro pack): the reaches that touch the city size's frame as GeoJSON, each with `m3s` and `order`; the basin that holds the cell's middle, a GeoJSON feature with `sub_area` and `up_area` in km²; and `{nearest_km, nearest_m3s, largest_km, largest_m3s}`, the nearest reach and the one that carries most.
- `grid`: `{fossil_low_pct, substation_km, plants, sun}` from the energy pack. `substation_km` is null while the pack's result was computed for another res-8 cell, until its next poll. `plants` are the plants of 1 MW or more within 30 km, each `{name, fuel, mw, lat, lon, km, large}`, nearest first; `large` is the energy pack's own cut, 100 MW or more. `sun` is `{kwh_m2, roof_kwh, panel_kw}`: the sun on each square metre of the cell today, what a panel of the size the house set would make with it, and that size. It is null when the pack has no `today`.
- `change`: the newest land-change pair the Wall may show, `{a, b, ha, corners, png}`, where `png` is `/earth/wall.png?pair=<a>_<b>` and `corners` its four corners, `[lon, lat]` from the north-west round (the earth pack, after `planetai run earth change`).
- `smoke`: the side smoke is arriving from, `{sector, from, to}`: `sector` is one of eight directions, 0 for north and on clockwise to 7 for north-west, and `from` and `to` are the ends of a distance band in whole km from the middle of the cell. Null unless the fire pack's last look, under two hours old, says smoke is arriving and could tell the direction. It gives no bearing and no point, and names no station.
- `fires`: the fires upwind of the cell in the last look by satellite, `{n, km, to}`: how many, and the distance in km and the direction in degrees of the nearest one from the middle of the cell. `km` and `to` are null when there is none. Null without a look in the last 24 hours, or without a wind to say what is upwind.
- `scenes`: what the Wall tells, in the order it is shown, each `{k, hue, title, figure, word, says, src, at, layers, data}`. `title`, `says` and `src` are `{en, id, es}`. `figure` is `{value, unit}`; a smoke distance is the band as text. `word` is how the figure was got: `live`, `partial`, `model`, `cached` or `example`. `hue` names a colour variable of the page, `at` is the day of the reading where there is one, and `layers` are the layers the scene belongs to, each `{key, figure, state, at, when}`: `figure`, `state` and `at` as in [`GET /layers`](#get-layers), and `when` the day in words, `{en, id, es}`, or null. The first scene, `sheets`, carries every layer. Then come `feels`, `day`, `kilometre`, `tomorrow`, `line` and `dust`, then `built`, `sun`, `ground`, `rain`, `around`, `smoke`, `change`, `lab`, `rivers`, `grid`, `basin`, `sea` and `island`, then `issue-<key>` for an issue none of those shows and `section-<id>` for a pack's section marked for the wall. A scene with nothing to show is left out. When no figure of the node is current, `sheets` is the only scene. `data` holds the scene's further figures, or is null. Its `shape` says how they are laid out: The node keeps the scenes for up to ten minutes, one copy for each kind of reader, and works out the next ones after it has answered, so a figure here can be a few minutes older than on [`GET /issues`](#get-issues). A copy stops being used as soon as a sensor, a private channel or what the node shares changes.
  - `hours`: `{line, unit, hours, places}`: the local hour of each value, and for each place `{key, label, values}`, the hours of the last day (`day`).
  - `rings`: `{line, unit, date, places}`, 24 values a place, the usual value of each hour of the day (`tomorrow`).
  - `week`: `{line, unit, places}`, each place `{key, label, over, n, of}`: one true, false or null for each hour of the week, how many are past the line and how many were read (`line`).
  - `fill`: `{line, unit, places}`, each `{key, label, value}`, the newest reading at each distance (`dust`).
  - `dots`: `{dots, line}`, each dot `{value, over, ringed}`, one a station with no name and no point (`around`, `island`). `ringed` marks an official station.
  - `rose`: `{sector, parts}`, the side something comes from, 0 for north and on clockwise (`smoke`, `sea`).
  - `parts`: `{parts}`, up to four further figures, each `{figure: {value, unit}, label}`.

  `label` is `{en, id, es}`. Without a token no `data` holds an indoor or private reading.
  - `kilometre` counts, among the H3 res-9 cells within 1 km of the middle of the node's cell (less where the mapped radius is shorter), those where OpenStreetMap's roofs cover more ground than its green, and those where green covers more.
  - `tomorrow` is the usual value of each hour over the last seven days (three days at least for an hour, twenty hours at least for a place), held against the heat line. It is marked `model`.
  - Without a token the figures are worked out with no indoor sensor and no private channel. On a `community` or `district` node the sentences say "this place" where a house node says "house".

Each of `island`, `roofs`, `lab`, `rivers`, `basin`, `river`, `grid` and `change` is null while its pack is off or has nothing yet, and a pack file the route cannot read costs only its own block.

It answers without a token, so nothing in it is finer than the res-8 cell. Distances are whole km from the cell's middle. Only public places carry a point, at 3 decimals. A station is kept only where the station packs' own radius and separation would keep it wherever in the cell the house stands, so a station near the house is never in the list. The rivers and the basin are chosen round the cell's middle, the roofs are counted round it, and the land-change image is placed by the Wall's own crop, never by the earth pack's square round the house. 409 before the node has a place.

## Images and things

A capture is one picture with the facts a reading has: when, which cell, who, with what. The file lives in `CAPTURES_DIR`, the row in the database. These routes are on no allowlist and `BACKUP_TOKEN` opens none of them, and no picture goes into an export, an aggregate or a parent push. The file is cleaned of EXIF and GPS on arrival.

### POST /captures
Access: act

Adds one picture as a multipart form: `photo` (jpeg, png, heic or webp, up to 40 MB), and optionally `kind` (`microscope`, `phone`, `camera`, `drone` or `balloon`), `lat` and `lon` or a resolution-10 `cell`, `note`, `taken_at`, `actor`, and `describe=1`. GPS in the picture wins over `lat` and `lon`; with neither, the capture stands in the node's own cell. A picture already there answers `duplicate: true` and writes nothing. Returns `{"ok": true, "capture": <row>}`; 503 when `CAPTURES_DIR` is missing or not writable.

### GET /captures
Access: act

The images, newest first, each with `at`, the point a map draws it at. `?cell=` at any resolution, `?kind=`, `?limit=` up to 500 (default 50).

### PATCH /captures/{cid}
Access: act

Changes an image's `note`, `kind` or `meta`. `{"confirm": true, "actor": "<name>"}` confirms the model's findings and `{"findings": [...]}` replaces them with a person's list; both are 409 before the image is described.

### POST /captures/{cid}/describe
Access: act

Asks the image model (`EYES_MODEL`, in this machine's Ollama) about one image now and keeps its `analysis`: a summary and `findings` by class. The model is told never to describe or count people. With `SPECIES_MATCH=on` a plant or animal gets GBIF's `taxon` and whether the country's GRIIS checklist lists it as introduced. 409 when no image model is set, 503 when Ollama does not answer.

### DELETE /captures/{cid}
Access: admin

Deletes an image and its file, from loopback or with `ADMIN_TOKEN`. Returns `{"ok": true, "deleted": <id>}`.

### GET /captures/{cid}/file
Access: act

The picture itself; `?w=` up to 1024 answers a JPEG thumbnail.

### GET /species
Access: act

The species people here confirmed in images, per taxon, most counted first: `{cell, species: [{key, name, rank, class, count, images, cells}]}`. `?cell=` narrows it to one cell.

### GET /things
Access: admin

What this home keeps: `{things, classes, choices, summary: {things, idle, repair, offered}}`. Each thing has `class`, `name`, `count`, `used` (`weekly`, `monthly`, `yearly`, `never`), `condition` (`works`, `needs_repair`, `broken`), `offer` (`no`, `lend`, `give`), `capture_id` and `note`.

### POST /things
Access: admin

Adds a thing; `class` and `name` are required. Every change to the things rewrites `stock.<class>`, `idle.<class>` and `repair.<class>` as `private` readings on the `things:<node>` sensor, and nothing sends those. Returns `{"ok": true, "thing": <row>}`.

### PATCH /things/{tid}
Access: admin

Changes a thing's fields. Returns `{"ok": true, "thing": <row>}`.

### DELETE /things/{tid}
Access: admin

Deletes a thing.

### GET /offers
Access: public

What this home chose to lend or give: `{node, cell, contact, offers: [{id, class, name, condition, offer, count, ask}]}`, never a note, a photo or a place finer than the resolution-8 cell. `contact` and `ask` open the node's Telegram bot ([the bot](bot.md)). The offers are also in the daily export.

## What the node learned

None of this changes a rule or a setting. An agent, a request with `X-Agent`, reads the house's learnings only while every model stays home: `AGENT_PREFER=private` and no model at an address
outside your network.

### GET /learned
Access: admin

`{learnings, digests, checked}`. A learning's `kind` is `worked` (per act-level rule, acted against unanswered, net of the street, with a `verdict`), `usual` (the house's and the street's usual hours) or `asks` (how often a rule asks and is answered, with a `suggest`). Each has a `status`, a `statement` the node wrote from its `numbers`, and `for_whom`. Checked again once a day.

### GET /learned/place
Access: open

The holding `usual` learnings of scope `place`, the outdoor sensors' usual hours, for the doors' Wall. It holds nothing about the house.

### GET /learned/search
Access: admin

The diary and the learnings, searched: `?q=` words, `?scale=` `day`, `week`, `month` or `year`, `?limit=` up to 50 (default 12). Returns `{q, results}`. The node writes one digest for each completed day, week, month and year.

### GET /household
Access: admin

Who is in the house, as the household said: `older` (over 65), `under5`, `lungs`, `pregnant` and `outdoor` (works outdoors), each true or false. It sets `for_whom` in `/learned` and adds one line to a matching heat or air alert on Telegram. It changes no threshold.

### PUT /household
Access: admin

`{"people": {...}}`, with only those keys and only true or false. An agent may not write it.

## The Index contract

What the node computes for the Fab City Index, and what the network has registered as measurable.

### GET /cells
Access: open

The Index cells this node can compute, in the `fci-cells-v0` row shape. Domain cells come from the packs' `cells.yml`, and a pack cannot claim `live` before its `min_buckets` of hourly data exist. A `Governance|<Scale>` row appears after an act-level alert in the last 30 days, `partial` while fewer than 5 were answered.

```json
{"city": "bali", "cell": "Environmental|Community", "value": 18.4,
 "unit": "µg/m³ PM2.5 (24h mean, sensors in this node's custody)",
 "source": "planetai-node · pack:air-quality", "observed_at": "2026-10-20T08:35:02+00:00",
 "state": "live", "notes": "...", "registered": 2, "adapter": true, "reviewed": 2, "candidate": 1, "capable": 2}
```

`state` is `live`, `partial` or `mock`, and nothing downstream upgrades it. The last five fields are the registry's counts for the cell (see `/sources`).

### GET /sources
Access: open

The network's registry of what can be measured, a pinned copy of `awesome-fabcity-data` in `data/sources/`; at v0.94.0, pin `2581344` with 305 entries. Filters `?pillar=`, `?scale=`, `?cell=`, `?pilot=`, `?wired=` and `?status=`, combined with AND. Returns `{registry, counts, count, sources}`, where `counts` gives every cell its `capable`, `reviewed` and `candidate` numbers (12, 17 and 67 over 19 cells at this pin). See [the source registry](sources.md). 503 when the registry is missing.

### GET /sources/{pillar}/{scale}/{slug}
Access: open

One registry entry, such as `economic/community/fablabs-io`.

### GET /packs
Access: open

The packs this node has loaded: each `pack.yaml` as parsed, with `id`, `path` and `kind` (`data` or `code`), and
`shows` and `says`, below. Without a token or from another machine, a pack whose channels are all `private` is left
out, and no entry holds `secrets`, `switch`, `env` or `path`. `/packs/all` does the same.

`shows` is `[{door, at}]`: the doors of the page that the pack's files open (`now`, `data`, `wall`, `place`, `map`), and
the address in each, such as `#now/air`. An issue gives all of Now, Data and the Wall. A layer gives Now, and Place when
its drawing has a shape. A section goes to Now or Data by its stage, and to the Wall when it says `wall: true`. A
readout for an issue gives that issue's place on Now, and a question opens the Map. `says` is one sentence in `en`,
`id` and `es`: where the pack shows, or why it brings nothing (switched off, nothing yet, refused, waiting for a key
or a setting, or files the node cannot read).

### GET /packs/all
Access: open

Every pack this node could run: each pack folder on its disk and each pack on the wild list that is not, under
`packs`, with `tier` (`core` or `wild`), `installed`, `on` (in `PACKS_ENABLED`, or that list is empty), `loaded`, and
`why` when it is not loaded (`switched off`, a code pack waiting, a `requires:` it does not meet, `not installed`).
An installed pack also carries `shows` and `says`. Wild packs carry `source`, `commit`, `added` and `status`. `list` says whether the wild list was read (once an hour).

### GET /packs/preview?id=
Access: admin token

What installing a listed wild pack would bring, read from its `pack.yaml` at the commit it would be installed at:
`author`, `status`, `source`, `commit`, `code_url`, `kind`, `metrics`, `needs`, `pip`, `settings`, and `loads_here`
(null, or why it would not load). Writes nothing.

### POST /packs/install
Access: admin token; refused to a request carrying `X-Agent`

`{"id": "<listed id>", "commit": "<the commit /packs/preview returned>"}`. Writes one request to `out/requests/` for
`planetai packs pending` on the host, which installs that commit only if the wild list still gives it, then restarts
the app. 409 while another install runs, or when the pack is here already. `GET /packs/install` (admin token) says how
it is going: `idle`, `waiting` (with `stuck` after three minutes), `running`, `done` or `failed`, with the node's `line`.

### POST /update
Access: admin token; refused to a request carrying `X-Agent`

Body `{}`. Asks the host to install the newer release the hourly check found, at once, whatever the 5 days and the
hour say: it writes one request to `out/requests/` for `planetai update pending`, and returns
`{"state": "waiting", "version"}`. 409 when this node runs from a git checkout, which updates only by hand with
`planetai update`, when there is no newer release, or while an update runs. A request carrying `X-Agent` is refused,
and no MCP tool calls it.

### GET /update/status
Access: admin token

How the last update is going: `{state, version, actor, line, t, stuck}`. `state` is `idle`, `waiting` (the host has not
picked the request up, and `stuck` is true after three minutes), `running`, `done`, `failed` or `refused`. `actor` is `auto` for the
node's own request and `gui` for Update now, and `line` is the last line the host's update printed. `failed` means the
update ran and stopped, and that version is not tried again by the node. `refused` means nothing was installed: the
request was more than 2 hours old, `AUTO_UPDATE` was off by then, the channel no longer served that release, or the
download did not arrive and the node is still on its old version. The reason is in `line`, and the node asks again.

## Federation

A child sends its parent hourly means and alert timestamps. Raw readings do not travel this way. See [federation](federation.md).

Both pushes are signed with the child's key, in four headers beside the token: `X-Node-Id`, `X-Node-Key` (the public
key, base64), `X-Node-Ts` (unix seconds) and `X-Node-Signature`, an Ed25519 signature over
`planetai-node-v1\n<route>\n<ts>\n<sha256 of the body, hex>`. The parent checks the token first, then the signature,
then pins the child's name to its key on first contact. A signature that does not verify, or a timestamp more than
10 minutes from the parent's clock, answers 401. A name pinned to another key, a key pinned under another name, or a
name that `registry.json` lists under another ID answers 409, and the `detail` says what to run. An unsigned push is
accepted under a name that has never signed, and refused with 401 under one that has.

### GET /aggregates
Access: token; on a community node at `SHARE_LEVEL=open`, also a request with no token, without the indoor sensors

This node's hourly means, newest first, without `private` channels: `[{bucket, sensor_id, metric, mean, min, max, n}]`. `?hours=` up to 2160 (default 24).

### POST /aggregates
Access: children

A child pushes the hourly means of its own outdoor sensors, and of its rooms only with `PARENT_INDOOR=on`, each row saying whether it is indoors.

```json
{"schema": "aggregates-v0", "node": "bayu-ungasan", "scale": "community",
 "rows": [{"bucket": "2026-10-20T07:00:00+00:00", "sensor_id": "sc-1234", "metric": "pm25",
           "mean": 18.4, "min": 12.0, "max": 25.1, "n": 12, "indoor": false}]}
```

The parent keeps each mean as one reading of sensor `<node>/<sensor_id>`, of kind `child`. Returns `{"accepted": <n>, "node": <this node's name>, "photo_asks": [...]}`, the photos this node asked that child for, each `{id, image, node, by, at}`. A parent cannot reach a home node, so this is how an ask goes down.

### POST /place/maps/received
Access: children

A child sends a map its household shared, whole, at most once a minute after each change, and a `delete` when it is unshared or deleted.

```json
{"schema": "planetai.place.map/v0", "node": "bayu-ungasan", "map_id": 7, "op": "put",
 "geojson": {"type": "FeatureCollection", "map": "Garden plan", "owner": "cc5gqlek2e2rhfy6", "features": [...]}}
```

The parent keeps it under the child's name and map id, its drawings replaced on each `put`, and lists it read-only in `GET /place/maps`. A drawing with a photo carries `image`, the child's number for it, and `photo`, `{kind, note, meta, taken}`, with `taken` the day it was taken. Where it was taken and who took it do not travel. The parent keeps both as the drawing's `photo`, and the file comes only on an ask. The map's `owner` is the child node, never a person: its ID when the push is signed (as `/aggregates` is, and pinned the same way), its name when it is not. A drawing carries no `drawn_by`. A map holds 2,000 drawings and 20,000 points at most (413), a drawing 1,000 points (422), and a colour is 1 to 6 (422). Returns `{"ok": true, "marks": <n>}` for a `put` and `{"ok": true}` for a `delete`. A photo that is no longer on any map of that child's closes its ask, and the file the child sent for it is deleted.

### POST /place/photos/received
Access: children

A child's answer to an ask, signed as a shared map is: `{schema: "planetai.place.photo/v0", node, ask, image, answer, picture}`, with `answer` one of `sent`, `no` or `gone`, and `picture` the file as base64 with a `sent` (null otherwise). The ask has to be that child's, for that photo, still waiting (404, 409). The picture is opened and written again with no metadata. It is a JPEG, PNG or WebP of 25 MB at most. Returns `{"ok": true, "state": …}`.

### POST /events
Access: children

A child pushes one row per alert it raised, timestamps only: `alert_id`, `rule`, `level`, `kind`, `raised_at`, `responded_at`, `acted_at`, `measured_at`. No text, actor or sensor travels. The parent counts them in its ρ. A community node pushes none: nobody can answer its alerts. Returns `{"accepted": <n>}`.

### GET /children
Access: token

The children this node has pinned, by name: `[{name, node_id, public_key, first_seen, last_seen}]`. `node_id` and
`public_key` are null for a child that still pushes unsigned. Set up › Sharing and `planetai children` show it.

### DELETE /children/{name}
Access: token

Forgets a child's pin, after it lost its key and came back as a new node. Its readings and events stay, and its next
push is pinned to the key it signs with. 404 when no child of that name is pinned. `planetai children forget <name>`.

## Open data and backups

### GET /export
Access: public

One day of this node as open data under CC BY 4.0, for `?day=YYYY-MM-DD`: hourly means, the Index cells, the first line of each alert (null for an alert raised before the one-time cut recorded in `data_cuts`, and for every alert while none is recorded), ρ and, with the things pack on, the offers. Never raw readings, `private` channels, secrets or readings of a source whose licence is non-commercial, and the node's own sensors are named by role (`indoor-1`), a child's as a home nearby (`home-1/outdoor-1`). `backup.sh` writes it every night to `exports/<node>/YYYY-MM-DD.json`.

```json
{"schema": "export-v0", "node": "bayu-ungasan", "lat": -8.825, "lon": 115.159, "day": "2026-10-19",
 "version": "v0.94.0", "licence": "CC BY 4.0",
 "hourly": [{"t": "2026-10-19T00:00:00+08:00", "sensor": "indoor-1", "metric": "pm25", "mean": 11.2, "n": 12}],
 "alerts": [], "cells": [], "rho": {}, "offers": []}
```

### GET /exports
Access: open

The daily exports on disk: `[{node, name, bytes}]`.

### GET /exports/{node}/{name}
Access: open

One export file.

### GET /backups
Access: pull

The database dumps, newest first, so a NAS can fetch the ones it lacks: `[{name, bytes, mtime}]`.

### GET /backups/{name}
Access: pull

One dump as `application/gzip`.

## Settings

### GET /settings
Access: public

Every runtime setting with its group, label, help and value, the bootstrap keys, and the keys the installed packs declare. Secrets are always masked, and without the admin token so is every value outside the public set (`settings.PUBLIC`). At `SHARE_LEVEL=off` an untrusted caller sees only `UI_LAYOUT` and `SHARE_LEVEL`. Without the admin token the node's coordinates, the backup and database folders and the broker host show only as set or not. Returns `{unlocked, runtime, bootstrap}`; each row has `key`, `group`, `label`, `secret`, `restart`, `help`, `value`, `set`, `source`, `choices`, `default`, `outward` and `runs_code`, and a pack's key also has `pack`.

### PUT /settings
Access: admin

`{"KEY": "value", ...}` sets runtime settings and pack keys, in effect within about 20 seconds; a blank value goes back to `.env`. An unknown key or a value outside its choices is 400. Each call writes a `settings` row to the ledger under the `X-Agent` name (default `gui`). `AUTO_UPDATE` is guarded by the admin token, like every write here. The `X-Agent` check on top only keeps the node's own agents out: they name themselves in that header (the local model's and the MCP tools' requests do), so a call whose `X-Agent` is not `doors`, `dashboard` or `planetai-cli` is refused with 403, and a call with no `X-Agent` is taken as a person's. The MCP `settings_set` tool refuses the key on its own. Returns `{changed, by, effective_within_s}`.

### GET /settings/phone
Access: admin

`{"act": <ACT_TOKEN>}`, which Set up draws as the QR code a phone unlocks with.

### GET /settings/raw
Access: admin

Every setting unmasked, for the node's own processes; `BACKUP_TOKEN` does not open it. Never call it from a browser.

## The agent surface

### /mcp
Access: admin

The MCP server over streamable HTTP at exactly `/mcp`, with `Authorization: Bearer <ADMIN_TOKEN>` on every call. Its tools call the API back on `http://127.0.0.1:8080`, as loopback. They are `status`, `health_check`, `sensors`, `context`, `readings`, `report_latest`, `report_now`, `report_bundle`, `learned`, `history`, `alerts`, `act`, `settings_get`, `settings_set`, `packs`, `cells`, `issues`, `series`, `export_day`, `run_pack_script` and `maintenance`. `act` refuses an empty note or a placeholder such as `done`. The [MCP page](mcp.md) describes each.

## Subscribers

A community node's bot keeps its subscribers here: a chat id, the feeds picked and a language, nothing else. Every route but the counts is a `POST` with the chat id in a JSON body `{"chat": "<id>"}`, never in a path or query string, and every route answers 409 `{"error": ...}` on a private node.

### POST /subscribers/start
Access: admin

Returns the subscribe card: `{text, keyboard, lang}`, where `keyboard` is rows of `{text, callback_data}` and a ticked feed starts with a check mark. It keeps nothing: a chat that is not a subscriber gets the card with no feed ticked and no row is made. The row appears with the first feed the chat picks.

### POST /subscribers/toggle
Access: admin

`{"chat", "what"}` where `what` is the name of any feed the node offers (the six every node has, `weekly`, `air`, `heat`, `waves`, `fire` and `rain`, and the feeds of enabled packs) or `lang:en` or `lang:id`. Flips the feed or sets the language and returns the card. A chat with no row gets one with the first feed it picks (the blank card's buttons for a language other than English send `<feed>:<lang>`, such as `air:id`, so the pick keeps the language); a language alone makes none, and the card comes back with nothing ticked in that language. Unticking the last feed deletes the row. Anything else leaves the row as it was.

### POST /subscribers/stop
Access: admin

Deletes the chat's row. Returns `{text}`, the goodbye in the chat's language.

### POST /subscribers/card
Access: admin

The card for a chat, or 404 when it is not a subscriber.

### POST /subscribers/now
Access: admin

The newest line of each feed the chat picked, from today, or a fixed line. Returns `{text}`.

### POST /subscribers/week
Access: admin

The latest weekly message in the chat's language, or a fixed line before the first Monday. Returns `{text}`.

### POST /subscribers/answer
Access: admin

`{"chat", "data"}` where `data` is the callback string of a button on the rain question: `wa:<YYYYMMDD>:y` or `wa:<YYYYMMDD>:n` for the first question, `wp:<YYYYMMDD>:<low point id>` or `wp:<YYYYMMDD>:x` (somewhere else) for the second. Stores the answer, one for each person and day, a later one replacing an earlier one, and returns the message for the next step as `{text, keyboard}`, where `keyboard` is rows of `{text, callback_data}` or null on the last step. After the answer window has closed it returns `{"text": "This question has closed."}` and stores nothing. A day nobody was asked about also answers the closed line. A chat that is not a subscriber (and not the node's own chat), a low point the node does not have, or a string that is not a button answers 404 and stores nothing. The chat id is not in any reply.

### GET /subscribers/counts
Access: admin

`{total, feeds, labels}`: how many subscribers there are, how many picked each feed the node offers (the six every node has and the feeds of enabled packs), and each feed's English label, in the bot's order. No chat id.

## The community page

A community node's bot opens a page inside Telegram where a person picks their feeds, reads today and reads the week. The page is a file the node serves, and it calls four routes. They answer a request carrying Telegram's signature and nothing else: every call sends the `initData` Telegram gave the page in the `X-Telegram-Init-Data` header, and the node checks its signature against the bot token (`TELEGRAM_BOT_TOKEN`). A bearer token does not open them, and neither does a caller on this machine. The chat is the signed user's own number, so nothing about it is in a path or a query string. Every route answers in this order: 409 `{"error": ...}` on a private node, 503 when the node has no bot token, 401 when the signature is missing, wrong or more than a day old, and 403 when the page was opened from a group or a channel and not from the person's own chat with the bot. Nothing is stored on a refused call.

### GET /tg/
Access: telegram

The page, `app/static/tg/index.html`, sent with `Cache-Control: no-cache, must-revalidate`. It holds no data of its own, so it is served to anyone. 404 on a private node.

### GET /tg/report
Access: telegram

The page the week button opens for the printed Place report: it shows the download while it comes, then opens the file. Served like the page, with `Cache-Control: no-cache, must-revalidate`, to anyone, and it carries no data. 404 on a private node.

### GET /tg/tg.js
Access: telegram

The page's one script, `app/static/tg/tg.js`, with the same header. It carries no data and calls only the four routes below. 404 on a private node.

### POST /tg/api/me
Access: telegram

`{place, lang, picks, catalogue, public_url}`. `picks` is the list of feeds the chat has picked, or `null` when it has no row (looking makes none). `lang` is the chat's language. With no row it is the `lang` of the body, `{"lang": "en"}` or `{"lang": "id"}`, which the page sends when someone taps a language before picking a feed; with no such body it is `id` when Telegram says the phone is in Indonesian, else `en`. A body that is anything else is ignored, and a chat with a row keeps its saved language. `catalogue` is the feeds this node offers in that language, each `{name, label, about, when, icon, group}`.

### POST /tg/api/save
Access: telegram

`{"feeds": ["air"], "lang": "en"}`. Stores the feeds the node offers, making the row if there is none, and returns what `me` returns. With no feed in the list the row is deleted and the answer carries `"stopped": true`. A body that is not that shape gets 400 and changes nothing.

### POST /tg/api/today
Access: telegram

What the chat's feeds said since local midnight, and the day's figures: `{date, lines, quiet, hours, figures, sources}`. `lines` are `{feed, icon, label, time, text, data}` (and `day` for the surf feed), `quiet` the picked feeds with neither a line nor a figure, `figures` one figure for each picked feed that has one (the number now, a strip of 48 hours from local midnight, measured and then forecast, and a line on what is ahead), `hours` the frame of those 48 hours and `sources` the credit of the forecasts they used.

### POST /tg/api/week
Access: telegram

The newest weekly message: `{head, lines, link, bars}`, or the fixed line in `head` before the first Monday.

## Warnings ahead

### GET /warn
Access: admin

The record behind the warnings ahead of a community node: `{hazards: [{id, feed, line, unit, live, open, card, bar, proposals, outcome_source}]}`, one entry for each hazard a pack declares ([Warnings ahead](warnings.md)). `open` lists the heads-ups for today and later and any that has not lapsed yet, as `{day, state, sent, texts}` with `texts` in English and Indonesian. `live` is true when the hazard is named in `WARN_LIVE`. `card` counts, at each of `after`, `tomorrow` and `today` (two days, one day and no days before), the node's own heads-up as `pair` and each source alone, as `days_reached`, `hits`, `misses`, `false_alarms`, `right_offs` and `wrong_offs`. `bar` is `{met, days, warned, false_per_hit}`, the three `WARN_BAR_*` settings and whether the day-before record meets them. `proposals` is the day before recomputed at the line and 20 % and 40 % either side of it, `{line, hits, misses, false_alarms}`, with `source_lines` when each source has a line of its own. `outcome_source` is where the latest closed day's figure came from, or null. A hazard that nothing on the node measures, swell, has a `card` of `{agreed_days, days_seen}` only and no proposals. 409 on a private node. With no token, or one the node does not know, you get 403, and a node token that is not the admin one gets 401. It reads and writes nothing.

## The ask pane

The dashboard's pane asks the model in Set up → Model about what the page shows, and keeps nothing it was asked or answered. It changes nothing either: a write comes back as a proposal for the person to press. See [Ask](ask.md).

### GET /ask/status
Access: open

Which model the pane asks first, where it runs and whether it answers: `{model, rung, where, host, running, why, rungs, leaves, tools, stored}`. `leaves` is true when an online model is in the order. A reader without the admin or act token, other than this machine, gets `host` null for a model on your own network (an online model's address stays), and `tools` without the `act` and `admin` ones. 404 when no model is set up, with the tag `planetai agent local` would pull.

### POST /ask
Access: open

One answer, streamed as `text/event-stream`. Takes `{messages, view, mode, focus?, prompt?}`, at most 24 messages. The node builds the model's context from `/issues` with no coordinate, sensor name or id in it, and `prompt: wall` builds the Wall's public context instead and offers the model no tools, so it answers from that context without thinking. The model reads `learned` only for the admin or act token or this machine. The events are `token`, `tools`, `retry`, `proposal`, `done` and `error`. 404 when no model is set up.

### GET /docs/search
Access: open

This documentation searched without a model, `?q=` of 2 to 200 characters: the whole query as a phrase first, then the sections that hold most of its words, a rare word weighing more than a common one. Returns at most 20 `{page, anchor, title, snippet}`.

## Wire formats

Each document that travels between nodes names its format in `schema`: `issues-v0`, `export-v0`, `report-v0`, `aggregates-v0`, `events-v0`, `days-v0`, `forecast-v0`, `planetai.place.map/v0` and `planetai.place.photo/v0`. A receiver never refuses on it: an unknown value is logged once and the fields it knows are read.

## What the node calls out

| To | When | What travels |
|---|---|---|
| `POST {PARENT_API_URL}/aggregates` | Hourly, with a parent set | The last 2 hours of hourly means of its own outdoor sensors, and of its rooms only with `PARENT_INDOOR=on`, with `PARENT_TOKEN` |
| `POST {PARENT_API_URL}/events` | Hourly, after an alert in the last 36 hours | Alert timestamps, a room's only with `PARENT_INDOOR=on` |
| `POST {PARENT_API_URL}/place/maps/received` | Within a minute of a change to a map the household shared | The map's drawings, at their exact place, with their labels, notes and measures, and each photo's kind, note, words and day |
| `POST {PARENT_API_URL}/place/photos/received` | Within a minute of somebody here answering an ask for a photo | The answer, and with a Send the photo's file, which lost its GPS when it came into this node |
| Telegram | Each alert at or above `ALERT_LEVEL`, each report, once per newer release, and `getMe` once a day for the bot's name | The message, with `TELEGRAM_BOT_TOKEN` |
| `planetai.fab.city/node0/get/VERSION` | Hourly, unless `UPDATE_CHECK=off` | Nothing about the house |
| GitHub's `registry.json` | Hourly, unless `UPDATE_CHECK=off` | Nothing about the house |
| GBIF | With `SPECIES_MATCH=on` and the eyes pack on: each new scientific name, and weekly the country's checklist and the record counts for the cell the node stands in and the six around it; and each area pulled on Place, at most once a day per area | A name, a country, seven cells with the node's own in the middle, an area's outline |
| Open-Meteo | With `FORECAST_OPENMETEO=1` and the forecast pack on, each area pulled on Place, at most once an hour per area | The area's centre |
| `POST {RETICULUM_URL}/send` | Each act-level alert | The alert text |
| MQTT | Each act-level alert (`MESH_ALERTS=1`), Home Assistant discovery (`HA_DISCOVERY=1`) | The alert's first line, discovery and state topics |

The sources the node polls are on the [sensors page](sensors.md).

## Where this leads

The [schema page](schema.md) says what each table and view holds. [Federation](federation.md) points a child at a parent, and [MCP](mcp.md) puts an agent on the node.
