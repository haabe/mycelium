"""Two places that disagreed, and one field written and never declared (0.337.12).

Until 0.337.12 `engine/confidence-thresholds.yml` rated a single conversation as speculation and
`skills/log-evidence/SKILL.md`, the skill that writes the value, rated it anecdotal. A reader who
opened one of the two took it for the rule. These tests pin that the two now say the same thing
and that each names the other, so a later edit to one of them fails here.

`backfill_note` has been written on a task by log-evidence since 0.39.10 and read by
canvas-health step 8c(d); the human-tasks schema did not declare it.
"""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2] / "plugins" / "mycelium"


def _log_evidence_step_4():
    text = (ROOT / "skills" / "log-evidence" / "SKILL.md").read_text(encoding="utf-8")
    start = text.index("4. **Classify the evidence**")
    return text[start:text.index("5. **Update canvas provenance**")]


def _explanations():
    data = yaml.safe_load((ROOT / "engine" / "confidence-thresholds.yml").read_text(encoding="utf-8"))
    return data["confidence_explanations"]


def test_log_evidence_names_the_thresholds_edge_cases_before_its_rungs():
    step = _log_evidence_step_4()
    assert "engine/confidence-thresholds.yml#confidence_explanations" in step
    # The exceptions come before the rung they qualify.
    assert step.index("stays `speculation`") < step.index("-> `anecdotal` (0.3)")


def test_log_evidence_no_longer_rates_any_single_conversation_anecdotal():
    assert "- Single conversation -> `anecdotal`" not in _log_evidence_step_4()


def test_thresholds_say_one_deliberate_outside_conversation_is_anecdotal():
    cases = _explanations()[0.3]["edge_cases"]
    assert any(c.startswith("One conversation held on purpose") and "log-evidence" in c for c in cases)


def test_thresholds_keep_the_friend_chat_at_speculation():
    cases = _explanations()[0.1]["edge_cases"]
    assert any("informal conversation with a friend = speculation" in c for c in cases)
    # The template no longer calls any single anecdote speculation.
    assert "single anecdote" not in _explanations()[0.1]["template"]


def test_backfill_note_is_declared_wherever_a_task_can_carry_it():
    schema = json.loads((ROOT / "schemas" / "canvas" / "human-tasks.schema.json").read_text(encoding="utf-8"))
    found = []

    def walk(node):
        if isinstance(node, dict):
            props = node.get("properties")
            if isinstance(props, dict) and "touch_log" in props:
                found.append(props.get("backfill_note"))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    assert found, "no task shape found in the schema"
    assert all(isinstance(p, dict) and p.get("type") == "string" for p in found), found
