"""Inline Python in a hook holds nothing the shell would run (v0.339.4).

WHAT WAS WRONG. Hooks carry Python as `python3 -c "..."`. Inside double quotes the shell still
expands backticks and `$(...)`, so a Python COMMENT that put two words in backticks had the
shell run them as commands, at every session start (`session-start.sh`) and at every turn end
(`stop-check.sh`). Both words were ordinary names (`scripts`, `scale_locks`); a program of
either name on the person's PATH would have been run. Seen as two "command not found" lines
on stderr while session start was being timed.

Since 0.339.6 those two hooks carry no inline Python: it is in scripts/hook_parts.py. Since
0.339.8 no shell file does (scripts/tool_hook_parts.py; test_tool_hook_parts.py holds that, and
lists the one-line module probes that remain). This test still reads every shell file: it is the
second net under that one, for the day a block is written into a hook again.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
SHELL_FILES = sorted([*PLUGIN.glob("hooks/*.sh"), *PLUGIN.glob("scripts/*.sh")])

OPENS = re.compile(r'-c "\s*$')
CLOSES = re.compile(r'^\s*"( |\)|$)')
RUNS = re.compile(r"`|(?<!\\)\$\(")


def blocks(text: str) -> list[tuple[int, list[str]]]:
    """Each double-quoted `-c "` block: the line it opens on and its lines."""
    found, current, start = [], None, 0
    for number, line in enumerate(text.splitlines(), 1):
        if current is None:
            if OPENS.search(line):
                current, start = [], number
        elif CLOSES.match(line):
            found.append((start, current))
            current = None
        else:
            current.append(line)
    return found


def offending(text: str) -> list[tuple[int, str]]:
    return [(start + offset, line.strip())
            for start, lines in blocks(text)
            for offset, line in enumerate(lines, 1) if RUNS.search(line)]


def test_the_scan_finds_a_block_when_there_is_one_and_the_shell_files_have_none():
    """An empty scan would pass every file, so the scan is shown a block first. Until 0.339.8
    this test pointed at reflexion-gate.sh and post-write-nudge.sh, which carried such blocks;
    no shell file carries one now, and a new one is found here by name."""
    two = 'A=$(python3 -c "\nimport sys\n" "$F")\nB=$(python3 -c "\nprint(1)\n")\n'
    assert [(start, lines) for start, lines in blocks(two)] == [(1, ["import sys"]), (4, ["print(1)"])]
    assert len(SHELL_FILES) > 40
    carrying = [p.name for p in SHELL_FILES if blocks(p.read_text(encoding="utf-8", errors="replace"))]
    assert carrying == [], "Python for a hook goes in scripts/tool_hook_parts.py as a named part"


def test_the_scan_catches_the_line_that_was_shipped():
    shipped = ('X=$(python3 -c "\nimport os\n'
               "# `scripts` in the PROJECT on the path and imported `scale_locks` from it\n"
               '" "$FILE")\n')
    assert offending(shipped) == [
        (3, "# `scripts` in the PROJECT on the path and imported `scale_locks` from it")]
    assert offending('X=$(python3 -c "\nprint($(id))\n")\n') == [(2, "print($(id))")]


def test_the_scan_leaves_ordinary_inline_python_alone():
    assert offending('X=$(python3 -c "\nimport sys\nprint(sys.argv[1], \'$HOME\')\n" "$F")\n') == []


@pytest.mark.parametrize("path", SHELL_FILES, ids=lambda p: p.name)
def test_no_hook_has_the_shell_run_something_from_inside_its_python(path):
    found = offending(path.read_text(encoding="utf-8", errors="replace"))
    assert found == [], (
        f"{path.name}: inside a double-quoted python3 -c block the shell runs backticks and "
        f"$(...) before Python sees the text: {found}")
