"""Two texts follow what their cited authors now say (0.338.2).

Gilad: an ICE total compares only ideas with a similar level of confidence, so /mycelium:ice-score
groups by Confidence before it ranks. Torres: being handed a solution is an ordinary start, and the
failure is the missing feedback loop, so anti-pattern 1 no longer fires on solution language alone.
"""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "mycelium"
ICE = (PLUGIN / "skills" / "ice-score" / "SKILL.md").read_text(encoding="utf-8")
ANTI = (PLUGIN / "harness" / "anti-patterns.md").read_text(encoding="utf-8")


def _flat(text):
    return re.sub(r"\s+", " ", text)


def _section(text, start, end):
    return _flat(text.split(start, 1)[1].split(end, 1)[0])


def test_ranking_happens_inside_a_confidence_group():
    step = _section(ICE, "### Step 3: Calculate", "### Step 4")
    assert "similar level of confidence" in step
    assert step.index("Group by Confidence first") < step.index("Rank by total inside a group")
    assert "Rank the leaves that share a metric by total" not in step


def test_output_shows_the_group_and_does_not_lead_on_a_total_across_groups():
    out = _section(ICE, "### Output", "## Rules")
    assert "| Group | Solution |" in out
    assert "never as a higher total" in out
    rows = [r for r in ICE.split("### Output", 1)[1].split("## Rules", 1)[0].splitlines()
            if r.startswith("|")]
    assert len(rows) == 3
    assert len({r.count("|") for r in rows}) == 1, "the table's rows differ in columns"


def test_solution_language_alone_is_not_the_failure():
    entry = _section(ANTI, "### 1. Solution-First Discovery", "### 2.")
    assert "Arriving with a solution is not the failure" in entry
    assert "missing feedback loop" in entry
    assert "/mycelium:assumption-test" in entry
    assert "appears before problem framing is complete" not in entry
