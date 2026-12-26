#!/bin/bash
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_prelude.sh" 2>/dev/null || true  # no-op outside a Mycelium project; state ignore file (v0.318.0)
# Mycelium Stop guardrail check
# Layer 4: Verify guardrail compliance when Claude finishes responding.
# Returns warnings via additionalContext (does NOT block by default).
#
# Checks:
# 1. If delivering code but required canvas files are empty templates
# 2. Corrections count for session summary
# 3. Decision log check
# 4. Overdue feedback loops (BVSSH, DORA) -- from feedback-loops.md

# SELF-LOCATION, added v0.88.0. This script lives at <plugin_root>/hooks/, so
# its own path resolves the plugin root without anyone setting anything. Needed
# because CLAUDE_PLUGIN_ROOT is a Claude Code variable: Cursor exports
# CLAUDE_PROJECT_DIR instead and Codex exports neither, so every
# "${CLAUDE_PLUGIN_ROOT}/scripts/*.py" lookup below resolved to "/scripts/*.py"
# there, missed, and fell through to a silent no-op. Same class as the
# hardcoded cache path removed from the runtime manifests in this release: an
# artifact asserting a location it cannot know, failing open when wrong.
if [ -z "${CLAUDE_PLUGIN_ROOT:-}" ]; then
  _mycelium_self="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." 2>/dev/null && pwd || true)"
  if [ -n "$_mycelium_self" ] && [ -d "$_mycelium_self/scripts" ]; then
    CLAUDE_PLUGIN_ROOT="$_mycelium_self"
    export CLAUDE_PLUGIN_ROOT
  fi
fi

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-.}"
# The Python this hook needs is in scripts/hook_parts.py (v0.339.6), one named part per step:
# `python3 "$_HP" <part> [arguments]`. Add Python there, not here; session-start.sh says why.
# `_HP` is scripts/part.py (v0.339.8), which imports that file and runs the part.
_HP="${_MYCELIUM_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." 2>/dev/null && pwd)}/scripts/part.py"
CANVAS_DIR="$PROJECT_DIR/.claude/canvas"
ACTIVE_FILE="$PROJECT_DIR/.claude/diamonds/active.yml"
WARNINGS=""

# ============================================================
# CHECK 1: Canvas population for delivery diamonds
# ============================================================
# Check if we have active L4 delivery diamonds
if [ -f "$ACTIVE_FILE" ]; then
  # An open L4 building or delivering, read from the YAML (v0.289.0). Until then this matched the
  # substrings "L4" and "deliver" anywhere in the file, so a note mentioning them fired it and an
  # L4 written as scale: 'L4' beside phase text elsewhere could be missed. Without PyYAML it falls
  # back to the old substring test, which errs toward the warning.
  HAS_L4=$(python3 "$_HP" has-l4 "$ACTIVE_FILE" 2>/dev/null || echo "no")

  if [ "$HAS_L4" = "yes" ]; then
    # Check required canvas files for delivery
    # threat-model.yml should be populated if handling user data
    if [ -f "$CANVAS_DIR/threat-model.yml" ]; then
      COMPONENTS_EMPTY=$(grep -c "^components: \[\]" "$CANVAS_DIR/threat-model.yml" 2>/dev/null || echo "0")
      if [ "$COMPONENTS_EMPTY" -gt 0 ]; then
        WARNINGS="${WARNINGS}GUARDRAIL G-S2: threat-model.yml has no components assessed. If this solution handles user data, run /threat-model before completing delivery.@@W@@"
      fi
    fi

    # services.yml should be assessed for user-facing work
    if [ -f "$CANVAS_DIR/services.yml" ]; then
      NOT_ASSESSED=$(grep -c "not-assessed" "$CANVAS_DIR/services.yml" 2>/dev/null || echo "0")
      TOTAL_PRINCIPLES=15
      if [ "$NOT_ASSESSED" -ge "$TOTAL_PRINCIPLES" ]; then
        WARNINGS="${WARNINGS}GUARDRAIL G-V2: Downe's 15 service principles have not been assessed. Run /service-check for user-facing work.@@W@@"
      fi
    fi
  fi
fi

# ============================================================
# CHECK 2: Corrections count summary
# ============================================================
# The same pattern preflight.sh and session-start.sh count with, which must stay equivalent to
# ENTRY_RE in scripts/_corrections_lib.py (tests/python/test_correction_count_agreement.py
# reads this file for it). This hook counted `### ` headings only, so an entry written as
# `## <date>` or as a dated bullet did not move the count.
CORRECTIONS_COUNT=0
if [ -f "$PROJECT_DIR/.claude/memory/corrections.md" ]; then
  # grep -c prints the count and exits 1 on no match, so `|| true`, never `|| echo 0`.
  CORRECTIONS_COUNT=$(grep -cE '^#{2,4}[[:space:]]+[0-9]{4}-[0-9]{2}-[0-9]{2}|^-[[:space:]]+\*\*[^*]*\([0-9]{4}-[0-9]{2}-[0-9]{2}[a-z]?[,)][^*]*\*\*' "$PROJECT_DIR/.claude/memory/corrections.md" 2>/dev/null || true)
  CORRECTIONS_COUNT=${CORRECTIONS_COUNT//[^0-9]/}
  CORRECTIONS_COUNT=${CORRECTIONS_COUNT:-0}
fi

# ============================================================
# CHECK 3: Decision log check
# ============================================================
# Count ### headings OUTSIDE code blocks (same template-scaffolding concern)
DECISIONS_COUNT=0
if [ -f "$PROJECT_DIR/.claude/harness/decision-log.md" ]; then
  DECISIONS_COUNT=$(awk '
    /^```/ { in_code = !in_code; next }
    !in_code && /^### / { count++ }
    END { print count+0 }
  ' "$PROJECT_DIR/.claude/harness/decision-log.md" 2>/dev/null || echo "0")
fi

# ============================================================
# CHECK 4: Overdue feedback loops (Loop 3 cadence from feedback-loops.md)
# ============================================================
if [ -f "$CANVAS_DIR/bvssh-health.yml" ]; then
  BVSSH_OVERDUE=$(python3 "$_HP" overdue last_assessed never "$CANVAS_DIR/bvssh-health.yml" 2>/dev/null || echo "unknown")

  if [ "$BVSSH_OVERDUE" = "overdue" ] || [ "$BVSSH_OVERDUE" = "never" ]; then
    WARNINGS="${WARNINGS}FEEDBACK LOOP: BVSSH health check overdue (monthly cadence). Run /bvssh-check.@@W@@"
  fi
fi

# Delivery metrics check -- routes to product-type-appropriate canvas (v0.11.0)
METRICS_CANVAS_STOP=""
mycelium_metrics_canvas "$PROJECT_DIR"
METRICS_CANVAS_STOP="$_MYCELIUM_METRICS_CANVAS"

if [ -f "$METRICS_CANVAS_STOP" ]; then
  METRICS_OVERDUE=$(python3 "$_HP" overdue last_measured ok "$METRICS_CANVAS_STOP" 2>/dev/null || echo "unknown")

  if [ "$METRICS_OVERDUE" = "overdue" ]; then
    WARNINGS="${WARNINGS}FEEDBACK LOOP: Delivery metrics overdue (monthly cadence). Review delivery health.@@W@@"
  fi
fi

# ============================================================
# CHECK 5: Direct diamond state edits (observability from diamond-state-audit.sh)
# ============================================================
# Count entries in the audit log: every row it still holds, NOT only this session's (until 0.322.3
# the message said "this session" for that count; blind read round 2). If > 0, surface a reminder
# that /diamond-progress is the idiomatic path for diamond state transitions.
DIAMOND_DIRECT_EDITS=0
AUDIT_LOG="$PROJECT_DIR/.claude/state/diamond-state-audit.jsonl"
if [ -f "$AUDIT_LOG" ]; then
  DIAMOND_DIRECT_EDITS=$(wc -l < "$AUDIT_LOG" 2>/dev/null | tr -d ' ' || echo 0)
fi

if [ "$DIAMOND_DIRECT_EDITS" -gt 0 ]; then
  WARNINGS="${WARNINGS}OBSERVABILITY: ${DIAMOND_DIRECT_EDITS} direct diamond state edit(s) in the audit log (outside /diamond-progress; the log keeps 90 days by default, so this is not only this session). Verify these were intentional -- /diamond-progress is the idiomatic path for gate evaluation and recording decisions. See .claude/state/diamond-state-audit.jsonl for details.@@W@@"
fi

# ============================================================
# Build output
# ============================================================
# CHECK 8: Unreconciled reflexions — the learning loop's denominator
# ============================================================
# corrections.md was the numerator with nothing to divide by: an ignored
# reflexion looked exactly like one that never fired. reflexion-gate.sh now
# records each firing, and a reflexion is answered by a DECISION — either a
# corrections entry or an explicit dismissal with a reason. Silence is not a
# decision.
#
# Reports, never blocks. Learning debt should accumulate visibly (and resurface
# at SessionStart) rather than gate a session end.
RECONCILE="${CLAUDE_PLUGIN_ROOT}/scripts/reconcile_reflexions.py"
if [ -f "$RECONCILE" ]; then
  # A report that cannot be read is said, not counted as 0 (v0.339.6; session-start.sh, _digest).
  if ! OUTSTANDING=$(python3 "$RECONCILE" --project-dir "$PROJECT_DIR" --json 2>/dev/null \
    | python3 "$_HP" outstanding 2>/dev/null); then
    OUTSTANDING=0
    WARNINGS="${WARNINGS}OBSERVABILITY: reconcile_reflexions.py printed no report that could be read, so whether a reflexion went unanswered this session is not known. To see the error: python3 \"$RECONCILE\" --project-dir . --json@@W@@"
  fi
  if [ "${OUTSTANDING:-0}" -gt 0 ]; then
    WARNINGS="${WARNINGS}${OUTSTANDING} reflexion(s) fired this session and produced no recorded decision. Each needs a corrections.md entry OR 'reconcile_reflexions.py --dismiss \"why this was not a learning\"'. Run the script to see which commands.@@W@@"
  fi
fi

# ============================================================
# CHECK 9: the class no hook can see — asked in prose, deliberately
# ============================================================
# CHECK 8 only sees failures that FIRED the reflexion hook. The costlier class
# leaves no failure at all: a command that printed a confident wrong answer, or
# a fix applied inline while building and explained only in a code comment. Two
# of the three unlogged learnings that motivated this check were of that shape.
# No mechanical signal for it was found, so this asks — and is labelled a
# stopgap rather than dressed up as a mechanism.
if [ "$CORRECTIONS_COUNT" -gt 0 ] || [ -n "$WARNINGS" ]; then
  WARNINGS="${WARNINGS}Before ending: did you fix anything in-flight without recording it — a wrong answer you quietly re-ran, or a bug you fixed and explained only in a code comment? A code comment is read by whoever opens that file; corrections.md is read at every session start. |@@W@@"
fi

# SAID ONCE PER CHANGE (v0.250.1). Stop fires after EVERY response, so the human line below was
# repeated on every turn once anything had been logged: identical repetition, the pattern that stops
# being read after the second showing (Anderson et al., CHI 2015). E2E run 20 relayed it to the human
# three turns running. The count is now said when it has changed since it was last said.
# ONCE PER SITTING (v0.252.0). "When a count changes" still fired 46 times in 78 turns of E2E run
# 21, because an agent logs a decision on most turns, and the line asks for nothing: it is status,
# not an action (Google SRE: every page actionable). Now once per session per day, and again only
# when the CORRECTIONS count changes, which is rarer and is the one a human should hear about.
COUNTS_SEEN="$PROJECT_DIR/.claude/state/stop-check-counts-shown"
SAY_COUNTS=0
_SC_SID=""
[ -t 0 ] || _SC_SID="$(python3 "$_HP" payload-field session_id 2>/dev/null)"
_COUNTS_NOW="${_SC_SID}|$(date -u +%Y-%m-%d)|${CORRECTIONS_COUNT}"
if [ "$(cat "$COUNTS_SEEN" 2>/dev/null)" != "$_COUNTS_NOW" ]; then
  SAY_COUNTS=1
  { mkdir -p "$(dirname "$COUNTS_SEEN")" && printf '%s\n' "$_COUNTS_NOW" > "$COUNTS_SEEN"; } 2>/dev/null || true
fi

# ============================================================
if [ -n "$WARNINGS" ]; then
  python3 "$_HP" emit-stop "$WARNINGS" "$CORRECTIONS_COUNT" "$DECISIONS_COUNT" "$SAY_COUNTS"
elif { [ "$CORRECTIONS_COUNT" -gt 0 ] || [ "$DECISIONS_COUNT" -gt 0 ]; } && [ "$SAY_COUNTS" = 1 ]; then
  # Surface counts only when something was actually logged this session.
  # Silence is the correct output when nothing happened — emitting
  # "Session ended. 0 corrections, 0 decisions logged." on every turn
  # reads as visual noise / error to first-run users (per opp-003).
  # Serialised, not interpolated: Claude Code 2.1.248 reports brace-led stdout
  # that is not valid JSON as a hook error instead of showing it as text.
  python3 "$_HP" emit-counts "$CORRECTIONS_COUNT" "$DECISIONS_COUNT"
fi

exit 0
