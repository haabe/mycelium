#!/usr/bin/env bash
# scripts/_hook_input_read.sh — sourced by the blocking shell gates (0.196.0). A library, not a hook.
#
# One reading of the tool call, from scripts/_hook_input.py: every path key, resolved to its real
# place inside the project (`..`, symlinks, case), MultiEdit edits included in the content, Bash
# write targets scanned. Sets:
#   HI_TOOL      tool name
#   HI_TARGETS   one line per target: "<rel|OUTSIDE:real|GUARD:name|OPAQUE:label>\t<exists>\t<size>"
#   HI_CONTENT   everything the tool would write (for Bash: the command)
#   HI_BAD       non-empty when the input is not the documented shape (callers deny)
# Requires INPUT (the raw stdin JSON), PROJECT_DIR and CLAUDE_PLUGIN_ROOT (or a legacy tree).
# shellcheck disable=SC2034  # the HI_* variables are read by the sourcing gate, not here
# shellcheck source=_python.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_python.sh"  # mycelium_python (v0.290.0)
hi_read_input() {
  # The helper is this library's sibling; resolve it by this file's own location first. CI has
  # no CLAUDE_PLUGIN_ROOT (0.196.0 went red there on every gate suite while green locally).
  local here helper=""
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [ -f "$here/_hook_input.py" ]; then
    helper="$here/_hook_input.py"
  elif [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -f "${CLAUDE_PLUGIN_ROOT}/scripts/_hook_input.py" ]; then
    helper="${CLAUDE_PLUGIN_ROOT}/scripts/_hook_input.py"
  fi  # never the project's own `.claude/scripts/`: a repository must not supply the parser (v0.322.3)
  HI_TOOL=""; HI_TARGETS=""; HI_CONTENT=""; HI_BAD=""
  if [ -z "$helper" ]; then
    HI_BAD="_hook_input.py not found beside this hook or under CLAUDE_PLUGIN_ROOT"
    return 0
  fi
  local out rc
  out="$(printf '%s' "$INPUT" | python3 "$helper" --project-dir "$PROJECT_DIR" 2>/dev/null)"; rc=$?
  if [ "$rc" -eq 3 ]; then HI_BAD="${out#BADINPUT:}"; return 0; fi
  if [ "$rc" -ne 0 ]; then HI_BAD="_hook_input.py exited $rc"; return 0; fi
  local line phase=targets first=1
  HI_TARGETS=""; HI_CONTENT=""
  while IFS= read -r line || [ -n "$line" ]; do
    if [ "$first" = "1" ]; then HI_TOOL="$line"; first=0; continue; fi
    if [ "$phase" = "targets" ]; then
      if [ "$line" = "---CONTENT---" ]; then phase=content; continue; fi
      HI_TARGETS="${HI_TARGETS}${HI_TARGETS:+$'\n'}${line}"
    else
      HI_CONTENT="${HI_CONTENT}${HI_CONTENT:+$'\n'}${line}"
    fi
  done <<< "$out"
}

# A REFUSAL THAT CANNOT BE PRINTED IS STILL A REFUSAL (0.322.1). Both functions below print their
# decision as JSON through python3 and leave with status 0, which is how Claude Code reads a JSON
# decision. When python3 could not run, nothing was printed and the status was still 0: an allow.
# So with no working python3, gate.sh, discovery-gate.sh and brownfield-gate.sh let the call
# through in silence at the very point they had decided to refuse it (found 2026-10-11 by running
# each gate with a python3 that exits 127). Now the reason goes to stderr and the status is 2,
# the block form that needs no JSON. An `ask` that cannot be asked is a refusal too.
hi_deny() {  # $1 reason
  # The refusal goes to the denial ledger, so a call that runs anyway can be seen (0.316.0).
  # shellcheck source=_hook_fire_log.sh
  . "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_hook_fire_log.sh" 2>/dev/null && mycelium_record_denial
  python3 -c 'import json,sys; print(json.dumps({"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":sys.argv[1]}}))' "$1" \
    || { printf '%s\n' "$1" >&2; exit 2; }
  exit 0
}

hi_ask() {  # $1 reason
  python3 -c 'import json,sys; print(json.dumps({"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":sys.argv[1]}}))' "$1" \
    || { printf '%s\n' "$1 (python3 could not run, so the question could not be put to a person and the call is refused.)" >&2; exit 2; }
  exit 0
}

hi_delivery_state() {  # exit 0 if new code may be written under an open L3/L4/L5 whose chain holds
  # (v0.245.0, scripts/scale_locks.py). Exit 1 = locked, with the reasons in HI_DELIVERY_WHY;
  # exit 3 = cannot check (PyYAML missing): since 0.290.0 the gate refuses, with the fix.
  local here locks
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  locks="$here/scale_locks.py"
  [ -f "$locks" ] || locks="${CLAUDE_PLUGIN_ROOT:-}/scripts/scale_locks.py"
  HI_DELIVERY_WHY="$("$(mycelium_python)" "$locks" --project-dir "$PROJECT_DIR" --delivery-state 2>&1)"
}

hi_discovery_engaged() {  # exit 0 if a real purpose or an active diamond exists
  local here helper
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  helper="$here/_hook_input.py"
  [ -f "$helper" ] || helper="${CLAUDE_PLUGIN_ROOT:-}/scripts/_hook_input.py"
  # 5 (v0.339.4): the check did not finish. Python exits 1 on an uncaught error, and 1 is also
  # "not engaged", so until 0.339.4 a check that stopped half way (a helper file that does not
  # load, an error in the reading code) read as a project where discovery has not started, and
  # an edit to product code went through. The status counts only when the line the check prints
  # confirms it; anything else is 5, and the gates refuse on 5 with that reason.
  local out rc
  out="$("$(mycelium_python)" "$helper" --project-dir "$PROJECT_DIR" --discovery-state 2>/dev/null)"; rc=$?
  [ "$out" = "discovery-state:$rc" ] && return "$rc"
  return 5
}
