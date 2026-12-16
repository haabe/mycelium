"""The steps after the interview lead to diamonds the entry locks open (v0.338.5).

`after-the-interview.md` told the agent to put the L2 on an opportunity and to move diamonds through
phases retired in 0.306.0. This builds the chain the text now describes and asks the real locks, and
checks that the old instructions are gone.
"""
import importlib.util
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
PARTS = PLUGIN / "skills" / "interview"
_spec = importlib.util.spec_from_file_location("scale_locks", PLUGIN / "scripts" / "scale_locks.py")
sl = importlib.util.module_from_spec(_spec)
sys.modules["scale_locks"] = sl
_spec.loader.exec_module(sl)


def _build(tmp_path, *, l2_open=True, target=True):
    canvas, diamonds = tmp_path / ".claude" / "canvas", tmp_path / ".claude" / "diamonds"
    canvas.mkdir(parents=True)
    diamonds.mkdir(parents=True)
    files = {
        "purpose.yml": {"why": "Swaps are approved in one place so nobody relays them by hand",
                        "who": {"description": "Shift leads at small cafes"}},
        "north-star.yml": {"metric": {"name": "swaps settled per week"}},
        "landscape.yml": {"components": [{"id": "comp-001", "name": "group chat"}]},
        "opportunities.yml": {
            "desired_outcomes": [{"id": "out-001", "metric": "shift leads settle swaps without a call",
                                  "north_star_input_ref": "swaps settled per week", "set_by": "l1"}],
            "opportunities": [{"id": "opp-001", "name": "Approver is off", "status": "open",
                               "rolls_up_to": "out-001",
                               "provenance": {"evidence_type": "anecdotal",
                                              "evidence_sources": ["interview-2026-12-01-shift-lead"],
                                              "source_classes": ["external_human"]}}]},
    }
    for name, body in files.items():
        (canvas / name).write_text(yaml.safe_dump(body))
    l2 = {"id": "l2", "scale": "L2", "parent": "l1", "object_ref": "out-001"}
    if target:
        l2["target"] = {"opportunity": "opp-001", "chosen_on": "2026-12-02", "compared": "none yet",
                        "why": "the only one with a story behind it"}
    (diamonds / "active.yml").write_text(yaml.safe_dump({"active_diamonds": [
        {"id": "l0", "scale": "L0"},
        {"id": "l1", "scale": "L1", "parent": "l0", "object_ref": "lead with small cafes"},
        *([l2] if l2_open else [])]}))
    return str(tmp_path)


def test_the_chain_in_the_text_opens(tmp_path):
    before = _build(tmp_path / "before", l2_open=False)
    assert sl.can_open(before, "L2", object_ref="out-001", parent="l1") == []
    after = _build(tmp_path / "after")
    assert sl.can_open(after, "L3", object_ref="opp-001", parent="l2") == []


def test_control_without_the_target_the_l2_hands_nothing_down(tmp_path):
    assert sl.can_open(_build(tmp_path, target=False), "L3", parent="l2")


def test_control_an_l2_that_does_not_name_its_l1_is_refused(tmp_path):
    missing = sl.can_open(_build(tmp_path, l2_open=False), "L2", object_ref="out-001")
    assert any("`parent`" in m for m in missing)


def test_no_interview_file_moves_a_diamond_through_a_retired_phase():
    old = re.compile(r"phase discover|born in discover|progress it to \*\*|and to \*\*Deliver", re.IGNORECASE)
    found = [f"{f.name}: {m.group(0)}"
             for f in sorted(PARTS.glob("*.md")) for m in old.finditer(f.read_text(encoding="utf-8"))]
    assert found == []


def test_the_l2_sits_on_an_outcome_and_the_l3_decisions_are_named():
    text = (PARTS / "after-the-interview.md").read_text(encoding="utf-8")
    assert "`object_ref` the outcome's id, `parent` the L1" in text and "`object_ref` the opportunity id" not in text
    for decision in ("set_target", "start_experiment", "commit_to_build", "release"):
        assert f"`{decision}`" in text


def test_the_depth_question_offers_the_job_and_says_topics():
    text = (PARTS / "go-deeper.md").read_text(encoding="utf-8")
    question = text.split("How deep?")[1].split("Heuristic table")[0]
    assert "pick specific topics: the job" in question and "phases" not in question
