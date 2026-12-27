"""hooks.cursor.json holds only what Cursor can read (v0.339.10).

Two faults, both found in the shipped file on 2026-12-27:

  1. A `PreToolUse` event in Claude Code's nested shape, with two entries whose `hooks` lists
     were empty. Cursor's event is `preToolUse` and its entries are flat, so the block ran
     nothing. The same block was found and removed at v0.83.0, when it held the only
     registration of shell-safety-guard, and came back at 0.196.0. Nothing checked for it.
  2. Eight shell matchers said `Bash|shell` where hooks/README.md, from Cursor's own hooks page,
     names the tool `Shell`. Seven other entries in the same file already said `Shell`. Whether
     Cursor compares a matcher by case was not established, so every shell matcher names all
     three spellings.

Not shown: any of this running in Cursor. These tests read our own file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / "plugins" / "mycelium" / "hooks"
MANIFEST = json.loads((HOOKS / "hooks.cursor.json").read_text(encoding="utf-8"))
#: The events this plugin registers on Cursor. A new one is added here on purpose, with its
#: spelling read from Cursor's hooks page.
EVENTS = {"preToolUse", "postToolUse", "postToolUseFailure", "stop", "sessionStart",
          "beforeSubmitPrompt"}


def _entries():
    for event, entries in MANIFEST["hooks"].items():
        for entry in entries:
            yield event, entry


def test_every_event_is_one_cursor_has():
    assert set(MANIFEST["hooks"]) <= EVENTS, sorted(set(MANIFEST["hooks"]) - EVENTS)
    assert all(e[0].islower() for e in MANIFEST["hooks"]), "Cursor's event names are camelCase"


def test_every_entry_is_flat_and_runs_a_script_that_exists():
    seen = 0
    for event, entry in _entries():
        assert "hooks" not in entry, f"{event}: a nested `hooks` list is Claude Code's shape"
        command = entry.get("command", "")
        named = re.search(r"/hooks/([A-Za-z0-9_.-]+\.sh)", command)
        assert named, f"{event}: an entry that runs no hook script: {entry}"
        assert (HOOKS / named.group(1)).is_file(), named.group(1)
        seen += 1
    assert seen > 30, "the manifest was not read; this test would pass on nothing"


def test_a_matcher_for_the_shell_tool_names_cursors_own_spelling():
    shell = [e for _, e in _entries()
             if re.search(r"(^|\|)(Bash|shell|Shell)(\||$)", e.get("matcher", ""))]
    assert len(shell) >= 15, "no shell matchers were found; this test would pass on nothing"
    for entry in shell:
        names = entry["matcher"].split("|")
        assert "Shell" in names, f"{entry['command'][-40:]}: {entry['matcher']}"


def test_every_gate_on_the_shell_in_claude_code_is_on_the_shell_in_cursor():
    def scripts(manifest: dict, event: str, tool: str) -> set[str]:
        out = set()
        for entry in manifest["hooks"][event]:
            if tool not in entry.get("matcher", "").split("|"):
                continue
            commands = [entry.get("command", "")] + [h.get("command", "")
                                                     for h in entry.get("hooks", [])]
            out |= {m.group(1) for c in commands
                    for m in [re.search(r"/hooks/([A-Za-z0-9_.-]+\.sh)", c)] if m}
        return out

    claude = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))
    on_bash = scripts(claude, "PreToolUse", "Bash")
    assert len(on_bash) >= 10
    # gate-override-check.sh is Claude Code only by design (hooks/README.md): it is not a
    # PreToolUse hook, so it is not in this set and needs no exception here.
    assert on_bash <= scripts(MANIFEST, "preToolUse", "Shell"), \
        sorted(on_bash - scripts(MANIFEST, "preToolUse", "Shell"))


# The tool names are written once, in scripts/cursor_matchers.py (v0.339.11) ----------------

import importlib.util  # noqa: E402

_SPEC = importlib.util.spec_from_file_location("cursor_matchers",
                                               ROOT / "scripts" / "cursor_matchers.py")
cm = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cm)
TEXT = (HOOKS / "hooks.cursor.json").read_text(encoding="utf-8")


def test_every_matcher_in_the_manifest_is_in_full_form():
    """A matcher typed by hand that leaves a spelling out fails here; the fix is
    `python3 scripts/cursor_matchers.py --write`."""
    assert len(cm.matchers(TEXT)) >= 30, "the manifest was not read"
    assert cm.differences(TEXT) == []


def test_every_name_in_a_matcher_belongs_to_a_kind():
    stray = {name for m in cm.matchers(TEXT) for name in cm.unknown(m)}
    assert stray == set(), f"put each in a kind in scripts/cursor_matchers.py: {sorted(stray)}"


def test_a_name_inside_brackets_is_not_split():
    assert cm.split("a|b__(x|y)|c") == ["a", "b__(x|y)", "c"]


def test_one_spelling_of_a_kind_is_written_out_as_all_of_them():
    assert cm.normalise("Shell") == "Bash|shell|Shell"
    assert cm.normalise("shell|Read") == "Bash|shell|Shell|Read|read"
    assert cm.normalise("Bash|shell|Shell") == "Bash|shell|Shell"


def test_a_name_of_no_kind_is_kept_after_the_kinds():
    assert cm.normalise("NewTool|Bash") == "Bash|shell|Shell|NewTool"
    assert cm.unknown("NewTool|Bash") == ["NewTool"]


def _manifest(tmp_path, *found):
    path = tmp_path / "hooks.cursor.json"
    entries = ",\n".join(f'      {{\n        "matcher": "{m}",\n        "command": "x"\n      }}'
                         for m in found)
    path.write_text('{\n  "hooks": {\n    "preToolUse": [\n' + entries
                    + '\n    ],\n    "stop": [\n      {"command": "y"}\n    ]\n  }\n}\n')
    return path


def test_check_lists_what_differs_and_changes_nothing(tmp_path, capsys):
    path = _manifest(tmp_path, "Shell", "Read|read")
    before = path.read_text()
    assert cm.main(["--check", "--manifest", str(path)]) == 1
    assert "differs: Shell" in capsys.readouterr().out
    assert path.read_text() == before


def test_write_changes_only_the_matchers_and_then_the_check_passes(tmp_path, capsys):
    path = _manifest(tmp_path, "Shell", "Shell", "Read|read")
    before = path.read_text()
    assert cm.main(["--write", "--manifest", str(path)]) == 0
    assert path.read_text() == before.replace('"Shell"', '"Bash|shell|Shell"')
    assert cm.main(["--check", "--manifest", str(path)]) == 0
    assert "3 matchers, each in full form." in capsys.readouterr().out


def test_a_file_that_is_not_a_manifest_is_said_and_left_alone(tmp_path, capsys):
    path = tmp_path / "hooks.cursor.json"
    path.write_text("[]")
    assert cm.main(["--write", "--manifest", str(path)]) == 2
    assert "Nothing was checked or changed" in capsys.readouterr().err
    assert path.read_text() == "[]"
    assert cm.main(["--check", "--manifest", str(tmp_path / "absent.json")]) == 2


def test_a_matcher_the_text_does_not_hold_as_one_pair_is_refused():
    text = '{"hooks": {"preToolUse": [{"matcher"  :  "Shell", "command": "x"}]}}'
    try:
        cm.rewrite(text)
    except ValueError as exc:
        assert "was not rewritten" in str(exc)
    else:
        raise AssertionError("a matcher that was not rewritten must be said")
