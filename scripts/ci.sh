#!/usr/bin/env bash
set -euo pipefail

die() {
  echo "error: $*" >&2
  exit 1
}

require_file() {
  local path="$1"
  [[ -f "$path" ]] || die "missing required file: $path"
}

require_file "docs/PROJECT_MAP.md"
require_file "docs/RUNBOOK.md"
require_file "docs/ARCHITECTURE.md"
require_file "AGENTS.md"

if grep -n "__FILL_ME__" docs/PROJECT_MAP.md docs/RUNBOOK.md >/dev/null 2>&1; then
  die "placeholders found in docs. Replace '__FILL_ME__' in docs/PROJECT_MAP.md and docs/RUNBOOK.md."
fi

if [[ "${ALLOW_MULTIPLE_ACTIVE_PLANS:-0}" != "1" ]]; then
  plan_count="$(find docs/exec-plans/active -maxdepth 1 -type f -name '*.md' | wc -l | tr -d ' ')"
  if [[ "$plan_count" -gt 1 ]]; then
    die "more than one active execution plan found in docs/exec-plans/active/. Set ALLOW_MULTIPLE_ACTIVE_PLANS=1 to bypass."
  fi
fi

# Optional hook for repo-specific checks without changing the harness wiring.
if [[ -x "scripts/ci.extra.sh" ]]; then
  ./scripts/ci.extra.sh
fi

echo "ok: ci checks passed"
