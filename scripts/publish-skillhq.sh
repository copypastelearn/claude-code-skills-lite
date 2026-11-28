#!/usr/bin/env bash
# Publish (or update) one skill on SkillHQ after validation and an explicit confirmation.
# Usage: scripts/publish-skillhq.sh <skill-dir-name> [price] [category] [--update "changelog"]
set -euo pipefail
SKILL="${1:?skill folder name under skills/}"; PRICE="${2:-0}"; CATEGORY="${3:-devops}"
UPDATE=(); if [[ "${4:-}" == "--update" ]]; then UPDATE=(--update --changelog "${5:?changelog text}"); fi
[[ "$SKILL" =~ ^[a-z0-9-]+$ ]] || { echo "bad skill name" >&2; exit 2; }
DIR="skills/$SKILL"; test -f "$DIR/SKILL.md"
SKILLHQ="${SKILLHQ:-skillhq}"
$SKILLHQ auth status
$SKILLHQ validate "$DIR"
read -r -p "Publish $SKILL on SkillHQ at price $PRICE in category $CATEGORY ${UPDATE[*]:-}? [y/N] " ok
[[ "$ok" == "y" ]] || { echo "cancelled"; exit 0; }
$SKILLHQ publish "$DIR" --price "$PRICE" --category "$CATEGORY" "${UPDATE[@]}"
