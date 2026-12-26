"""Inline Python in a hook holds nothing the shell would run (v0.339.4).

WHAT WAS WRONG. Hooks carry Python as `python3 -c "..."`. Inside double quotes the shell still
expands backticks and `$(...)`, so a Python COMMENT that put two words in backticks had the
shell run them as commands, at every session start (`session-start.sh`) and at every turn end
(`stop-check.sh`). Both words were ordinary names (`scripts`, `scale_locks`); a program of
either name on the person's PATH would have been run. Seen as two "command not found" lines
on stderr while session start was being timed.

Since 0.339.6 those two hooks carry no inline Python: it is in scripts/hook_parts.py. This test
still reads every shell file, because the other hooks carry such blocks.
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


def test_the_scan_finds_the_blocks_it_is_meant_to_read():
    """An empty scan would pass every file. The two hooks that had the fault carry no inline
    Python since 0.339.6 (scripts/hook_parts.py, held by test_hook_parts.py); these two still
    carry double-quoted blocks, and reflexion-gate.sh has more than one."""
    for name in ("reflexion-gate.sh", "post-write-nudge.sh"):
        assert blocks((PLUGIN / "hooks" / name).read_text(encoding="utf-8")), name
    assert len(blocks((PLUGIN / "hooks" / "reflexion-gate.sh").read_text(encoding="utf-8"))) > 1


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
