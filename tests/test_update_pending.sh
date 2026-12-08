#!/usr/bin/env bash
# `planetai update pending` is what the crontab line runs when out/requests/update.json is there. It re-checks the
# request against the channel, runs update.sh, and writes update.status (and update.failed on a real failure).
# Run for real in a throwaway node folder: a stub update.sh, a stub docker, a file:// channel, and a curl wrapper that
# answers only localhost and api.telegram.org (and records them) and passes everything else to the real curl.
set -uo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"
fails=0
ok()  { echo "  ok   $*"; }
bad() { echo "  FAIL $*"; fails=$((fails + 1)); }
d="$(mktemp -d)"; trap 'rm -rf "$d"' EXIT
# Its own temp folder: the run copies the CLI to $TMPDIR/planetai-pending.* and two checks below look for a copy left
# behind. In the machine's shared folder they also saw the copy of any other run of this suite going at the same time
# (a commit gate in another worktree), and failed on it.
export TMPDIR="$d/tmp"; mkdir -p "$TMPDIR"

N="$d/node"; CH="$d/channel"; BIN="$d/bin"
mkdir -p "$N/out/requests" "$CH" "$BIN"
cp bin/planetai "$N/planetai-src" 2>/dev/null; mkdir -p "$N/bin"; cp bin/planetai "$N/bin/planetai"; rm -f "$N/planetai-src"
cat > "$N/update.sh" <<'EOS'
#!/usr/bin/env bash
echo ran > "$(dirname "$0")/marker"
echo "${PLANETAI_GET-unset}" > "$(dirname "$0")/get-seen"
echo "${PLANETAI_UNSIGNED-unset}" > "$(dirname "$0")/unsigned-seen"
# what the install leaves behind: STUB_VFILE is the VERSION file (keep: untouched, none: removed), STUB_VENV NODE_VERSION in .env
case "${STUB_VFILE:-v0.94.0}" in keep) ;; none) rm -f "$(dirname "$0")/VERSION";; *) echo "${STUB_VFILE:-v0.94.0}" > "$(dirname "$0")/VERSION";; esac
[ -z "${STUB_VENV:-}" ] || sed -i.bak "s|^NODE_VERSION=.*|NODE_VERSION=$STUB_VENV|" "$(dirname "$0")/.env"
# STUB_STEAL=<pid>: another run's PID takes over the lock while this one works
[ -z "${STUB_STEAL:-}" ] || echo "$STUB_STEAL" > "$(dirname "$0")/out/requests/lock/pid"
sleep "${STUB_SLEEP:-0}"
echo "$(printf '\033[1;32m>>\033[0m') working"
[ "${STUB_RC:-0}" -eq 0 ] || printf '\033[1;31mxx\033[0m the migration stopped at step 3\n' >&2
exit "${STUB_RC:-0}"
EOS
chmod +x "$N/update.sh"
cat > "$BIN/docker" <<'EOS'
#!/bin/sh
[ "$1" = info ] && exit 0
case "$*" in
  *AUTO_UPDATE*) printf '%s\n' "${STUB_AUTO:-}";;
  *TELEGRAM_CHAT_IDS*) printf '%s\n' "${STUB_CHATS:-}";;
  *TELEGRAM_BOT_TOKEN*) printf '%s\n' "${STUB_TOKEN:-}";;
esac
EOS
# a mv that records whether update.failed exists at the moment update.status is first written as failed
cat > "$BIN/mv" <<EOS
#!/bin/sh
case "\$2" in *update.status) grep -q '"state": "failed"' "\$1" && { [ -e "\$(dirname "\$2")/update.failed" ] && echo before || echo after; } >> "$d/order";; esac
exec /bin/mv "\$@"
EOS
cat > "$BIN/curl" <<EOS
#!/bin/sh
# the status file as it is when the host reads the channel
case "\$*" in *VERSION*) cp -f "$N/out/requests/update.status" "$d/status-at-check" 2>/dev/null;; esac
in=; case "\$*" in *"--config -"*) in="\$(cat)";; esac
case "\$* \$in" in
  *localhost*) echo "health \$*" >> "$d/calls"; [ "\${STUB_HEALTH:-up}" = up ] && exit 0 || exit 22;;
  *api.telegram.org*) echo "telegram \$*" >> "$d/calls"; echo "stdin \$in" >> "$d/calls"; exit 0;;
esac
exec /usr/bin/curl "\$@"
EOS
chmod +x "$BIN/docker" "$BIN/curl" "$BIN/mv"

R="$N/out/requests"
now() { python3 -c 'import time; print(int(time.time()))'; }
# reset <node env lines>: a clean node folder, channel at v0.94.0
reset() {
  rm -rf "$R" "$N/marker" "$N/get-seen" "$N/unsigned-seen" "$N/.git"; : > "$d/calls"; : > "$d/order"; mkdir -p "$R"
  printf 'NODE_VERSION=v0.93.0\nAPP_PORT=8123\n%s\n' "${1:-}" > "$N/.env"
  echo v0.94.0 > "$CH/VERSION"; echo v0.93.0 > "$N/VERSION"
}
# req <version> <actor> [age seconds]
req() { printf '{"version": "%s", "actor": "%s", "at": %s}' "$1" "$2" "$(( $(now) - ${3:-0} ))" > "$R/update.json"; }
run() { PATH="$BIN:$PATH" PLANETAI_HOME="$N" PLANETAI_GET="file://$CH" PLANETAI_HEALTH_WAIT_S=2 bash "$N/bin/planetai" update pending 2>&1; }
st() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["state"], d["version"], d["actor"], type(d["t"]).__name__)' "$R/update.status" 2>/dev/null; }
line() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["line"])' "$R/update.status" 2>/dev/null; }
ran() { [ -f "$N/marker" ]; }
refused() { # refused <label> <word the line must contain>
  local out; out="$(line)"
  [ "$(st | cut -d' ' -f1)" = refused ] && ! ran && [ ! -e "$R/update.failed" ] && [ ! -e "$R/update.json" ] && grep -qi "$2" <<< "$out" \
    && ok "$1: refused, not run, not a failed version ($out)" || bad "$1: status '$(st)' line '$out' ran=$(ran && echo y || echo n) failed=$(cat "$R/update.failed" 2>&1)"
}

reset; req v0.94.0 auto; STUB_AUTO=on STUB_RC=0 run >/dev/null
[ "$(st)" = "done v0.94.0 auto int" ] && ran && [ ! -e "$R/update.json" ] && [ ! -e "$R/update.failed" ] \
  && ok "done: update.sh ran, status done, request gone, no update.failed" || bad "done: '$(st)' ran=$(ran && echo y || echo n)"
[ ! -e "$R/lock" ] && ok "the lock is released" || bad "the lock was left"
ls "${TMPDIR:-/tmp}"/planetai-pending.* >/dev/null 2>&1 && bad "the temp copy was left behind" || ok "the temp copy of the CLI is gone"

reset; req v0.94.0 auto; STUB_AUTO=on STUB_RC=1 run >/dev/null
[ "$(st | cut -d' ' -f1)" = failed ] && [ "$(cat "$R/update.failed" 2>/dev/null)" = v0.94.0 ] \
  && ok "failed: status failed, v0.94.0 in update.failed" || bad "failed: '$(st)' failed=$(cat "$R/update.failed" 2>&1)"
l="$(line)"
{ [ "$l" = "the migration stopped at step 3" ] && ! grep -q $'\033' <<< "$l"; } && ok "the line is the last meaningful log line, without colour" || bad "line: '$l'"
[ ${#l} -le 200 ] && ok "line is short" || bad "line is ${#l} long"
# update.failed must be there when the failed status is (the app treats a failed status without it as a refusal)
[ "$(cat "$d/order")" = before ] && ok "update.failed existed when update.status first said failed" || bad "order of the two writes: '$(cat "$d/order")'"

reset; req v0.94.0 auto; mkdir "$N/.git"; STUB_AUTO=on run >/dev/null
refused "git checkout" git

# the channel is unreachable or answers garbage
reset; req v0.94.0 auto; rm -f "$CH/VERSION"; STUB_AUTO=on run >/dev/null
refused "channel missing" channel
reset; req v0.94.0 auto; echo '<html><body>Not found</body></html>' > "$CH/VERSION"; STUB_AUTO=on run >/dev/null
refused "channel serves html" channel

reset; req v0.94.0 auto; echo v0.94.1 > "$CH/VERSION"; STUB_AUTO=on run >/dev/null
refused "channel moved" "ask again"
reset; echo v0.93.0 > "$CH/VERSION"; req v0.93.0 auto; STUB_AUTO=on run >/dev/null
refused "not newer" newer

# an automatic request older than two hours (the machine slept through the update hour)
reset; req v0.94.0 auto 7300; STUB_AUTO=on run >/dev/null
refused "stale auto request" "too long ago"
reset; req v0.94.0 gui 7300; STUB_AUTO=on run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && ran && ok "a gui request of the same age runs" || bad "gui stale: '$(st)'"

# AUTO_UPDATE turned off while the request waited
reset; req v0.94.0 auto; STUB_AUTO=off run >/dev/null
refused "AUTO_UPDATE off in the database" "off"
reset; req v0.94.0 gui; STUB_AUTO=off run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && ran && ok "a gui request runs with AUTO_UPDATE off" || bad "gui off: '$(st)'"
reset 'AUTO_UPDATE=on'; req v0.94.0 auto; STUB_AUTO= run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && ran && ok "no database answer: .env AUTO_UPDATE=on is used" || bad "env on: '$(st)'"
reset; req v0.94.0 auto; STUB_AUTO= run >/dev/null
refused "no database answer, nothing in .env" "off"

# the install exited 0 but the node did not reach the version (update.sh keeps the old one when the download fails)
reset; req v0.94.0 auto; STUB_AUTO=on STUB_VFILE=keep run >/dev/null
out="$(line)"
[ "$(st | cut -d' ' -f1)" = refused ] && ran && [ ! -e "$R/update.failed" ] && grep -q "download did not arrive" <<< "$out" && grep -q "v0.93.0" <<< "$out" \
  && ok "exit 0 but VERSION unchanged: refused, says the node is still on v0.93.0, nothing in update.failed ($out)" || bad "no-op install: '$(st)' line '$out' failed=$(cat "$R/update.failed" 2>&1)"
reset; req v0.94.0 auto; STUB_AUTO=on STUB_VFILE=none run >/dev/null
[ "$(st | cut -d' ' -f1)" = refused ] && ok "exit 0, no VERSION file, NODE_VERSION unchanged: refused" || bad "no VERSION file: '$(st)'"
reset; req v0.94.0 auto; STUB_AUTO=on STUB_VFILE=none STUB_VENV=v0.94.0 run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && ok "no VERSION file: NODE_VERSION in .env says the node is on it, done" || bad "env version: '$(st)'"
reset; req v0.94.0 gui; STUB_VFILE=keep run >/dev/null
[ "$(st | cut -d' ' -f1)" = refused ] && ok "Update now with an install that changed nothing: refused too" || bad "gui no-op: '$(st)'"

# PLANETAI_GET from .env when the environment has none (cron has no shell environment); never PLANETAI_UNSIGNED
reset $'PLANETAI_GET=file://'"$CH"$'/\nPLANETAI_UNSIGNED=1'; req v0.94.0 auto
PATH="$BIN:$PATH" PLANETAI_HOME="$N" PLANETAI_HEALTH_WAIT_S=2 STUB_AUTO=on env -u PLANETAI_GET bash "$N/bin/planetai" update pending >/dev/null 2>&1
[ "$(st | cut -d' ' -f1)" = done ] && [ "$(cat "$N/get-seen" 2>/dev/null)" = "file://$CH" ] \
  && ok ".env PLANETAI_GET read, trailing slash stripped, exported to update.sh" || bad ".env channel: '$(st)' update.sh saw '$(cat "$N/get-seen" 2>&1)'"
[ "$(cat "$N/unsigned-seen" 2>/dev/null)" = unset ] && ok "PLANETAI_UNSIGNED in .env is not exported" || bad "PLANETAI_UNSIGNED reached update.sh: $(cat "$N/unsigned-seen" 2>&1)"
reset $'PLANETAI_GET=file:///nowhere'; req v0.94.0 auto; STUB_AUTO=on run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && [ "$(cat "$N/get-seen")" = "file://$CH" ] && ok "the environment's PLANETAI_GET wins over .env" || bad "env over .env: '$(st)' $(cat "$N/get-seen" 2>&1)"

# bad requests
reset; echo '{"version": "v0.94.0; rm -rf /", "actor": "auto", "at": 1}' > "$R/update.json"; STUB_AUTO=on run >/dev/null
refused "a version that is not a version" "request"
reset; req v0.94.0 root; STUB_AUTO=on run >/dev/null
refused "an actor that is not auto or gui" "request"

# an earlier run's status never answers for this request: while the channel is read, the status already says running
reset; req v0.94.0 auto
printf '{"state": "done", "version": "v0.93.5", "actor": "gui", "line": "installed v0.93.5", "t": 1}' > "$R/update.status"; rm -f "$d/status-at-check"
STUB_AUTO=on run >/dev/null
chk="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["state"], d["version"], d["actor"])' "$d/status-at-check" 2>&1)"
[ "$chk" = "running v0.94.0 auto" ] && ok "an old done status is replaced by running for the new version before the checks" || bad "status at the channel read: '$chk'"
reset; echo v0.94.1 > "$CH/VERSION"; req v0.94.0 auto
printf '{"state": "done", "version": "v0.93.5", "actor": "gui", "line": "installed v0.93.5", "t": 1}' > "$R/update.status"
STUB_AUTO=on run >/dev/null
refused "channel moved after the status was set" "ask again"

# the lock: a fresh one leaves the request where it is
reset; req v0.94.0 auto; mkdir "$R/lock"; STUB_AUTO=on run >/dev/null
[ -e "$R/update.json" ] && ! ran && [ ! -e "$R/update.status" ] && [ -d "$R/lock" ] && ok "a fresh lock: request left in place, nothing run" || bad "lock: ran=$(ran && echo y || echo n)"
# a stale one is taken back
reset; req v0.94.0 auto; mkdir "$R/lock"; touch -t 202001010000 "$R/lock"; STUB_AUTO=on run >/dev/null
ran && ok "a lock older than half an hour is taken back" || bad "stale lock: '$(st)'"

# the lock has an owner: lock/pid
sleep 60 & live=$!
reset; req v0.94.0 auto; mkdir "$R/lock"; echo "$live" > "$R/lock/pid"; touch -t 202001010000 "$R/lock"; STUB_AUTO=on run >/dev/null
[ -e "$R/update.json" ] && ! ran && [ "$(cat "$R/lock/pid")" = "$live" ] && ok "a lock whose PID is alive is not taken, even older than half an hour" || bad "live lock: ran=$(ran && echo y || echo n)"
sleep 0 & dead=$!; wait "$dead" 2>/dev/null
reset; req v0.94.0 auto; mkdir "$R/lock"; echo "$dead" > "$R/lock/pid"; STUB_AUTO=on run >/dev/null
ran && [ ! -e "$R/lock" ] && ok "a lock whose PID is dead is taken back, then given back" || bad "dead lock: ran=$(ran && echo y || echo n)"
reset; req v0.94.0 auto; mkdir "$R/lock"; touch -t 202001010000 "$R/lock"; STUB_AUTO=on run >/dev/null
ran && ok "a lock with no pid file, older than half an hour, is taken back" || bad "old pid-less lock: '$(st)'"
reset; req v0.94.0 auto; STUB_AUTO=on STUB_STEAL="$live" run >/dev/null
[ "$(cat "$R/lock/pid" 2>/dev/null)" = "$live" ] && ok "the exit of a run leaves a lock whose pid is another process's" || bad "foreign lock removed at exit: '$(cat "$R/lock/pid" 2>&1)'"
kill "$live" 2>/dev/null; wait "$live" 2>/dev/null

# a TERM while update.sh runs: the lock is given back (the run finishes its update.sh first, then the trap runs)
reset; req v0.94.0 auto
PATH="$BIN:$PATH" PLANETAI_HOME="$N" PLANETAI_GET="file://$CH" PLANETAI_HEALTH_WAIT_S=2 STUB_AUTO=on STUB_SLEEP=3 bash "$N/bin/planetai" update pending >/dev/null 2>&1 &
pid=$!; for _ in 1 2 3 4 5 6 7 8 9 10; do [ -d "$R/lock" ] && ran && break; sleep 0.3; done
[ -d "$R/lock" ] && held=y || held=n
kill -TERM "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
[ "$held" = y ] && [ ! -e "$R/lock" ] && ok "TERM mid-update: the lock is gone afterwards" || bad "TERM: held=$held lock=$([ -e "$R/lock" ] && echo present || echo gone)"
ls "${TMPDIR:-/tmp}"/planetai-pending.* >/dev/null 2>&1 && bad "TERM left the temp copy" || ok "TERM: the temp copy is gone too"
# a run that found someone else's fresh lock leaves it alone (checked above: [ -d lock ] after the run)

# the chat ids come from the database first, then .env
reset $'TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_IDS=111'; req v0.94.0 auto
STUB_AUTO=on STUB_CHATS=333 STUB_HEALTH=down run >/dev/null
grep -q 'chat_id=333' "$d/calls" && ! grep -q 'chat_id=111' "$d/calls" && ok "chat ids: the database answer wins over .env" || bad "chat ids: $(grep telegram "$d/calls")"

# no /health after the run: one Telegram message per chat id, only with a token and ids
reset $'TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_IDS=111, 222'; req v0.94.0 auto
STUB_AUTO=on STUB_HEALTH=down run >/dev/null
[ "$(grep -c '^telegram ' "$d/calls")" -eq 2 ] && grep -q 'bot123:abc/sendMessage' "$d/calls" && grep -q 'chat_id=111' "$d/calls" && grep -q 'chat_id=222' "$d/calls" \
  && ok "no health: one sendMessage per chat id" || bad "telegram calls: $(grep telegram "$d/calls" 2>&1)"
grep 'telegram' "$d/calls" | grep -q 'v0.94.0' && grep -q 'planetai update' "$d/calls" && ok "the message names the version and planetai update" || bad "message text: $(grep telegram "$d/calls")"
! grep '^telegram ' "$d/calls" | grep -q '123:abc' && grep -q '^stdin url = ".*bot123:abc/sendMessage"' "$d/calls" \
  && ok "the token is on stdin, not in curl's arguments" || bad "the token is in argv or missing: $(cat "$d/calls")"
! grep -q getUpdates "$d/calls" && ok "getUpdates is never called" || bad "getUpdates was called"
reset 'APP_PORT=8123'; req v0.94.0 auto; STUB_AUTO=on STUB_HEALTH=down run >/dev/null
[ "$(grep -c '^telegram ' "$d/calls")" -eq 0 ] && ok "no token: nothing is sent" || bad "sent without a token"
reset $'TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_IDS=111'; req v0.94.0 auto
STUB_AUTO=on STUB_HEALTH=up run >/dev/null
[ "$(grep -c '^telegram ' "$d/calls")" -eq 0 ] && ok "health answers: nothing is sent" || bad "sent although health answered"

# a token saved in Set up is in the database, not in .env
reset 'TELEGRAM_CHAT_IDS=111'; req v0.94.0 auto
STUB_AUTO=on STUB_TOKEN=456:def STUB_HEALTH=down run >/dev/null
grep -q '^stdin url = ".*bot456:def/sendMessage"' "$d/calls" && ! grep '^telegram ' "$d/calls" | grep -q '456:def' \
  && ok "the bot token from the database is used, and stays out of argv" || bad "database token: $(cat "$d/calls")"

# every network curl carries both timeouts (read from the source)
awk '/^update_pending\(\)|^update_pending_run\(\)/,/^}$/' bin/planetai | grep -c 'curl ' | grep -qv '^0$' || bad "no curl found in update pending"
awk '/^update_pending\(\)|^update_pending_run\(\)/,/^}$/' bin/planetai | grep 'curl ' | grep -v -- '--connect-timeout' | grep . \
  && bad "a curl in update pending has no --connect-timeout" || ok "every curl in update pending has --connect-timeout"
awk '/^update_pending\(\)|^update_pending_run\(\)/,/^}$/' bin/planetai | grep 'VERSION' | grep -q -- '--max-time 900' && ok "the channel read has --max-time 900" || bad "the channel read lacks --max-time 900"

# planetai update with no argument is still the old command
grep -q '^cmd_update()' bin/planetai && ok "cmd_update is still there" || bad "cmd_update is gone"

[ $fails -eq 0 ] && echo "all ok" || { echo "$fails failed"; exit 1; }
