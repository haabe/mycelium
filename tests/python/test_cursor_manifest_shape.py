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
