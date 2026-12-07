#!/usr/bin/env bash
# `planetai packs cron` also writes the update crontab line and out/requests/host.json, which says whether the node
# folder is a tarball install or a git checkout. Run for real in a throwaway node folder with a stub crontab first on
# PATH that keeps its lines in a file, and once with no crontab at all.
set -uo pipefail
cd "$(dirname "$0")/.."
fails=0
ok()  { echo "  ok   $*"; }
bad() { echo "  FAIL $*"; fails=$((fails + 1)); }
d="$(mktemp -d)"; trap 'rm -rf "$d"' EXIT

N="$d/node"; mkdir -p "$N/app" "$d/bin"; printf 'APP_PORT=1\n' > "$N/.env"
printf '#!/bin/sh\nif [ "$1" = -l ]; then cat "%s/crontab" 2>/dev/null; else cat > "%s/crontab.new" && mv "%s/crontab.new" "%s/crontab"; fi\n' "$d" "$d" "$d" "$d" > "$d/bin/crontab"; chmod +x "$d/bin/crontab"
pc() { PATH="$d/bin:$PATH" PLANETAI_HOME="$N" bash bin/planetai packs cron 2>&1; }
host() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["install"], str(d["update_line"]).lower(), type(d["at"]).__name__)' "$N/out/requests/host.json" 2>/dev/null; }
echo "17 3 * * * cd /x && ./backup.sh # planetai-backup" > "$d/crontab"

pc >/dev/null
[ "$(grep -c '# planetai-update$' "$d/crontab")" -eq 1 ] \
  && grep -q "^\* \* \* \* \* \[ -f '$N/out/requests/update.json' \] && cd '$N' && PATH=/opt/homebrew/bin:/usr/local/bin:\$PATH bin/planetai update pending >/dev/null 2>&1 # planetai-update\$" "$d/crontab" \
  && ok "update cron line added" || bad "the crontab: $(cat "$d/crontab")"
pc >/dev/null
[ "$(grep -c planetai-update "$d/crontab")" -eq 1 ] && ok "added once" || bad "after a second run: $(cat "$d/crontab")"
[ "$(grep -c '# planetai-packs$' "$d/crontab")" -eq 1 ] && grep -q planetai-backup "$d/crontab" \
  && ok "the packs line is still added, and the backup's is kept" || bad "the crontab: $(cat "$d/crontab")"
[ "$(host)" = "tarball true int" ] && ok "host.json says tarball, with the line in place" || bad "host.json: $(cat "$N/out/requests/host.json" 2>&1)"
mkdir "$N/.git"; pc >/dev/null
[ "$(host)" = "git true int" ] && ok "host.json says git once there is a .git" || bad "host.json: $(cat "$N/out/requests/host.json" 2>&1)"
ls "$N/out/requests" | grep -q 'tmp' && bad "a temp file was left behind: $(ls "$N/out/requests")" || ok "host.json is written through a temp file that is gone"

# no crontab on this machine: the line cannot be in place, and the command still succeeds
rm -rf "$N/.git" "$N/out"; mkdir -p "$d/nocron"
for t in bash python3 dirname date mv rm mkdir cat grep tr sed; do ln -sf "$(command -v $t)" "$d/nocron/$t"; done
out="$(PATH="$d/nocron" PLANETAI_HOME="$N" /bin/bash bin/planetai packs cron 2>&1)"; rc=$?
[ $rc -eq 0 ] && [ "$(host)" = "tarball false int" ] && ok "no crontab: exit 0, host.json says update_line false" || bad "no crontab: exit $rc, $(host), $out"

[ $fails -eq 0 ] && echo "all ok" || { echo "$fails failed"; exit 1; }
