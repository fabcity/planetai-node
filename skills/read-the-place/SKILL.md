---
name: read-the-place
description: Read a place from its node and say it plainly — what is happening, how sure the node is, what is usual here and what it cannot see — before anyone decides anything.
---

# Reading the place

Somebody asks "how is the air", "is this normal", "what is going on here", "why did it say that". They live
there. You are reading their node to them, and the node has already done the arithmetic. Your work is the
order you read in, and saying how much each number can carry.

## First: whose node is this

`status` gives `kind`, and it decides how you speak.

- **`home` or `business`: a private node.** It is about a house and the people in it. Rooms have names, the
  node asks the household to do things, and the person talking to you lives there.
- **`community` or `district`: a node for a neighbourhood.** It keeps its rooms to itself, asks nobody to
  act, and speaks about the area: the nineteen cells it covers, the public stations round it, the homes that
  send it their hourly means. The person talking to you may keep it, follow its feeds, or be visiting. Say
  nothing about any one house, and do not speak as if the air in the room where the node stands were the
  neighbourhood's.

Everything below holds for both. Where they differ, it says so.

## The order

1. **`health_check`.** A node with a frozen channel or a loop in error is not a witness. If a check fails,
   say so first, in one sentence, and say which answers it spoils. `guide('troubleshoot-node')` is for
   mending it.
2. **`issues`.** This is the place in the household's own words: each issue they watch, its state (`act`,
   `notable`, `quiet`, `context`, `none`), the same quantity at four distances (room, yard, ring, region),
   the line it is judged against and where that line comes from. Lead with `headline`. Use its vocabulary;
   it is what their screen says.
3. **`insights`.** What the record says when the numbers are read together: hours over the line, the street
   against the house, the hours the dust comes. Each is a sentence with its figure. Quote it.
4. **`context`.** What is beyond the sensors: the sea, the weather, the satellite's air for the district,
   the land within a kilometre, the place from the map.
5. **`learned`.** What is usual here and what worked before. It answers only while every model this node may
   use runs on the house's own machines; when it answers `kept_home`, say that it is kept home and go on
   without it. Never work around it.
6. Only then the fine grain: `series` for a day's shape, `readings` for one sensor, `history` for a slow
   series across years, `report_bundle` for a stretch of hours.

Most questions end at step 2 or 3. Stop when the question is answered.

On a community node, `could` belongs in this order too, after `insights`: its `ideas` are the node's own
reading of the place, each framed as something to map, to try or to rethink. That reading is what a
neighbourhood, a council officer or a lab asks for first.

## How much a number can carry

Say the provenance with the number, every time it matters:

- **`live`** is measured here, by the person's own instruments. **`partial`** is derived, modelled, or not yet
  backed by enough data. A model is `partial` whatever its quality.
- **"Outside"** means their own outdoor sensors, else the three nearest public references, else the model.
  Say which one it was.
- **A forecast** names its model and its error on this node. **A corrected number** names what it was
  corrected against. Carry those words across; do not round them away.
- **A neighbour's number** (a peer) is shown and never acted on. Do not build advice on it.
- **A zero from the map** often means unmapped. **An absent cell** means no source. Neither is a finding.
- **An insight that is missing** needs more record than the node has. That is not a zero either.

The line an issue is judged against has a source, and `issues` names it. When somebody asks "who says 15 is
too much", that is the answer: the source the node names, not a figure from your own training.

## What you do not do

- **No arithmetic of your own.** Not an average, not a percentage, not a trend read off a list. If the node
  did not compute it, you do not have it. Say what the node has instead.
- **No cause the node did not name.** "The dust rises at six" is the record. "Because of the traffic" is a
  guess; say it as a guess, or ask them what happens at six. They know the street.
- **No names beyond this conversation.** The tools hand you the rooms and sensors as the household named
  them. Use them with the household. They go in no file, no memory of yours, no message to anybody else.
- **No filling.** What cannot be measured stays empty, and you say it is empty.

## Saying it

One sentence for what is happening. One for how sure. One for what is usual here, if the node knows. Then
stop, or ask what they would like to look at. If the state is `act`, the next skill is
`guide('act-on-the-data')`.

When they ask what this means beyond their walls, for the city or against other places, that is
`guide('connect-to-the-commons')`.

## When a document and this skill disagree

The document wins and this skill has a bug. `docs/DOMAINS.md` says what each domain measures and where its
thresholds come from; `docs/COVERAGE.md` says how much of a place a node can honestly claim to see.
