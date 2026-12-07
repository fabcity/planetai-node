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

N="$d/node"; CH="$d/channel"; BIN="$d/bin"
mkdir -p "$N/out/requests" "$CH" "$BIN"
cp bin/planetai "$N/planetai-src" 2>/dev/null; mkdir -p "$N/bin"; cp bin/planetai "$N/bin/planetai"; rm -f "$N/planetai-src"
cat > "$N/update.sh" <<'EOS'
#!/usr/bin/env bash
echo ran > "$(dirname "$0")/marker"
echo "$(printf '\033[1;32m>>\033[0m') working"
[ "${STUB_RC:-0}" -eq 0 ] || printf '\033[1;31mxx\033[0m the migration stopped at step 3\n' >&2
exit "${STUB_RC:-0}"
EOS
chmod +x "$N/update.sh"
printf '#!/bin/sh\nif [ "$1" = info ]; then exit 0; fi\nprintf "%%s\\n" "${STUB_AUTO:-}"\n' > "$BIN/docker"
cat > "$BIN/curl" <<EOS
#!/bin/sh
case "\$*" in
  *localhost*) echo "health \$*" >> "$d/calls"; [ "\${STUB_HEALTH:-up}" = up ] && exit 0 || exit 22;;
  *api.telegram.org*) echo "telegram \$*" >> "$d/calls"; exit 0;;
esac
exec /usr/bin/curl "\$@"
EOS
chmod +x "$BIN/docker" "$BIN/curl"

R="$N/out/requests"
now() { python3 -c 'import time; print(int(time.time()))'; }
# reset <node env lines>: a clean node folder, channel at v0.94.0
reset() {
  rm -rf "$R" "$N/marker" "$N/.git"; : > "$d/calls"; mkdir -p "$R"
  printf 'NODE_VERSION=v0.93.0\nAPP_PORT=8123\n%s\n' "${1:-}" > "$N/.env"
  echo v0.94.0 > "$CH/VERSION"
}
# req <version> <actor> [age seconds]
req() { printf '{"version": "%s", "actor": "%s", "at": %s}' "$1" "$2" "$(( $(now) - ${3:-0} ))" > "$R/update.json"; }
run() { PATH="$BIN:$PATH" PLANETAI_HOME="$N" PLANETAI_GET="file://$CH" PLANETAI_HEALTH_WAIT_S=2 bash "$N/bin/planetai" update pending 2>&1; }
st() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["state"], d["version"], d["actor"], type(d["t"]).__name__)' "$R/update.status" 2>/dev/null; }
line() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["line"])' "$R/update.status" 2>/dev/null; }
ran() { [ -f "$N/marker" ]; }
refused() { # refused <label> <word the line must contain>
  local out; out="$(line)"
  [ "$(st | cut -d' ' -f1)" = failed ] && ! ran && [ ! -e "$R/update.failed" ] && [ ! -e "$R/update.json" ] && grep -qi "$2" <<< "$out" \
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
order="$(cd "$R" && ls -t update.failed update.status 2>/dev/null | head -1)"
[ -e "$R/update.failed" ] && ok "update.failed written (before the status, by construction)" || bad "no update.failed"

reset; req v0.94.0 auto; mkdir "$N/.git"; STUB_AUTO=on run >/dev/null
refused "git checkout" git

# Review Focus 3: the channel is unreachable or answers garbage
reset; req v0.94.0 auto; rm -f "$CH/VERSION"; STUB_AUTO=on run >/dev/null
refused "channel missing" channel
reset; req v0.94.0 auto; echo '<html><body>Not found</body></html>' > "$CH/VERSION"; STUB_AUTO=on run >/dev/null
refused "channel serves html" channel

reset; req v0.94.0 auto; echo v0.94.1 > "$CH/VERSION"; STUB_AUTO=on run >/dev/null
refused "channel moved" "ask again"
reset; echo v0.93.0 > "$CH/VERSION"; req v0.93.0 auto; STUB_AUTO=on run >/dev/null
refused "not newer" newer

# Review Focus 4: the Mac slept through 04:00
reset; req v0.94.0 auto 7300; STUB_AUTO=on run >/dev/null
refused "stale auto request" "too long ago"
reset; req v0.94.0 gui 7300; STUB_AUTO=on run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && ran && ok "a gui request of the same age runs" || bad "gui stale: '$(st)'"

# Review Focus 5: the keeper turned it off while the request waited
reset; req v0.94.0 auto; STUB_AUTO=off run >/dev/null
refused "AUTO_UPDATE off in the database" "off"
reset; req v0.94.0 gui; STUB_AUTO=off run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && ran && ok "a gui request runs with AUTO_UPDATE off" || bad "gui off: '$(st)'"
reset 'AUTO_UPDATE=on'; req v0.94.0 auto; STUB_AUTO= run >/dev/null
[ "$(st | cut -d' ' -f1)" = done ] && ran && ok "no database answer: .env AUTO_UPDATE=on is used" || bad "env on: '$(st)'"
reset; req v0.94.0 auto; STUB_AUTO= run >/dev/null
refused "no database answer, nothing in .env" "off"

# bad requests
reset; echo '{"version": "v0.94.0; rm -rf /", "actor": "auto", "at": 1}' > "$R/update.json"; STUB_AUTO=on run >/dev/null
refused "a version that is not a version" "request"
reset; req v0.94.0 root; STUB_AUTO=on run >/dev/null
refused "an actor that is not auto or gui" "request"

# the lock: a fresh one leaves the request where it is
reset; req v0.94.0 auto; mkdir "$R/lock"; STUB_AUTO=on run >/dev/null
[ -e "$R/update.json" ] && ! ran && [ ! -e "$R/update.status" ] && [ -d "$R/lock" ] && ok "a fresh lock: request left in place, nothing run" || bad "lock: ran=$(ran && echo y || echo n)"
# a stale one is taken back
reset; req v0.94.0 auto; mkdir "$R/lock"; touch -t 202001010000 "$R/lock"; STUB_AUTO=on run >/dev/null
ran && ok "a lock older than half an hour is taken back" || bad "stale lock: '$(st)'"

# no /health after the run: one Telegram message per chat id, only with a token and ids
reset $'TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_IDS=111, 222'; req v0.94.0 auto
STUB_AUTO=on STUB_HEALTH=down run >/dev/null
[ "$(grep -c '^telegram ' "$d/calls")" -eq 2 ] && grep -q 'bot123:abc/sendMessage' "$d/calls" && grep -q 'chat_id=111' "$d/calls" && grep -q 'chat_id=222' "$d/calls" \
  && ok "no health: one sendMessage per chat id" || bad "telegram calls: $(grep telegram "$d/calls" 2>&1)"
grep 'telegram' "$d/calls" | grep -q 'v0.94.0' && grep -q 'planetai update' "$d/calls" && ok "the message names the version and planetai update" || bad "message text: $(grep telegram "$d/calls")"
! grep -q getUpdates "$d/calls" && ok "getUpdates is never called" || bad "getUpdates was called"
reset 'APP_PORT=8123'; req v0.94.0 auto; STUB_AUTO=on STUB_HEALTH=down run >/dev/null
[ "$(grep -c '^telegram ' "$d/calls")" -eq 0 ] && ok "no token: nothing is sent" || bad "sent without a token"
reset $'TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_IDS=111'; req v0.94.0 auto
STUB_AUTO=on STUB_HEALTH=up run >/dev/null
[ "$(grep -c '^telegram ' "$d/calls")" -eq 0 ] && ok "health answers: nothing is sent" || bad "sent although health answered"

# every network curl carries both timeouts (read from the source)
awk '/^update_pending\(\)|^update_pending_run\(\)/,/^}$/' bin/planetai | grep -c 'curl ' | grep -qv '^0$' || bad "no curl found in update pending"
awk '/^update_pending\(\)|^update_pending_run\(\)/,/^}$/' bin/planetai | grep 'curl ' | grep -v -- '--connect-timeout' | grep . \
  && bad "a curl in update pending has no --connect-timeout" || ok "every curl in update pending has --connect-timeout"
awk '/^update_pending\(\)|^update_pending_run\(\)/,/^}$/' bin/planetai | grep 'VERSION' | grep -q -- '--max-time 900' && ok "the channel read has --max-time 900" || bad "the channel read lacks --max-time 900"

# planetai update with no argument is still the old command
grep -q '^cmd_update()' bin/planetai && ok "cmd_update is still there" || bad "cmd_update is gone"

[ $fails -eq 0 ] && echo "all ok" || { echo "$fails failed"; exit 1; }
