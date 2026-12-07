#!/usr/bin/env bash
# The doctor's clock rows and its row for sources that stopped (7 Dec 2026, before two nodes went to a workshop with no
# clock battery on the board and nobody on site to read a page). Runs the real functions lifted out of bin/planetai.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
sed -n '/^backup_age_min() {/,/^}$/p;/^sources_quiet() {/,/^}$/p;/^clock_behind() {/,/^}$/p;/^clock_synced() {/,/^}$/p' bin/planetai > "$d/fn.sh"
for f in backup_age_min sources_quiet clock_behind clock_synced; do
  grep -q "^$f() {" "$d/fn.sh" || { echo "  FAIL could not lift $f() out of bin/planetai"; exit 1; }
done
fail=0
check() { [[ "$1" == "$2" ]] && echo "  ok  $3" || { echo "  FAIL $3: got '$1', expected '$2'"; fail=1; }; }

# clock_behind: 0 for a file written in the past, the days for one written after "now"
touch "$d/old"; touch -t 203001010000 "$d/future"
check "$(bash -c "source '$d/fn.sh'; clock_behind '$d/old'")" 0 "a clock after the install's files is not behind"
n="$(bash -c "source '$d/fn.sh'; clock_behind '$d/future'")"
[[ "$n" -gt 1000 ]] && echo "  ok  a clock years before the install's files says how many days ($n)" \
  || { echo "  FAIL a clock before the install's files should be days behind, got '$n'"; fail=1; }
check "$(bash -c "source '$d/fn.sh'; clock_behind '$d/missing'")" 0 "no file to compare with: not behind, rather than red"

# clock_synced: timedatectl's answer, nothing where there is no timedatectl
mkdir "$d/bin"; printf '#!/bin/sh\necho no\n' > "$d/bin/timedatectl"; chmod +x "$d/bin/timedatectl"
check "$(PATH="$d/bin:$PATH" bash -c "source '$d/fn.sh'; clock_synced")" no "timedatectl says no"
check "$(PATH=/nonexistent /bin/bash -c "source '$d/fn.sh'; clock_synced")" "" "no timedatectl (macOS): nothing to say"

# sources_quiet: names only the sources that were set up and stopped
rows='{"sources":[{"name":"Your own sensors","state":"quiet"},{"name":"Alerts on your phone (Telegram)","state":"missing"},
{"name":"Weather (Open-Meteo)","state":"ok"},{"name":"Nightly backup","state":"quiet"},{"name":"Air stations nearby","state":"waiting"}]}'
q() { R="$1" bash -c "source '$d/fn.sh'; envget() { :; }; api() { printf '%s' \"\$R\"; }; sources_quiet"; }
check "$(q "$rows" | paste -sd'|' -)" "Your own sensors|Nightly backup" "quiet sources named, a missing or waiting one left out"
check "$(q '{"sources":[{"name":"x","state":"ok"}]}')" "" "all running: nothing"
check "$(q 'not json')" "" "a node that does not answer: nothing (its own row says so)"

# the doctor carries the rows
grep -q 'chk "every data source that is set up is sending"' bin/planetai && echo "  ok  the doctor has the stopped-sources row" \
  || { echo "  FAIL the doctor lost its stopped-sources row"; fail=1; }
grep -q 'chk "the clock reads after this install"' bin/planetai && echo "  ok  the doctor has the clock row" \
  || { echo "  FAIL the doctor lost its clock row"; fail=1; }
[[ $fail -eq 0 ]] && echo "doctor health: ok"
exit $fail
