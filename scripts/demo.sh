#!/usr/bin/env bash
# Guided demo: ask, change the sources, sync, ask again. Works on a temporary copy of
# data/sources, then re-syncs from the original sources so the knowledge base is left clean.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
WORK="$(mktemp -d)"
cp -R data/sources "$WORK/sources"
export SOURCES_DIR="$WORK/sources"
POLICIES="$SOURCES_DIR/policies"
DIRECTORY="$SOURCES_DIR/directory/employees.json"

step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
kb() { uv run --quiet kb "$@"; }
add_group() {
  uv run --quiet python -c "
import json, sys
path, email, group = sys.argv[1:]
records = json.load(open(path))
for record in records:
    if record['email'] == email and group not in record['groups']:
        record['groups'].append(group)
json.dump(records, open(path, 'w'), indent=2, ensure_ascii=False)
" "$DIRECTORY" "$1" "$2"
}

step "1. Start from an empty knowledge base and sync the sources"
kb db upgrade
kb reset --yes
kb sync

step "2. Giulia (Italy, engineering) asks about parental leave"
kb ask --user giulia.rossi@example.com "How many weeks of parental leave do I get?"

step "3. Emma (Canada) asks the same question and gets the Canadian policy"
kb ask --user emma.tremblay@example.com "How many weeks of parental leave do I get?"

step "4. Giulia asks about salary bands, which only the People team can read"
kb ask --user giulia.rossi@example.com "What are the salary bands for senior engineers?"

step "5. Giulia joins the People team in the directory; the next sync grants access (no re-embedding)"
add_group giulia.rossi@example.com people-team
kb sync
kb ask --user giulia.rossi@example.com "What are the salary bands for senior engineers?"

step "6. The remote work policy is edited (30 -> 40 days abroad); only that policy is re-embedded"
sed -i.bak 's/up to 30 working days/up to 40 working days/' "$POLICIES/remote-work.md" && rm "$POLICIES/remote-work.md.bak"
kb sync
kb ask --user giulia.rossi@example.com "How many days can I work from abroad?"

step "7. Emma (product) cannot read the managers' review procedure; the policy's ACL is widened (metadata update only)"
kb ask --user emma.tremblay@example.com "How does performance review calibration work?"
sed -i.bak 's/allowed_groups: \[managers, people-team\]/allowed_groups: [managers, people-team, product]/' "$POLICIES/performance-review.md" && rm "$POLICIES/performance-review.md.bak"
kb sync
kb ask --user emma.tremblay@example.com "How does performance review calibration work?"

step "8. The remote work policy is deleted in the source; the next sync removes it everywhere"
rm "$POLICIES/remote-work.md"
kb sync
kb ask --user giulia.rossi@example.com "How many days can I work from abroad?"

step "9. Source freshness"
kb status

step "10. Restore: sync again from the original sources"
export SOURCES_DIR="$ROOT/data/sources"
kb sync
rm -rf "$WORK"
