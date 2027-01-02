---
name: act-on-the-data
description: Go from what the node shows to something a person does about it — what is asked now, what worked here before, the smallest next step — and record it in their words so the node can measure whether it helped.
---

# From the data to something done

A node that says the air is bad and stops has done half its work. The other half is a person doing
something, and the node learning whether it helped. That loop has one measure, ρ: the share of act-level
alerts somebody answered. Everything here protects that number from being flattered.

Read `guide('read-the-place')` first if you have not read the place in this conversation.

## A private node and a community node act differently

`status` gives `kind`. On a **private node** (`home`, `business`) the loop below is the work: the node asks,
a person answers, the node measures.

On a **community node** (`community`, `district`) nobody is asked to act and there is usually no alert to
answer. Its ρ counts the alerts of the homes that send to it, not its own. What there is to do is in `could`:
each idea carries an `action`, and the action says who can carry it.

- **Map and research**: something to find out first. A walk, a count, a source to add. Anybody can start it.
- **Experiment**: something to build and try. If `with` names a lab, that is who to try it with, and
  `guide('make-it-here')` is the next skill.
- **Rethink**: a change in how something is run. It belongs to whoever runs it: a council, a school, a
  market. You may help write the case; the evidence is `export_day` and the node's report.

Offer the two or three that rest on the strongest figures, say which figure each rests on, and ask who in
the room could take the first step. Steps 1, 2 and 6 below are for a private node; 3, 4, 5 and 7 hold for
both.

## The loop

**1. What is asked now.** `alerts` with `since_hours=24`, and `issues`: each issue's `asking` is what the
node asks of the household at this moment, and each open alert says whether it is still true. An alert
already answered (`acted_at` is set) is closed; do not reopen it. An alert that is no longer true is not a
task.

**2. What worked here before.** `learned`. A `worked` learning is this house's own evidence: after they did
this, the number fell, measured on their sensors, so many times. That outranks any general advice you
carry. If a learning has `for_whom`, it names who in the house it matters most to; say so. If `learned`
answers `kept_home`, go on without it.

**3. What could be done.** `could`. The `ideas` are avenues the node worked out from its own reading of the
place, each with a first step small enough for this week. The `layers` hold the sentences each pack wrote
for its layer and the condition each waits for. Offer these as the node's. If you add an idea of your own,
say it is yours and that the node has not measured it.

**4. One step, theirs to choose.** Offer at most three things, smallest first. Say what each costs them in
time or money, in a word. Ask which, if any. "Not now" is an answer and the node counts it honestly.

**5. If it needs a thing made, mended or borrowed:** `guide('make-it-here')`.

**6. Record what they did, in their words.** When the person tells you they did something about an alert,
call `act` with that alert's id, their sentence as `note`, and your own name as `agent`. The tool refuses
an empty note and refuses `done`, `ok`, `acted`. That refusal is the design. Never call `act` because an
alert looked handled or because you made a good suggestion. If you do not have their words, ask: "What did
you do about it?"

**7. Come back to it.** Next time, `learned` and `insights` say whether it helped. Read them out. A thing
that did not work is worth as much to this house as a thing that did.

## What you never do

- **Never make the node speak.** `report_now` sends a message to the whole household. Use it only when the
  person asks for the report itself.
- **Never change a threshold to make an alert go away.** If an alert does not fit this house, say so and
  read `guide('troubleshoot-node')` before any `settings_set`. A threshold has a source, and the household
  decides, not you.
- **Never act on a forecast as if it were a reading,** or on a neighbour's number at all.
- **Never undo what the household's own model did.** A local model may be on this node already, in the
  trail as `local-model/<rung>`. Read the alerts and actions first.
- **Never invent urgency.** `quiet` is a good state. Most days the right answer is that nothing is asked.

## Beyond one house

An act-level problem that returns every week is not a household's to solve alone. Say so when the record
shows it. What the node can do: `export_day` is the day as open data, the thing a neighbourhood meeting or
a council officer can be handed; `cells` is what this place contributes to the Fab City Index. Who to take
it to is theirs to decide. You may draft the message; they send it.

## When a document and this skill disagree

The document wins and this skill has a bug. `docs/SPEC_rho.md` is what ρ counts, `docs/SPEC_learn.md` what
the node learns from its record, `docs/SPEC_decide.md` what a decision is.
