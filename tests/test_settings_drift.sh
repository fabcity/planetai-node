#!/usr/bin/env bash
# The doctor's settings rows: a key whose .env value is not the one Set up saved, and a key nobody chose in Set up
# whose value is not the role's starting one (presets/roles/<role>.env). Runs the real settings_drift() lifted out of
# bin/planetai, with api stubbed to answer /settings and /settings/raw. A secret's value never reaches the output.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
sed -n '/^envget() {/p;/^settings_drift() {/,/^}$/p' bin/planetai > "$d/fn.sh"
grep -q 'settings/raw' "$d/fn.sh" || { echo "  FAIL could not lift settings_drift() out of bin/planetai"; exit 1; }
mkdir -p "$d/node/presets/roles"
printf 'ALERT_LEVEL=act\nALERT_ENGINE=events\nSHARE_LEVEL=open\nPACKS_ADD=nearby\n' > "$d/node/presets/roles/community.env"
printf 'ALERT_ENGINE=events\nSHARE_LEVEL=off\n' > "$d/node/presets/roles/private.env"

row() {  # key source value [secret] [default]
  printf '{"key":"%s","source":"%s","value":"%s","secret":%s,"default":%s}' "$1" "$2" "$3" "${4:-false}" "${5:-null}"
}
# what /settings answers with the admin token: secrets masked, everything else as it is in force
SETTINGS="{\"unlocked\":true,\"runtime\":[$(row ALERT_LOCALE gui en),$(row REPORT_EVERY gui 24),\
$(row TELEGRAM_TOKEN gui '•••• set' true),$(row OPENAI_API_KEY gui '•••• set' true),$(row CAMERA_TOKEN gui '•••• set' true),\
$(row ALERT_LEVEL env warn),$(row ALERT_ENGINE gui shadow),$(row SHARE_LEVEL default '' false '"off"'),\
$(row QUIET_FROM default '')]}"
RAW='{"ALERT_LOCALE":"en","REPORT_EVERY":"24","TELEGRAM_TOKEN":"tg-from-setup","OPENAI_API_KEY":"same-key","ALERT_LEVEL":"warn","ALERT_ENGINE":"shadow","SHARE_LEVEL":"","QUIET_FROM":""}'
ENV='NODE_KIND=community
ALERT_LOCALE=id   # an old comment
REPORT_EVERY="24"
TELEGRAM_TOKEN=tg-from-env
OPENAI_API_KEY=same-key
CAMERA_TOKEN=cam-of-env
ALERT_LEVEL=warn
ALERT_ENGINE=rules'

run() {  # $1 = /settings, $2 = /settings/raw, $3 = .env
  printf '%s\n' "$3" > "$d/node/.env"
  S="$1" R="$2" bash -c "cd '$d/node'; source '$d/fn.sh'
api() { case \"\$1\" in /settings) [[ -n \"\$S\" ]] && printf '%s' \"\$S\";; /settings/raw) [[ -n \"\$R\" ]] && printf '%s' \"\$R\";; esac; }
settings_drift" 2>&1 || true
}
fail=0
has()  { grep -qF -- "$2" <<< "$1" && echo "  ok  $3" || { echo "  FAIL $3: no '$2' in:"; sed 's/^/        /' <<< "$1"; fail=1; }; }
hasnt(){ grep -qF -- "$2" <<< "$1" && { echo "  FAIL $3: '$2' in:"; sed 's/^/        /' <<< "$1"; fail=1; } || echo "  ok  $3"; }

out="$(run "$SETTINGS" "$RAW" "$ENV")"
has   "$out" "ALERT_LOCALE: .env says id, Set up says en" ".env and Set up disagree: both values, and which one the node uses"
hasnt "$out" "REPORT_EVERY"                             "the same value in both, quoted in .env: no line"
has   "$out" "TELEGRAM_TOKEN: .env and Set up hold different values" "a secret that differs is named"
hasnt "$out" "tg-from"                                  "and neither of its values is printed"
hasnt "$out" "OPENAI_API_KEY"                           "a secret that is the same in both: no line"
has   "$out" "CAMERA_TOKEN: set in .env and in Set up" "a pack's secret, which /settings/raw leaves out, is named when .env holds one too"
hasnt "$out" "cam-of-env"                             "and its value is not printed"
has   "$out" "ALERT_LEVEL is warn (from .env), and a community node starts at act" "a key not chosen in Set up, off the role's value"
hasnt "$out" "ALERT_ENGINE is"                          "a key chosen in Set up is the keeper's, whatever the role says ..."
has   "$out" "ALERT_ENGINE: .env says rules, Set up says shadow, and the node uses shadow" "... and its .env line is still named"
has   "$out" "SHARE_LEVEL is off (built in), and a community node starts at open" "blank everywhere: the built-in value against the role's"
hasnt "$out" "QUIET_FROM"                               "blank with no built-in value and not in the role: no line"
hasnt "$out" "PACKS_ADD"                                "the role's pack list is not a setting"
[[ $(grep -c . <<< "$out") -eq 6 ]] && echo "  ok  six lines, no more" || { echo "  FAIL expected six lines, got:"; sed 's/^/        /' <<< "$out"; fail=1; }

out="$(run "$SETTINGS" "$RAW" "${ENV/NODE_KIND=community/NODE_KIND=home}")"
has   "$out" "ALERT_LOCALE: .env says id" "a private node gets the .env lines too ..."
hasnt "$out" "starts at"          "... and reads presets/roles/private.env, which names neither ALERT_LEVEL nor a SHARE_LEVEL other than off"

out="$(run "${SETTINGS/\"unlocked\":true/\"unlocked\":false}" "" "$ENV")"
[[ -z "$out" ]] && echo "  ok  without the admin token the values are masked: no line rather than a wrong one" || { echo "  FAIL locked: got '$out'"; fail=1; }
out="$(run "" "" "$ENV")"
[[ -z "$out" ]] && echo "  ok  the node does not answer: no line" || { echo "  FAIL node down: got '$out'"; fail=1; }

[[ $fail -eq 0 ]] && echo "settings drift: ok"
exit $fail
