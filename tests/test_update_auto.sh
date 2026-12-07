#!/usr/bin/env bash
# `planetai update auto on|off|status` and the doctor's "automatic updates" row. Run for real in a throwaway node folder
# with a stub curl (the node's /health, /settings, /update/status; every settings write is recorded), a stub crontab that
# keeps its lines in a file, and a stub docker.
set -uo pipefail
cd "$(dirname "$0")/.."
fails=0
ok()  { echo "  ok   $*"; }
bad() { echo "  FAIL $*"; fails=$((fails + 1)); }
d="$(mktemp -d)"; trap 'rm -rf "$d"' EXIT

N="$d/node"; BIN="$d/bin"; mkdir -p "$N/bin" "$N/out" "$BIN"; cp bin/planetai "$N/bin/planetai"
printf '#!/bin/sh\nif [ "$1" = -l ]; then cat "%s/crontab" 2>/dev/null; else cat > "%s/crontab.new" && mv "%s/crontab.new" "%s/crontab"; fi\n' "$d" "$d" "$d" "$d" > "$BIN/crontab"
printf '#!/bin/sh\nexit 1\n' > "$BIN/docker"
cat > "$BIN/curl" <<EOS
#!/bin/sh
case "\$*" in
  *localhost*) ;;
  *) exec /usr/bin/curl "\$@";;
esac
[ "\${STUB_DOWN:-}" = 1 ] && exit 22
case "\$*" in
  *"-X PUT"*) echo "put \$*" >> "$d/puts"; printf '\n200'; exit 0;;
  */health*) printf '%s' "\${STUB_HEALTH:-}";;
  */update/status*) [ "\${STUB_STATUS_DOWN:-}" = 1 ] && exit 22; printf '%s' "\${STUB_STATUS:-}";;
  */settings*) printf '{"runtime":[{"key":"AUTO_UPDATE","group":"sharing","secret":false,"restart":false,"value":"%s","source":"gui","help":""},{"key":"UPDATE_CHECK","group":"sharing","secret":false,"restart":false,"value":"%s","source":"gui","help":""}],"bootstrap":[]}' "\${STUB_AUTO:-off}" "\${STUB_CHECK:-on}";;
esac
EOS
chmod +x "$BIN"/*

reset() { rm -rf "$N/.git" "$d/puts" "$d/crontab" "$N/out"; mkdir -p "$N/out"; touch "$d/puts"; printf 'NODE_VERSION=v0.93.0\nAPP_PORT=8123\nADMIN_TOKEN=tok\n' > "$N/.env"; }
pl() { PATH="$BIN:$PATH" PLANETAI_HOME="$N" bash "$N/bin/planetai" "$@" 2>&1; }
H_OFF='{"release":{"current":"v0.93.0","latest":"v0.94.0","newer":true,"auto":{"on":false,"from":null,"why":"off","last":null,"install":"tarball"}}}'
H_ON='{"release":{"current":"v0.93.0","latest":"v0.94.0","newer":true,"auto":{"on":true,"from":"2026-12-12","why":"waiting until 2026-12-12","last":{"state":"done","version":"v0.93.0","t":1764900000},"install":"tarball"}}}'
H_NONE='{"release":{"current":"v0.94.0","latest":"v0.94.0","newer":false,"auto":{"on":true,"from":null,"why":"no newer release","last":null,"install":"tarball"}}}'

# auto on, git checkout: refuses, exit 1, sets nothing, adds no crontab line
reset; mkdir "$N/.git"; out="$(STUB_HEALTH="$H_OFF" pl update auto on)"; rc=$?
[ $rc -eq 1 ] && grep -qF "This node runs from a git checkout, so it updates only by hand: planetai update" <<< "$out" \
  && [ ! -s "$d/puts" ] && [ ! -e "$d/crontab" ] && ok "git checkout: warns, exit 1, nothing set, no crontab line" || bad "git: rc=$rc puts=$(cat "$d/puts") out=$out"

# auto on, tarball: the crontab line, host.json, the setting, and when it installs
reset; out="$(STUB_HEALTH="$H_ON" pl update auto on)"; rc=$?
[ $rc -eq 0 ] && grep -q "# planetai-update" "$d/crontab" && grep -q 'AUTO_UPDATE":"on"' "$d/puts" \
  && ok "tarball: exit 0, crontab line added, AUTO_UPDATE on written" || bad "tarball: rc=$rc puts=$(cat "$d/puts") cron=$(cat "$d/crontab" 2>&1)"
grep -q '"update_line": true' "$N/out/requests/host.json" && ok "host.json shows the line just added" || bad "host.json: $(cat "$N/out/requests/host.json" 2>&1)"
grep -q "5 days after this node first saw it" <<< "$out" && grep -q "update auto status" <<< "$out" && ! grep -q "2026-12-12" <<< "$out" \
  && ok "says what it does and points to status, no date guessed" || bad "closing line: $out"
reset; out="$(STUB_HEALTH="$H_NONE" pl update auto on)"
grep -q "update auto status" <<< "$out" && ok "no newer release: same closing line" || bad "none: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_CHECK=off pl update auto on)"
grep -qi "UPDATE_CHECK" <<< "$out" && grep -q 'AUTO_UPDATE":"on"' "$d/puts" && ok "UPDATE_CHECK off: warned, still set" || bad "check off: $out"

# auto off
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on pl update auto off)"; rc=$?
[ $rc -eq 0 ] && grep -q 'AUTO_UPDATE":"off"' "$d/puts" && [ ! -e "$d/crontab" ] && ok "off: AUTO_UPDATE off written, crontab untouched" || bad "off: rc=$rc puts=$(cat "$d/puts")"

# auto status
reset; out="$(STUB_HEALTH="$H_OFF" STUB_AUTO=off pl update auto status)"
grep -qiE "automatic updates +off" <<< "$out" && ok "status: off" || bad "status off: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on STUB_STATUS='{"state":"done","version":"v0.93.0","actor":"auto","line":"","t":1764900000}' pl update auto status)"
grep -qiE "automatic updates +on" <<< "$out" && grep -q "v0.94.0" <<< "$out" && grep -q "2026-12-12" <<< "$out" && grep -qi "tarball" <<< "$out" \
  && grep -qi "last update.*done.*v0.93.0.*by itself" <<< "$out" && ok "status: on, install kind, latest, date, last update by itself" || bad "status on: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on STUB_STATUS='{"state":"failed","version":"v0.93.0","actor":"auto","line":"the migration stopped at step 3","t":1764900000}' pl update auto status)"
grep -qi "last update.*failed" <<< "$out" && grep -q "the migration stopped at step 3" <<< "$out" && ok "status: a failed run shows its line" || bad "status failed: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on STUB_STATUS='{"state":"done","version":"v0.93.0","actor":"gui","line":"","t":1764900000}' pl update auto status)"
grep -qi "last update.*done.*v0.93.0.*Update now" <<< "$out" && ! grep -qi "none yet" <<< "$out" && ok "status: a run from Update now is the last update, and says so" || bad "status gui: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on STUB_STATUS='{"state":"waiting","version":"v0.94.0","actor":"gui","line":"","t":1764900000,"stuck":false}' pl update auto status)"
grep -qi "last update.*v0.94.0 asked for, waiting" <<< "$out" && ! grep -qi "none yet" <<< "$out" && ok "status: a request the host has not picked up is said as waiting" || bad "status waiting: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on STUB_STATUS='{"state":"waiting","version":"v0.94.0","actor":"gui","line":"","t":1764900000,"stuck":true}' pl update auto status)"
grep -q 'v0.94.0 asked for, but the host has not picked it up after 3 minutes. Is the "# planetai-update" line in crontab -l? planetai update auto on adds it' <<< "$out" \
  && ! grep -q "within a minute" <<< "$out" && ok "status: a request the host left for 3 minutes names the crontab line" || bad "status stuck: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on STUB_STATUS_DOWN=1 pl update auto status)"
grep -qi "could not be read" <<< "$out" && grep -qi "admin token" <<< "$out" && ! grep -q "none yet" <<< "$out" && ok "status: unreadable last run names the admin token" || bad "status 401: $out"
# on/off is the value in force, not /health's release.auto.on (which changes at the next hourly tick, and is off while UPDATE_CHECK is off)
reset; out="$(STUB_HEALTH="$H_OFF" STUB_AUTO=on pl update auto status)"
grep -qiE "automatic updates +on" <<< "$out" && ! grep -qiE "automatic updates +off" <<< "$out" && ok "status: on right after auto on, before the hourly check says so" || bad "status just on: $out"
reset; out="$(STUB_HEALTH='{"version":"v0.93.0"}' STUB_AUTO=on STUB_CHECK=off pl update auto status)"
grep -qiE "automatic updates +on" <<< "$out" && ok "status: on with UPDATE_CHECK off (no release in /health)" || bad "status check off: $out"
grep -q "latest release      not checked: UPDATE_CHECK is off (planetai config set UPDATE_CHECK on)" <<< "$out" && ! grep -q "not checked yet" <<< "$out" \
  && ok "status: UPDATE_CHECK off says why there is no release, not that the check is yet to come" || bad "status check off line: $out"
reset; out="$(STUB_HEALTH='{"version":"v0.93.0"}' STUB_AUTO=on pl update auto status)"
grep -q "not checked yet" <<< "$out" && ! grep -q "this node is on it" <<< "$out" && ok "status: no check yet since the start is said as that" || bad "status no check: $out"
reset; out="$(STUB_HEALTH='{"version":"v0.93.0","release":{"error":"ConnectError","asked":1}}' STUB_AUTO=on pl update auto status)"
grep -q "could not reach the release site" <<< "$out" && ! grep -q "this node is on it" <<< "$out" && ok "status: a channel out of reach is said as that" || bad "status unreached: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=off pl update auto status)"
grep -qiE "automatic updates +off" <<< "$out" && ! grep -q "this node takes it" <<< "$out" && ok "status: off in force wins over /health's on" || bad "status off in force: $out"
reset; out="$(STUB_HEALTH='{"release":{"current":"v0.93.0","latest":"v0.94.0","newer":true,"auto":{"on":true,"from":null,"why":"held","last":null,"install":"tarball"}}}' STUB_AUTO=on pl update auto status)"
grep -q "not yet (held)" <<< "$out" && ok "status: the reason comes from /health" || bad "status why: $out"
reset; out="$(STUB_HEALTH="$H_OFF" STUB_AUTO=on pl update auto status)"
grep -q "not yet" <<< "$out" && ! grep -q "not yet (off)" <<< "$out" && ok "status: a stale 'off' reason is not shown right after turning on" || bad "status stale why: $out"
reset; out="$(STUB_HEALTH="$H_ON" STUB_AUTO=on STUB_STATUS='{"state":"refused","version":"v0.94.0","actor":"auto","line":"asked at 04:10, too long ago; it will ask again","t":1764900000}' pl update auto status)"
grep -qi "last update.*not installed.*too long ago" <<< "$out" && ! grep -qi "failed" <<< "$out" && ok "status: a refused run reads 'not installed: <line>'" || bad "status refused: $out"

reset; out="$(STUB_DOWN=1 pl update auto status)"; rc=$?
grep -qi "not answering" <<< "$out" && ok "status: node down says so" || bad "status down: rc=$rc $out"
reset; out="$(pl update auto sideways)"; rc=$?
[ $rc -ne 0 ] && grep -q "auto on|off|status" <<< "$out" && ok "an unknown word prints the usage" || bad "usage: rc=$rc $out"

# doctor row
drow() { PATH="$BIN:$PATH" PLANETAI_HOME="$N" bash "$N/bin/planetai" doctor 2>&1 | grep -A1 "automatic updates"; }
reset; out="$(STUB_AUTO=off drow)"
grep -q "automatic updates" <<< "$out" && ! grep -q "!" <<< "$out" && ok "doctor: off is a plain row" || bad "doctor off: $out"
reset; out="$(STUB_AUTO=on drow)"
grep -q "!" <<< "$out" && grep -q "planetai update auto on" <<< "$out" && ok "doctor: on with no crontab line is amber, fix named" || bad "doctor no line: $out"
reset; echo "* * * * * x # planetai-update" > "$d/crontab"; out="$(STUB_AUTO=on drow)"
grep -q "automatic updates" <<< "$out" && ! grep -q "!" <<< "$out" && ok "doctor: on with the line is plain" || bad "doctor ok: $out"
reset; echo "* * * * * x # planetai-update" > "$d/crontab"; mkdir "$N/.git"; out="$(STUB_AUTO=on drow)"
grep -q "!" <<< "$out" && grep -q "planetai update auto off" <<< "$out" && ok "doctor: on in a git checkout is amber, fix is off" || bad "doctor git: $out"
reset; echo "* * * * * x # planetai-update" > "$d/crontab"; out="$(STUB_AUTO=on STUB_CHECK=off drow)"
grep -q "!" <<< "$out" && grep -q "UPDATE_CHECK" <<< "$out" && ok "doctor: on with UPDATE_CHECK off is amber" || bad "doctor check: $out"

[ $fails -eq 0 ] && echo "all ok" || { echo "$fails failed"; exit 1; }
