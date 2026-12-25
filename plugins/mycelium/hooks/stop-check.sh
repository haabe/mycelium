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
  HAS_L4=$(python3 -c "
import sys
path = sys.argv[1]
try:
    import yaml
except ImportError:
    content = open(path).read()
    print('yes' if 'L4' in content and ('deliver' in content.lower() or 'develop' in content.lower()) else 'no')
    sys.exit(0)
doc = yaml.load(open(path), Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)) or {}
live = [d for d in (doc.get('active_diamonds') or []) if isinstance(d, dict)]
import os
# Beside this hook, never a relative folder: with CLAUDE_PLUGIN_ROOT unset the old line put
# the scripts folder in the PROJECT on the path and imported scale_locks from it (v0.322.4). No
# backticks in this comment: it sits in a double-quoted shell string, where the shell ran the
# two words as commands at every session start and turn end until 0.339.4.
sys.path.insert(0, os.path.join(os.environ.get('_MYCELIUM_ROOT') or '/nonexistent', 'scripts'))
try:
    from scale_locks import phase_of  # where a diamond is, from its decisions (v0.305.0)
except ImportError:
    phase_of = lambda d: str(d.get('phase'))  # noqa: E731
has_l4 = any(str(d.get('scale')) == 'L4' and phase_of(d) in ('develop', 'deliver')
             and str(d.get('state') or '') not in ('archived', 'parked', 'killed') for d in live)
print('yes' if has_l4 else 'no')
" "$ACTIVE_FILE" 2>/dev/null || echo "no")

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
  BVSSH_OVERDUE=$(python3 -c "
import yaml, sys
from datetime import datetime, timezone
try:
  with open(sys.argv[1]) as f:
    data = yaml.load(f, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)) or {}
  last = data.get('last_assessed')
  if not last or last in ('null', 'None', None):
    print('never')
  else:
    d = datetime.fromisoformat(str(last).replace('Z','+00:00'))
    days = (datetime.now(timezone.utc) - d).days
    print('overdue' if days > 30 else 'ok')
except Exception: print('unknown')
" "$CANVAS_DIR/bvssh-health.yml" 2>/dev/null || echo "unknown")

  if [ "$BVSSH_OVERDUE" = "overdue" ] || [ "$BVSSH_OVERDUE" = "never" ]; then
    WARNINGS="${WARNINGS}FEEDBACK LOOP: BVSSH health check overdue (monthly cadence). Run /bvssh-check.@@W@@"
  fi
fi

# Delivery metrics check -- routes to product-type-appropriate canvas (v0.11.0)
METRICS_CANVAS_STOP=""
PRODUCT_TYPE_STOP=$(python3 -c "
import yaml, sys
try:
  with open(sys.argv[1]) as f:
    data = yaml.load(f, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)) or {}
  pt = None
  for d in (data.get('active_diamonds') or []):
    if d.get('product_type'):
      pt = d['product_type']
      break
  print(pt or data.get('product_type') or 'software')
except Exception: print('software')
" "$PROJECT_DIR/.claude/diamonds/active.yml" 2>/dev/null || echo "software")

case "$PRODUCT_TYPE_STOP" in
  content_course|content_publication|content_media) METRICS_CANVAS_STOP="$CANVAS_DIR/content-metrics.yml" ;;
  ai_tool) METRICS_CANVAS_STOP="$CANVAS_DIR/ai-tool-metrics.yml" ;;
  service_offering) METRICS_CANVAS_STOP="$CANVAS_DIR/service-metrics.yml" ;;
  *) METRICS_CANVAS_STOP="$CANVAS_DIR/dora-metrics.yml" ;;
esac

if [ -f "$METRICS_CANVAS_STOP" ]; then
  METRICS_OVERDUE=$(python3 -c "
import yaml, sys
from datetime import datetime, timezone
try:
  with open(sys.argv[1]) as f:
    data = yaml.load(f, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)) or {}
  last = data.get('last_measured')
  if not last or last in ('null', 'None', None):
    print('ok')  # Don't nag if never measured -- SessionStart handles that
  else:
    d = datetime.fromisoformat(str(last).replace('Z','+00:00'))
    days = (datetime.now(timezone.utc) - d).days
    print('overdue' if days > 30 else 'ok')
except Exception: print('unknown')
" "$METRICS_CANVAS_STOP" 2>/dev/null || echo "unknown")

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
  OUTSTANDING=$(python3 "$RECONCILE" --project-dir "$PROJECT_DIR" --json 2>/dev/null \
    | python3 -c "import json,sys;print(json.load(sys.stdin).get('outstanding',0))" 2>/dev/null || echo 0)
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
[ -t 0 ] || _SC_SID="$(python3 -c 'import json,sys
try:
    print(json.load(sys.stdin).get("session_id") or "")
except Exception:
    print("")' 2>/dev/null)"
_COUNTS_NOW="${_SC_SID}|$(date -u +%Y-%m-%d)|${CORRECTIONS_COUNT}"
if [ "$(cat "$COUNTS_SEEN" 2>/dev/null)" != "$_COUNTS_NOW" ]; then
  SAY_COUNTS=1
  { mkdir -p "$(dirname "$COUNTS_SEEN")" && printf '%s\n' "$_COUNTS_NOW" > "$COUNTS_SEEN"; } 2>/dev/null || true
fi

# ============================================================
if [ -n "$WARNINGS" ]; then
  python3 -c "
import json, sys

# GROUPED, NOT CONCATENATED (2026-09-01). This is the LAST thing a session says, and it was a
# single run-on string: measured at 1272 characters and five findings on a real project, with two
# chronic large-number warnings drowning the two actionable ones. Three laws apply and all three
# are surface-independent, so they hold here exactly as they would in a GUI:
#   Miller  — chunk into named groups of a few, so the reader can hold the list while deciding.
#   Serial position — first and last are what survive; put the actionable first, the standing
#             question last.
#   Peak-end — a session is remembered by its worst moment and its LAST message. Ending on an
#             undifferentiated wall with no next action is what gets remembered.
# See auto-memory reference-laws-of-ux. NOTHING IS DROPPED: every warning still appears, and the
# count is stated so a shorter message is never mistaken for fewer findings.

warnings = [w.strip() for w in sys.argv[1].split('@@W@@') if w.strip()]
corrections, decisions = sys.argv[2], sys.argv[3]

def group_of(w):
    if w.startswith('GUARDRAIL'):
        return 'GUARDRAIL'
    if w.startswith('FEEDBACK LOOP'):
        return 'FEEDBACK LOOP'
    if w.startswith('OBSERVABILITY'):
        return 'OBSERVABILITY'
    if 'reflexion' in w[:40]:
        return 'UNRECORDED'
    return 'BEFORE YOU STOP'

# Session-specific findings before standing conditions: they are actionable now and they expire.
# 'BEFORE YOU STOP' is the standing in-flight question, not a finding, so it goes last.
ORDER = ['UNRECORDED', 'OBSERVABILITY', 'GUARDRAIL', 'FEEDBACK LOOP', 'BEFORE YOU STOP']
grouped = {}
for w in warnings:
    grouped.setdefault(group_of(w), []).append(w)

def strip_prefix(key, w):
    # The group name is now the label, so repeating it in the body is pure interface-load.
    # 'GUARDRAIL G-S2' keeps its code — that identifies WHICH guardrail and is problem-load.
    if key == 'GUARDRAIL' and w.startswith('GUARDRAIL '):
        return w[len('GUARDRAIL '):]
    for lead in (key + ': ', key + ':'):
        if w.startswith(lead):
            return w[len(lead):]
    return w

findings = sum(len(v) for k, v in grouped.items() if k != 'BEFORE YOU STOP')
names = [k for k in ORDER if k in grouped and k != 'BEFORE YOU STOP']
lines = ['MYCELIUM SESSION CLOSE — %d finding(s) in %d group(s).' % (findings, len(names))]
for key in ORDER:
    items = grouped.get(key, [])
    for i, w in enumerate(items):
        head = '%s (%d):' % (key, len(items)) if i == 0 else '·'.rjust(len(key) + 1)
        body = strip_prefix(key, w).rstrip().rstrip('|').rstrip()
        lines.append('  %s %s' % (head, body))
# 'in the plugin' is LOAD-BEARING and locked by tests/bash/test_stop_check.sh since v0.49.10:
# a bare .claude/engine/ path is dead in plugin form. Do not shorten this phrase.
lines.append('Address these or record why they do not apply for this project type '
             '(check engine/canvas-guidance.yml in the plugin).')
output = {'additionalContext': chr(10).join(lines)}
if sys.argv[4] == '1':
    output['systemMessage'] = f'Session: {corrections} corrections, {decisions} decisions logged.'
print(json.dumps(output))
" "$WARNINGS" "$CORRECTIONS_COUNT" "$DECISIONS_COUNT" "$SAY_COUNTS"
elif { [ "$CORRECTIONS_COUNT" -gt 0 ] || [ "$DECISIONS_COUNT" -gt 0 ]; } && [ "$SAY_COUNTS" = 1 ]; then
  # Surface counts only when something was actually logged this session.
  # Silence is the correct output when nothing happened — emitting
  # "Session ended. 0 corrections, 0 decisions logged." on every turn
  # reads as visual noise / error to first-run users (per opp-003).
  # Serialised, not interpolated: Claude Code 2.1.248 reports brace-led stdout
  # that is not valid JSON as a hook error instead of showing it as text.
  python3 -c "
import json, sys
print(json.dumps({'systemMessage': 'Session: %s corrections, %s decisions logged.' % (sys.argv[1].strip(), sys.argv[2].strip())}))
" "$CORRECTIONS_COUNT" "$DECISIONS_COUNT"
fi

exit 0
