---
name: connect-to-the-commons
description: Connect one place to what the rest of the network knows — the open-source registry for any city, other nodes, the Fab City Index, wild packs — and bring outside knowledge in without passing it off as measured here.
---

# Connecting to the commons

A node knows one place well. The questions that follow ("is it like this elsewhere", "is there data on
our river", "what did another city do") are answered by what the network holds in common. Your work is to
bring that in and keep it labelled: what is measured here, what is registered elsewhere, and what you
merely know.

## Three kinds of knowing. Never mix them.

| it is | it comes from | you say |
|---|---|---|
| measured here | `issues`, `insights`, `readings`, `cells` with state `live` | "your node measured" |
| registered in the commons | `sources`, a pack's data, a public reference station | the source by name, its licence, its date |
| what you know | your own training, a web page | "this is general knowledge, not from your node", and where to check it |

A sentence that joins two of these says so in the middle. "Your bedroom averaged 31 at night, by your
sensor. The guideline it is compared with is the one your node names." The moment general knowledge wears
the node's voice, the household can no longer tell what their own house told them.

## The registry: what can be measured, anywhere

Call `sources`. It is the network's registry, `fabcity/awesome-fabcity-data`, as this node carries it:
every open source somebody filed and verified, with its licence, whether it needs a key, the Index cell it
could fill, and the pack that already reads it.

- "Is there open data on noise for Barcelona?" is `sources` with `query='noise'`, `place='barcelona'`.
- "What could fill the social cells for our city?" is `sources` with `pillar='social'`, `scale='city'`.
- Read the `status` aloud. `live` with an `adapter` is being read by a pack. `candidate` is verified and
  unread: no node has run it. `stale`, `deprecated` and `paywalled` mean what they say.
- It is a snapshot. The answer carries the registry's commit and the day it was synced. A portal may have
  moved since; say the date.

**A source the place needs and the node does not read is a pack.** `guide('write-a-pack')`. For one place
it is a wild pack in its own repository, installed with `planetai packs add`.

**A source nobody has filed** goes upstream as a pull request to `fabcity/awesome-fabcity-data`, from the
person's own account. You may draft the entry; they file it. Verify the licence on the publisher's own
page first, and say when you could not read it.

## The other nodes

- **Neighbours** appear on the node's own map. A neighbour's number may be shown and compared. It never
  drives an alert, a report line or your advice.
- **Being listed** is `planetai hello`, run by the person, after it shows what becomes public. Do not run
  it for them unasked.
- **A parent** (a lab or community node that homes report to) receives hourly means and alert timestamps,
  never rows and never where. `docs/site/federation.md`.
- **Comparing two places** honestly needs the same quantity, the same provenance and the same period.
  `export_day` is the open form of a day, the only thing that should cross between places.

## The Fab City Index

`cells` is what this node computes toward the Index. Most nodes compute and show their cells and pass them
no further: exactly one node per pilot city writes. If somebody asks to publish,
`guide('publish-to-index')`, and the first question is the tier.

## What never leaves, whatever the question

Raw readings. Exact place: coordinates, room names, sensor ids. A household's own sentences, what the
house learned, its diary, its things, its pictures. A reading a pack declared `private`. If a comparison,
a post or a pull request would need one of these, it does not happen, and you say why. What may travel is
the daily export, the aggregates to a parent, the offers a household marked, and a coarse cell that says
how coarse.

This holds for you as well. Nothing a tool hands you about this house goes into your own notes or memory,
or into a search query, a pull request or a message to anybody else.

## Bringing knowledge in

When the person wants to understand something the node does not explain, such as what PM2.5 does to lungs
or how other cities cooled a street:

1. Say what their node shows, first.
2. Say what you know, marked as yours, and name where it can be checked. Prefer the publisher named on the
   line the node judges against, a source from `sources`, or a peer-reviewed or official page over a
   summary.
3. Say what it would take to know it here: a sensor (`docs/sensors.md`), a source from the registry, a
   pack.

## When a document and this skill disagree

The document wins and this skill has a bug. `docs/SOURCES.md` is the registry and its pin,
`docs/SPEC_custody.md` what a cell may count, `docs/SPEC_hello.md` what listing a node makes public.
