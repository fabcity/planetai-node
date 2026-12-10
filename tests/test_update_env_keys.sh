#!/usr/bin/env bash
# update.sh step 5 adds the .env.example keys a node's .env lacks, under a dated marker, but not a key Set up already
# holds: Set up wins over .env, so the default would change nothing and only make the doctor warn. When the keys Set up
# holds cannot be read, it adds every missing key, as it did before. The real env_new_keys() and the line that reads
# the keys are lifted out of update.sh and run in a throwaway node folder, with docker stubbed on PATH.
set -uo pipefail
cd "$(dirname "$0")/.."
fails=0
ok()  { echo "  ok   $*"; }
bad() { echo "  FAIL $*"; fails=$((fails + 1)); }
d="$(mktemp -d)"; trap 'rm -rf "$d"' EXIT

{ grep '^warn()' update.sh; sed -n '/^env_new_keys() {/,/^}$/p' update.sh; grep '^setup_keys=' update.sh; } > "$d/lift.sh"
grep -q '^env_new_keys() {' "$d/lift.sh" && grep -q 'select key from settings' "$d/lift.sh" \
  || { echo "  FAIL could not lift env_new_keys and the settings read out of update.sh"; exit 1; }
grep -q '^env_new_keys "\$setup_keys"$' update.sh && ok "update.sh calls it with the keys it read" || bad "update.sh does not call env_new_keys \"\$setup_keys\""

# docker stub: STUB_ROWS is what psql prints, STUB_RC its exit code; the arguments are recorded
mkdir -p "$d/bin"
printf '#!/bin/sh\necho "$*" > "%s/docker-args"\nprintf "%%s" "$STUB_ROWS"\nexit "${STUB_RC:-0}"\n' "$d" > "$d/bin/docker"; chmod +x "$d/bin/docker"

N="$d/node"; mkdir -p "$N"
cat > "$N/.env.example" <<'EOF'
# a comment
NODE_NAME=my-node
RETICULUM_PROPAGATION=0
NEW_THING=5   # what it does
EOF
# run: a fresh .env with only NODE_NAME, then the lifted read and step, as update.sh runs them
run() { printf 'NODE_NAME=kept\n' > "$N/.env"; ( cd "$N" && PATH="$d/bin:$PATH" bash -c "set -euo pipefail; source '$d/lift.sh'; env_new_keys \"\$setup_keys\"" 2>&1 ); }

out="$(STUB_ROWS=$'PACKS_ENABLED\nRETICULUM_PROPAGATION\n' run)"; rc=$?
[ $rc -eq 0 ] && ok "runs under set -euo pipefail" || bad "exit $rc: $out"
grep -q 'exec -T db psql -U planetai planetai -At -c select key from settings' "$d/docker-args" \
  && ok "reads the keys with step 4's psql call" || bad "docker was called with: $(cat "$d/docker-args")"
! grep -q '^RETICULUM_PROPAGATION=' "$N/.env" && ok "a key with a Set up row is not added" || bad "RETICULUM_PROPAGATION was added: $(cat "$N/.env")"
grep -qx 'NEW_THING=5   # what it does' "$N/.env" && ok "a key with no Set up row is added as written" || bad "NEW_THING missing: $(cat "$N/.env")"
awk '/^# ---- added by update on [0-9-]+ \(see .env.example/{m=1} m && /^NEW_THING=/{f=1} END{exit !f}' "$N/.env" \
  && ok "under the dated marker" || bad "no marker above NEW_THING: $(cat "$N/.env")"
grep -qx 'NODE_NAME=kept' "$N/.env" && [ "$(grep -c '^NODE_NAME=' "$N/.env")" = 1 ] && ok "a key already in .env is left as it is" || bad "NODE_NAME changed: $(cat "$N/.env")"
grep -q '+ NEW_THING' <<< "$out" && ! grep -q '+ RETICULUM_PROPAGATION' <<< "$out" && grep -q '1 new setting' <<< "$out" \
  && ok "and it says what it added, and only that" || bad "output: $out"

out="$(STUB_ROWS='' STUB_RC=1 run)"; rc=$?
[ $rc -eq 0 ] && ok "a failed read does not stop the update" || bad "exit $rc: $out"
grep -q '^RETICULUM_PROPAGATION=0$' "$N/.env" && grep -q '^NEW_THING=' "$N/.env" && grep -q '2 new setting' <<< "$out" \
  && ok "a failed read adds every missing key, as before" || bad "after a failed read: $(cat "$N/.env") / $out"

out="$(STUB_ROWS=$'RETICULUM_PROPAGATION\nNEW_THING\n' run)"
grep -q 'nothing new' <<< "$out" && [ "$(cat "$N/.env")" = 'NODE_NAME=kept' ] \
  && ok "every missing key in Set up: nothing new, and .env untouched" || bad "output: $out / $(cat "$N/.env")"

out="$(STUB_ROWS=$'RETICULUM_PROPAGATION_X\n' run)"
grep -q '^RETICULUM_PROPAGATION=0$' "$N/.env" && ok "a Set up key is matched whole, not as a prefix" || bad "$(cat "$N/.env")"

[ $fails -eq 0 ] || exit 1
