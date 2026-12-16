"""The interview skill carries no text that reads as a write to an unnamed file (v0.338.3, v0.338.4).

Anthropic's plugin directory reads a plugin's text and refused v0.338.0 and v0.338.3 on this skill:
"Found: write to .yarnrc". Nothing in the skill names that file. Two shapes read as a shell redirect
into a name the line does not show: an arrow before a word, and a line that begins with a
greater-than sign. Another project's refusal under the same code went away when its lines of the
second shape did. This pins the wording only; it does not reproduce the directory's check.

Since v0.338.4 the skill is five files, so this also pins that SKILL.md names each of the others by a
path that exists: a part nothing points at is a part no agent reads.
"""
import pathlib
import re

FOLDER = pathlib.Path(__file__).resolve().parents[2] / "plugins/mycelium/skills/interview"
WRITE_SHAPED = re.compile(r"[-=]>\s*\S|^\s*>")
POINTER = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/skills/interview/([a-z-]+\.md)")


def write_shaped(text):
    return [line for line in text.splitlines() if WRITE_SHAPED.search(line)]


def test_the_pattern_finds_the_lines_that_were_there():
    old = '- software -> `.claude/canvas/dora-metrics.yml`\nDiscover->Define\n> "How deep?\n>\n'
    assert len(write_shaped(old)) == 4


def test_a_placeholder_is_not_flagged():
    assert write_shaped("# Brief: <one-line idea name>\n") == []


def test_no_file_of_the_interview_skill_has_any():
    for page in sorted(FOLDER.glob("*.md")):
        assert write_shaped(page.read_text(encoding="utf-8")) == [], page.name


def test_the_skill_points_at_every_part_and_at_nothing_else():
    named = set(POINTER.findall((FOLDER / "SKILL.md").read_text(encoding="utf-8")))
    parts = {p.name for p in FOLDER.glob("*.md")} - {"SKILL.md"}
    assert named == parts
