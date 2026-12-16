"""The interview skill carries no text that reads as a write to an unnamed file (v0.338.3).

Anthropic's plugin directory reads a plugin's text and refused v0.338.0 on this skill: "Found: write
to .yarnrc". Nothing in the skill names that file. An arrow before a code span or a bracket is, to a
reader that treats the line as shell, a redirect into a name the line does not show.
This pins the wording only; it does not reproduce the directory's check.
"""
import pathlib
import re

SKILL = pathlib.Path(__file__).resolve().parents[2] / "plugins/mycelium/skills/interview/SKILL.md"
WRITE_SHAPED = re.compile(r"[-=]>\s*\S")


def write_shaped(text):
    return [line for line in text.splitlines() if WRITE_SHAPED.search(line)]


def test_the_pattern_finds_the_lines_that_were_there():
    old = "- software -> `.claude/canvas/dora-metrics.yml`\n- L1 Strategy: [base] -> [effective]\nDiscover->Define\n"
    assert len(write_shaped(old)) == 3


def test_a_quote_line_and_a_placeholder_are_not_flagged():
    assert write_shaped('> "How deep?"\n# Brief: <one-line idea name>\n') == []


def test_the_interview_skill_has_none():
    assert write_shaped(SKILL.read_text(encoding="utf-8")) == []
