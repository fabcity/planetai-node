# The report
<!-- checked: v0.94.0 -->

The report is the node telling the household what the ground is doing, in their language, on a schedule. The node
writes it itself, with SQL against its own tables, so a node with no model reachable anywhere still gets it. With
the `make` pack on, it can also name the nearest workshop where somebody could make or fix something.

`app/report.py` holds both halves: `bundle()`, every number the node has about the window, and `sheet()`, the
report written from it.

## The two reports

The report on this page is the short one. The node writes it on a schedule, sends it to the chat and keeps a copy in
`reports`.

There is also a long one, written only when you ask for it, with `POST /report/write`
([the API](api.md#post-reportwrite)) and the household's token. It goes through the place layer by layer, with what
could be done for each. It is sent to nobody and no copy is kept. In a house it can be written without the rooms, and
that version can be passed on. It takes its distances and its satellite figures from the middle of the node's cell,
the way a reader without the token gets them, and so does a community node's report, which never names a room. `app/written.py` writes it.

The sentences about what could be done come with the packs, and they are general. Read them all in Set up, under
**Suggestions**, before you rely on them. There you can change the words, add your own and switch one off. A sentence of
yours is used before the pack's, so it takes their place until you switch it off or remove it. When somebody who lives
there has read the list, press **Mark all of these as read**. The node keeps the date and asks for no name. Until then
the report says nobody there has read them, and a sentence whose words change goes back to unread.

Its page is `/?layout=report`, and **write a report**, one of the icons in the bar at the top, takes you there. With no token on
the screen it asks for one. The keys write it again, download the text, print or save it as a PDF, and in a house
leave the rooms out. It prints on A4 or Letter in four pages, five or six when the node has many layers, and each
page says which report it is, when it was written and its number. A node with no packs has much less to say and
prints on two pages. Writing it sends nothing to anybody, so if somebody should read it you have to pass it on
yourself. Somebody who knows your streets can still recognise the place from the drawings, so think about who you
give it to.

### The page of the reports

Two shorter reports open on the same page, and the links at its top change from one to the other. They have the same
bar as the rest of the node, and both print.

- **The place**, at `/?layout=report#place`: the reading the node made of its ground and ways to improve it, what it
  cannot see yet, the forecast for the next days, the layers with their figures, the years the satellite has seen and who to
  credit. Where the node prints its own PDF every day, **The PDF** opens the last one.
- **The week**, at `/?layout=report#week`: how many days were bad, hour by hour, and the weeks before. You pick the
  figure, the sensors and the two lines, and the address keeps what you picked, so you can send it to somebody. On a
  community node the smoke days are under it.

On a community node set to `SHARE_LEVEL=open` anybody can read these two with no token. In a house the page asks for
the token, the week names the rooms on your screen, and the paper never does, because printing asks the node for the
week again without them.

The earlier page still has its own two, at `/?layout=doors#place/report` and `/?layout=doors#data/report`. A public link
goes on using those, see [Sharing](sharing.md#a-public-link-for-the-report-and-the-wall).

If you change the page, this prints the reports from a made-up place and reads the paper for what should not be on it:

```bash
PLAYWRIGHT_ENTRY=file:///path/to/node_modules/playwright/index.mjs node tools/report_check.mjs
```

It needs Playwright with its Chromium, and Poppler for `pdfinfo`, `pdftotext` and `pdftocairo`. Without
`PLAYWRIGHT_ENTRY` it prints `SKIPPED` and checks nothing.

A community's report also has figures for every cell, in `where.places`: the share of that cell's ground under roofs
and the share the public map shows as green. `where.ground` has the same two for all the cells whose map the node has,
taken as the total over that total ground, so it is not the average of the cells. Roofs a model found in satellite
imagery count too, and the figure then says it is modelled. A cell whose map is still being fetched says so and shows
nothing. No sensor reading is given per cell.

## When

`REPORT_EVERY` takes 3, 4, 6, 8, 12 or 24. Each divides 24, so the rhythm does not walk round the clock, and
anything else falls back to the default. Left blank, `REPORT_EVERY` is 6 on a private node and 24 on a community
node, which writes one report a day. `REPORT_ANCHOR` is the local hour it counts from (0 to 23), 6 when blank: a
private node reports at 06:00, 12:00, 18:00 and 00:00 where it is, a community node at 06:00. `planetai report every 12` and `planetai report at 7` change
it without a restart, and so does the dashboard's Set up view.

The rules loop checks once a minute. In the first twenty minutes of a due hour it writes the report, and the
`reports` row for that local hour is the lock, so a container that restarts inside the window does not send twice.
A report due inside quiet hours is written and stored with `held_quiet` and not sent; the next report to go out
folds every held hour in and opens with "Overnight and this morning." A node that was off for a week reports the

A report with nothing new to tell is written and stored and not sent (`REPORT_SKIP_EMPTY`, on unless you set it to
`0`). Nothing new means no heat, no alert in the window, no sensor that ran unusual, nothing still over its line, no
sensor that stopped and no failed check that is yours to fix: the report would have been where the air stands and
"Nothing needs doing before the next report." Three reports always go: one with something to tell, the one at
`REPORT_ANCHOR`, so a quiet house still hears from its node once a day, and the one that carries a held night or
the morning memory. The next report that is sent covers every hour since the last one that was, and says
"Overnight" only when a night was held. A skipped report is in `GET /report/latest` with `sent` false and
`held_quiet` false, and `planetai logs` says "written and not sent: nothing new". On a private node at its default
rhythm a calm day is one message where it was four.
last two days (the window is capped at 48 hours).

## Read one now

1. **Run `planetai report`.** The node writes a report at once and sends it. The terminal prints the text, then
   `  written by node, sent.`, and Telegram, when it is connected, receives the same text. `written by node` means
   the node wrote every sentence itself, from its own tables, with no model. With no admin token in `.env` it stops
   at `no ADMIN_TOKEN in .env; run planetai ui`.
2. **Run `planetai report last`.** It prints the last report's text and one line under it, `<date> <time> · <hours>
   hours · written by node`, with `· HELD for quiet hours, folded into the next one` when quiet hours kept it back.
   Before any report it prints `no report yet; the first one lands at the next due hour`. A report you ask for does
   not move the scheduled ones.

## The four parts

Plain text in `ALERT_LOCALE` (English, Bahasa Indonesia or Spanish), each part a sentence or two, an empty part left
out, and written to stay under a hundred words. There is one sign, the headline's, and a line is always named with
its owner and its unit, never as a bare number.

1. **The headline, in words.** Heat first, if an open act-level alert comes from the `heat` pack or the event
   engine has sent a heat event that is still open: "dangerously hot" only at `heat_danger` or a danger event
   (feels like 40 °C or more), otherwise "🌡️ It is hot inside." Else the worst indoor PM2.5 against 35 (unhealthy)
   and 15 (the clean line), said as unhealthy, middling or clean. Else that there is no sensor inside yet, so what
   follows is the district and not the rooms. No number in it. A community node has no rooms: it reads the air
   outside, its own outdoor sensors first, else the public stations, and says "the air here" only when three or more
   read alike. Otherwise it names the station, and it names one that reads worse than the rest. With none it says
   no station here has sent an air reading yet.
2. **What happened, per room, with the local time.** (A community node leaves out heat and every sentence about a room.) Heat, at most two rooms: "In Kids and Living Room it has felt
   past this house's heat line, 35 °C feels-like, since 14:47." (an `unusual` event is "hotter than usual", never
   past the line). Then each act alert with a threshold, one sentence per room, at most two: "Kitchen went past the
   US EPA's unhealthy level, 35.5 µg/m³, at 15:00; it is back under now." or "…, and is still past it." The lines
   are the rules' own: the US EPA's unhealthy level (35.5), its level unhealthy for everyone (55.5), the WHO line
   (15). Then up to two rooms whose window was unusual: "Studio was more humid than usual.", "The air in Kitchen was
   dirtier than usual." Then one clause only the models know, if its rule is loaded and crossed: a heavy swell, or
   the European air model (CAMS) putting the district past the US EPA's unhealthy level.
3. **The one thing to do.** When the node knows one, [the nearest place to make or
   fix](#the-nearest-place-to-make-or-fix) comes first. Then a room still over its line, a sensor gone quiet (the place
   and the device: "Check Terrace (Kit A): it has stopped sending."), or the
   first failing health check, in the household's words ("A sensor has gone quiet: Kitchen."), never the admin's
   fix and never a source refusing (the dashboard's Running section names those). Or "Nothing needs doing before
   the next report." A community report leaves that line out when there is nothing to do.
4. **The invitation.** "Ask me anything about the air, the heat or the sea." Always last on a private node: the
   morning memory goes above it. A community report has no invitation, and its morning memory goes at the end.

## The nearest place to make or fix

When the bundle holds a `facility` row, the third part opens with one line before the to-do, so a person reads
what happened first and only then where somebody could act on it:

```
Nearest place to make or fix something: {lab}, {distance} km ({up to three capabilities}).
```

The distance is measured from the middle of the node's res-8 cell, so the line says the same wherever in the cell
the house stands, and anyone can read it at `SHARE_LEVEL=open`. It reads `<0.1` for a node inside a lab, and the
capabilities are in the report's language. The row comes from the `make` pack, which is off unless both
`MAKE_ENABLED=1` and `PACKS_ALLOW_CODE=1` are set, and which stores only the labs within `MAKE_RADIUS_KM` (50) that
publish coordinates. The same line is offered on the alerts in `GET /issues`, as `asks.where`. The line adds to the hundred words.

> **Careful.** The Fab Lab Network directory the pack reads is not openly licensed: each lab keeps copyright in its
> own record, and no data licence is published. Fab City Foundation's permission to read it covers the Foundation,
> not each node's operator. Read [packs/make/README.md](../../packs/make/README.md) before turning it on, and leave
> it off if that matters to you.

## Two numbers behind it

**Notability** is the window's mean for a sensor and metric against the mean of the same local hours on each of
the previous seven days, in standard deviations of that baseline. It is null until three days exist, so a node in
its first three days claims nothing. It decides which two places get a sentence in part 2, which is how the report
can say "The air in Kitchen was dirtier than usual." without anyone reading a chart.

**Trend** compares the second half of the window with the first, against a step per metric: 3 µg/m³ for PM2.5,
half a degree for temperature, and 5% of the window's range for a metric with no step of its own.

## The bundle

Everything the sheet was written from, as one JSON document, SQL only, most of it run as the read-only role:

| key | what it holds |
|---|---|
| `meta` | node, locale, local time, window, held hours |
| `series` | per sensor and metric: min, max, mean, n, trend, notability, the usual value and how many baseline days |
| `observations` | sea, weather, satellite air, place, land, with yesterday's value |
| `now` | the `stats` view |
| `alerts` | the alerts in the window |
| `open_act` | unanswered act alerts of the last 24 hours, at most five |
| `open_events` | the event engine's open act events that were sent, with their rooms (on `ALERT_ENGINE=events` only) |
| `sensors_quiet` | the house's own sensors that sent a reading and have gone quiet, each with `sensor_id`, `name`, `source_name` (the platform's own name, which a room hides, or null) and `silent_minutes`; never a survey such as the things it keeps, and never a radio that has not sent yet |
| `rho` | ρ now and a week ago |
| `previous` | the last sent report |
| `cells` | the Index cells, with what changed |
| `rules`, `health` | the loaded rules, the health checks |
| `facility` | the nearest lab, or null |
| `<pack>/<rule>` | the first row of every pack's `contributes: report` rule |

On `ALERT_ENGINE=events`, `alerts` and `open_act` leave out the rows the replaced packs record without sending, so
the report tells what reached the household. A contributor may not use a name the bundle owns (`RESERVED` in
`app/report.py`); one that tries is skipped and logged. The bundle is trimmed to 64 kB by dropping the least
notable series first.

`GET /report/bundle?hours=` returns it behind the read-only or admin token, and the MCP tool `report_bundle` reads
it too. Any number in a sentence about the node must come from here. No sentence of the report says ρ; a ρ
sentence is proposed in `docs/SPEC_rho.md` and not built.

## A model in the path

This version ships without one, and the schema is ready for it. Every report row carries `sheet` (always the node's
own text), `text` (equal to `sheet` until a model rewrites it), `depth` (`sheet` today; `brief`, `standard` and
`deep` reserved), `rung` (`node` today; `local`, `remote` and `online` reserved) and `fallback_reason`, for a model's
text that is refused because it invented a number, timed out, or had no agent. `REPORT_DEPTH` takes `auto`,
`brief`, `standard` or `deep`, and changes nothing yet. When a model comes it is handed the bundle and the sheet,
anything it writes is checked against the numbers in them before it goes out, and the sheet is what the node falls
back to.

## Delivery

The report goes to Telegram with its own sign and no other, and to Home Assistant's *latest alert* entity. The
mesh and Reticulum do not carry it.

The first report sent each day that finds yesterday's diary entry written carries, in Telegram only, the house's
memory, between the to-do and the invitation: yesterday's entry, last week's on a Monday, last month's on the 1st
and last year's on 1 January, then each learning whose status changed that day (now holding, weakening or gone),
in its own sentence. `LEARN_PUSH` sets it: `all` (the default), `week` (only the week, month and year) or `off`.
The memory is never in the stored report, `/report/latest`, the bundle, Home Assistant or the mesh, which other
people and machines can read. `reports.memory` says which report carried it, so a restart does not send it twice,
and whatever does not fit in one Telegram message is left for `/learned`.

| | |
|---|---|
| `GET /report/latest` | the last report, always with the same keys: `schema` (`report-v0`), `id, ts, due_local, window_hours, depth, rung, text, sent, held_quiet, fallback_reason`, and `note`, which is null when a report exists and "no report yet; the first one lands at the next due hour" when none does. Open at `SHARE_LEVEL=open`, but a reader without a token gets `text` null on a community node, and for a report written before the node began keeping that text back |
| `GET /report/bundle?hours=` | what it was written from; read-only or admin token |
| `POST /report/now` | write one now and send it; admin token. Written without a `due_local`, so the scheduled one still happens |
| `planetai report` · `report last` · `report every N` · `report at H` · `report level act`, `warn` or `info` | the same from the command line; `level` sets `ALERT_LEVEL`, what may interrupt between reports |
| `report_latest` · `report_now` · `report_bundle` | the same over MCP |

## The digest on the page

`GET /issues` carries a second summary, separate from the report: `digest`, four sentences, one per stage
(observe, decide, act, measure), in English, Bahasa Indonesia and Spanish. It also carries `simple`, the paragraph
simple mode draws on Now (the house's own stations and the nearest others, the oldest open alert, how the last 30
days of asking went), and `prompts`, the ask pane's questions, the first three of which it opens with. Every figure
in them is one the page already draws further down, and the node writes them. On a node whose alert engine is
`shadow` or `events` the open alerts they count leave out the heat and air alerts, because an event stands for
them.

The measure sentence reads "Of the {acts} alerts here that asked for something, {answered} have been answered, and
the usual wait was {median} minutes." It is not ρ: it counts the Act stage's ledger, where an alert is answered
once it has an `acted` or `measured` row, and ρ has its own window and its own query in `app/index.py`.

## Smoke days

On a community node with the `fire` pack in `PACKS_ENABLED`, the Report tab also shows a section called Smoke days. It keeps one row a day for the
place. It reads the node's own outdoor air, so it does not need `FIRE_ENABLED`, which only switches on the fire download. A
private node keeps no smoke-day record.

An hour counts as a smoke hour when the outdoor PM2.5 from the outdoor sensors in and around the cell is at least 25 µg/m³, at least one and a half
times what that hour usually reads over the 14 days before, and at least three of those sensors are reporting. A day with two
smoke hours or more is a smoke day. A day where too few hours could be judged is shown as a gap, since a sensor that went quiet says nothing about
the air. The record starts 14 days after the node first read the air outside, and until then the
page says the date it starts. Where the air is over the line most hours anyway, the page says so instead of picking
out single days.

The section draws a strip with a cell for each day, the smoke days in each month, the hours of the day when smoke was
in the air, and the eight sectors the wind came from on smoke days, with calm and changing wind counted beside it. The
wind is a measured one first, from a sensor or a public station, and the BMKG forecast when nothing was measured. It
is the wind's direction and says nothing about where the smoke came from. The Print smoke days button prints the
section on one A4 page, and the weekly PDF carries it as a page of its own (that one in English or Indonesian). `GET /smoke` serves the same record
([API](api.md)).

While the `fire` pack's hourly look says smoke is arriving, the section opens with one line, "Smoke is arriving now
from the north-east, 10 to 25 km away.", and Now shows a Smoke row above the others with the same direction and
distance. Pressing that row opens this section. A day on which the node said smoke was arriving has a ring around its
cell in the strip, so you can see whether the day ended as a smoke day.

## Contributing to it from a pack

A rule with `contributes: report` and no message is never sent. Its first row lands in the bundle under the rule's
id, where the sheet may read it and a model may quote from it. Five ship:

| contributor | what it puts in the bundle |
|---|---|
| `insight/digest` | inside, outside, modelled, the day's mean and peak, the trend |
| `nearby/alone` | a ring of fewer than two stations, or none within 10 km |
| `forecast/ahead` | wind and rain for the next day |
| `surface-heat/ground` | the ground's temperature in the node's cell at the newest clear Landsat pass, against the land around it, beside the house's own outdoor air at the same half hour (else the weather model's) |
| `season/record` | this week's PM2.5 around the node against the usual: each Bali Air Dispatch station's last 7 days against its own preceding 60, the median of the differences, and the station count, whether or not it crossed a line |

How to write one is on [Packs](packs.md).

## Where this leads

This page is the household's report, to the keeper. The weekly report on the air, in the colours of Indonesia's air
index, is [on its own page](#the-page-of-the-reports) and in [Grafana](grafana.md#the-weekly-report), and the Place report,
which a stranger may read on a community node, is described on [Place](place.md).

Between reports the node speaks only when a reading crosses a line: [alerts](alerts.md) is how it asks, and
[channels](channels.md) is where the asking reaches people.
