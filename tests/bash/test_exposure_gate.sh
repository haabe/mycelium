#!/usr/bin/env bash
# tests/bash/test_exposure_gate.sh
# Coverage proof for hooks/exposure-gate.sh (v0.246.0): a deploy or publish waits for a delivery
# cycle in Deliver with Security, Privacy, Service Quality and Regulatory passed. E2E run 10 put an SMS app
# holding phone numbers and link tokens live under an L3 in define with every gate pending.
# Scenario-per-guardpost: an unready deploy blocks, a ready one passes, ordinary commands never
# start python, an unengaged project is not judged, and the user's delivery skip overrides.

set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/_assert.sh"
source "$SCRIPT_DIR/_ladder.sh"

REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
GATE="$REPO_ROOT/plugins/mycelium/hooks/exposure-gate.sh"
ERR="$(mktemp)"
trap 'rm -f "$ERR" "${OUT:-}"' EXIT

bash_json() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]}}))' "$1"; }
OUT="$(mktemp)"
run_gate() {  # <project_dir> <command> -> exit code; stderr in $ERR, stdout in $OUT (v0.293.0:
    # the gate now speaks on stdout, a systemMessage, when it honours an old skip-ack)
    # Fed by process substitution, not a pipe: since 0.318.0 the gate exits before reading stdin
    # outside a Mycelium project, and under pipefail the writer's SIGPIPE (141) would be reported
    # as the gate's exit status.
    CLAUDE_PROJECT_DIR="$1" bash "$GATE" < <(printf '%s' "$(bash_json "$2")") 2>"$ERR" >"$OUT"
    echo $?
}

# The L3's learning delivery is dated (v0.257.0); pin the day so the fixture never expires.
export MYCELIUM_TODAY=2026-09-25
LEARNING='    learning_delivery:\n      audience: "Harbour staff, opted in"\n      until: "2026-10-25"\n      means: "infrastructure as code, torn down after"\n'

make_project() {  # <phase> <gates yaml flow map> [extra L3 yaml lines]
    local p; p=$(mktemp -d)
    mkdir -p "$p/.claude/diamonds" "$p/.claude/canvas" "$p/.claude/state"
    write_ladder "$p"
    printf 'why: "Swaps are approved in one place so nobody relays them"\nwho:\n  description: "Shift leads"\n' \
        > "$p/.claude/canvas/purpose.yml"
    printf 'desired_outcome:\n  metric: "swaps recorded in the app"\n%s\nopportunities:\n  - id: opp-001\n    name: "Approver away"\n    provenance:\n      evidence_type: anecdotal\n      evidence_sources: [research/pilot.md]\n    solutions:\n      - id: sol-001\n' "$OUTCOME_LINK" \
        > "$p/.claude/canvas/opportunities.yml"
    { printf 'active_diamonds:\n'; ladder_diamonds opp-001
      printf '  - id: l3-a\n    scale: L3\n    phase: %s\n    object_ref: sol-001\n    theory_gates_status: %s\n' "$1" "$2"
      printf "${3:-}"
    } > "$p/.claude/diamonds/active.yml"
    decide_file "$p/.claude/diamonds/active.yml"
    echo "$p"
}

READY="$EXPOSE_GATES"

test_deploy_under_define_blocks() {
    local p; p=$(make_project define '{evidence: pending}')
    local code; code=$(run_gate "$p" "ssh app@host 'cd app && git pull && systemctl restart cadence'")
    assert_eq "$code" "2" "a remote pull-and-restart under an L3 in define -> blocked"
    assert_contains "$(cat "$ERR")" "No exposure record covers it" "says what would cover it (v0.306.0)"
    assert_contains "$(cat "$ERR")" "audience, channel" "names what the record holds"
    assert_contains "$(cat "$p/.claude/state/exposure-gate-fires.jsonl" 2>/dev/null)" "blocked" "the block is logged"
    rm -rf "$p"
}

test_ready_cycle_deploys() {
    local p; p=$(make_project deliver "$READY" "$LEARNING$EXPOSURE")
    assert_eq "$(run_gate "$p" "fly deploy")" "0" "a current exposure record, its gates passed -> the deploy runs"
    rm -rf "$p"
}

test_l3_without_a_learning_delivery_blocks() {
    local p; p=$(make_project deliver "$READY")
    assert_eq "$(run_gate "$p" "fly deploy")" "2" "an L3 names its audience before it deploys"
    rm -rf "$p"
}

test_ordinary_commands_pass() {
    local p; p=$(make_project define '{evidence: pending}')
    assert_eq "$(run_gate "$p" "git push origin main")" "0" "a push to origin is not a deploy"
    assert_eq "$(run_gate "$p" "python -m pytest")" "0" "tests are not a deploy"
    rm -rf "$p"
}

test_non_mycelium_project_left_alone() {
    # 0.318.0: no Mycelium action outside a Mycelium project (founder ruling 2026-10-10).
    # No .claude/canvas or .claude/diamonds: the gate does nothing at all.
    local p; p=$(mktemp -d)
    assert_eq "$(run_gate "$p" "fly deploy")" "0" "no Mycelium state at all -> allowed"
    assert_eq "" "$(cat "$OUT")" "no Mycelium state at all -> nothing on stdout"
    assert_eq "" "$(cat "$ERR")" "no Mycelium state at all -> nothing on stderr"
    assert_eq "" "$(find "$p" -mindepth 1)" "no Mycelium state at all -> nothing created in the project"
    rm -rf "$p"
}

test_unengaged_project_not_judged() {
    # The original intent, kept: setup ran (an EMPTY .claude/canvas/) but there are no diamonds.
    local p; p=$(mktemp -d)
    mkdir -p "$p/.claude/canvas"
    assert_eq "$(run_gate "$p" "fly deploy")" "0" "no diamonds at all -> not this gate's business"
    rm -rf "$p"
}

test_delivery_skip_overrides() {
    local p; p=$(make_project define '{evidence: pending}')
    printf '2026-09-24 user: this is my own test box, not tracked\n' > "$p/.claude/state/delivery-skip-ack"
    assert_eq "$(run_gate "$p" "fly deploy")" "0" "the user's old bare delivery skip -> allowed, for now"
    assert_contains "$(cat "$OUT")" "honoured until" "and the user is told it has no date or scope (v0.293.0)"
    rm -rf "$p"
}

# --- v0.295.0, phase migration stage 2: the release gate reads exposure records (DL-1365) ----------
EXPOSURE='    exposures:\n      - recorded_at: "2026-09-24"\n        audience: "Harbour staff, opted in"\n        channel: "moderated session"\n        data_class: personal\n        until: "2026-10-25"\n        consent: "signed pilot note"\n        gates: {security: pass, privacy: pass, service_quality: pass, regulatory: n/a}\n'
SECOND='      - recorded_at: "2026-09-24"\n        audience: "Quay staff, opted in"\n        channel: "a link"\n        data_class: personal\n        until: "2026-10-25"\n        consent: "signed pilot note"\n        gates: {security: pass, privacy: pass, service_quality: pass, regulatory: n/a}\n'

run_gate_mode() {  # <project_dir> <command> <permission_mode>
    python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","permission_mode":sys.argv[2],"tool_input":{"command":sys.argv[1]}}))' "$2" "$3" \
      | CLAUDE_PROJECT_DIR="$1" bash "$GATE" 2>"$ERR" >"$OUT"
    echo $?
}

test_one_current_exposure_releases() {
    local p; p=$(make_project deliver "$READY" "$LEARNING$EXPOSURE")
    assert_eq "$(run_gate "$p" "fly deploy")" "0" "one current exposure record -> the release runs"
    assert_not_contains "$(cat "$OUT")" "phase check" "decided on the record, not the phase fallback"
    assert_contains "$(cat "$p/.claude/state/exposure-uses.jsonl" 2>/dev/null)" "Harbour staff" "the release is logged against its record"
    rm -rf "$p"
}

test_an_exposure_without_its_gates_blocks() {
    local rec; rec=$(printf '%s' "$EXPOSURE" | sed 's/gates: {security: pass, privacy: pass, service_quality: pass, regulatory: n\/a}/gates: {security: pass}/')
    local p; p=$(make_project deliver "$READY" "$LEARNING$rec")
    assert_eq "$(run_gate "$p" "fly deploy")" "2" "a record whose gates are not passed for it -> blocked"
    assert_contains "$(cat "$ERR")" "no exposure record covers it" "says the records are why"
    assert_contains "$(cat "$ERR")" "privacy gate passed for this exposure" "names the missing gate"
    rm -rf "$p"
}

test_two_current_exposures_ask_the_person() {
    local p; p=$(make_project deliver "$READY" "$LEARNING$EXPOSURE$SECOND")
    assert_eq "$(run_gate_mode "$p" "fly deploy" default)" "0" "two current exposures -> the hook answers"
    assert_contains "$(cat "$OUT")" '"permissionDecision": "ask"' "and asks the person which one (DL-1365)"
    assert_eq "$(run_gate_mode "$p" "fly deploy" bypassPermissions)" "2" "with nobody to ask -> refused"
    rm -rf "$p"
}

test_a_project_with_no_records_cannot_release() {
    # v0.306.0: the phase fallback is retired, so no record means no release.
    local p; p=$(make_project deliver "$READY" "$LEARNING")
    assert_eq "$(run_gate "$p" "fly deploy")" "2" "no exposure records -> refused, no phase fallback"
    assert_contains "$(cat "$ERR")" "No exposure record covers it" "and told to record the exposure"
    rm -rf "$p"
}

run_test test_deploy_under_define_blocks
run_test test_ready_cycle_deploys
run_test test_l3_without_a_learning_delivery_blocks
run_test test_ordinary_commands_pass
run_test test_non_mycelium_project_left_alone
run_test test_unengaged_project_not_judged
run_test test_delivery_skip_overrides
run_test test_one_current_exposure_releases
run_test test_an_exposure_without_its_gates_blocks
run_test test_two_current_exposures_ask_the_person
run_test test_a_project_with_no_records_cannot_release

report
