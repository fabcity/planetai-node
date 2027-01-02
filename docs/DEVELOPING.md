# Developing

## Two machines

The dev machine has git and pushes. A node runs `planetai update` and never commits. Node #1 is a Mac mini at Fab Lab
Bali; its Python is Apple's 3.9 with no third-party libraries, and that is the Python the CLI must run on.

## Before every commit

```bash
make lint      # shell syntax, SQL idempotency, compose mounts, CLI snippets as Python 3.9 with stdlib only,
               # rules and cells against init.sql, docs against the code, the GUI, pyflakes, the app imports
make test      # the 56 offline suites in tests/all, one line each and a count at the end
```

The pre-commit hook runs lint and refuses `.env`, credentials, `.DS_Store`, and anything under `.git`. Install it once:
`cp tools/hooks/pre-commit .git/hooks/`.

## What each gate exists for

Every gate is a bug that shipped.

| gate | the bug |
|---|---|
| `check_sql.py` | a comment ate a closing bracket; a missing config Docker replaced with an empty directory; `.DS_Store` committed; `\| grep -q` under pipefail failing a good dump |
| `check_cli_python.py` | f-strings that crashed on Python 3.9; PyYAML the node does not have; a `for` after a semicolon |
| `check_rules.py` | a 69-day cooldown that made `test-alert` report a dead node; message placeholders the SQL never returned |
| `check_docs.py` | "two containers, five rules" when there were nine adapters and eight packs; links to files that had moved. Reads `docs/site/` too since v0.72.1, when the site was found fifteen releases behind |
| `build_docs.py --check` | the docs site as a site: a NAV source that is gone, a page NAV never lists, a link to no page, an anchor to no heading |
| `check_ui.py` | an element id the script referenced that was not in the markup |
| `next_check.mjs` | the new page at `/?layout=next` in a browser, at phone, laptop and wall size: every layer opened, every figure the same as the node's answer, nothing spilling, no request outside the node. Every door that is built is opened at four widths. It runs what each tab checks of itself, `tools/checks/<tab>.mjs`. `next_check.mjs page` leaves out what is timed and `next_check.mjs speed` runs only that. It starts the node it opens with `next_serve.py`, and needs `PLAYWRIGHT_ENTRY` to name a Playwright (without it, it says so and stops) |
| `check_theme.py` | the copy of the design repo's theme drifting on this side, where nothing would say what moved. Holds the three frozen files to the sha256s in `data/frozen_layer.txt` on every lint — including CI and a node, where planetai-design is not checked out and the byte comparison cannot run |
| `check_registry.py` | a pack naming `environmental/city/alphaearth` after the registry filed it as `alphaearth-satellite-embedding`, and a `social/community/openstreetmap` twin that was never filed. Also a hand-edited `data/sources/index.json`, and a pin that stopped half-way through a sync |
| `tools/session.sh preflight` / `land` | not a lint gate — the two ends of a session. Four PRs unmerged for two weeks; the redesign on one laptop; two branches moving the suite count and git keeping one; CI red on main for a day. `skills/preflight/` and `skills/land/` |
| `tools/sweep.py` | the same, once a day, into one pinned issue: six releases tagged with no CHANGELOG heading, the site at v0.59 while main was at v0.60 |
| import check | `PARENT.startswith()` on a function, at import, so uvicorn never listened |
| `check_requirements.sh` | `uvicorn==0.30.*` pinned against `mcp`, which needs 0.31; the image failed to build on the node |

## Looking at the page

```bash
python3 tools/shots.py                 # docs/design/shots/<capture>-<door>-<width>.jpg
```

This draws the page a node serves at `/`. It works offline, from a capture in `app/issues/fixtures/`, and makes
thirteen pictures: the six doors (`now`, `place`, `node`, `data`, `wall`, `setup`) at 1440 and at 390, and the page a
phone is sent to. It exits 1 if a page throws, scrolls sideways, comes out empty or asks another site for its code,
and prints which picture and why.

Name one or more captures to draw those, or pass `--all`, which leaves out `node1-2026-09-06`: that node was too old
to send its cell, and today's page needs it. To draw a node that is running, pass
`--url http://127.0.0.1:8080 --token <admin token>`. Those pictures hold a house's readings, so keep them in the
`shots/` folder in `docs/design/`, which git ignores.

It needs Chromium, and Playwright from the `planetai-design` checkout beside this one. From a git worktree, set
`PLANETAI_DESIGN_REPO` to where that checkout is. A node has no Chromium, so the command is not in `make test`. CI
runs it in the `doors` part of `tests/visual/gate.sh`.

`tools/preview.py` serves the capture with the node's own page route, static allowlist and settings. A capture holds
the answers of some routes only, and the page draws the rest as it does when a node does not answer. The map on the
Wall is the hand-built one in `tests/fixtures/wall-node1.json`, for captures whose name starts with `node1`. The
classic layout (`?layout=classic`) has no pictures here; `tests/visual/measure.mjs` measures it.

### A new capture

You need one when the page reads something the committed captures do not carry. Take it from a node you can throw
away:

1. Install a node to test on, as in [Run a node from your clone](site/developing.md#run-a-node-from-your-clone), and
   wait for `make health` to answer.
2. On it, run `bin/planetai snapshot --out <file>`. The file holds the position you gave the node and the names of
   the kits around it.
3. Move and rename them as [Making one](design/fixtures/README.md#making-one) says. The snapshot command does not do
   it, and this repository is public.
4. Save the file as `app/issues/fixtures/<name>.json` and run `python3 tools/shots.py <name>`. It is a file under
   `app/`, so the pull request needs a line in the changelog.

## Two habits

**Test the file, not a copy typed into the test.** Three times a test retyped the code it was checking, and the
retyping hid the bug.

**Break something on purpose before trusting a new gate.** A check that has never failed has not been tested.

## Releasing

```bash
PLANETAI_SIGNING_KEY=~/.planetai/release_key tools/release.sh 0.73
# lint + test, tag v0.73, push, then tools/ship.sh: the signed tarball AND the docs site, from the
# same commit, into the site repo, and deploy. Needs a `## v0.73` section in CHANGELOG.md.
```

## Agents

`AGENTS.md` at the root is the operating manual for an AI agent (Claude, Codex, a local model): the MCP surface at
`/mcp`, the `--json` commands, the invariants, the gates. `planetai agent` prints the endpoint, the token and a config
snippet. The MCP server is `app/agent.py`, twenty-six tools over the existing API; host operations are handed back as
commands because the container has no Docker or git. `app/agent_loop.py` is a local model (Ollama, `qwen3.5:4b` on 8 GB) using
those tools, talking to the household over Telegram; `planetai agent local` sets it up. A bigger model on a laptop or workstation becomes the `remote` rung with
`tools/remote-model.sh gptoss` (llama.cpp, `--jinja` for tool calls, an API key, the tailnet address printed for the
node's `.env`). Tested: gpt-oss-120b answers in about two seconds with correct tool use; the node falls back to its
local model when the laptop is away. The final answer is requested
as constrained JSON because a 4B model narrates its reasoning as prose otherwise.

## Layout

```
app/          main.py (api, loops, notify) · sources.py (adapters) · index.py (cells, ρ) · packs.py · settings.py ·
              bootstrap.py · ask.py (the ask pane) · static/ (the dashboard)
bin/planetai  the operator CLI
packs/        seventeen packs; see PACKS.md
config/       rules.yml (two domain-blind rules), mosquitto, reticulum
tools/        gates, hooks, bundle, release, radio.py + radio_profiles/ (planetai radio), nas/ (the NAS puller)
tests/        offline suites
docs/         you are here
```
