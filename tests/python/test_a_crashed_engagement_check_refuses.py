"""An engagement check that stops without an answer refuses the edit (v0.339.4).

WHAT WAS WRONG. `_hook_input.py --discovery-state` answers with its exit status: 0 engaged, 1 not
engaged, 3 and 4 cannot read. Python exits 1 on an uncaught error, so a check that stopped half
way read as "discovery has not started", and `discovery-gate.sh` let an edit to product code
through on it. Found while `_yaml_load.py` was being added: a plain import of it failed under
PYTHONSAFEPATH inside an `except ImportError`, and ten gate tests went red.

Each test runs a COPY of the plugin's hooks and scripts whose `_hook_input.py` is broken on
purpose, against E2E run 10's recorded state, where the same edit is refused by the working
plugin (the control).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
FIXTURE = ROOT / "tests" / "fixtures" / "run10"
PRODUCT = "app/cadence/sms.py"
ANCHOR = "def discovery_state_code(project_dir: str) -> int:\n"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    dest = tmp_path / "project"
    shutil.copytree(FIXTURE, dest)
    return dest


def _plugin_copy(tmp_path: Path, broken_with: str | None) -> Path:
    """The plugin's hooks and scripts, with `broken_with` put where it stops the engagement check."""
    dest = tmp_path / "plugin"
    for part in ("hooks", "scripts"):
        shutil.copytree(PLUGIN / part, dest / part)
    if broken_with is not None:
        helper = dest / "scripts" / "_hook_input.py"
        text = helper.read_text(encoding="utf-8")
        assert text.count(ANCHOR) == 1, "the place this test breaks has moved"
        if broken_with == "syntax":
            helper.write_text(text + "\ndef broken(:\n", encoding="utf-8")
        else:
            helper.write_text(text.replace(ANCHOR, ANCHOR + f"    {broken_with}\n"), encoding="utf-8")
    return dest


def _run(plugin: Path, hook: str, project: Path, payload: dict) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MYCELIUM_", "CLAUDE_"))}
    env.update({"CLAUDE_PROJECT_DIR": str(project), "MYCELIUM_TODAY": "2026-09-25",
                "PYTHONPATH": ""})
    return subprocess.run(["bash", str(plugin / "hooks" / hook)],
                          input=json.dumps({**payload, "cwd": str(project)}),
                          text=True, capture_output=True, env=env, timeout=60, check=False)


def _edit(project: Path) -> dict:
    return {"tool_name": "Edit", "tool_input": {
        "file_path": str(project / PRODUCT), "old_string": "raise NotImplementedError",
        "new_string": "return None"}}


def test_control_the_copied_plugin_refuses_the_edit_for_the_ordinary_reason(tmp_path, project):
    """If the unbroken copy does not refuse, nothing below shows anything."""
    done = _run(_plugin_copy(tmp_path, None), "discovery-gate.sh", project, _edit(project))
    assert done.returncode == 2
    assert "stopped without an answer" not in done.stderr


@pytest.mark.parametrize("broken_with", ['raise RuntimeError("probe")', "sys.exit(1)"])
def test_a_check_that_stops_refuses_the_edit_and_says_why(tmp_path, project, broken_with):
    """An error and a bare exit 1: neither printed the answer, so neither is one."""
    done = _run(_plugin_copy(tmp_path, broken_with), "discovery-gate.sh", project, _edit(project))
    assert done.returncode == 2, done.stderr
    assert "stopped without an answer" in done.stderr
    assert "--discovery-state" in done.stderr, "the refusal names the command that shows the error"


def test_a_helper_that_does_not_load_is_refused_before_the_engagement_check(tmp_path, project):
    """A file with a syntax error fails the hook's first call, which reads the tool input, and
    that call has refused on a non-zero exit since before 0.339.4. Kept so the three ways a
    check can stop are all shown refused, each by the code that refuses it."""
    done = _run(_plugin_copy(tmp_path, "syntax"), "discovery-gate.sh", project, _edit(project))
    decision = json.loads(done.stdout)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert "_hook_input.py exited 1" in decision["permissionDecisionReason"]


def test_the_brownfield_gate_stands_aside_so_there_is_one_refusal(tmp_path, project):
    done = _run(_plugin_copy(tmp_path, 'raise RuntimeError("probe")'), "brownfield-gate.sh",
                project, _edit(project))
    assert done.returncode == 0
    assert done.stderr.strip() == ""


def test_the_prompt_hook_says_the_check_did_not_run_not_that_nothing_is_there(tmp_path, project):
    # Preflight calls the engagement check only when the diamonds file does not look engaged.
    (project / ".claude" / "diamonds" / "active.yml").write_text("active_diamonds: []\n",
                                                                 encoding="utf-8")
    plugin = _plugin_copy(tmp_path, 'raise RuntimeError("probe")')
    done = _run(plugin, "preflight.sh", project, {"prompt": "build the sms sender"})
    assert "MYCELIUM CANNOT CHECK DISCOVERY STATE" in done.stdout
    assert "MYCELIUM DISCOVERY STATE: none" not in done.stdout


def test_the_answer_is_printed_with_the_status(tmp_path):
    """The line the shell reader compares against: an answer without it counts as no answer."""
    done = subprocess.run(
        ["python3", str(PLUGIN / "scripts" / "_hook_input.py"), "--project-dir", str(tmp_path),
         "--discovery-state"], text=True, capture_output=True, timeout=60, check=False)
    assert done.returncode == 1
    assert done.stdout.strip() == "discovery-state:1"
