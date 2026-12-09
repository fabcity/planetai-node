# Feeds for subscribers
<!-- checked: v0.93.0 -->

On a community node, anyone can start the node's Telegram bot, pick what they want to hear about, and get a short message when it happens. A private node does none of this.

## What a subscriber gets

A person opens the bot and sends `/start`. In a private chat the bot says what it does and gives one button, "Pick your feeds", that opens the node's page inside Telegram. Nobody is subscribed until they pick a feed. Someone who has picked already sees "Change your feeds" on the same button. `/feeds` shows it again, and the bot's menu button, "Feeds", opens the page too.

### The page

The page has three tabs.

- **Feeds** lists every feed the node offers with what it sends and when, and a switch for each. A switch saves at once. The chat is added to the node when the first feed is switched on, and deleted when the last one is switched off, the same as `/stop`. The language, English or Bahasa Indonesia, is chosen under the feeds.
- **Today** has a row for each feed you picked, with the number now, a strip of 48 hours from local midnight to tomorrow night, and a line on what is ahead. The hours already past are drawn solid from what the outdoor stations around the node measured, the rest is the forecast the node reads, and a thin mark shows the hour now. Air shows the fine dust, Heat what the air feels like and the UV, Rain and floods the rain and the strongest gusts, Big swell warning the swell and its period, and Fire the fires seen in the last 24 hours, the nearest one and where the wind comes from. Under a row sits the newest line the feed has sent since midnight, with its time. A feed with no row and no line says "Nothing yet today". A feed from a pack can show more than its line, such as a set of good hours for each spot; the surf windows for today come from the evening before, and show as "Surf, today" with the time they were sent. A forecast issued more than 26 hours ago is left out, and a station that has been quiet for more than three hours gives no number now. The foot of the tab names where the forecast comes from.
- **Week** shows the newest weekly message: the head line, the fine dust for each of the seven days as bars, and one row for each line the week supports. When the message ends with a link, a button at the bottom, "Open the full report", opens it.

The page opens on Feeds for someone who has not picked a feed, and on Today for everyone else. It takes its colours from the person's Telegram, light or dark, and starts in Bahasa Indonesia when Telegram is set to it. It loads nothing from anyone but the node. It works only when opened from the bot in a person's own chat; opened from a group, or outside Telegram, it says so and shows nothing.

To have it, the node must be a community node, with `TELEGRAM_BOT_TOKEN` set and `PUBLIC_URL` an `https://` address that reaches the node's `/tg` path from outside ([Sharing](sharing.md#a-public-link-for-the-report-and-the-wall)). A node without that address keeps the card, and so does a group chat, because Telegram opens a page from a button in a private chat only. The card has a button for each feed and one for each language, with nothing ticked. The first tap on a feed adds the chat to the node, and `/feeds` shows the card again.

### The feeds

| Feed | What it sends | When | Where it comes from |
|---|---|---|---|
| Weekly report | a head line with the dates, then one line for each thing the week's readings support | Mondays at 07:00 local | the node's own readings and the model points |
| Air | the air around here is unhealthy, or smoke has reached the node | once a day at most | the outdoor stations the node reads, and the fire rules |
| Heat | nothing of its own at the moment; the week's hottest afternoon is in the weekly report | not yet | the node's own readings |
| Big swell warning | a heavy, long-period swell is arriving, with sheltered beaches only and small boats staying in | when it happens | the marine model point |
| Fire | satellites saw fire near, and fire upwind | any time, even at night | the fire pack |
| Rain and floods | heavy rain in the next 24 hours | once a day at most, and once before a storm | the forecast, against `RAIN_HEAVY_MM` |

The swell warning is the feed called `waves` in the node's data, and a chat that picked it before keeps it. A pack can add a feed of its own, such as a forecast for a spot, and it is shown only while that pack runs.

Any pack can add a feed to the page. The pack names it, gives it an icon and says what it sends and when in English, and in Bahasa Indonesia where it likes (English shows where it does not), in a `feeds:` block of its `pack.yaml` ([Packs](packs.md#fields-in-packyaml)). The feed appears while the pack is on and goes when the pack is turned off. It starts unticked for everyone.

No rule sends to the heat feed at the moment, so somebody who picks only Heat hears nothing until one does. The node does write down a heat heads-up a day or two ahead, and marks it not sent ([Warnings ahead](warnings.md)).

Each line has two parts: what is happening, then what to do. Air readings are in µg/m³ of fine dust (PM2.5). A feed sends at most one line a local day. The exception is a fire upwind of the node, which can send again. The smoke line and the air-around line share the air feed's one line a day, so on a day the air was already called unhealthy the smoke line waits.

The weekly message has a head line with the place and the dates, then only the lines the week's readings support: the worst air day, the hottest afternoon, the highest swell, the rain, the hour the air is usually worst. A week with none of them sends nothing. If `PUBLIC_URL` is set, the last line is a link to the report.

## The question after heavy rain

On a community node, the rain feed can also ask once. It is off until `WATER_ASK` is set to `1`. With it off, a question already asked stays answerable for its 48 hours and a line already queued still goes out; the node keeps each day's rain either way. When a finished local day measured 20 mm or more on the node's own rain gauge, or on the nearest station, the next morning from 07:00 local the feed sends everyone who picked it one message, "It rained 25 mm yesterday. Did water stand or run near you?", with Yes and No buttons. A house node never asks. After Yes, and when the node has found low points on its ground ([the `terrain` pack](packs-reference.md)), the message changes to ask where, with one button for each low point, named by direction and whole hundreds of metres from the middle of the node's cell, and one for somewhere else. After No, or after the where, the message changes to a thank-you. It says how many neighbours have answered for that day only once three have; fewer, and it only says thank you.

A person's answer is kept against a salted hash, never the chat id, and a person who stops has it unlinked. The question closes 48 hours after the day ends, and a button pressed after that says the question has closed. The question is a message of its own beside the day's rain line, never joined to it, and it is not shown in `/now` or on the page.

## The line before a storm

When water stood at a low point on three days, the node keeps the smallest rain those days measured as that point's line ([the `terrain` pack](packs-reference.md#terrain)). When the forecast for the next 24 hours is at or above it, a community node's rain feed sends one line, once per storm: "🌧️ 41 mm of rain forecast in the next 24 hours." and under it "Water stood at the low point 300 m to the south-west on 3 days like this. Worth clearing the drain before it rains." The point is named by whole hundreds of metres from the middle of the node's cell and one of eight directions. Its last sentence is the only one a feed sends that suggests doing something, and the line has no buttons.

A storm is an unbroken run of hours at or above the line. The line goes out in the first 6 hours of the run and not again for 24 hours. The day's other rain line does not stop it, and quiet hours hold it back like any other line. Once it is queued, the heavy-rain line of that day does not follow it. A house node never sends it. Until neighbours have answered the question after heavy rain on three days at a place, no line exists and nothing is sent.

## What a feed never carries

A feed line is built from outdoor and public readings only. Each feed rule reads outdoor and public rows only, and when the line is queued, a row that names an indoor sensor or a private channel is dropped.

A child node's station counts only when that node signs what it sends, because an older child did not say which of its sensors were indoors. It is never named: a line about it says "a neighbour's station".

## Commands

| Command | What it does |
|---|---|
| `/start` | says what the bot does and shows the button that opens the page, or the card where there is no page; adds nothing |
| `/feeds` | shows the button again, or the card, to change feeds or language |
| `/now` | the newest line of each feed picked, from today |
| `/week` | the latest weekly message, or the day it first comes |
| `/stop` | deletes the chat from the node |

Someone who picks a feed gets its lines from then on, not the ones queued before; `/now` still shows today's.

Anything else gets one line saying what the bot does. No model answers a subscriber. The keeper's chats (`TELEGRAM_CHAT_IDS`) keep everything they had, including asking the model, and can use these commands too.

## When messages go

The node checks for new lines every 2 minutes and sends one message per person per check, with everything that person picked. Quiet hours (`QUIET_FROM` to `QUIET_TO`, 22:00 to 06:00 by default) hold every line except a fire upwind. A held line goes out when quiet hours end, unless it is 12 hours old by then, counted from when it was queued, and then it is dropped. If Telegram is down, the lines wait for the next check. It waits a moment between chats, and when Telegram asks it to slow down it waits and tries once more.

## What the node keeps

A chat number, the feeds picked, the language, the date they started and when the last message went. Nothing else: no name, no messages. `/stop` deletes the row. If someone blocks the bot, the node deletes the row on the next send. Backups leave the subscriber data out, and the chat number is not written to the log. Set up › Subscribers shows counts only, how many people and how many on each feed.

## Settings

| Setting | What it does |
|---|---|
| `PLACE_NAME` | the name on the card and at the top of the weekly message |
| `PUBLIC_URL` | the link that ends the weekly message, and the address the page opens from; it must be `https://` for the page |
| `WATER_ASK` | `1` lets the rain feed ask about standing water after heavy rain; off by default |
| `RAIN_HEAVY_MM` | the forecast rain, in mm over 24 hours, that sends the rain feed; 50 by default |

## Adding a feed line to a rule

A rule in a pack can carry a `feed:` block. The `feed:` block and the rules the feeds come from are in [Alerts](alerts.md). Its `name` is one of the feeds on this page, a pack's included. It can also carry a `data:` column, kept beside the line for the page and never sent in the message. A rule can also carry `community: false`, and then a community node never sends it, or a `community:` message in English, Bahasa Indonesia and Spanish, which a community node says instead of the household message. Without one it says the feed line, and a rule with neither says nothing there. A rule with a feed line goes to the feed's subscribers and not also to whoever runs the node.
