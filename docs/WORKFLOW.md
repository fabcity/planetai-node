# From a change to a release

How work moves here, written down on 5 October 2026 so that improving things on the spot does not turn into a release
nobody can describe. Four places hold the state, and each has one job:

| where | what it holds |
|---|---|
| a pull request | one change, with its CHANGELOG line, its milestone and its testing label |
| `main` | everything merged: the upcoming release, already running on node #1 |
| the release milestone, the one open on GitHub | the list of what the next release carries, and what is still untested |
| `CHANGELOG.md`, `## Unreleased` | the release notes a tester reads, one line per change |

`docs/NEXT_RELEASE.md` stays what it is: the larger work that is owed and the rules for staging it.

## 1. Make the change

A branch in your own worktree, never the checkout that holds `main` (`skills/preflight/SKILL.md`). When it is ready,
open a pull request and give it three things:

- **A line under `## Unreleased` in `CHANGELOG.md`**, written for the person running a node: what changed for them.
  CI fails a pull request that changes what a node runs (`app/`, `bin/`, `packs/`, `config/`, `presets/`,
  `init.sql`, the installers, `docker-compose.yml`) without one. A change that truly needs none carries the label
  `no changelog`.
- **The release milestone**, the one open on GitHub: `gh api repos/{owner}/{repo}/milestones -q '.[].title'` prints its
  name, and `gh pr edit <n> --milestone <name>` sets it. Assign it when the pull request opens, not when the
  release is cut. That is the moment to see whether the release is getting too big or breaks one of
  `docs/NEXT_RELEASE.md`'s rules (one large change per release; the page and the packs in separate releases). Moving
  a pull request to the next milestone before it merges is easy; splitting a release after is not.
- **`needs testing`** if it changes what a node does. Documentation and tooling need no label.
- **Where a person finds it.** A new feature, setting or command has a place on the page or in Set up where a
  household would look, and a page or section under `docs/site/` (AGENTS.md, "Anything new is visible"). Say in the
  pull request where both are. A command or a `.env` key alone is not a feature anybody can use.

Then `make lint && make test`.

The quick Linux checks run on every push. The visual gate runs on Macs and there are only five at a time, so on a
pull request ask for it once the review is settled. Until then
`gh pr checks <n>` shows `mac checks requested` as failed, which means the Macs have not run on this commit. When no
more review fixes are coming, ask for them on the newest commit:

```bash
gh run rerun <run>
```

`<run>` is the number after `/runs/` in the link beside `mac checks requested`. The six `visual` jobs then start, five at a time.
Another push puts it back to not run, so ask again for the commit you mean to merge. On `main` and on a release tag
the gate runs by itself, and a pull request from a fork needs no asking.

Merge with a squash once every check is green, with one exception. `visual (speed)` times how fast the page draws, and its
first line says PASS, SLOW, NOT TIMED or FAIL. NOT TIMED means that GitHub's Mac was too slow to time every drawing. When
that is the only red, run the same check on a quicker Mac that has Playwright and its Chromium, and the Python packages
from `pip install pyyaml numpy duckdb -r app/requirements.txt`:

```bash
PLAYWRIGHT_ENTRY=file:///path/to/node_modules/playwright/index.mjs node tools/next_check.mjs speed
```

It has to pass on the newest commit of the pull request, with nothing uncommitted. The first line gives the full commit. Write
that commit and the milliseconds a frame in a comment on the pull request, then merge. SLOW, FAIL or any other red check
has to be fixed first.

## 2. Prove it on a node

Two nodes track `main` and get a merge on their next update. They are the test nodes:

| node | where | how to reach it | update |
|---|---|---|---|
| #1 `bayu-ungasan` | Fab Lab Bali, Mac mini, port 8081 | `ssh <node-1-host>` | `planetai update` |
| #3 `dieznode` | Tomas's Omarchy laptop, port 8080 (tailnet `omarchy-gmail`) | `ssh omarchy-gmail` | `planetai update` |

```bash
ssh <node-1-host> 'export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"; cd ~/planetai/planetai-node && planetai update'
ssh omarchy-gmail 'cd ~/planetai && planetai update'
```

Node #3 was a release-tarball install until 5 October 2026; it became a git checkout of `main` that day. Update the
test nodes the day you merge, not on a Friday. A change is **tested** when it has gone through one real cycle of the
thing it changes (an alert, a report, an update, a setting saved) on a node, and the log shows no errors. Then swap
the label to `tested: node 1` or `tested: node 3` (or both), and leave one comment saying what you saw. Node #1 has
sensors in three rooms and Telegram; node #3 has two Xiaomi purifiers and models, no Telegram; a change to a
household message is proven on #1.

## 3. Plan the release

Open the milestone. Cut the release when there is enough in it to be worth a tester's update, or when one change is
needed out there now, and when every pull request in it that changes a node is labelled `tested`. Anything still
`needs testing` either gets tested or moves to the next milestone.

## 4. Cut it

The steps are in `docs/site/developing.md` (Releasing) and `skills/release-docs/SKILL.md`. In order:

1. Sync the registry (`docs/NEXT_RELEASE.md`, rule 4).
2. The release pull request renames `## Unreleased` to `## vX.Y — date — title`. From that commit `make lint` fails
   until every page of the documentation site has been read again for vX.Y and its stamp moved.
3. Merge it, tag, push the tag, wait for CI, then ship with the signing key. Deploying the site is `make deploy` in
   the site repository, and it is Tomas's.
4. Rebuild the docs site from the tag and deploy it, then open every docs page this release added on
   planetai.fab.city. A page that is only in this repository is not documentation anybody can read.
5. Close the milestone and open the next one.

The nodes that take releases, Menorca and any household node, update to it from then on.
