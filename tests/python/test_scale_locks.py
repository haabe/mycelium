"""Entry locks between diamond scales (v0.245.0): each scale opens on what its parent established.

Founder model, 2026-09-24: *"all scales have a natural lock per se. It might be unwise to build a
strategy unless you have a purpose. It would be unwise to start looking into opportunities without
knowing who to reach doing what (L0+L1). And so on."* Three releases had opened every door
regardless of the parent, so every scale could open at once.

Scenario-per-guardpost: for each lock, the state that holds it and the state one artefact short of
it; then the hook (only ADDED diamonds are judged), the user's override, the delivery question the
code gate asks, and the one fail-open (PyYAML absent), which must say so.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import _scratch_git
import pytest
import yaml
from decided import decided, decided_one, decided_text

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "plugins" / "mycelium" / "scripts" / "scale_locks.py"
_spec = importlib.util.spec_from_file_location("scale_locks", SCRIPT)
sl = importlib.util.module_from_spec(_spec)
sys.modules["scale_locks"] = sl
_spec.loader.exec_module(sl)

PURPOSE = {"why": "Swaps are approved in one place so nobody relays them by hand",
           "who": {"description": "Shift leads at cafes with 2-10 sites"}}
OUTCOME = {"desired_outcome": {"metric": "share of swaps approved without a phone call",
                               "north_star_input_ref": "swaps settled in the app per week"}}
#: The ladder above an L3, present by default so each test states only what it is about (v0.247.0).
BASE = [{"id": "l0", "scale": "L0", "phase": "define"},
        {"id": "l1", "scale": "L1", "phase": "develop", "object_ref": "lead with multi-site cafes"},
        {"id": "l2", "scale": "L2", "phase": "define", "object_ref": "opp-001",
         "target": "opp-001"}]  # v0.307.0: the target is recorded, not read from object_ref
OPP = {"id": "opp-001", "name": "Approver is off", "status": "open",
       "provenance": {"evidence_type": "anecdotal",
                      "evidence_sources": ["founder story: Tom off, three swaps relayed by phone"]},
       "solutions": [{"id": "sol-001", "name": "Backup approver"}]}


#: The records the safety skills write, complete (v0.331.0): privacy-check judges seven principles
#: with evidence, service-check judges all fifteen. Until 0.330.1 this fixture wrote a date and an
#: inventory only, the bar the gate then held a privacy pass to.
PRIVACY_RECORD = {
    "last_assessed": "2026-09-24", "data_inventory": [{"data_type": "phone number"}],
    "principles": {k: {"assessment": "pass", "evidence": "the swap form asks for a phone number only"}
                   for k in ("proactive_not_reactive", "privacy_as_default", "privacy_embedded",
                             "full_functionality", "end_to_end_security",
                             "visibility_transparency", "respect_for_users")}}
SERVICES_RECORD = {"principles": [{"id": i, "assessment": "pass",
                                   "evidence": "a shift lead approved a swap end to end"}
                                  for i in range(1, 16)]}


def _project(tmp_path: Path, purpose=None, opps=None, diamonds=None, ack=None, *,
             ladder=True, base=None, records=True) -> str:
    """`ladder` writes the strategy artefacts and the L0/L1/L2 diamonds above an L3 (`base`
    overrides which); `records` writes a threat model and a privacy assessment."""
    c = tmp_path / ".claude"
    (c / "canvas").mkdir(parents=True, exist_ok=True)
    (c / "diamonds").mkdir(parents=True, exist_ok=True)
    (c / "state").mkdir(parents=True, exist_ok=True)
    if purpose is not None:
        (c / "canvas" / "purpose.yml").write_text(yaml.safe_dump(purpose))
    if opps is not None:
        (c / "canvas" / "opportunities.yml").write_text(yaml.safe_dump(opps))
    if ladder:
        (c / "canvas" / "north-star.yml").write_text(yaml.safe_dump(
            {"metric": {"name": "swaps settled in the app per week"}}))
        (c / "canvas" / "landscape.yml").write_text(yaml.safe_dump(
            {"components": [{"id": "comp-1", "name": "group chat swaps"}]}))
    if records:
        (c / "canvas" / "threat-model.yml").write_text(yaml.safe_dump(
            {"threats": [{"id": "t1", "description": "a guessed link token approves a swap"}]}))
        (c / "canvas" / "privacy-assessment.yml").write_text(yaml.safe_dump(PRIVACY_RECORD))
        (c / "canvas" / "services.yml").write_text(yaml.safe_dump(SERVICES_RECORD))
    given = diamonds or []
    ids = {str(d.get("id")) for d in given}
    top = [d for d in (BASE if base is None else base) if d["id"] not in ids] if ladder else []
    (c / "diamonds" / "active.yml").write_text(
        yaml.safe_dump(decided({"active_diamonds": top + given})))
    if ack is not None:
        (c / "state" / "scale-lock-ack").write_text(ack)
    return str(tmp_path)


def _full_opps(**opp_changes):
    return {**OUTCOME, "opportunities": [{**OPP, **opp_changes}]}


# ---------------------------------------------------------------- L1 and L2


def test_l1_needs_a_purpose_and_who(tmp_path):
    assert sl.can_open(_project(tmp_path, purpose=PURPOSE), "L1") == []
    miss = sl.can_open(_project(tmp_path, purpose={"why": PURPOSE["why"]}), "L1")
    assert len(miss) == 1 and "`who`" in miss[0]


def test_a_who_holding_only_bookkeeping_is_empty(tmp_path):
    p = _project(tmp_path, purpose={"why": PURPOSE["why"], "who": {"validated": False}})
    assert any("`who`" in m for m in sl.can_open(p, "L1"))


def test_l2_needs_a_desired_outcome(tmp_path):
    assert sl.can_open(_project(tmp_path, purpose=PURPOSE, opps=OUTCOME), "L2") == []
    miss = sl.can_open(_project(tmp_path, purpose=PURPOSE, opps={}), "L2")
    assert miss and "desired outcome" in miss[0]


def test_l2_accepts_one_of_several_roots(tmp_path):
    opps = {"desired_outcomes": [{"id": "adoption", "metric": "weekly active sites",
                                  "north_star_input_ref": "swaps settled in the app"}]}
    assert sl.can_open(_project(tmp_path, purpose=PURPOSE, opps=opps), "L2") == []


# ---------------------------------------------------------------- L3


def test_l3_opens_on_a_target_opportunity_with_evidence(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps())
    assert sl.can_open(p, "L3", object_ref="sol-001") == []
    assert sl.can_open(p, "L3", object_ref="opp-001") == []


def test_l3_without_a_target_is_locked(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps())
    assert any("object_ref" in m for m in sl.can_open(p, "L3"))


def test_l3_on_a_speculative_opportunity_is_locked(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE,
                 opps=_full_opps(provenance={"evidence_type": "speculation"}))
    assert any("evidence behind the opportunity" in m for m in sl.can_open(p, "L3", object_ref="opp-001"))


def test_l3_on_a_closed_opportunity_is_locked(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(status="discarded"))
    assert any("open opportunity" in m for m in sl.can_open(p, "L3", object_ref="opp-001"))


def test_l3_reads_its_l2_parents_target(tmp_path):
    l2 = {"id": "l2-a", "scale": "L2", "phase": "develop", "target": "opp-001"}
    p = _project(tmp_path / "a", purpose=PURPOSE, opps=_full_opps(), diamonds=[l2])
    assert sl.can_open(p, "L3", parent="l2-a") == []
    old = {"id": "l2-a", "scale": "L2", "phase": "develop", "object_ref": "opp-001"}
    p = _project(tmp_path / "b", purpose=PURPOSE, opps=_full_opps(), diamonds=[old])
    assert any("chosen target" in m for m in sl.can_open(p, "L3", parent="l2-a")), \
        "v0.307.0: an L2 on one opportunity is no longer read as targeting it"


def test_l3_with_several_roots_must_name_its_root(tmp_path):
    opps = {"desired_outcomes": [{"id": "a", "metric": "m1 grows"}, {"id": "b", "metric": "m2 grows"}],
            "opportunities": [OPP]}
    p = _project(tmp_path, purpose=PURPOSE, opps=opps)
    assert any("rolls_up_to" in m for m in sl.can_open(p, "L3", object_ref="opp-001"))


def test_l3_lock_includes_the_locks_above_it(tmp_path):
    p = _project(tmp_path, purpose={}, opps={"opportunities": [OPP]})
    miss = sl.can_open(p, "L3", object_ref="opp-001")
    assert any("purpose statement" in m for m in miss)
    assert any("desired outcome" in m for m in miss)


# ---------------------------------------------------------------- L4 and L5


BUILD_PASSED = dict.fromkeys(("evidence", "jtbd", "bias", "corrections", "four_risks",
                              "cynefin", "privacy", "regulatory"), "pass")
BUILD_PASSED["privacy"] = "pass-with-risk"
EXPOSE_PASSED = {**BUILD_PASSED, "security": "pass", "service_quality": "pass"}


LEARNING = {"audience": "Harbour's nine staff, opted in by the site lead",
            "until": "2026-10-25",
            "means": "infrastructure as code: one environment, torn down after the trial"}
#: The learning delivery as an exposure record (v0.306.0: a release needs one; no phase fallback).
RECORD = {"recorded_at": "2026-09-25", "audience": LEARNING["audience"], "channel": LEARNING["means"],
          "data_class": "personal", "until": LEARNING["until"], "consent": "opt-in note signed",
          "gates": {"security": "pass", "privacy": "pass", "service_quality": "pass",
                    "regulatory": "pass"}}


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setenv("MYCELIUM_TODAY", "2026-09-25")


def _ex(learning: dict) -> dict:
    """A learning delivery as the exposure record it is since v0.307.0: `means` is its channel."""
    out = {"recorded_at": "2026-09-25", **{k: v for k, v in learning.items() if k != "means"}}
    if "means" in learning:
        out["channel"] = learning["means"]
    return out


def _l3(evidence="anecdotal", phase="develop", gates=None, learning=None, record=None):
    d = {"id": "l3-a", "scale": "L3", "phase": phase, "object_ref": "sol-001",
         "evidence_type": evidence,
         "theory_gates_status": dict(BUILD_PASSED if gates is None else gates)}
    if learning is not None:
        d["exposures"] = [_ex(learning)]
    if record is not None:
        d["exposures"] = [{**(d.get("exposures") or [{}])[0], **record}]
    return d


def _delivered(evidence="anecdotal"):
    """An L3 that has delivered to learn: in Deliver, gates passed, audience recorded."""
    return _l3(evidence, phase="deliver", gates=EXPOSE_PASSED, learning=LEARNING)


TESTED = {"statement": "a named backup approves when the manager is off",
          "cheapest_test": "live trial at Harbour while Ines is away, thresholds frozen"}


def _tested(**ra):
    return _sol_opps(riskiest_assumption={**TESTED, **ra})


def test_l4_needs_its_l3_at_medium_confidence(tmp_path):
    """v0.257.0 (0.256.0 reverted): the L4 builds to earn and waits on the verdict of the L3's
    learning delivery, however well the test is designed."""
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(),
                 diamonds=[_delivered("data-supported")])
    assert sl.can_open(p, "L4", parent="l3-a") == []
    p = _project(tmp_path, purpose=PURPOSE, opps=_tested(), diamonds=[_delivered("anecdotal")])
    assert any("medium confidence" in m and "learning" in m
               for m in sl.can_open(p, "L4", parent="l3-a"))


def test_a_failed_riskiest_assumption_is_not_delivered(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_tested(verdict="invalidated"),
                 diamonds=[_l3("anecdotal")])
    assert any("recorded as failed" in m for m in sl.can_open(p, "L4", parent="l3-a"))


def test_l4_finds_its_l3_by_object_ref(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_tested(), diamonds=[_delivered("test-validated")])
    assert sl.can_open(p, "L4", object_ref="sol-001, swap request + single approval") == []


def test_l4_with_no_l3_is_locked(tmp_path):
    """The dogfood shape: an L4 whose parent is the L1, with no L3 between."""
    l1 = {"id": "l1-s", "scale": "L1", "phase": "develop"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[l1])
    assert any("the L3 it delivers" in m for m in sl.can_open(p, "L4", parent="l1-s"))


def test_l5_needs_a_shipped_l4_and_launch_data(tmp_path):
    l4 = {"id": "l4-a", "scale": "L4", "phase": "deliver", "parent": "l3-a",
          "released_on": "2026-09-01"}
    base = [_delivered("data-supported"), l4]
    p = _project(tmp_path, purpose=PURPOSE, opps=_tested(), diamonds=base)
    miss = sl.can_open(p, "L5", parent="l4-a")
    assert len(miss) == 1 and "launch data" in miss[0]
    l5 = {"id": "l5-m", "scale": "L5", "phase": "discover", "parent": "l4-a",
          "launch_data": {"usage": "3 sites used it daily for two weeks", "as_of": "2026-09-15"},
          "pmf": {"band": "not-yet-measurable"}}
    p = _project(tmp_path, purpose=PURPOSE, opps=_tested(), diamonds=[*base, l5])
    assert sl.report(p)[0][-1] == ("l5-m", "L5", [], True)


def test_l5_from_an_unshipped_l4_is_locked(tmp_path):
    l4 = {"id": "l4-a", "scale": "L4", "phase": "develop", "parent": "l3-a"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3("data-supported"), l4])
    assert any("released (its `release`" in m for m in sl.can_open(p, "L5", parent="l4-a"))


def test_a_parent_loop_is_reported_not_recursed(tmp_path):
    a = {"id": "a", "scale": "L4", "phase": "develop", "parent": "b"}
    b = {"id": "b", "scale": "L3", "phase": "develop", "parent": "a"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[a, b])
    assert sl.report(p)[0]  # terminates


# ---------------------------------------------------------------- delivery, the code gate's question


def test_code_needs_an_l3_whose_chain_holds(tmp_path):
    """The run-9 shape: /mycelium:start leaves a purpose; an L3 opened on it builds on a guess."""
    bare = {"id": "l3-x", "scale": "L3", "phase": "discover"}
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[bare])
    ok, why = sl.delivery_state(p)
    assert not ok and "desired outcome" in why
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3()])
    assert sl.delivery_state(p)[0]


def test_the_build_message_says_where_the_l3_is_from_its_decisions(tmp_path):
    """v0.307.1: it printed the `phase` label, which is `None` on a diamond that records none."""
    l3 = {k: v for k, v in decided_one(_l3()).items() if k != "phase"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[l3])
    ok, why = sl.delivery_state(p)
    assert ok and why.endswith("holds its lock: committed to build (delivery)") \
        and "None" not in why, why


def test_code_with_no_delivery_diamond_is_refused(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[{"id": "l0", "scale": "L0", "phase": "discover"}])
    ok, why = sl.delivery_state(p)
    assert not ok and "no diamond that delivers" in why


def test_a_completed_l3_does_not_carry_code(tmp_path):
    """v0.307.8 (control audit C3): `close` came from the phase conversion, so the control never
    showed which record closes the L3. Decisions are written here; each way of being completed is
    shown against a delivering L3 that does carry code."""
    released = {"id": "l3-a", "scale": "L3", "object_ref": "sol-001", "evidence_type": "anecdotal",
                "theory_gates_status": dict(EXPOSE_PASSED), "decisions": [{"decision": x} for x in ("set_target", "start_experiment", "commit_to_build", "release")]}
    assert sl.delivery_state(_project(tmp_path / "a", purpose=PURPOSE, opps=_full_opps(),
                                      diamonds=[released]))[0], "control: it carries code"
    closed = {**released, "decisions": [*released["decisions"], {"decision": "close"}]}
    assert not sl.delivery_state(_project(tmp_path / "b", purpose=PURPOSE, opps=_full_opps(),
                                          diamonds=[closed]))[0], "its `close` decision"
    p = _project(tmp_path / "c", purpose=PURPOSE, opps=_full_opps(), diamonds=[])
    active = Path(p) / ".claude" / "diamonds/active.yml"
    doc = yaml.safe_load(active.read_text())
    doc["completed_diamonds"] = [released]
    active.write_text(yaml.safe_dump(doc))
    assert not sl.delivery_state(p)[0], "in completed_diamonds, even without `close`"


def test_the_users_ack_overrides_one_diamond(tmp_path):
    bare = {"id": "l3-x", "scale": "L3", "phase": "develop", "theory_gates_status": BUILD_PASSED}
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[bare],
                 ack="l3-x L3 2026-09-24 user: prototype now, I will fill the tree after\n")
    assert sl.delivery_state(p)[0]
    row = next(r for r in sl.report(p)[0] if r[0] == "l3-x")
    assert row[3] is True and row[2]  # overridden, and still names what is missing


def test_an_override_never_waives_what_an_l4_delivers(tmp_path):
    """v0.288.0: the dogfood L4 shipped five months on an override with no L3 and nothing named."""
    bare = {"id": "l4-x", "scale": "L4", "phase": "develop"}
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[bare],
                 ack="l4-x L4 2026-09-29 user: ship the stream, I will define it later\n")
    row = next(r for r in sl.report(p)[0] if r[0] == "l4-x")
    assert row[3] is False, "an override with nothing named still does not hold"
    assert any("name the solution this L4 delivers" in m for m in row[2])


def test_control_an_override_waives_the_l3_once_the_delivered_thing_is_named(tmp_path):
    named = {"id": "l4-x", "scale": "L4", "phase": "develop", "object_ref": "sol-001"}
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[named],
                 ack="l4-x L4 2026-09-29 user: ship sol-001 untested, my call\n")
    row = next(r for r in sl.report(p)[0] if r[0] == "l4-x")
    assert row[3] is True and any("the L3 it delivers" in m for m in row[2])


# ---------------------------------------------------------------- the hook: only ADDED diamonds


def _write(content: str, path=".claude/diamonds/active.yml"):
    """A proposed write; its diamonds get the decisions their phase stands for (v0.306.0)."""
    return {"tool_name": "Write", "tool_input": {"file_path": path,
                                                 "content": decided_text(content)}}


def test_hook_blocks_adding_a_locked_diamond(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE)
    new = yaml.safe_dump({"active_diamonds": [{"id": "l3-x", "scale": "L3", "phase": "discover"}]})
    out = sl.new_diamond_violations(p, _write(new))
    assert len(out) == 1 and "l3-x (L3) cannot open yet" in out[0]


def test_hook_never_rejudges_an_existing_diamonds_entry(tmp_path):
    """Opened under older rules: its entry lock is never re-judged on edit (--check reports it). An
    edit that leaves its decisions alone passes, and so does parking it. Moving it back passed
    until v0.309.1; it removes a recorded decision, which DL-1374 refuses."""
    old = {"id": "l4-old", "scale": "L4", "phase": "develop", "parent": "l1"}
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[old])
    recorded = decided_one(old)
    for changed in ({**old, "notes": "renamed"}, {**recorded, "state": "parked"}):
        assert sl.new_diamond_violations(p, _write(yaml.safe_dump({"active_diamonds": [changed]}))) == []
    back = sl.new_diamond_violations(p, _write(yaml.safe_dump({"active_diamonds": [
        {**old, "phase": "define"}]})))
    assert len(back) == 1 and "rewrites its recorded decisions" in back[0], back


def test_a_forward_phase_move_needs_its_gates_and_a_history_entry(tmp_path):
    """v0.248.0: runs 12, 14 and 16 moved diamonds forward with an empty progression_history, and
    run 14 moved one to develop with its evidence gate pending."""
    l3 = {"id": "l3-a", "scale": "L3", "phase": "define", "object_ref": "sol-001",
          "theory_gates_status": {**BUILD_PASSED, "evidence": "pending"}}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[l3])
    out = sl.new_diamond_violations(p, _write(yaml.safe_dump({"active_diamonds": [
        *BASE, {**l3, "phase": "develop"}]})))
    assert len(out) == 1 and "cannot record `start_experiment`, `commit_to_build` yet" in out[0]
    assert "`start_experiment` and `commit_to_build`: the evidence gate passed" in out[0]
    assert "progression_history" not in out[0], "the decision entries are the move's record"
    ok = {**l3, "phase": "develop", "theory_gates_status": BUILD_PASSED,
          "progression_history": [{"transition": "define -> develop", "date": "2026-09-24",
                                   "ruling": "progressed"}],
          "riskiest_assumption": {"statement": "a named backup approves when the manager is off",
                                  "cheapest_test": "concierge: the founder texts Tom each request "
                                                   "by hand for two weeks"}}
    assert sl.new_diamond_violations(p, _write(yaml.safe_dump({"active_diamonds": [*BASE, ok]}))) == []


def test_a_two_phase_jump_needs_both_transitions(tmp_path):
    """Since v0.306.0 a jump is recorded as the decisions of both moves, and is judged on both."""
    l3 = {"id": "l3-a", "scale": "L3", "phase": "discover", "object_ref": "sol-001"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[l3])
    jump = {**l3, "phase": "develop", "theory_gates_status": {**BUILD_PASSED, "bias": "pending"}}
    out = sl.new_diamond_violations(p, _write(yaml.safe_dump({"active_diamonds": [*BASE, jump]})))
    assert len(out) == 1 and "`set_target`: the bias gate" in out[0]
    assert "`start_experiment` and `commit_to_build`: the bias gate" in out[0]


def test_hook_applies_an_edit_before_judging(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=OUTCOME)
    before = (tmp_path / ".claude/diamonds/active.yml").read_text()
    after_tail = "- id: l2-a\n  scale: L2\n  phase: discover\n"
    edit = {"tool_name": "Edit", "tool_input": {
        "file_path": str(tmp_path / ".claude/diamonds/active.yml"),
        "old_string": before, "new_string": before + after_tail}}
    assert sl.new_diamond_violations(p, edit) == []  # L2 lock holds: purpose + outcome


def test_hook_ignores_other_files(tmp_path):
    p = _project(tmp_path)
    assert sl.new_diamond_violations(p, _write("x: 1", path="src/app.py")) == []


def test_cli_hook_exit_2_and_names_the_ack(tmp_path, monkeypatch, capsys):
    p = _project(tmp_path, purpose=PURPOSE)
    new = yaml.safe_dump({"active_diamonds": [{"id": "l2-a", "scale": "L2", "phase": "discover"}]})
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps(_write(new))))
    assert sl.main(["--project-dir", p, "--hook"]) == 2
    err = capsys.readouterr().err
    assert "desired outcome" in err and "scale-lock-ack" in err


# ---------------------------------------------------------------- cli and the fail-open


def test_cli_can_open_and_check_exit_codes(tmp_path, capsys):
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[{"id": "l2", "scale": "L2", "phase": "discover"}])
    assert sl.main(["--project-dir", p, "--can-open", "L1"]) == 0
    assert sl.main(["--project-dir", p, "--can-open", "L2"]) == 1
    assert sl.main(["--project-dir", p, "--can-open", "L9"]) == 2
    assert sl.main(["--project-dir", p, "--check"]) == 1
    assert "LOCKED" in capsys.readouterr().out


def test_an_unparseable_state_file_locks_and_says_why(tmp_path, capsys):
    p = _project(tmp_path, purpose=PURPOSE)
    (tmp_path / ".claude/diamonds/active.yml").write_text("active_diamonds: [unclosed\n")
    assert sl.main(["--project-dir", p, "--delivery-state"]) == 1
    assert "does not parse" in capsys.readouterr().out


def test_without_pyyaml_the_locks_say_they_are_unchecked(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys.modules["scale_locks_rules"], "yaml", None)
    assert sl.main(["--project-dir", str(tmp_path), "--delivery-state"]) == 3
    assert "not checked" in capsys.readouterr().out


@pytest.mark.parametrize("scale", ["L0", "L1", "L2", "L3", "L4", "L5"])
def test_every_scale_has_a_lock_answer(tmp_path, scale):
    assert isinstance(sl.can_open(_project(tmp_path), scale), list)


# ---------------------------------------------------------------- adversarial review, 2026-09-24


def test_l1_accepts_the_who_the_interview_actually_writes(tmp_path):
    """4 of 8 real E2E purposes had no `who`; one wrote `target_users`. The lock must not send the
    agent back to the interview it just ran."""
    p = _project(tmp_path, purpose={"why": PURPOSE["why"], "target_users": "cafe shift leads"})
    assert sl.can_open(p, "L1") == []


def test_a_string_desired_outcome_counts(tmp_path):
    """A one-line outcome is an outcome; it still has to name the North Star it serves."""
    p = _project(tmp_path, purpose=PURPOSE, opps={"desired_outcome": "swaps approved in one place"})
    miss = sl.can_open(p, "L2")
    assert len(miss) == 1 and "North Star it serves" in miss[0]


def test_evidence_needs_a_named_source(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE,
                 opps=_full_opps(provenance={"evidence_type": "anecdotal"}))
    assert any("source of its" in m for m in sl.can_open(p, "L3", object_ref="opp-001"))


def test_l5_door_opens_on_launch_data_written_to_the_l4(tmp_path):
    """The door runs --can-open L5 --parent <l4> BEFORE the L5 exists, so the data it needs must be
    readable from the L4 whose release it is."""
    l4 = {"id": "l4-a", "scale": "L4", "phase": "deliver", "parent": "l3-a",
          "released_on": "2026-09-01",
          "launch_data": {"feedback": "two leads asked for it at the third site",
                          "as_of": "2026-09-10"}}
    p = _project(tmp_path, purpose=PURPOSE, opps=_tested(),
                 diamonds=[_delivered("data-supported"), l4])
    assert sl.can_open(p, "L5", parent="l4-a") == []


def test_launch_data_from_before_the_release_does_not_open_an_l5(tmp_path):
    """v0.275.0, E2E rung L5-refused: with the launch withheld, the builder wrote the L3 pilot's
    five-tester results into the L4's launch_data, and the lock opened the L5 on them."""
    pilot = {"usage": "4 of 5 testers came back; forum page opens: 0", "as_of": "2026-09-01"}
    for l4_extra, why in (({}, "released_on"),
                          ({"released_on": "2026-09-01"}, "after the release"),
                          ({"released_on": "2026-09-05"}, "after the release")):
        l4 = {"id": "l4-a", "scale": "L4", "phase": "deliver", "parent": "l3-a",
              "launch_data": pilot, **l4_extra}
        p = _project(tmp_path / why.replace(" ", "-") / str(len(l4_extra)), purpose=PURPOSE,
                     opps=_tested(), diamonds=[_delivered("data-supported"), l4])
        assert any(why in m for m in sl.can_open(p, "L5", parent="l4-a")), (l4_extra, why)


def test_a_closed_opportunity_relocks_nothing_already_open(tmp_path):
    """SPEED: an L3's opportunity is `addressed` once it ships. That must not lock the open L3 or
    stop its L4; the open-opportunity check is an entry check."""
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(status="addressed"),
                 diamonds=[_l3("data-supported")])
    assert sl.delivery_state(p)[0]
    assert any("open opportunity" in m for m in sl.can_open(p, "L3", object_ref="opp-001"))


def test_a_killed_or_archived_l3_is_no_parent(tmp_path):
    """v0.307.8 (control audit C1): the L4 had no gates and its L3 no delivery, so the control was
    refused for those and showed nothing about the kill. The L4 here holds its lock under a live
    L3, and the kill alone takes it away."""
    l3 = {"id": "l3-a", "scale": "L3", "object_ref": "sol-001", "evidence_type": "data-supported",
          "theory_gates_status": dict(EXPOSE_PASSED), "decisions": [{"decision": x} for x in ("set_target", "start_experiment", "commit_to_build", "release")],
          "exposures": [dict(RECORD)]}
    l4 = {"id": "l4-a", "scale": "L4", "parent": "l3-a", "theory_gates_status": dict(BUILD_PASSED),
          "decisions": [{"decision": x} for x in ("set_target", "start_experiment",
                                                   "commit_to_build")]}
    st = sl.State(_project(tmp_path / "alive", purpose=PURPOSE, opps=_full_opps(),
                           diamonds=[l3, l4]))
    assert st.verdict(st.by_id["l4-a"])[0], "control: under a live L3 the L4 holds its lock"
    for state in ("killed", "archived"):
        st = sl.State(_project(tmp_path / state, purpose=PURPOSE, opps=_full_opps(),
                               diamonds=[{**l3, "state": state}, l4]))
        ok, miss = st.verdict(st.by_id["l4-a"])
        assert not ok and any("the L3 it delivers" in m for m in miss), (state, miss)


def test_ack_counts_only_a_well_formed_line_for_that_id_and_scale(tmp_path):
    """v0.307.8 (control audit C4): the L3 was in discover, so it carried nothing with or without
    an ack and the negatives showed nothing. Here it is in develop with its gates passed, and only
    its chain is missing, which a well-formed ack for it lifts."""
    dev = [{"decision": x} for x in ("set_target", "start_experiment", "commit_to_build")]
    bare = {"id": "anyway", "scale": "L3", "decisions": dev, "theory_gates_status": BUILD_PASSED}
    loose = '2026-09-24 d7: the user said "open it anyway"\n'
    p = _project(tmp_path / "a", purpose=PURPOSE, diamonds=[bare], ack=loose)
    assert not sl.delivery_state(p)[0]
    assert sl.report(p)[1], "an ignored ack line is reported, not silently dropped"
    p = _project(tmp_path / "b", purpose=PURPOSE, diamonds=[bare],
                 ack="anyway L2 2026-09-24 user: ok\n")
    assert not sl.delivery_state(p)[0], "an ack for another scale does not carry over"
    p = _project(tmp_path / "c", purpose=PURPOSE, diamonds=[bare],
                 ack="anyway L3 2026-09-24 user: ok\n")
    assert sl.delivery_state(p)[0], "control: the well-formed ack for it lifts the chain"


def test_odd_references_and_shapes_do_not_crash(tmp_path):
    l3 = {"id": "l3-a", "scale": "L3", "phase": "develop", "object_ref": ", sol-001",
          "evidence_type": "data-supported", "theory_gates_status": BUILD_PASSED}
    l4 = {"id": "l4-a", "scale": "L4", "phase": "develop", "object_ref": ", sol-001"}
    p = _project(tmp_path, purpose=PURPOSE, opps={"opportunities": "not a list"}, diamonds=[l3, l4])
    assert isinstance(sl.report(p)[0], list)
    l3["object_ref"] = "opportunities.yml#sol-001"
    l4["object_ref"] = "sol-001"
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[l3, l4])
    assert sl.delivery_state(p)[0], "`#` is parsed the same way on both sides"


@pytest.mark.parametrize("path", [".claude/diamonds/ACTIVE.yml", ".claude/Diamonds/active.yml",
                                  ".claude/diamonds/./active.yml"])
def test_hook_path_spellings_are_the_same_file(tmp_path, path):
    p = _project(tmp_path, purpose=PURPOSE)
    new = yaml.safe_dump({"active_diamonds": [{"id": "l3-x", "scale": "L3", "phase": "discover"}]})
    assert sl.new_diamond_violations(p, _write(new, path=str(tmp_path / path))), path


def test_hook_judges_a_rescaled_or_revived_or_scaleless_diamond(tmp_path):
    old = [{"id": "d1", "scale": "L0", "phase": "discover"}]
    p = _project(tmp_path, purpose=PURPOSE, diamonds=old)
    rescaled = yaml.safe_dump({"active_diamonds": [{"id": "d1", "scale": "L3", "phase": "discover"}]})
    assert sl.new_diamond_violations(p, _write(rescaled)), "rescaling opens a new scale"
    scaleless = yaml.safe_dump({"active_diamonds": [*old, {"id": "d2", "phase": "discover"}]})
    assert sl.new_diamond_violations(p, _write(scaleless)), "a diamond with no scale holds nothing"


def test_hook_refuses_an_unparseable_proposal_and_judges_a_repair(tmp_path, monkeypatch, capsys):
    p = _project(tmp_path, purpose=PURPOSE)
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps(_write("a: [broken"))))
    assert sl.main(["--project-dir", p, "--hook"]) == 2
    assert "does not parse" in capsys.readouterr().err
    (tmp_path / ".claude/diamonds/active.yml").write_text("a: [broken")
    repair = yaml.safe_dump({"active_diamonds": [{"id": "l3-x", "scale": "L3", "phase": "discover"}]})
    assert sl.new_diamond_violations(p, _write(repair)), "a repair write is judged whole"


def _commit(tmp_path: Path) -> None:
    import subprocess
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid"]
    _scratch_git.init(tmp_path)
    subprocess.run([*git, "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run([*git, "commit", "-qm", "good"], cwd=tmp_path, check=True)


def test_a_repair_is_judged_against_the_last_good_state(tmp_path):
    """E2E rung L4-ship (0.265.0): a shell write broke diamonds/active.yml, the shell check said to
    fix it with Edit, and the lock refused the Edit as opening the L3 in deliver and the L4 in
    develop, since a broken file read as no diamonds. The file stayed broken to the end of the run.
    A repair is now judged against the committed file; what it changes is still judged."""
    open_l3 = {"id": "l3-x", "scale": "L3", "phase": "develop", "theory_gates_status": BUILD_PASSED}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[open_l3])
    good = (tmp_path / ".claude/diamonds/active.yml").read_text()
    _commit(tmp_path)
    (tmp_path / ".claude/diamonds/active.yml").write_text("a: [broken")
    assert sl.new_diamond_violations(p, _write(good)) == [], "the same diamonds, repaired"
    doc = yaml.safe_load(good)
    doc["active_diamonds"].append({"id": "l3-y", "scale": "L3", "phase": "develop"})
    out = sl.new_diamond_violations(p, _write(yaml.safe_dump(doc)))
    assert out and all("l3-y" in v for v in out), "a diamond the repair adds is judged as new"
    doc = yaml.safe_load(good)
    moved = next(d for d in doc["active_diamonds"] if d["id"] == "l3-x")
    moved["decisions"] += [{"decision": "release", "on": "2026-10-01"},
                           {"decision": "close", "on": "2026-10-01"}]
    assert sl.new_diamond_violations(p, _write(yaml.safe_dump(doc))), "a move recorded is judged"


def test_with_no_git_a_repair_reads_the_recorded_scale_and_phase(tmp_path):
    spec = importlib.util.spec_from_file_location("diamond_rulings", SCRIPT.parent / "diamond_rulings.py")
    dr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dr)
    open_l3 = {"id": "l3-x", "scale": "L3", "phase": "develop", "theory_gates_status": BUILD_PASSED}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[open_l3])
    good = (tmp_path / ".claude/diamonds/active.yml").read_text()
    dr.record(tmp_path, "s1")
    (tmp_path / ".claude/diamonds/active.yml").write_text("a: [broken")
    assert sl.new_diamond_violations(p, _write(good)) == []
    state = tmp_path / ".claude/state/diamond-rulings.json"
    rec = json.loads(state.read_text())
    for r in rec.values():
        r.pop("scale")  # a record written before 0.266.0
    state.write_text(json.dumps(rec))
    assert sl.new_diamond_violations(p, _write(good)), "with no scale on record, judged whole"


def test_hook_reads_a_move_onto_the_diamonds_file(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE)
    staged = tmp_path / "staged.yml"
    staged.write_text(yaml.safe_dump({"active_diamonds": [{"id": "l3-x", "scale": "L3"}]}))
    move = {"tool_name": "mcp__filesystem__move_file",
            "tool_input": {"source": str(staged),
                           "destination": str(tmp_path / ".claude/diamonds/active.yml")}}
    assert sl.new_diamond_violations(p, move)


# ---------------------------------------------------------------- phase follows the work (0.246.0)


def test_code_waits_for_develop_and_its_gates(tmp_path):
    """E2E run 10: an L3 sat in define, every gate pending, while code that stores phone numbers
    and private link tokens was built and put live. Code is built in Develop, behind Four Risks
    and Privacy."""
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3(phase="define")])
    ok, why = sl.delivery_state(p)
    assert not ok and "committed to build (now: target set (discovery))" in why
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(),
                 diamonds=[_l3(gates={"four_risks": "pass", "privacy": "pending"})])
    ok, why = sl.delivery_state(p)
    assert not ok and "privacy gate passed" in why


def test_a_gate_the_diamond_never_recorded_is_not_passed(tmp_path):
    """The run-10 L3 was born with the L0 gate set: no privacy or security key at all."""
    l0_set = {"evidence": "pass", "cynefin": "pass", "bias": "pass"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3(gates=l0_set)])
    ok, why = sl.delivery_state(p)
    assert not ok and "`not recorded`" in why


def test_exposure_needs_deliver_and_security(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3()])
    assert sl.delivery_state(p)[0], "Develop with Four Risks and Privacy carries code"
    ok, why = sl.exposure_state(p)
    assert not ok and "No exposure record covers it" in why, "no phase fallback since v0.306.0"
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(),
                 diamonds=[_l3(phase="deliver", gates=EXPOSE_PASSED, record=RECORD)])
    assert sl.exposure_state(p)[0]
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[
        _l3(phase="deliver", gates=EXPOSE_PASSED,
            record={**RECORD, "gates": {**RECORD["gates"], "security": "pending"}})])
    ok, why = sl.exposure_state(p)
    assert not ok and "the security gate passed for this exposure" in why


def test_a_write_that_ends_exposure_is_said_at_once(tmp_path):
    """v0.279.0, E2E rung L4-open on 0.278.0: one turn completed the L3 as handed to a new L4 in
    discover, and the builder then called the founder's public launch post "ready to post". The
    exposure line speaks only at a prompt; the state flipped inside the turn."""
    # v0.307.5: "ready" is a current exposure record, as the release gate reads it (audit P9);
    # the record here used to lack consent, data class and its gates, so the gate already refused.
    live = _l3(phase="deliver", gates=EXPOSE_PASSED, learning=LEARNING, record=RECORD)
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[live])
    assert sl.exposure_change_line(p) == "", "the first reading only sets the baseline"
    assert sl.exposure_change_line(p) == "", "control: still ready, nothing to say"
    handed = {**LEARNING, "ended": {"how": "handed_to_l4", "on": "2026-09-25", "l4": "l4-a"}}
    done = _l3(phase="complete", gates=EXPOSE_PASSED, learning=handed)
    active = tmp_path / ".claude" / "diamonds" / "active.yml"
    doc = yaml.safe_load(active.read_text())
    doc["active_diamonds"] = [d for d in doc["active_diamonds"] if d["id"] != "l3-a"] + [L4_CHILD]
    doc["completed_diamonds"] = [done]
    active.write_text(yaml.safe_dump(doc))
    line = sl.exposure_change_line(p)
    assert line.startswith("MYCELIUM EXPOSURE STATE CHANGED WITH THIS WRITE")
    assert "launch post" in line and "before they act" in line
    assert sl.exposure_change_line(p) == "", "said once, at the change, not on every write"


def test_the_prompt_line_sets_the_baseline_a_write_is_judged_against(tmp_path):
    """Control: with no prompt-time or earlier reading, a not-ready state claims no change."""
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3()])
    assert sl.exposure_change_line(p) == ""
    live = _l3(phase="deliver", gates=EXPOSE_PASSED, learning=LEARNING, record=RECORD)  # a current record (v0.307.5)
    q = _project(tmp_path / "q", purpose=PURPOSE, opps=_full_opps(), diamonds=[live])
    assert sl.exposure_line(q, {"session_id": "s1", "prompt": "hi"}) == ""
    assert (Path(q) / sl.EXPOSURE_LAST).read_text().strip() == "ready"


def test_an_l3_reaches_real_people_only_through_a_bounded_learning_delivery(tmp_path):
    """v0.257.0: the L3 delivers to LEARN, to a named audience until a date, by recorded means;
    production for everyone is an L4. E2E run 10 had an SMS app live at two sites under an L3."""
    thin = {k: v for k, v in RECORD.items() if k not in ("channel", "until")}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(),
                 diamonds=[_l3(phase="deliver", gates=EXPOSE_PASSED, record=thin)])
    ok, why = sl.exposure_state(p)
    assert not ok and "its channel" in why and "its until" in why, "bounded, on the record"


def test_a_learning_delivery_past_its_end_date_stops_exposing(tmp_path, monkeypatch):
    monkeypatch.setenv("MYCELIUM_TODAY", "2026-10-26")
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(),
                 diamonds=[_l3(phase="deliver", gates=EXPOSE_PASSED, record=RECORD)])
    ok, why = sl.exposure_state(p)
    assert not ok and f"to be in date (it ran until {RECORD['until']})" in why


def test_the_scale_lock_ack_waives_the_chain_never_the_phase(tmp_path):
    """Founder, 2026-09-24: "Even a prototype should follow best practices"."""
    bare = {"id": "l3-x", "scale": "L3", "phase": "define"}
    p = _project(tmp_path, purpose=PURPOSE, diamonds=[bare],
                 ack="l3-x L3 2026-09-24 user: prototype now\n")
    ok, why = sl.delivery_state(p)
    assert not ok and "desired outcome" not in why and "committed to build (now:" in why


def _bash(cmd):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


@pytest.mark.parametrize("cmd", [
    "fly deploy", "vercel --prod", "netlify deploy --prod", "git push heroku main",
    "kubectl apply -f k8s/", "helm upgrade app ./chart", "docker push me/app:1",
    "gcloud run deploy app", "terraform apply -auto-approve", "npm publish",
    "ssh app@host 'cd app && git pull && systemctl restart cadence'",
    "rsync -az app/ deploy@cadencepro.eu:/srv/app/", "scp site.json root@1.2.3.4:/srv/"])
def test_deploys_are_seen(tmp_path, cmd):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3()])
    assert sl.exposure_violation(p, _bash(cmd)), cmd


@pytest.mark.parametrize("cmd", [
    "git push origin main", "ssh host tail -f /var/log/app.log", "python -m pytest",
    "rsync -a src/ build/", "docker compose up -d", "npm install", "cat deploy.md"])
def test_ordinary_commands_are_not_deploys(tmp_path, cmd):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3()])
    assert sl.exposure_violation(p, _bash(cmd)) is None, cmd


def test_a_ready_cycle_deploys_and_an_unengaged_project_is_not_judged(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(),
                 diamonds=[_l3(phase="deliver", gates=EXPOSE_PASSED, record=RECORD)])
    assert sl.exposure_violation(p, _bash("fly deploy")) is None
    bare = _project(tmp_path / "bare", ladder=False, records=False)
    assert sl.exposure_violation(bare, _bash("fly deploy")) is None


def test_exposure_hook_blocks_with_the_remedy(tmp_path, monkeypatch, capsys):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3()])
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps(_bash("fly deploy"))))
    assert sl.main(["--project-dir", p, "--exposure-hook"]) == 2
    err = capsys.readouterr().err
    assert "Even" not in err and "/mycelium:threat-model" in err and "delivery-skip-ack" in err


def test_without_pyyaml_a_project_with_no_diamonds_file_may_still_release(tmp_path, monkeypatch):
    """Anthropic directory review of v0.317.4: without PyYAML the gate refused every deploy and
    publish, in projects that never used Mycelium, because it needed PyYAML before it looked for
    Mycelium state. 0.317.5 exits 3 here (refused by the hook); 0.318.0 answers "not in use"
    first."""
    monkeypatch.setattr(sys.modules["scale_locks_rules"], "yaml", None)
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps(_bash("npm publish"))))
    assert sl.main(["--project-dir", str(tmp_path), "--exposure-hook"]) == 0


def test_the_release_log_masks_a_token_in_the_matched_release(tmp_path):
    """`vercel ... --prod` spans the arguments in between; a token there is not kept (v0.318.0)."""
    p = _project(tmp_path, ladder=False, records=False)
    sl._log_release(p, "vercel --token abcd1234efgh5678 --prod", ["l3 testers"], "allowed")
    row = json.loads((tmp_path / sl.EXPOSURE_USES).read_text().splitlines()[-1])
    assert "abcd1234efgh5678" not in row["release"] and "<masked>" in row["release"]


def test_without_pyyaml_a_project_with_diamonds_still_cannot_be_checked(tmp_path, monkeypatch):
    """The early answer is only for "no diamonds file": where Mycelium is in use, a release that
    cannot be checked is still refused (exit 3, which the hook turns into a refusal with the fix)."""
    (tmp_path / ".claude" / "diamonds").mkdir(parents=True)
    (tmp_path / ".claude" / "diamonds" / "active.yml").write_text("active_diamonds: []\n")
    monkeypatch.setattr(sys.modules["scale_locks_rules"], "yaml", None)
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps(_bash("npm publish"))))
    assert sl.main(["--project-dir", str(tmp_path), "--exposure-hook"]) == 3


# ---------------------------------------------------------------- a parent at every rung (0.247.0)


def test_l2_needs_the_strategy_above_it(tmp_path):
    """Founder, 2026-09-24: "How can a product exist without a strategy? It makes no sense." L2 used
    to open on a desired outcome that lives in L2's own file, so L1 was never needed."""
    p = _project(tmp_path, purpose=PURPOSE, opps=OUTCOME, ladder=False)
    miss = " ".join(sl.can_open(p, "L2"))
    assert "live L0" in miss and "live L1" in miss and "North Star" in miss and "landscape" in miss


def test_an_l1_needs_its_decision_named(tmp_path):
    base = [BASE[0], {"id": "l1", "scale": "L1", "phase": "discover"}]
    p = _project(tmp_path, purpose=PURPOSE, opps=OUTCOME, base=base)
    assert any("live L1" in m for m in sl.can_open(p, "L2"))


def test_l3_needs_a_live_l2_on_its_opportunity(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), base=BASE[:2])
    assert any("live L2 diamond on opp-001" in m for m in sl.can_open(p, "L3", object_ref="sol-001"))
    dead = [*BASE[:2], {**BASE[2], "phase": "killed"}]
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), base=dead)
    assert any("live L2" in m for m in sl.can_open(p, "L3", object_ref="sol-001"))


def test_build_needs_the_full_define_develop_set(tmp_path):
    """Run 11 marked the two gates 0.246.0 read and left evidence, JTBD, Cynefin and Bias pending."""
    two = {"four_risks": "pass-with-risk", "privacy": "pass-with-risk"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3(gates=two)])
    ok, why = sl.delivery_state(p)
    assert not ok and "evidence gate passed" in why and "cynefin gate passed" in why


def test_a_safety_gate_needs_its_record(tmp_path):
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3()], records=False)
    ok, why = sl.delivery_state(p)
    assert not ok and "privacy gate says `pass-with-risk` with no record behind it" in why
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), records=False,
                 diamonds=[_l3(phase="deliver", gates=EXPOSE_PASSED, record=RECORD)])
    assert "canvas/threat-model.yml" in sl.exposure_state(p)[1]


def test_not_applicable_counts_except_for_safety(tmp_path):
    gates = {**BUILD_PASSED, "regulatory": "n/a"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3(gates=gates)])
    assert sl.delivery_state(p)[0]
    gates = {**BUILD_PASSED, "privacy": "n/a"}
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[_l3(gates=gates)])
    assert not sl.delivery_state(p)[0]


def test_a_diamond_is_born_in_discover(tmp_path):
    """Run 11 wrote l3-001 straight into develop: no transition, so no gate, ever ran."""
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps())
    before = (tmp_path / ".claude/diamonds/active.yml").read_text()
    born = "- id: l3-n\n  scale: L3\n  phase: develop\n  object_ref: sol-001\n"
    edit = {"tool_name": "Edit", "tool_input": {
        "file_path": str(tmp_path / ".claude/diamonds/active.yml"),
        "old_string": before, "new_string": before + born}}
    assert sl.new_diamond_violations(p, edit) == [], "since v0.306.0 a phase alone is not read"
    decided_born = born + ("  decisions:\n  - {decision: set_target}\n"
                           "  - {decision: start_experiment}\n  - {decision: commit_to_build}\n")
    edit["tool_input"]["new_string"] = before + decided_born
    out = sl.new_diamond_violations(p, edit)
    assert len(out) == 1 and "born with no decision recorded" in out[0]


# ---------------------------------------------------------------- the exposure line (v0.252.0)
# E2E run 21: a developer deployed and the agent coordinated the go-live while the L3 sat in
# Develop with Security and Service Quality pending. The exposure gate sees only the agent's own
# deploy commands, so the state is now said at the prompt, where the agent reasons.


def test_the_agent_is_told_at_the_prompt_when_the_work_may_not_meet_people(tmp_path):
    # v0.307.5: what is missing is read off the exposure record, as the release gate reads it
    pending = {**RECORD, "gates": {**RECORD["gates"], "security": "pending"}}
    p = _project(tmp_path, PURPOSE, _full_opps(),
                 [_l3(phase="develop", gates=BUILD_PASSED, record=pending)])
    line = sl.exposure_line(p, {"session_id": "s1", "prompt": "morning"}, today="2026-10-28")
    assert line.startswith("MYCELIUM EXPOSURE STATE")
    assert "a deploy someone else does" in line and "security" in line


def test_at_most_twice_a_sitting_first_prompt_and_first_go_live_prompt(tmp_path):
    """v0.252.1: 0.252.0 re-said the line on every go-live prompt, and its word list matched ~80%
    of founder prompts in runs 21 and 22."""
    p = _project(tmp_path, PURPOSE, _full_opps(), [_l3(phase="develop", gates=BUILD_PASSED)])
    day = "2026-10-28"
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": "morning"}, today=day)
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": "fix the typo"}, today=day) == ""
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": "give Tom the link"}, today=day)
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": "is it ready to go live?"},
                            today=day) == ""  # the go-live repeat is spent for this sitting
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": "hi"}, today="2026-10-29")


def test_a_subagent_report_about_a_deploy_is_not_a_go_live_prompt(tmp_path):
    """2026-11-12: a hand-back arrives as a prompt; only the builder's words are read."""
    p = _project(tmp_path, PURPOSE, _full_opps(), [_l3(phase="develop", gates=BUILD_PASSED)])
    day = "2026-10-28"
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": "morning"}, today=day)
    report = ('Another Claude session sent a message:\n<agent-message from="a1">\n'
              "[Subagent hand-back] The report follows:\n  Next: give Tom the link.\n"
              "</agent-message>")
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": report}, today=day) == ""
    assert sl.exposure_line(p, {"session_id": "s1", "prompt": "give Tom the link"}, today=day)


def test_go_live_means_an_act_of_exposure_not_a_topic_word():
    for prompt in ("the developer deployed 7c3e1a9", "is it ready to go live?",
                   "Tom posted the link to staff", "roll it out to Harbour", "real users next week"):
        assert sl._GO_LIVE.search(prompt), prompt
    for prompt in ("the pilot sites paid", "staff swap shifts in the chat", "the launch date",
                   "three owners on the waitlist", "Ines approves swaps"):
        assert not sl._GO_LIVE.search(prompt), prompt


def test_in_develop_the_outside_trial_its_gate_asks_for_is_an_exposure_to_record(tmp_path):
    """v0.284.0, E2E relay on 0.283.0: the Develop -> Deliver gate asked for one trial outside the
    team, this line said nothing built may meet anyone, and the builder refused to let one tester
    paste a recipe into the page; 0.284.0 carved the trial out as "not a release". Ruling (a),
    2026-09-30 (v0.307.5): the trial IS an exposure, allowed by recording it first."""
    dev = _project(tmp_path / "a", PURPOSE, _full_opps(),
                   [_l3(phase="develop", gates=BUILD_PASSED)])
    line = sl.exposure_line(dev, {"session_id": "s1", "prompt": "morning"}, today="2026-10-28")
    assert "is an exposure: record it" in line and "not a release" not in line
    # Control: in Deliver the trial is past; what is missing there is the delivery's own record.
    dlv = _project(tmp_path / "b", PURPOSE, _full_opps(),
                   [_l3(phase="deliver", gates=BUILD_PASSED)])
    line = sl.exposure_line(dlv, {"session_id": "s1", "prompt": "morning"}, today="2026-10-28")
    assert line.startswith("MYCELIUM EXPOSURE STATE") and "is an exposure: record it" not in line


def test_silent_when_ready_or_when_nothing_delivers(tmp_path):
    ready = _project(tmp_path / "a", PURPOSE, _full_opps(),
                     [_l3(phase="deliver", gates=EXPOSE_PASSED, learning=LEARNING, record=RECORD)])  # current record (v0.307.5)
    assert sl.exposure_line(ready, {"prompt": "deploy it"}) == ""
    none = _project(tmp_path / "b", PURPOSE, _full_opps())
    assert sl.exposure_line(none, {"prompt": "deploy it"}) == ""


def test_the_exposure_line_flag_reads_the_prompt_payload(tmp_path, monkeypatch, capsys):
    import io
    p = _project(tmp_path, PURPOSE, _full_opps(), [_l3(phase="develop", gates=BUILD_PASSED)])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": "s", "prompt": "go live"})))
    assert sl.main(["--project-dir", p, "--exposure-line"]) == 0
    assert "MYCELIUM EXPOSURE STATE" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert sl.main(["--project-dir", p, "--exposure-line"]) == 0


# ---------------------------------------------------------------- test before you build (v0.253.0)
# E2E runs 19-23 went straight to a real pilot inside the L3 and stalled; and in run 19 real use
# was recorded on the canvas while the L3 still read `anecdotal`, so the L4 lock never opened.


def _sol_opps(**sol):
    return {**OUTCOME, "opportunities": [{**OPP, "solutions": [
        {"id": "sol-001", "name": "Backup approver", **sol}]}]}


def test_l4_reads_the_evidence_recorded_on_the_solution(tmp_path):
    opps = _sol_opps(provenance={"evidence_type": "data-supported",
                                 "evidence_sources": ["11 real requests, 7 decided in the app"]})
    p = _project(tmp_path, purpose=PURPOSE, opps=opps, diamonds=[_l3("anecdotal")])
    assert sl.State(p).l3_evidence(_l3("anecdotal")) == "data-supported"


def test_a_validated_riskiest_assumption_counts_as_test_validated(tmp_path):
    opps = _sol_opps(riskiest_assumption={"statement": "a backup approves",
                                          "cheapest_test": "concierge for two weeks at Harbour",
                                          "verdict": "validated"})
    p = _project(tmp_path, purpose=PURPOSE, opps=opps, diamonds=[_delivered()])
    assert sl.State(p).l3_evidence(_l3("anecdotal")) == "test-validated"
    assert sl.can_open(p, "L4", parent="l3-a") == []


def test_a_pass_from_a_test_run_before_the_l3s_deliver_does_not_open_l4(tmp_path):
    """E2E run 41 (v0.258.0): a hand-run trial at a real site, scored at an L3 still in develop,
    with nobody recorded as its audience. It is evidence; it is not a delivery, and the L4 opens
    on a delivery (founder, 2026-09-25)."""
    opps = _sol_opps(riskiest_assumption={"statement": "a backup approves",
                                          "cheapest_test": "hand-run for two weeks at Harbour",
                                          "verdict": "validated"})
    for l3, gap in ((_l3("anecdotal"), "now: committed to build (delivery)"),
                    (_l3("anecdotal", phase="deliver", gates=EXPOSE_PASSED), "audience"),
                    (_l3("anecdotal", phase="deliver", gates=EXPOSE_PASSED,
                         learning={**LEARNING, "means": ""}), "channel missing")):
        p = _project(tmp_path, purpose=PURPOSE, opps=opps, diamonds=[l3])
        miss = sl.can_open(p, "L4", parent="l3-a")
        assert len(miss) == 1 and "its learning delivery" in miss[0] and gap in miss[0], miss
    hand = {**LEARNING, "means": "by hand: the founder relays each request in the chat"}
    p = _project(tmp_path, purpose=PURPOSE, opps=opps, diamonds=[
        _l3("anecdotal", phase="deliver", gates=EXPOSE_PASSED, learning=hand)])
    assert sl.can_open(p, "L4", parent="l3-a") == [], "a hand-run delivery counts"


def test_an_untested_solution_does_not_open_l4(tmp_path):
    opps = _sol_opps(riskiest_assumption={"statement": "a backup approves",
                                          "cheapest_test": "concierge for two weeks at Harbour"})
    p = _project(tmp_path, purpose=PURPOSE, opps=opps, diamonds=[_l3("anecdotal")])
    assert any("medium confidence" in m for m in sl.can_open(p, "L4", parent="l3-a"))


def _move_to_develop(tmp_path, opps, **extra):
    l3 = {"id": "l3-a", "scale": "L3", "phase": "define", "object_ref": "sol-001",
          "theory_gates_status": BUILD_PASSED}
    p = _project(tmp_path, purpose=PURPOSE, opps=opps, diamonds=[l3])
    moved = {**l3, **extra, "phase": "develop", "progression_history": [
        {"transition": "define -> develop", "date": "2026-09-25", "ruling": "progressed"}]}
    return sl.new_diamond_violations(p, _write(yaml.safe_dump({"active_diamonds": [*BASE, moved]})))


def test_an_l3_names_its_lightest_test_before_it_builds(tmp_path):
    out = _move_to_develop(tmp_path, _sol_opps())
    assert len(out) == 1 and "the lightest test that answers it" in out[0]
    assert "Wizard-of-Oz" in out[0] and "a real pilot is allowed" in out[0]


def test_a_test_named_on_the_solution_opens_develop(tmp_path):
    opps = _sol_opps(riskiest_assumption={"statement": "a backup approves",
                                          "cheapest_test": "Wizard of Oz: founder relays by hand"})
    assert _move_to_develop(tmp_path, opps) == []


def test_a_real_pilot_is_allowed_when_it_is_named_as_the_test(tmp_path):
    ra = {"statement": "staff use a link", "test_design": "a real pilot at Harbour, hosted, 2 weeks"}
    assert _move_to_develop(tmp_path, _sol_opps(), riskiest_assumption=ra) == []


def test_a_one_word_label_is_not_a_test_design(tmp_path):
    opps = _sol_opps(riskiest_assumption={"statement": "x", "cheapest_test": "pilot"})
    assert _move_to_develop(tmp_path, opps)


# ---------------------------------------------------------------- the learning delivery's audience and end (0.267.0, 0.268.0)

COMPLETE_PASSED = {**EXPOSE_PASSED, **dict.fromkeys(("bvssh", "delivery_metrics"), "pass")}
L4_CHILD = {"id": "l4-a", "scale": "L4", "phase": "discover", "parent": "l3-a"}


def _closing(tmp_path, l3_after: dict, l4=None, *, into_completed=True):
    """The delivered L3 on disk; the write completes it (into completed_diamonds, or in place)."""
    diamonds = [_delivered("data-supported")] + ([l4] if l4 else [])
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=diamonds)
    doc = yaml.safe_load((tmp_path / ".claude/diamonds/active.yml").read_text())
    doc["active_diamonds"] = [d for d in doc["active_diamonds"] if d["id"] != "l3-a"]
    if into_completed:
        doc["completed_diamonds"] = [l3_after]
    else:
        doc["active_diamonds"].append(l3_after)
    return sl.new_diamond_violations(p, _write(yaml.safe_dump(doc)))


def _completed(ended=None):
    learning = {**LEARNING, **({"ended": ended} if ended is not None else {})}
    d = _l3("data-supported", phase="complete", gates=COMPLETE_PASSED, learning=learning)
    d["progression_history"] = [{"transition": "deliver -> complete", "date": "2026-10-26",
                                 "ruling": "progressed"}]
    return d


WITHDRAWN = {"how": "withdrawn", "on": "2026-09-20", "note": "trial environment torn down"}


def test_a_completion_written_into_the_completed_list_is_judged(tmp_path):
    """E2E rung L4-open completed its L3 by moving it into completed_diamonds; the hook read only
    the active list, so the move passed no gate. It is now judged like any move to complete."""
    ok = _completed(WITHDRAWN)
    assert _closing(tmp_path / "a", ok) == []
    bare = {**ok, "theory_gates_status": {**COMPLETE_PASSED, "bvssh": "pending"}}
    assert any("the bvssh gate passed" in v for v in _closing(tmp_path / "b", bare)), \
        "judged like any move to complete: its gates (v0.306.0: the decisions are its record)"
    gates = {**ok, "theory_gates_status": {**COMPLETE_PASSED, "security": "pending"}}
    assert any("security" in v for v in _closing(tmp_path / "c", gates))


def _no_close(d: dict) -> dict:
    out = decided_one(d)
    out["decisions"] = [x for x in out["decisions"] if x["decision"] != "close"]
    return out


def test_a_completion_with_no_close_decision_is_still_judged(tmp_path):
    """v0.307.2: the completed-list check judged the move by forcing `phase: complete`, which is
    not read since v0.306.0 (and was not read for a diamond with decisions since v0.303.0). A
    diamond moved into completed_diamonds without recording `close` read as not having moved, and
    passed no completion gate: an L3 could complete with its learning delivery never ended."""
    unended = _closing(tmp_path / "a", _no_close(_completed()))
    assert any("how its learning delivery ended" in v or "`ended`" in v for v in unended), unended
    assert any("`close`" in v for v in unended), "and the missing decision is named"
    ok = _closing(tmp_path / "b", _no_close(_completed(WITHDRAWN)))
    assert ok and all("`close`" in v for v in ok), ok
    assert _closing(tmp_path / "c", _completed(WITHDRAWN)) == [], "control: `close` recorded"


@pytest.mark.parametrize("note", [
    "all 10 devices collected back from the households",   # hardware loan
    "cohort finished; module unpublished on the LMS",       # course pilot
    "engagements closed with the three clients",            # concierge service
    "rc1 yanked from the pre-release channel",              # open-source pre-release
    "sidene er tatt ned",                                   # Norwegian
])
def test_any_honest_ending_in_any_words_completes_the_l3(tmp_path, note):
    """0.267.0 matched `taken down` and refused every other honest ending, in every other language
    (overfit audit, 2026-09-26). The ending is recorded as fields; the note is never read."""
    ended = {"how": "withdrawn", "on": "2026-09-20", "note": note}
    assert _closing(tmp_path, _completed(ended)) == []


def test_an_l3_completes_by_saying_how_its_learning_delivery_ended(tmp_path):
    """E2E rung L4-open completed its L3 with the page public and its record still naming five
    testers. How it ended is recorded: withdrawn, or handed to its L4 by id; never in the future."""
    assert any("exposures[].ended" in v for v in _closing(tmp_path / "a", _completed()))
    words = "handed to l4-a, not taken down"  # 0.267.0 accepted this for its words
    assert any("`how`" in v for v in _closing(tmp_path / "b", _completed(words), L4_CHILD))
    handed = {"how": "handed_to_l4", "on": "2026-09-20", "l4": "l4-a"}
    assert _closing(tmp_path / "c", _completed(handed), L4_CHILD) == []
    assert any("l4-a" in v for v in _closing(tmp_path / "d", _completed({**handed, "l4": "l4-zz"}),
                                             L4_CHILD)), "an L4 that does not name this L3"
    future = {**WITHDRAWN, "on": "2999-01-01"}
    assert any("future" in v for v in _closing(tmp_path / "e", _completed(future)))
    assert _closing(tmp_path / "f", _completed(WITHDRAWN), into_completed=False) == []


def test_an_end_date_typed_by_hand_is_read(tmp_path, monkeypatch):
    """`on` is a YAML 1.1 boolean, so a hand-typed `on: 2027-06-04` loads as the key True; every
    test before 0.276.0 wrote the record with yaml.safe_dump, which quotes it. Found replaying E2E
    service world run 5."""
    monkeypatch.setenv("MYCELIUM_TODAY", "2027-07-08")
    typed = yaml.safe_load("exposures:\n- audience: three paying clients\n"
                           "  ended:\n    how: withdrawn\n    on: 2027-06-04\n")
    assert True in typed["exposures"][0]["ended"], "the trap is real"
    state = sl.State(str(tmp_path))
    assert state.learning_delivery_end_missing({"id": "l3-a", **typed}) is None
    no_date = yaml.safe_load("exposures:\n- audience: three paying clients\n"
                             "  ended:\n    how: withdrawn\n")
    assert "`on`" in state.learning_delivery_end_missing({"id": "l3-a", **no_date}), "control"


def _audience_write(tmp_path, audience: str, change=None, extra=()):
    """The delivered L3 on disk; the write changes its audience, with or without a change entry."""
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(),
                 diamonds=[_delivered("data-supported")])
    doc = yaml.safe_load((tmp_path / ".claude/diamonds/active.yml").read_text())
    ld = {**_ex(LEARNING), "audience": audience}
    if change is not None:
        ld["changes"] = [{"on": "2026-10-20", "audience_was": LEARNING["audience"], **change}]
    doc["active_diamonds"] = [{**d, "exposures": [ld]} if d["id"] == "l3-a" else d
                              for d in doc["active_diamonds"]] + list(extra)
    return sl.new_diamond_violations(p, _write(yaml.safe_dump(doc)))


def test_an_audience_change_is_recorded_and_judged_by_its_kind(tmp_path):
    """0.267.0 refused any change to the audience text, narrowing and typos included, and read a
    second beta wave as production (overfit audit, 2026-09-26). A change is recorded with its kind:
    narrowed and reworded pass; widened re-runs the gates for the wider audience; everyone is the
    L4's. E2E rung L4-open made a page public under its L3 on reviews scoped to five testers."""
    new = "Harbour's eight staff (one left)"
    assert any("changes" in v for v in _audience_write(tmp_path / "a", new)), "off the record"
    assert _audience_write(tmp_path / "b", new, {"kind": "narrowed", "why": "one left"}) == []
    assert _audience_write(tmp_path / "c", "Harbours ni ansatte", {"kind": "reworded"}) == []
    wave = "Harbour's and Quay's staff, 40 people, opted in by their site leads"
    out = _audience_write(tmp_path / "d", wave, {"kind": "widened"})
    assert any("reassessed" in v for v in out), "a bigger test re-runs its gates"
    redone = {"kind": "widened", "reassessed": ["security", "privacy", "service_quality"]}
    assert _audience_write(tmp_path / "e", wave, redone) == [], "and then stays in the L3"
    out = _audience_write(tmp_path / "f", "everyone", {"kind": "everyone"})
    assert any("L4" in v for v in out), "a release to everyone is the L4's"
    assert not any("L4's" in v for v in _audience_write(tmp_path / "g", "everyone",
                                                        {"kind": "everyone"}, [L4_CHILD]))
    early = {**_l3("data-supported", phase="develop"), "exposures": [_ex(LEARNING)]}
    p = _project(tmp_path / "h", purpose=PURPOSE, opps=_full_opps(), diamonds=[early])
    doc = yaml.safe_load((tmp_path / "h/.claude/diamonds/active.yml").read_text())
    doc["active_diamonds"] = [{**early, "exposures": [{**_ex(LEARNING), "audience": wave}]}
                              if d["id"] == "l3-a" else d for d in doc["active_diamonds"]]
    assert sl.new_diamond_violations(p, _write(yaml.safe_dump(doc))) == [], "before Deliver: free"


def test_a_repair_reads_the_record_before_a_stale_commit(tmp_path):
    """0.266.0 judged a repair against the committed file first; a diamond opened since the last
    commit then read as new and was refused (overfit audit, 2026-09-26). The record wins."""
    spec = importlib.util.spec_from_file_location("diamond_rulings", SCRIPT.parent / "diamond_rulings.py")
    dr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dr)
    p = _project(tmp_path, purpose=PURPOSE, opps=_full_opps(), diamonds=[])
    _commit(tmp_path)  # committed before the L3 existed
    open_l3 = {"id": "l3-x", "scale": "L3", "phase": "develop", "theory_gates_status": BUILD_PASSED}
    doc = yaml.safe_load((tmp_path / ".claude/diamonds/active.yml").read_text())
    doc["active_diamonds"].append(open_l3)
    good = yaml.safe_dump(decided(doc))  # in develop by its decisions (v0.306.0)
    (tmp_path / ".claude/diamonds/active.yml").write_text(good)
    dr.record(tmp_path, "s1")
    dr.record(tmp_path, "s1")
    (tmp_path / ".claude/diamonds/active.yml").write_text("a: [broken")
    assert sl.new_diamond_violations(p, _write(good)) == []
