"""merge_runtime_hooks.py, called directly (v0.339.10).

test_runtime_hook_install_keeps_other_hooks.py runs it through the installer, as a person does.
That starts it as a separate program, which the per-file coverage floor cannot see, and it does
not reach the refusals one at a time. These call the functions and `main` in this process.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
sys.path.insert(0, str(PLUGIN / "scripts"))
import merge_runtime_hooks as m  # noqa: E402 - found through the line above

HERE = "/opt/plugins/mycelium/0.2.0"


def _manifest(shape: str) -> dict:
    """A small manifest in Cursor's flat shape or Codex's nested one."""
    gate = f'bash "{HERE}/hooks/gate.sh"'
    if shape == "cursor":
        return {"version": 1, "hooks": {"preToolUse": [{"matcher": "Write", "command": gate}]}}
    return {"hooks": {"PreToolUse": [{"matcher": "Write",
                                      "hooks": [{"type": "command", "command": gate}]}]}}


OWN = {"matcher": "Write", "command": 'bash "/opt/tools/format-on-save.sh"'}


@pytest.mark.parametrize("shape", ["cursor", "codex"])
def test_a_persons_entry_event_and_key_are_kept_and_ours_come_first(shape):
    manifest = _manifest(shape)
    event = next(iter(manifest["hooks"]))
    existing = json.loads(json.dumps(manifest))
    existing["hooks"][event].append(OWN)
    existing["hooks"]["theirOwnEvent"] = [OWN]
    existing["theirKey"] = {"a": 1}
    merged, kept = m.merge(existing, manifest, HERE)
    assert kept == 2
    assert merged["hooks"][event] == [*manifest["hooks"][event], OWN]
    assert merged["hooks"]["theirOwnEvent"] == [OWN]
    assert merged["theirKey"] == {"a": 1}
    again, kept_again = m.merge(merged, manifest, HERE)
    assert again == merged and kept_again == 2, "a second run must change nothing"


def test_an_older_installs_entries_are_replaced_when_its_folder_is_gone():
    manifest = _manifest("cursor")
    old = {"matcher": "Write",
           "command": 'bash "/gone/cache/haabe-mycelium/mycelium/0.1.0/hooks/gate.sh"'}
    not_ours = {"matcher": "Write", "command": 'bash "/gone/cache/other-tool/hooks/gate.sh"'}
    merged, kept = m.merge({"hooks": {"preToolUse": [old, not_ours]}}, manifest, HERE)
    assert kept == 1
    assert merged["hooks"]["preToolUse"] == [*manifest["hooks"]["preToolUse"], not_ours]


def test_a_nested_entry_keeps_the_persons_command_beside_ours():
    manifest = _manifest("codex")
    mixed = {"matcher": "Write", "hooks": [
        {"type": "command", "command": f'bash "{HERE}/hooks/gate.sh"'},
        {"type": "command", "command": "bash /opt/tools/lint.sh"}]}
    merged, kept = m.merge({"hooks": {"PreToolUse": [mixed]}}, manifest, HERE)
    assert kept == 1
    theirs = merged["hooks"]["PreToolUse"][-1]
    assert [h["command"] for h in theirs["hooks"]] == ["bash /opt/tools/lint.sh"]


@pytest.mark.parametrize("existing", [[], {"hooks": []}, {"hooks": {"preToolUse": "x"}}])
def test_a_file_that_is_not_shaped_like_a_hooks_file_is_refused(existing):
    with pytest.raises(m.ShapeError):
        m.merge(existing, _manifest("cursor"), HERE)


def test_main_prints_the_merged_file_and_says_how_many_were_kept(tmp_path, capsys):
    manifest = _manifest("cursor")
    (tmp_path / "m.json").write_text(json.dumps(manifest))
    (tmp_path / "e.json").write_text(json.dumps({"hooks": {"preToolUse": [OWN]}}))
    code = m.main(["--existing", str(tmp_path / "e.json"), "--manifest", str(tmp_path / "m.json"),
                   "--plugin-root", HERE])
    said = capsys.readouterr()
    assert code == 0
    assert json.loads(said.out)["hooks"]["preToolUse"][-1] == OWN
    assert "kept 1 hook entry that are not Mycelium's" in said.err


@pytest.mark.parametrize(("which", "word"), [("e.json", "could not be merged into"),
                                             ("m.json", "own manifest could not be read")])
def test_main_refuses_a_file_it_cannot_read_and_prints_nothing(tmp_path, capsys, which, word):
    (tmp_path / "m.json").write_text(json.dumps(_manifest("cursor")))
    (tmp_path / "e.json").write_text(json.dumps({"hooks": {}}))
    (tmp_path / which).write_text("{ not json")
    code = m.main(["--existing", str(tmp_path / "e.json"), "--manifest", str(tmp_path / "m.json"),
                   "--plugin-root", HERE])
    said = capsys.readouterr()
    assert code == 2 and said.out == "" and word in said.err
