#!/usr/bin/env bash
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_prelude.sh" 2>/dev/null || true  # no-op outside a Mycelium project; state ignore file (v0.318.0)
# Mycelium diamond state audit hook (PostToolUse on Edit|Write|MultiEdit)
#
# Observability-only hook that logs direct edits to diamond state files
# (.claude/diamonds/*.yml) to .claude/state/diamond-state-audit.jsonl.
#
# This is NOT a guardrail (does not block). It creates an audit trail for
# the dogfood report finding M1 ("agent bypassed /diamond-progress by
# hand-editing state files"). The agent can still edit these files, but
# the edit becomes visible via the audit log, and stop-check.sh surfaces
# the count at session end.
#
# Why observability instead of BLOCK: the hook cannot reliably distinguish
# between edits from `/diamond-progress` (legitimate) and direct agent edits
# (bypass). A false-positive block would prevent legitimate skill operation.
# Observability creates friction and traceability without false positives.
#
# Fail-open: audit failures never block.

set -uo pipefail

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
AUDIT_LOG="$PROJECT_DIR/.claude/state/diamond-state-audit.jsonl"

mkdir -p "$(dirname "$AUDIT_LOG")" 2>/dev/null || exit 0

INPUT=$(cat)

# One row when the edited file is a diamond state file (scripts/tool_hook_parts.py, part
# audit-diamond-edit). The log's path is an argument: until 0.339.8 the shell pasted it into the
# Python source between quotes, and an apostrophe in the project's path stopped the log.
printf '%s' "$INPUT" | python3 "$(dirname "${BASH_SOURCE[0]}")/../scripts/part.py" audit-diamond-edit "$AUDIT_LOG" 2>/dev/null

# v0.250.0: record, on the machine's clock, when a diamond's phase or ruling changed, so next_item
# can tell whether evidence landed after the assessment (scripts/diamond_rulings.py).
printf '%s' "$INPUT" | python3 "${CLAUDE_PLUGIN_ROOT:-$(dirname "$0")/..}/scripts/diamond_rulings.py" 2>/dev/null || true

# v0.324.0: a shell command that is still running keeps a copy of the diamonds file from before
# it started, and is undone if it changed where a delivery cycle may write. This write went
# through the edit tools, where the person is asked, so that copy takes it (bash_state_guard.py).
printf '%s' "$INPUT" | python3 "${CLAUDE_PLUGIN_ROOT:-$(dirname "$0")/..}/scripts/bash_state_guard.py" edited 2>/dev/null || true

exit 0
