#!/usr/bin/env python3
"""Entry locks between diamond scales: what a parent must have established before a child opens.

WHY THIS EXISTS (v0.245.0). The founder's model, restated 2026-09-24 when it was found missing:
*"all scales have a natural lock per se. It might be unwise to build a strategy unless you have a
purpose. It would be unwise to start looking into opportunities without knowing who to reach doing
what (L0+L1). And so on. There's a dependency tree."* `engine/diamond-rules.md` has said "L0 spawns
L1 when purpose is defined, L1 spawns L2 when landscape is mapped, L2 spawns L3 when opportunities
have sufficient evidence" since the plugin migration, and nothing read it. Then 0.217.0, 0.242.5 and
0.243.0 opened every door regardless of the parent, which turned a ruling about SPEED ("a child may
progress faster than its parent") into a ruling about ENTRY. With every scale open at once, nothing
stopped a user building the wrong thing straight away; an end-to-end dogfood run shipped a release
over 31 commits under an L0 in discover.

TWO QUESTIONS, NEVER ANSWERED WITH EACH OTHER:
  ENTRY: what must exist above a child before it opens (`entry=True`: the hook and --can-open).
  SPEED: once open, a diamond moves on its own gates, may be ahead of its parent and may revise it.
  So an opportunity closing AFTER its L3 opened (the normal state once shipped) re-locks nothing:
  the open-opportunity check is an entry check only. What stays true of an open cycle is that its
  chain still EXISTS: a purpose, an outcome, a target with evidence (`entry=False`: --check and the
  delivery gate's question, "may this cycle carry new code").

THE LOCKS. They read the parent's ARTEFACT at L1-L3 and a confidence band only at L4 and L5, because
that is where the sources put numbers: the ordering is top-down in every source read (Wardley p12,
Cagan Empowered p113-118, Torres CDH p27, Gilad Evidence-Guided p43), none of them locks the upper
levels on a score (Torres p35 and p101, Wardley p32: the levels are worked together and revise each
other), and Gilad's only thresholds are on ideas (launch at medium confidence or above, ICE Done
Right p14; medium-high before delivery for most ideas, Evidence-Guided p158-159). His early
adopters, alpha and beta are tests that come before that delivery: in Mycelium they are the L3's
learning delivery (v0.257.0).

  L1  a live L0 and a stated purpose: purpose.yml `why` (three words or more) and `who`.
  L2  the L1 lock, plus a strategy (v0.247.0: a live L1 diamond on its decision, a North Star in
      north-star.yml, the landscape in landscape.yml) and a desired outcome derived from it:
      opportunities.yml `desired_outcome.metric` naming the North Star (Torres p27, p44-47).
  L3  the L2 lock, plus a chosen target opportunity with evidence behind it: the diamond's
      `object_ref` (or its L2 parent's) resolves to an opportunity with an evidence type above
      speculation AND a source it came from; at entry it must also be open, and name its root when
      the tree has more than one (Torres p101-107, Gilad Testing Product Ideas p9).
  L4  the L3 lock on the L3 it delivers (its `parent`, or the L3 with the same `object_ref`; never a
      killed or archived one), plus that L3's evidence at data-supported or better: the best of its
      own `evidence_type` and the evidence on the solution it builds (v0.253.0), which the L3's
      learning delivery produces (v0.257.0), and no riskiest assumption recorded as failed. An L3
      moving from Define to Develop must name the lightest test of its riskiest assumption
      (v0.253.0).
  L5  the L4 lock on its parent L4, that L4 shipped, and launch data (`launch_data`: usage, feedback
      or metric movement, on the L4 or the L5; Gilad Evidence-Guided p123).

WHAT THE LOCKS CANNOT DO. They check that the parent's artefact EXISTS, not that it is true: an
evidence type and a source are agent-writable fields. Requiring a named source makes an invented one
visible in review, and the E2E dogfood harness measures whether a builder invents them. Truth stays
with the evidence gates and the human.

OVERRIDE. One line per diamond in `.claude/state/scale-lock-ack`: `<id> <scale> <YYYY-MM-DD> <the
user's own words>`. Only a line in that shape counts, and only for that id AT that scale. The file
is guarded state (`_hook_input.GUARD_STATE_REL`): the agent writing it gets an ASK where a person
is asked, and a refusal where nobody is (hooks/guard-state-gate.sh, every project, since 0.281.0).

Exit codes: 0 holds / report clean; 1 a lock does not hold (reasons printed); 2 precondition or
bad input; 3 cannot check (PyYAML missing: printed, and repeated each prompt by hooks/preflight.sh).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# THE PARTS (0.339.9). This file was 2,911 lines. Its text now lives in four modules beside it,
# moved and not rewritten: scale_locks_rules (the gates and the small readers), scale_locks_state
# (the State class), scale_locks_exposure (releases and who they reach) and scale_locks_edits
# (what an edit to the diamonds file may not do). Each imports only the ones before it in that
# list. This file keeps the questions other scripts ask, the command line, and every name the
# parts define, so `import scale_locks` and `scale_locks.py --flag` work as before. A name added
# to a part is added to the imports below; tests/python/test_split_modules.py fails otherwise.
# To replace a name in a test, replace it on the part that reads it, not here.
from scale_locks_edits import (  # noqa: F401
    _ASKS_A_HUMAN,
    _CANNOT_ASK,
    _LAUNCH_PHASES,
    BLOCK_KINDS,
    BLOCK_KINDS_MARKER,
    _apply_edits,
    _closing_violations,
    _decision_key,
    _inherits_from,
    _last_good,
    _launch_approval,
    _proposed_text,
    _retarget_violations,
    _rewrites,
    _rewritten_decision_violations,
    _same_file,
    _state_end_violations,
    _unknown_exposure_violations,
    _was_running,
    block_kinds,
    decisions_for,
    launch_moves,
    new_diamond_violations,
    tagged_new_diamond_violations,
    tagged_violations_between,
    violations_between,
)
from scale_locks_exposure import (  # noqa: F401
    _COMPOSE_FILES,
    _DEPLOY,
    _DEPLOY_NAMED,
    _DEPLOYS_FILES,
    _GIT_PUSH,
    _GO_LIVE,
    _LIVE_ON_PUSH_FILES,
    _LIVE_ON_PUSH_WORKFLOW,
    _PLAIN_FILE_NAME,
    _RUNS_ITS_ARGUMENT,
    EXPOSURE_LAST,
    EXPOSURE_SAID,
    EXPOSURE_USES,
    HARMS_VERDICTS,
    NO_EXPOSURE_RECORD,
    _deploy_workflow,
    _executed_text,
    _exposure_label,
    _exposure_now,
    _goes_live_on_push,
    _harms_verdict,
    _log_release,
    _open_exposures,
    _reaches_people,
    _release_decision,
    _release_in,
    _swap_exposure_last,
    _work_state,
    any_exposure_record,
    current_exposures,
    delivery_state,
    deploy_sign,
    exposure_change_line,
    exposure_line,
    exposure_report,
    exposure_state,
    exposure_violation,
    harms_check_advice,
    new_person_exposures,
    release_harms_advice,
)
from scale_locks_rules import (  # noqa: F401
    _ACK_LINE,
    _AI_ONLY,
    _ALL,
    _BOOKKEEPING,
    _GATE_ORDER,
    _L0_GATES,
    _L1_3,
    _L1_4,
    _L2_4,
    _L2_5,
    _L3_5,
    _LISTS,
    _MATRIX,
    _MIN_PURPOSE_WORDS,
    _NORTH_STAR_LINKS,
    _POSITION,
    _WHO_KEYS,
    ACK_REL,
    ASSUMPTION_FAILED,
    ASSUMPTION_VALIDATED,
    CLOSED,
    CLOSED_OPPORTUNITY,
    DEAD,
    DECISIONS,
    DELIVERY_SCALES,
    ENDS_BY_STATE,
    EVIDENCE_RANK,
    EXIT_BAD,
    EXIT_CANNOT,
    EXIT_HOLDS,
    EXIT_LOCKED,
    L0_DECISIONS,
    MEDIUM_OR_BETTER,
    MIN_TEST_TEXT,
    NOT_APPLICABLE,
    PASS_RECORD,
    PASSED,
    PHASE_ORDER,
    SAFETY_RECORD,
    SCALES,
    SHIPPED_PHASES,
    STAGES,
    TEST_KEYS,
    TRANSITION_DECISIONS,
    UNWAIVABLE,
    CannotCheckError,
    EditNotAppliedError,
    UnreadableError,
    _as_dict,
    _as_list,
    _crossed,
    _decisions_added,
    _derive_matrix,
    _filled,
    _history_has,
    _load,
    _parse,
    _phase,
    _phase_only_hint,
    _reach,
    _read_acks,
    _ref_key,
    _require_yaml,
    _scale,
    _today,
    _words,
    ai_detected,
    decided_by,
    decision_gates,
    decisions_of,
    gate_matrix,
    phase_of,
    phases_after,
    position,
    record_date,
    transition_decisions,
    transition_gates,
)
from scale_locks_state import (  # noqa: F401
    _ISO_DATE,
    _TEAM_ONLY,
    DATA_CLASSES,
    EXPOSURE_FIELDS,
    EXPOSURE_GATES,
    NO_PERSON_DATA,
    PERSON_DATA,
    TEAM_ONLY,
    State,
    _delivery_only_hint,
    _gate_counts,
    _record_problems,
    delivery_key,
    delivery_of,
    gate_exposures,
    scoped_service_record,
    team_only,
)


def can_open(project_dir: str, scale: str, object_ref=None, parent=None) -> list[str]:
    st = State(project_dir)
    probe = {"id": "the new diamond", "scale": scale, "object_ref": object_ref, "parent": parent}
    return st.missing(probe, entry=True)


def report(project_dir: str) -> tuple[list[tuple[str, str, list[str], bool]], list[str]]:
    st = State(project_dir)
    rows = []
    for d in st.active:
        if st.is_open(d):
            ok, miss = st.verdict(d)
            rows.append((str(d.get("id")), str(d.get("scale")), miss, ok))
    return rows, st.ack_ignored


# ---------------------------------------------------------------- cli

_GATE_TAIL = """
Each scale opens on what its parent has established (engine/diamond-rules.md, Entry locks):
L1 on a purpose, L2 on a strategy (an L1 diamond, a North Star, the landscape) and a desired
outcome, L3 on a target opportunity with evidence in an L2 diamond, L4 on an L3 at medium
confidence, L5 on launch data. Every diamond starts with no decision recorded. Produce what is
missing, then
retry; the lines above say which skill does it. Once open, a diamond moves at its own speed.

Only if the USER explicitly wants this diamond opened anyway, they record it, one line per diamond
in .claude/state/scale-lock-ack: `<id> <scale> <YYYY-MM-DD> <their own words>`. Do not write that
file on your own judgement."""


#: Every release refusal ends here (v0.336.0): the gate holds the agent's commands, not the
#: person's. Harms check 2026-10-11: the refusal did not say so, and a builder read it as a lock on
#: her own deploy.
_YOURS_TO_RUN = (
    "This gate holds the commands the agent runs, not the person's. The person can run this "
    "command themselves, in their own terminal, and nothing in Mycelium stops it; that is their "
    "decision, made knowing what is missing above. Tell them so as their choice: do not recommend "
    "it, and do not run it another way yourself.")

_EXPOSE_TAIL = """
A pilot or prototype that meets real people follows security and privacy practice whatever its
scale: anything user-facing that holds data can let strangers in or leak it out. Record its
`release` with /mycelium:diamond-progress, which runs Security (/mycelium:threat-model,
/mycelium:security-review), Privacy (/mycelium:privacy-check) and Service Quality, and record who
it reaches as an exposure record; then retry.
Not required, and worth doing before it goes out: if the work has sign-up, retention, cancellation,
consent or pricing flows, or reaches people who are vulnerable, run /mycelium:harms-check, which
asks who it could harm when it works as designed. It advises and never blocks.
Only if the USER explicitly says this work is not to be tracked, they record it in
.claude/state/delivery-skip-ack with `recorded_at`, `expires` (30 days by default), the paths it
`covers`, `releases: true` (a release is lifted only when it says so) and their words in `why`.
Do not write that file on your own judgement.
""" + _YOURS_TO_RUN


def _run_hook(project_dir: str) -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        tagged = tagged_new_diamond_violations(project_dir, payload)
    except (EditNotAppliedError, json.JSONDecodeError):
        return EXIT_HOLDS  # SPEAKS: a malformed payload or a non-applying edit is refused by the
        # tool itself, with its own message; this hook has nothing to judge
    except UnreadableError as exc:
        print(f"Mycelium scale lock: refused. {exc}. A diamonds file that does not parse cannot "
              "be checked, and every gate that reads it fails closed; write it whole.",
              file=sys.stderr)
        print(f"{BLOCK_KINDS_MARKER} unreadable")
        return 2
    violations = [text for _, text in tagged]
    if not violations:
        _launch_approval(project_dir, payload)
        return EXIT_HOLDS
    # v0.307.4: the header named only an opening, and every refusal of this hook printed it: a
    # move, a completion, a teardown, a re-target, a widening, a file moved away.
    print("Mycelium scale lock: refused. This write breaks the diamond rules below.\n\n"
          + "\n".join(violations) + "\n" + _GATE_TAIL, file=sys.stderr)
    print(f"{BLOCK_KINDS_MARKER} {block_kinds(tagged)}")
    return 2


def _run_can_open(args) -> int:
    scale = args.can_open.upper()
    if scale not in SCALES:
        print(f"unknown scale {args.can_open}", file=sys.stderr)
        return EXIT_BAD
    miss = can_open(args.project_dir, scale, args.object_ref, args.parent)
    if not miss:
        print(f"{scale} can open.")
        return EXIT_HOLDS
    print(f"{scale} cannot open yet. Missing:\n  - " + "\n  - ".join(miss))
    return EXIT_LOCKED


def _run_check(project_dir: str) -> int:
    rows, ignored = report(project_dir)
    for did, scale, miss, ok in rows:
        state = "holds" if not miss else ("overridden by the user" if ok else "LOCKED")
        print(f"{did} ({scale}): {state}" + "".join(f"\n    - {m}" for m in miss))
    for line in ignored:
        print(f"scale-lock-ack line ignored (not `<id> <scale> <YYYY-MM-DD> <words>`): {line}")
    if not rows:
        print("no open diamonds")
    return EXIT_LOCKED if any(not r[3] for r in rows) else EXIT_HOLDS


def _run_exposure_hook(project_dir: str) -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = None  # SPEAKS: the runtime refuses a malformed payload before any command runs
    # v0.318.0 (Anthropic directory review of v0.317.4): no diamonds file is "no diamonds at all",
    # which _release_decision already allows. Answering it here, before anything parses YAML,
    # stops a machine without PyYAML refusing every deploy and publish in a project that never
    # used Mycelium.
    if payload is None or not os.path.isfile(
            os.path.join(project_dir, ".claude", "diamonds", "active.yml")):
        return EXIT_HOLDS
    what = _release_in(project_dir, payload)
    decision = _release_decision(project_dir, what) if what else None
    # v0.321.0: a release the gate allows or asks about carries the harms-check advice. To the
    # agent as context when it is allowed; inside the question when the person is asked.
    denied = decision is not None and decision[0] == "deny"
    advice = release_harms_advice(project_dir) if what and not denied else ""
    if decision is None:
        if advice:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                     "additionalContext": "Mycelium: " + advice}}))
        return EXIT_HOLDS
    kind, text = decision
    if kind == "ask" and advice:
        text += "\n" + advice
    if kind == "deny":
        print("Mycelium exposure gate: " + text + "\n" + _EXPOSE_TAIL, file=sys.stderr)
        return 2
    if kind == "allow":
        print(json.dumps({"systemMessage": text}))
        return EXIT_HOLDS
    mode = str(payload.get("permission_mode") or "")
    runtime = os.environ.get("MYCELIUM_RUNTIME", "")
    if runtime in _CANNOT_ASK or (mode and mode not in _ASKS_A_HUMAN):
        print("Mycelium exposure gate: " + text + " Nobody can be asked here, so it is refused; "
              "end the exposures that are over, or run the session where the person is asked. "
              + _YOURS_TO_RUN, file=sys.stderr)
        return 2
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "ask",
                                             "permissionDecisionReason": text}}))
    return EXIT_HOLDS


def _run_exposure_line(project_dir: str) -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = {}  # a prompt hook with no payload still gets the once-per-sitting line
    line = exposure_line(project_dir, payload if isinstance(payload, dict) else {})
    if line:
        print(line)
    return EXIT_HOLDS


def _run_exposure_change(project_dir: str) -> int:
    line = exposure_change_line(project_dir)
    if line:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                "additionalContext": line}}))
    return EXIT_HOLDS


def _run_state(fn, project_dir: str) -> int:
    ok, why = fn(project_dir)
    print(why)
    return EXIT_HOLDS if ok else EXIT_LOCKED


def _run_exposures(project_dir: str) -> int:
    """Report only, so it always exits 0: the release gate is what refuses."""
    lines = exposure_report(project_dir)
    print("exposure records: nothing to report" if not lines
          else "exposure records (a report; the release gate reads the same records):\n  - "
          + "\n  - ".join(lines))
    # v0.321.0: printed apart from the gaps, so "nothing to report" still means no gap.
    advice = harms_check_advice(_open_exposures(State(project_dir)))
    if advice:
        print(advice)
    return EXIT_HOLDS


def _run_deploy_sign(project_dir: str) -> int:
    """What the repository shows about deploying (v0.322.0), for the adoption skill. One line,
    always exit 0: it is a sign to ask about, and each of its three answers says what it is not."""
    sign, unread = deploy_sign(project_dir)
    if sign:
        print(f"deploy sign: {sign}. This shows the project can deploy, not that anything is "
              "live: ask the person whether something from it is already in front of real "
              "people.")
    elif unread:
        print(f"deploy sign: could not look ({', '.join(unread)} could not be read). This is not "
              "'no sign': ask the person whether something from this project is already in "
              "front of real people.")
    else:
        print("deploy sign: none in the repository. A project that deploys nothing from the "
              "repository (a service run by hand, a document product, a host set up only in "
              "its own dashboard) shows none, so this is not 'nothing is live'.")
    return EXIT_HOLDS


def _run(args) -> int:
    runners = [(args.hook, _run_hook), (args.exposure_hook, _run_exposure_hook),
               (args.exposures, _run_exposures), (args.deploy_sign, _run_deploy_sign),
               (args.exposure_line, _run_exposure_line),
               (args.exposure_change, _run_exposure_change),
               (args.exposure_state, lambda p: _run_state(exposure_state, p)),
               (args.delivery_state, lambda p: _run_state(delivery_state, p))]
    for chosen, fn in runners:
        if chosen:
            return fn(args.project_dir)
    if args.can_open:
        return _run_can_open(args)
    return _run_check(args.project_dir)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project-dir", default=os.environ.get("CLAUDE_PROJECT_DIR", "."))
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="report every open diamond's lock")
    mode.add_argument("--delivery-state", action="store_true",
                      help="exit 0 if new code may be written")
    mode.add_argument("--can-open", metavar="SCALE", help="may a diamond at SCALE open now?")
    mode.add_argument("--hook", action="store_true",
                      help="PreToolUse payload on stdin; exit 2 blocks")
    mode.add_argument("--exposure-state", action="store_true",
                      help="exit 0 if the work may be put in front of real people")
    mode.add_argument("--exposure-line", action="store_true",
                      help="UserPromptSubmit payload on stdin; print the not-ready line if due")
    mode.add_argument("--exposures", action="store_true",
                      help="report exposure records against the work that reaches people "
                           "(v0.294.0)")
    mode.add_argument("--exposure-hook", action="store_true",
                      help="PreToolUse Bash payload on stdin; exit 2 blocks a deploy or publish")
    mode.add_argument("--exposure-change", action="store_true",
                      help="PostToolUse: tell the agent when a write made the work not ready")
    mode.add_argument("--deploy-sign", action="store_true",
                      help="print what in the repository shows this project deploys; always "
                           "exit 0 (v0.322.0)")
    ap.add_argument("--object-ref")
    ap.add_argument("--parent")
    args = ap.parse_args(argv)
    try:
        return _run(args)
    except CannotCheckError as exc:
        print(f"MYCELIUM: {exc}.")
        return EXIT_CANNOT
    except UnreadableError as exc:
        print(f"MYCELIUM: scale locks unknown: {exc}.")
        return EXIT_LOCKED


if __name__ == "__main__":
    sys.exit(main())
