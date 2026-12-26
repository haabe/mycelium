#!/usr/bin/env bash
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_prelude.sh" 2>/dev/null || true  # no-op outside a Mycelium project; state ignore file (v0.318.0)
# Mycelium change log hook (PostToolUse on Edit|Write|MultiEdit)
#
# Appends one JSONL line per successful code modification to
# .claude/state/change-log.jsonl. Creates an audit trail that can be
# cross-referenced with diamond state to answer "what did the agent touch
# during diamond X."
#
# Based on BDSK's change-log pattern (Daniel Bentes feedback). Kept minimal:
# timestamp, tool, file_path, session_id.
# Until 0.324.0 a row could also carry `diamond_id`, read from
# .claude/state/active-execution.json. Nothing Mycelium ships ever wrote that file, so no row
# carried it, and since 0.324.0 the file is read by nothing.
# No hash computation (keeps append fast, stays under POSIX atomic limit).
#
# Fail-open: audit logging failures never block code changes. A silent log
# failure is better than a broken edit workflow.

set -uo pipefail

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
LOG_FILE="$PROJECT_DIR/.claude/state/change-log.jsonl"

# Ensure state directory exists
mkdir -p "$(dirname "$LOG_FILE")" 2>/dev/null || exit 0

# Read hook input from stdin
INPUT=$(cat)

# One row per write (scripts/tool_hook_parts.py, part log-change). The log's path is an
# argument: until 0.339.8 the shell pasted it into the Python source between quotes, and a
# project folder with an apostrophe in its name stopped the log without a word.
printf '%s' "$INPUT" | python3 "$(dirname "${BASH_SOURCE[0]}")/../scripts/part.py" log-change "$LOG_FILE" 2>/dev/null

# Hook always exits 0 (observability-only, never blocks)
exit 0
