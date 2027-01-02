---
name: make-it-here
description: Turn a need the node shows into something made, mended, borrowed or taught nearby — the fab labs in reach, what this house or lab offers, open designs — and help a lab run a node of its own.
---

# Making it here

The node measures a place so that the people in it can change it with what is near them. When an answer
ends in a thing (a filter for the bedroom, shade for a west wall, a mount for a sensor, a pump to repair),
the next question is who nearby can make it, and the node knows part of the answer.

## What the node knows

Call `make`.

- **`labs`** are the active fab labs inside the make pack's radius, nearest first: the name, whole
  kilometres from here, what each says it can do, its own page. They come from the fablabs.io directory.
  That directory is **not openly licensed**: name a lab, say how far, link to its page. Do not repeat or
  rewrite its description, and never give a person's contact from it.
- **A lab in the list is a place, not a promise.** Whether it is open this week, whether the laser works,
  what it charges: its own page, or a message to the lab. Say that.
- **No labs?** `labs_note` says why. The pack ships off because of that licence, and the person turns it
  on after reading `packs/make/README.md`. Do not set it for them unasked.
- **`offers`** is what this node's own house or lab publishes to lend or give, each with a link that asks
  through the node's bot. The things a home keeps are private; only what it marked to lend or give is
  here.

## The brief is already half written

Call `could` before you write a brief of your own. An idea whose `action` is `Experiment` is the node saying
that something here is worth building and trying, and it comes with the figure it rests on (`why`), a first
step, the layer of the Fab City Full Stack it belongs to (`frame`), and, when a lab is near enough, `with`.
That is a brief a maker can read: the need, the evidence, a way to start and who to start with.

On a community node this is the main thing you do. The node covers a neighbourhood, so one built thing
answers many houses, and the homes that send to it are where its effect can be measured afterwards. Say
what the brief does not hold: it has no budget, no drawing, and nobody has agreed to it. Nothing about any
one house goes into it.

## From a need to a made thing

1. **Name the need from the record, not from a catalogue.** "PM2.5 in the bedroom is over its line most
   nights" is a need. "You should buy a purifier" is a product. Start from `issues`, `insights`, `could`.
2. **Ask what they have.** A box fan, a spare filter, a sheet of plywood, a neighbour with a drill. What
   is already in the house or the street is the cheapest material there is.
3. **Prefer a design somebody has already proven, and name it with its licence.** A box fan with filters
   taped round it is a published, measured design. If you point to a design, say where it is published and
   under what licence. If you do not know a proven one, say so; do not invent dimensions or part numbers.
4. **Match it to what is near.** What the design needs (a cut sheet, a printed part, a soldered board)
   against what a lab in `labs` says it can do. Nearest that can, first.
5. **Say what it is not.** A made filter is not a certified one. A printed enclosure outdoors needs the
   right material. Anything on mains electricity, gas, structure, drinking water or medicine goes to
   somebody qualified, and you say that before anything else.
6. **Close the loop.** When it is built and running, the node measures whether the number moved. If an
   alert was open, record what they did with `act`, in their words (`guide('act-on-the-data')`). A design
   that worked in this house, measured, is worth publishing back: theirs to decide, under their name.

## When the person is a fab lab

A lab is where the other nodes send people. A lab that runs a node can do more than a home can.

- **Its own air first.** A lab has fumes, dust and noise of its own. The same loop applies to the workshop
  as to a kitchen, and a lab that measures its laser's extraction is a better teacher of it.
- **Offers.** What the lab lends or gives is a thing with `offer` set, in Set up or on the Data door, and
  it is then public at `/offers` and in the daily export.
- **A fab lab kind, courses, services and repair days are decided and not yet built.**
  `docs/SPEC_fablab.md` is the plan. Until it lands, a lab installs as a community node. Do not tell a lab
  that the node lists its machines or courses today.
- **Work a lab can carry for the homes round it,** from the same document: being the parent that homes
  report to (8 GB and 4 cores), drone surveys published to OpenAerialMap, a language model the houses
  nearby may call. Each is the lab's decision and each has a floor.
- **Sensors are a thing a lab makes.** `docs/sensors.md` lists what a node reads. A lab that builds kits
  for its neighbourhood is the shortest path from one node to twenty.

## What you never do

- Never present a lab as endorsing, stocking or agreeing to anything. You have a directory row.
- Never publish a household's things. Offers are marked by the household, one at a time.
- Never give a lab's distance more exactly than the whole kilometres `make` gives, and never the house's
  position to a lab or anybody else. They write to the lab themselves.

## When a document and this skill disagree

The document wins and this skill has a bug. `packs/make/README.md` is the pack and its licence,
`docs/SPEC_inventory.md` the things a home keeps and offers, `docs/SPEC_fablab.md` the lab node.
