#!/usr/bin/env bash
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_prelude.sh" 2>/dev/null || true  # no-op outside a Mycelium project; state ignore file (v0.318.0)
# Mycelium framework-guard hook (PreToolUse on Write|Edit|MultiEdit)
#
# Blocks edits to FRAMEWORK-classified files in projects that are dogfood
# instances of an upstream Mycelium framework repo. Activated by the
# presence of .claude/state/upstream.json declaring the upstream repo.
#
# WHY THIS EXISTS:
# Recurring failure (≥3 incidents documented in mycelium-roadmap
# corrections.md as of 2026-05-03): agent edits framework files directly
# in the dogfood project instead of porting upstream first via the
# two-repo discipline (mycelium → push → upgrade.sh in dogfood). Recovery
# from the wrong-repo edits is multi-step (stash → patch → extract →
# upstream commit → upgrade), wasting conversation budget on a failure
# that's preventable with one upfront classification check at edit time.
# Single-loop behavioral discipline has not held; this hook is the
# double-loop harness fix per Lopopolo ("every interaction is a failure
# of the harness to provide enough context").
#
# DESIGN:
# - Fast no-op path when .claude/state/upstream.json is absent (most
#   Mycelium-using projects don't have a separate upstream — they ARE
#   the project).
# - Activates only when upstream.json exists and active=true.
# - Classifies the target file against .claude/manifest.yml framework lists.
# - If the file is framework: deny with a clear message naming the upstream
#   repo and the bypass instruction.
# - Helper script does the YAML parsing in Python stdlib (no PyYAML).
# - Fail-open on input parse errors; fail-closed on missing helper.
#
# Exit/output convention (modern Claude Code):
# - exit 0 silent → allow
# - exit 0 + JSON hookSpecificOutput.permissionDecision="deny" → block with UI message

set -euo pipefail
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


PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
STATE_FILE="$PROJECT_DIR/.claude/state/upstream.json"

# Fast path: no state file → not a dogfood instance → allow everything
[ ! -f "$STATE_FILE" ] && exit 0

# Helper resolution — prefer plugin path (post-0.20.x), fall back to legacy.
# F6 fix (2026-05-09 team-topologies dogfood): plugin migration removed the
# legacy helper from git but the hook still hardcoded the legacy path,
# producing a hard deadlock for anyone pulling main without a local copy.
HELPER=""
if [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -f "${CLAUDE_PLUGIN_ROOT}/scripts/framework_guard.py" ]; then
  HELPER="${CLAUDE_PLUGIN_ROOT}/scripts/framework_guard.py"
elif [ -f "$_MYCELIUM_ROOT/scripts/framework_guard.py" ]; then
  HELPER="$_MYCELIUM_ROOT/scripts/framework_guard.py"
fi

# Read input JSON from stdin
INPUT=$(cat)
# The verdict below is captured so a refusal reaches the denial ledger (0.316.0), then passed
# through unchanged: same stdout, same exit status.
# shellcheck source=/dev/null
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_fire_log.sh" 2>/dev/null || {
  mycelium_note_refusal() { :; }; mycelium_record_denial() { :; }; }

# Delegate to Python stdlib helper
# A here-string, not a pipe (0.322.1). The helper answers `"active": false` (the guard switched
# off on purpose) and a broken state file before it reads the tool call. Under
# `set -eo pipefail` a `printf | python3` pipe then died on any call larger than the pipe holds
# (printf: Broken pipe), and the hook left with printf's status, not the helper's 0. With
# `"onFailure": "block"` in hooks.json that status would refuse every large write in a project
# that had switched this guard off.
if [ -n "$HELPER" ]; then
  OUT=$(python3 "$HELPER" "$STATE_FILE" "$PROJECT_DIR" <<<"$INPUT"); RC=$?
  mycelium_note_refusal "$OUT" "$RC"
  [ -n "$OUT" ] && printf '%s\n' "$OUT"
  exit $RC
fi

# Helper missing in BOTH plugin and legacy paths → fail-closed.
mycelium_record_denial 2>/dev/null || true
# Updated bypass instruction names both paths so the user can diagnose.
# Plain shell, no Python (0.339.8): this branch runs when the scripts folder is missing or
# incomplete, so a refusal that needed a script from that folder could be missing with it.
_FG_ROOT=${CLAUDE_PLUGIN_ROOT-<CLAUDE_PLUGIN_ROOT not set>}
_FG_ROOT=${_FG_ROOT//[[:cntrl:]]/}  # a line break or tab in the path would make the JSON unreadable
_FG_ROOT=${_FG_ROOT//\\/\\\\}
_FG_ROOT=${_FG_ROOT//\"/\\\"}
printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "Mycelium framework-guard: framework_guard.py not found at %s/scripts/framework_guard.py NOR at .claude/scripts/framework_guard.py. Reinstall the plugin (/plugin update mycelium) OR delete .claude/state/upstream.json to disable framework-edit enforcement."}}\n' "$_FG_ROOT"
exit 0
