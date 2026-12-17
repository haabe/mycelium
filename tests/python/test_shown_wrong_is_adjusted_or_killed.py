"""Work shown wrong is adjusted or killed, never closed, and no L4 opens on it (v0.339.0).

Assumption test 2026-12-16: an L3 whose kill criterion had fired, recorded as closed with no verdict
on its solution, opened an L4. The rest of the chain is complete here, so only the ending decides.
"""
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
sys.path.insert(0, str(PLUGIN / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import check_scale_occupancy as occ  # noqa: E402
import derive_closing_path as dcp  # noqa: E402
import scale_locks as sl  # noqa: E402
from test_interview_handoff_opens_the_chain import _build  # noqa: E402

GATES = {"security": "pass", "privacy": "pass", "service_quality": "pass"}


def _l3(tmp_path, ending, verdict):
    root = Path(_build(tmp_path / "p"))
    opps = root / ".claude" / "canvas" / "opportunities.yml"
    body = yaml.safe_load(opps.read_text())
    assumption = {"statement": "People will pre-order lunch the evening before",
                  "cheapest_test": "two weeks with sixty office workers"}
    if verdict:
        assumption["verdict"] = verdict
    body["opportunities"][0]["solutions"] = [{
        "id": "sol-001", "name": "pre-order", "riskiest_assumption": assumption,
        "provenance": {"evidence_type": "test-validated" if verdict else "data-supported",
                       "evidence_sources": ["trial"], "source_classes": ["external_human"]}}]
    opps.write_text(yaml.safe_dump(body))
    active = root / ".claude" / "diamonds" / "active.yml"
    doc = yaml.safe_load(active.read_text())

    def made(name, on):
        return {"decision": name, "on": on, "ruling": "progressed", "gates": GATES}

    l3 = {"id": "l3", "scale": "L3", "parent": "l2", "object_ref": "opp-001",
          "front_runner": "sol-001",
          "decisions": [made("set_target", "2026-11-01"), made("start_experiment", "2026-11-02"),
                        made("commit_to_build", "2026-11-02"), made("release", "2026-11-04")],
          "exposures": [{"recorded_at": "2026-11-04", "audience": "60 named office workers",
                         "channel": "a form", "data_class": "none", "until": "2026-11-20",
                         "consent": "asked", "gates": GATES, "started": "2026-11-05",
                         "ended": {"how": "withdrawn", "on": "2026-11-20"}}]}
    if ending == "closed":
        l3["decisions"].append(made("close", "2026-11-20"))
        l3.update(state="completed", completed_at="2026-11-20")
        doc["completed_diamonds"] = [l3]
    else:
        if ending == "killed":
            l3.update(state="killed", killed_at="2026-11-20", killed_reason="shown wrong: 4 of 60")
        doc["active_diamonds"].append(l3)
    active.write_text(yaml.safe_dump(doc))
    return root


def _l4(root):
    return sl.can_open(str(root), "L4", parent="l3", object_ref="sol-001")


def test_a_closed_l3_whose_test_was_never_scored_opens_no_l4(tmp_path):
    missing = _l4(_l3(tmp_path, "closed", None))
    assert len(missing) == 1 and "never scored" in missing[0] and "sol-001" in missing[0]


def test_control_a_closed_l3_whose_bet_held_opens_the_l4(tmp_path):
    assert _l4(_l3(tmp_path, "closed", "validated")) == []


def test_control_an_open_l3_is_not_asked_for_a_verdict_it_may_still_be_testing(tmp_path):
    assert not any("never scored" in m for m in _l4(_l3(tmp_path, "open", None)))


@pytest.mark.parametrize("ending", ["closed", "killed"])
def test_a_failed_bet_opens_no_l4_however_it_ended(tmp_path, ending):
    assert _l4(_l3(tmp_path, ending, "invalidated"))


def test_a_killed_diamond_is_not_counted_as_active(tmp_path):
    killed = occ.cycles(_l3(tmp_path / "a", "killed", None) / ".claude" / "canvas")["L3"]
    still_open = occ.cycles(_l3(tmp_path / "b", "open", None) / ".claude" / "canvas")["L3"]
    assert killed == {"active": 0, "ever": 1} and still_open == {"active": 1, "ever": 1}


def test_a_killed_diamond_owes_nothing_before_a_next_decision(tmp_path, capsys):
    root = _l3(tmp_path, "killed", None)
    assert dcp.main(["--project-dir", str(root), "--diamond-id", "l3"]) == 0
    out = capsys.readouterr().out
    assert "closed (killed); not derived" in out and len(out.strip().splitlines()) == 1


def _read(rel):
    return (PLUGIN / rel).read_text(encoding="utf-8")


def test_no_file_lets_a_fired_kill_criterion_close_a_diamond():
    for rel in ("engine/diamond-rules.md", "skills/diamond-progress/SKILL.md",
                "skills/define-done/SKILL.md", "engine/status-translations.md"):
        text = _read(rel)
        for old in ("or its kill criterion fired", "or the kill criterion fired",
                    "done-by-invalidation", "or stopped on its kill criterion"):
            assert old not in text, (rel, old)


def test_the_bank_takes_any_idea_and_delivery_asks_for_the_tested_leaf():
    for rel in ("harness/guardrails.md", "harness/guardrails-delivery.md"):
        rule = _read(rel).split("**G-L2:")[1].split("*Source:")[0]
        assert "takes any idea" in rule and "Before an L4 delivers an idea" in rule, rel
    assert "The bank takes any idea, tested or not" in _read("skills/gist-plan/SKILL.md")
