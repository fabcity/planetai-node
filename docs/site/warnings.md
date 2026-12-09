# Warnings ahead
<!-- checked: v0.93.0 -->

A community node keeps what its forecasts said about heavy rain, heat, a big swell and smoke a day or two before, and what each day turned out to be. Where two forecasts agree it also keeps the heads-up it would have sent. Nothing is sent, so every heads-up is marked not sent. A private node writes none of this.

## What the node writes down

Each time a forecast source is read, the node keeps what that source says about each day ahead, for each hazard it can warn about. A day here runs from 06:00 to 06:00 in the node's time zone (`NODE_TZ`), so the night after an evening belongs to that evening. From 07:00 the next morning it keeps what the closed day measured, where something on the node measures it. When two sources agree, it keeps the heads-up, in English and in Bahasa Indonesia, and marks it not sent.

| hazard | feed | the two sources | agree when | what happened is read from |
|---|---|---|---|---|
| rain | Rain and floods | BMKG and Open-Meteo | one is at `RAIN_HEAVY_MM` (50 mm in the day) and the other at half of it | the nearest Digital Subak gauge within 10 km, else the airport's SYNOP total |
| heat | Heat | BMKG and Open-Meteo | one is at `WARN_HEAT_FELT` (39 °C felt) and the other within 2 °C of it | the outdoor public stations |
| swell | Waves | the two wave models, `forecast-marine` and `forecast-gfswave` | one is at `WARN_SWELL_M` (2.5 m, at a period of `WARN_SWELL_S` seconds or longer) and the other at half of it | nothing, because nothing on the node measures the sea |
| smoke | Air | the CAMS air forecast and the fires upwind | one is at its line and the other at half of it: `WARN_SMOKE_PM25` (25 µg/m³) and `WARN_SMOKE_FIRES` (25 burning places), the half of the fires rounded up | the smoke-day record, where the node holds it: two or more smoke hours make a smoke day |

Each pack declares the hazards it knows: the forecast pack two, the coast pack and the fire pack one each. Every hazard needs Open-Meteo for at least one of its two forecasts, and swell for both. `FORECAST_OPENMETEO` is `0` by default ([the configuration reference](configuration.md)), so until you set it to `1` no heads-up can open, since the second forecast never arrives.

A heads-up is `possible` when the two sources first agree. It becomes `still on` once, in the last 12 hours before its day and at least six hours after it last changed. It becomes `off` when they have not agreed for six hours, and `back on` once, if they agree again. Each heads-up has room for three messages at most.

A source's last run counts for 12 hours (`WARN_RUN_FRESH_H`). If a source is silent for longer, no new heads-up opens, and the ones already open wait. Nothing changes while one of the two is missing, and a heads-up goes `off` only after both have answered and still disagree.

When a day has closed, its heads-up is marked `lapsed`.

## Where you read it

On Now, Next days has a row under the days for each hazard with a heads-up open, with the first line of what it would say and "not sent" beside it. Only a screen holding a node token draws it.

Data has a Warnings ahead tab on a community node. Each hazard has its own block, with its heads-ups and a table of how they scored. Under that it says where the hazard stands against the bar, and a second table shows what other lines would have done. For swell it says that nothing measures this here, and how often the two models agreed.

`GET /warn` gives the same figures to a script, with the admin token ([the API](api.md)). With no token, or a token the node does not know, it answers 403, and with a node token that is not the admin one, 401. `planetai run forecast warn` prints them in a terminal.

## The scorecard

Every figure is counted at three distances before the day: two days, one day and the day itself. A day counts as reached when what happened is at or above the line, and for smoke when it was a smoke day.

| count | what it means |
|---|---|
| days reached | days that got to the line |
| warned right | days reached that the node had a heads-up for, at that distance or earlier |
| missed | days reached with no heads-up |
| false alarms | heads-ups on a day that did not reach the line |
| taken back, right | the heads-up went off and the day did not reach the line |
| taken back, wrong | the heads-up went off and the day reached it |

Each source also has its own count, as if it alone had warned at its own line. A day with no measurement is left out of every count.

The table of lines replays the days before at the line in use and at 20 % and 40 % either side of it, keeping the second source at half. For each line it shows how many days it would have warned right, missed and called falsely. It ignores the heads-ups the node actually kept, so you read what a different line would have done. For smoke every source's line moves by the same share.

## Starting to send

A hazard is ready to go when its record on the day before has reached the bar: at least `WARN_BAR_DAYS` days reached (3 by default), at least `WARN_BAR_WARNED` of them warned (2), and no more than `WARN_BAR_FALSE_PER_HIT` false alarms for each one warned right (1). The page says whether it is met. Swell never meets it, because nothing here can say what the sea did.

Naming a hazard in `WARN_LIVE`, a comma-separated list in Set up under Alerts, is how you say it should send. This version sends nothing: a hazard named there is shown as named, and its heads-ups stay marked not sent.

No rule sends to the Heat feed on the subscriber card for now, and the heat heads-up here is recorded and not sent, so someone who picks only Heat hears nothing ([Feeds](feeds.md)).

## Settings

| Setting | What it does |
|---|---|
| `WARN_HEAT_FELT`, `WARN_SWELL_M`, `WARN_SWELL_S`, `WARN_SMOKE_PM25`, `WARN_SMOKE_FIRES` | the lines above; rain's is `RAIN_HEAVY_MM` |
| `WARN_BAR_DAYS`, `WARN_BAR_WARNED`, `WARN_BAR_FALSE_PER_HIT` | the bar |
| `WARN_LIVE` | the hazards named as sending; blank now |
| `WARN_RUN_FRESH_H` | how long a source's last run counts; a source silent for longer pauses the heads-ups that are open |

Each one is in [the configuration reference](configuration.md).

## What the record holds

The three tables are `warn_runs`, `warn_outcomes` and `warn_heads` ([the schema](schema.md)). No person is in any of them. Nothing is pruned from them and the backups hold them, while the scorecard counts the last 120 days.
