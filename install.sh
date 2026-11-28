#!/usr/bin/env bash
# Install the two free guardrail hooks into one repository.
#
#   ./install.sh /path/to/repo                 rm guard + secrets guard
#   ./install.sh /path/to/repo --claude-md     + CLAUDE.md template (never overwrites)
#   ./install.sh /path/to/repo --agents-md     + AGENTS.md template (never overwrites)
#
# What it does:
#   - copies hooks/guard_rm.py and hooks/secrets_guard.py to <repo>/.claude/hooks/
#   - merges hooks/settings.json into <repo>/.claude/settings.json: existing settings are
#     kept, a backup is saved as settings.json.bak, and running it twice adds nothing twice
#   - adds .claude/settings.local.json to <repo>/.gitignore if it is not there yet
# Requires: bash and python3 (standard library only).
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
usage="usage: install.sh /path/to/repo [--claude-md] [--agents-md]"
[[ ${1:-} == -h || ${1:-} == --help ]] && { echo "$usage"; exit 0; }
target=${1:?$usage}
shift
templates=()
while [[ $# -gt 0 ]]; do
  case $1 in
    --claude-md) templates+=(CLAUDE.md) ;;
    --agents-md) templates+=(AGENTS.md) ;;
    -h|--help) echo "$usage"; exit 0 ;;
    *) echo "unknown option $1" >&2; echo "$usage" >&2; exit 1 ;;
  esac
  shift
done

[[ -d $target ]] || { echo "not a directory: $target" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required (the hooks are standard-library Python)" >&2; exit 1; }
target=$(cd "$target" && pwd)

mkdir -p "$target/.claude/hooks"
cp "$here/hooks/guard_rm.py" "$here/hooks/secrets_guard.py" "$target/.claude/hooks/"
chmod +x "$target/.claude/hooks/guard_rm.py" "$target/.claude/hooks/secrets_guard.py"
echo "hooks     -> $target/.claude/hooks/"

settings="$target/.claude/settings.json"
if [[ -f $settings ]]; then cp "$settings" "$settings.bak"; echo "backup    -> $settings.bak"; fi
python3 - "$settings" "$here/hooks/settings.json" <<'PY'
# Append each hook handler once per event; leave everything else in the file alone.
import json, pathlib, sys
target, preset = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
text = target.read_text(encoding="utf-8") if target.exists() else ""
base = json.loads(text) if text.strip() else {}
key = lambda h: (h.get("type"), h.get("command"), tuple(h.get("args") or ()))
for event, groups in preset["hooks"].items():
    existing = base.setdefault("hooks", {}).setdefault(event, [])
    known = {key(h) for g in existing for h in g.get("hooks", [])}
    for group in groups:
        fresh = [h for h in group["hooks"] if key(h) not in known]
        if fresh:
            existing.append({**group, "hooks": fresh})
            known |= {key(h) for h in fresh}
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(base, indent=2) + "\n", encoding="utf-8")
PY
echo "settings  -> $settings"

if ! grep -qsxF '.claude/settings.local.json' "$target/.gitignore"; then
  if [[ -s $target/.gitignore && -n $(tail -c1 "$target/.gitignore") ]]; then echo >> "$target/.gitignore"; fi
  echo ".claude/settings.local.json" >> "$target/.gitignore"
  echo "gitignore -> .claude/settings.local.json (personal settings, often holds tokens)"
fi

for name in ${templates[@]+"${templates[@]}"}; do  # empty-array safe on bash 3.2 (macOS)
  if [[ -f $target/$name ]]; then
    cp "$here/templates/$name" "$target/${name%.md}.template.md"
    echo "$name exists; template saved as ${name%.md}.template.md for you to merge"
  else
    cp "$here/templates/$name" "$target/$name"
    echo "$name -> $target/$name (replace the <placeholders>)"
  fi
done

echo "Done. Start claude in $target, run /hooks to check, then ask Claude to run: rm -rf build"
