"""install-runtime-hooks.sh must keep hooks that are not Mycelium's (v0.339.10).

The installer refuses a hooks.json with no "mycelium" in it and tells the person to merge by
hand. A merged file holds the word, and until v0.339.10 the next run replaced it whole: the
person's own hook was gone, exit 0, no warning (dogfood 2026-12-17, in a scratch project). The
guides say to run the installer again after each upgrade, so that run always comes.

Each case runs the shipped installer on a scratch project.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
INSTALLER = PLUGIN / "hooks" / "install-runtime-hooks.sh"

#: runtime -> (folder, an event name its manifest uses, a hook entry of the person's own).
RUNTIMES = {
    "cursor": (".cursor", "preToolUse",
               {"matcher": "Write", "command": 'bash "/opt/tools/format-on-save.sh"',
                "type": "command"}),
    "codex": (".codex", "PreToolUse",
              {"matcher": "Write",
               "hooks": [{"type": "command", "command": "bash /opt/tools/format-on-save.sh"}]}),
}


def _install(runtime: str, project: Path, plugin_root: Path = PLUGIN):
    return subprocess.run(
        ["bash", str(plugin_root / "hooks" / "install-runtime-hooks.sh"), runtime, str(project)],
        capture_output=True, text=True, timeout=120, check=False,
        env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(project)},
    )


def _commands(data: dict) -> list[str]:
    out = []

    def walk(entry):
        if isinstance(entry, dict):
            if isinstance(entry.get("command"), str):
                out.append(entry["command"])
            for child in entry.get("hooks") or []:
                walk(child)

    for entries in data["hooks"].values():
        for entry in entries:
            walk(entry)
    return out


@pytest.mark.parametrize("runtime", sorted(RUNTIMES))
def test_a_first_install_is_the_manifest_with_the_root_filled_in(tmp_path, runtime):
    folder, _event, _own = RUNTIMES[runtime]
    done = _install(runtime, tmp_path)
    assert done.returncode == 0, done.stderr
    written = json.loads((tmp_path / folder / "hooks.json").read_text())
    shipped = (PLUGIN / "hooks" / f"hooks.{runtime}.json").read_text()
    assert written == json.loads(shipped.replace("__MYCELIUM_PLUGIN_ROOT__", str(PLUGIN)))


@pytest.mark.parametrize("runtime", sorted(RUNTIMES))
def test_the_persons_own_hook_is_still_there_after_two_more_runs(tmp_path, runtime):
    folder, event, own = RUNTIMES[runtime]
    assert _install(runtime, tmp_path).returncode == 0
    target = tmp_path / folder / "hooks.json"
    data = json.loads(target.read_text())
    ours_before = _commands(data)
    data["hooks"].setdefault(event, []).append(own)
    data["hooks"]["theirOwnEvent"] = [own]
    data["theirOwnKey"] = "kept"
    target.write_text(json.dumps(data, indent=2))

    for _ in range(2):
        done = _install(runtime, tmp_path)
        assert done.returncode == 0, done.stderr
        assert "kept 2 hook entries that are not Mycelium's" in done.stdout

    after = json.loads(target.read_text())
    commands = _commands(after)
    assert commands.count(_commands({"hooks": {"e": [own]}})[0]) == 2, "the person's hook was lost"
    assert after["hooks"]["theirOwnEvent"] == [own]
    assert after["theirOwnKey"] == "kept"
    for cmd in ours_before:
        assert commands.count(cmd) == ours_before.count(cmd), f"Mycelium's own entry doubled: {cmd}"


def test_an_older_installs_entries_are_replaced_and_not_kept_beside_the_new(tmp_path):
    older = tmp_path / "cache" / "haabe-mycelium" / "mycelium" / "0.1.0"
    shutil.copytree(PLUGIN, older, ignore=shutil.ignore_patterns("__pycache__"))
    project = tmp_path / "project"
    project.mkdir()
    assert _install("cursor", project, plugin_root=older).returncode == 0
    target = project / ".cursor" / "hooks.json"
    assert str(older) in target.read_text()

    # still on disk: known by what the folder holds
    done = _install("cursor", project)
    assert done.returncode == 0, done.stderr
    assert str(older) not in target.read_text()

    # gone from disk: known by its path and the script names
    assert _install("cursor", project, plugin_root=older).returncode == 0
    older_text = target.read_text()
    shutil.rmtree(older)
    target.write_text(older_text)
    done = _install("cursor", project)
    assert done.returncode == 0, done.stderr
    assert str(older) not in target.read_text()
    shipped = (PLUGIN / "hooks" / "hooks.cursor.json").read_text()
    assert json.loads(target.read_text()) == json.loads(
        shipped.replace("__MYCELIUM_PLUGIN_ROOT__", str(PLUGIN)))


def test_a_file_that_is_not_json_is_refused_and_left_as_it_was(tmp_path):
    target = tmp_path / ".cursor" / "hooks.json"
    target.parent.mkdir()
    broken = '{"hooks": {"preToolUse": [ // mycelium, edited by hand\n'
    target.write_text(broken)
    done = _install("cursor", tmp_path)
    assert done.returncode != 0
    assert "left as it is" in done.stderr
    assert target.read_text() == broken
