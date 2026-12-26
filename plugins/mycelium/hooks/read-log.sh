#!/usr/bin/env bash
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_prelude.sh" 2>/dev/null || true  # no-op outside a Mycelium project; state ignore file (v0.318.0)
# Mycelium read log hook (PostToolUse on Read|Bash)
#
# Appends one JSONL line per file the agent opened, to
# .claude/state/read-log.jsonl.
#
# BASH READS ADDED v0.143.0, from a measured failure rather than for
# completeness. This hook was bound to the Read tool alone, so reads performed
# with cat/head/sed/grep/python were logged NOWHERE -- and sessions are routinely
# instructed to prefer Bash, so the record of what the agent consulted was
# near-empty by construction: 3,401 rows on the dogfood repo, every one from the
# Read tool. On 2026-08-31 an agent characterised four canvas records it had
# never opened -- a user_type field, two breadth_notes, a kill_criterion date --
# all four caught by the operator and none by any check, because nothing could
# tell that the records were unread.
#
# AN INFERRED READ IS NOT AN OBSERVED ONE, AND THE LOG SAYS SO. A Read tool call
# is proof a file was opened. A path named in a shell command is evidence it was
# consulted: strong, but inference. Bash rows carry inferred=true so a consumer
# can weight or ignore them rather than discovering the distinction later.
# Creates session-scoped evidence of which files the agent actually opened —
# the ground truth that `verify_citations.py` cross-references against the
# agent's citation claims to detect Level-3 anti-pattern #7 instances
# (fabricated file references in `(per: <source>)` citations).
#
# Sister mechanism to change-log.sh (which logs Write|Edit|MultiEdit).
# Together they answer: "what did the agent claim to read, read, and write
# during session X?"
#
# Schema (per line): {ts, tool: "Read"|"Bash", file_path, session_id,
#                    inferred?: true}
# Until 0.324.0 a row could also carry `diamond_id`, read from
# .claude/state/active-execution.json. Nothing Mycelium ships ever wrote that file, so no row
# carried it, and since 0.324.0 the file is read by nothing.
#
# Fail-open: audit logging failures never block reads. Observability-only.

set -uo pipefail

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
LOG_FILE="$PROJECT_DIR/.claude/state/read-log.jsonl"

# Ensure state directory exists
mkdir -p "$(dirname "$LOG_FILE")" 2>/dev/null || exit 0

# Read hook input from stdin
INPUT=$(cat)

# One row per file read (scripts/tool_hook_parts.py, part log-read). The two paths are
# arguments: until 0.339.8 the shell pasted them into the Python source between quotes, and a
# project folder with an apostrophe in its name stopped the log without a word. gate.sh asks
# this log whether corrections.md was read, so there the gate could not see a read.
printf '%s' "$INPUT" | python3 "$(dirname "${BASH_SOURCE[0]}")/../scripts/part.py" log-read "$LOG_FILE" "$PROJECT_DIR" 2>/dev/null

# Hook always exits 0 (observability-only, never blocks)
exit 0
