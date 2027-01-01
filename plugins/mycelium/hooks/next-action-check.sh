#!/bin/bash
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_prelude.sh" 2>/dev/null || true  # no-op outside a Mycelium project; state ignore file (v0.318.0)
# Mycelium Stop check: a framework turn ends on one next action (Downe P10).
#
# WHY THIS EXISTS. A cohort tester named the stall moment on 2026-05-31: "the
# framework goes quiet and you're not sure what to run next." v0.31.1 fixed one
# such moment (the post-build nudge). This is the general case, and it has
# teeth because a warning here would be the advisory tier the framework already
# measures as skipped, including by the agent that wrote it.
#
# WHAT IT DOES. On Stop, if a Mycelium skill ran in this turn and the agent's
# last message carries no line beginning "Next:", it returns
# {"decision":"block","reason":...} so the agent finishes the turn with exactly
# one next action. It says nothing on turns where no framework skill ran: an
# ordinary answer is not a framework state and needs no "Next:" line.
#
# THE NEXT LINE CITES ITS TRIGGER (0.311.0). Contract rule 4 asks for the trigger
# of a non-trivial move as "(per: <source>)". As prose it appeared in 3 of 12
# sessions on the dogfood project, twice measured (xai-check 2026-09-14 and
# 2026-10-03). The Next: line is the turn's one recommended move, so the hook now
# also blocks a Next: line with no "(per ...)" on it, once, like the missing line.
#
# LIMITS, stated rather than implied. (1) Scope is SKILL runs: a tool_use named
# "Skill" whose skill starts with "mycelium:", or (since 0.311.0) a slash command
# the person typed, "<command-name>/mycelium:...". Meta entries in the transcript
# (a command's skill body, injected reminders) do not start a new turn. Gate blocks (PreToolUse denies) are not detected in this version; their own
# reason strings are the surface for a next action and are a separate change.
# (2) Fail-open on any read failure: no transcript, unparseable JSON, a runtime
# that does not pass transcript_path (Cursor, Codex). A fail-open check is a
# known class in this framework; it is chosen here because a Stop hook that
# blocked on its own errors would trap the session, and the validator (Check
# 55) verifies the wiring rather than the runtime. (3) stop_hook_active is
# honoured: when this hook has already blocked once in the turn, it exits 0,
# so a message that still lacks the line after one correction is let through
# rather than looped.
#
# A QUESTION IS A NEXT ACTION (0.339.13). A turn whose last line is a question to the person is
# let through without a Next: line: the person has something to answer, so it is not a dead end.
# Until then the interview, which ends each of its first turns on one question, was blocked at
# every one of them, and the line the agent added could only repeat the question.
#
# PERSON OVERRIDE. MYCELIUM_NEXT_ACTION_CHECK=off disables it. The contract is
# "unskippable by the agent, deliberately overridable by the person"; an
# environment variable is the person's lever, not the agent's.

if [ "${MYCELIUM_NEXT_ACTION_CHECK:-on}" = "off" ]; then
  exit 0
fi

INPUT=$(cat)
[ -n "$INPUT" ] || exit 0

# The check itself is scripts/tool_hook_parts.py, part next-action-check (0.339.8). It reads the
# input on stdin; until then the input was an argument and the code a here-document.
printf '%s' "$INPUT" | python3 "$(dirname "${BASH_SOURCE[0]}")/../scripts/part.py" next-action-check
exit 0
