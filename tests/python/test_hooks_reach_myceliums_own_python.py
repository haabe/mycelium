"""Every hook reaches Mycelium's own Python, and "could not read" is not "never" (v0.337.9).

WHAT WAS WRONG. The four gates find a Python with PyYAML through `scripts/_python.sh`: the
`python3` on PATH if it imports yaml, else the environment `/mycelium:setup` creates in
`${CLAUDE_PLUGIN_DATA}/pyenv`. Every other hook called a bare `python3`. Found on the dogfood
project on 2026-12-04, the week after a Python upgrade left `python3` without PyYAML: session
start said "BVSSH health has never been assessed" and "metrics have never been measured" about
two canvas files that both read 2026-11-21, and wrote both lines into the advisory ledger. The
read had failed, and the fallback for a failed read was the word "never". Creating the plugin's
environment did not change it, because session start never looked there. The skills had the same
gap one step on: they tell the agent to run scripts with `python3`, and nothing told the agent
that on this machine another interpreter is the one that can read YAML.

WHAT HOLDS NOW. `_hook_prelude.sh` points every hook's `python3` at Mycelium's own environment
when that environment exists and the `python3` on PATH has no PyYAML. Session start asks once
whether it can read YAML; when it cannot, it says the canvas was not read and neither "never"
line is said. The contract's first part names the interpreter to the agent on a machine where
the hooks fell back to it.

The stand-in for "python3 without PyYAML" is the one test_run10_replay.py uses: a `yaml.py` on
PYTHONPATH that raises ImportError. The stand-in for Mycelium's own environment is a wrapper that
runs this interpreter without that path.
"""

from __future__ import annotations

import json
import os
import site
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
HOOKS = PLUGIN / "hooks"
sys.path.insert(0, str(PLUGIN / "scripts"))
import advisory_ledger  # noqa: E402
import contract_parts as cp  # noqa: E402

NEVER_ASSESSED = "BVSSH health has never been assessed"
NEVER_MEASURED = "have never been measured"
NOT_READ = "CANVAS NOT READ"


def _project(tmp_path: Path, *, dated: bool = True) -> Path:
    project = tmp_path / "proj"
    (project / ".claude" / "canvas").mkdir(parents=True)
    (project / ".claude" / "diamonds").mkdir()
    (project / ".claude" / "diamonds" / "active.yml").write_text("active_diamonds: []\n")
    stamp = 'last_assessed: "2026-11-21"\n' if dated else ""
    (project / ".claude" / "canvas" / "bvssh-health.yml").write_text("assessments: []\n" + stamp)
    stamp = 'last_measured: "2026-11-21"\n' if dated else ""
    (project / ".claude" / "canvas" / "dora-metrics.yml").write_text(
        "deployment_frequency:\n  current: daily\n" + stamp)
    return project


def _no_pyyaml(tmp_path: Path) -> Path:
    shim = tmp_path / "no-pyyaml"
    shim.mkdir()
    (shim / "yaml.py").write_text('raise ImportError("simulated: PyYAML not installed")\n')
    return shim


def _own_environment(tmp_path: Path) -> tuple[Path, Path]:
    data = tmp_path / "plugin-data"
    (data / "pyenv" / "bin").mkdir(parents=True)
    own = data / "pyenv" / "bin" / "python"
    own.write_text(f'#!/bin/sh\nPYTHONPATH= exec "{sys.executable}" "$@"\n')
    own.chmod(0o755)
    return data, own


def _run(hook: str, project: Path, *args: str, shim: Path | None = None,
         data: Path | None = None) -> str:
    env = {"PATH": os.environ["PATH"], "HOME": str(project), "TMPDIR": str(project),
           "CLAUDE_PROJECT_DIR": str(project), "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
           "PYTHONUSERBASE": site.getuserbase(), "MYCELIUM_CROSS_REPO_WATCH": ""}
    if shim is not None:
        env["PYTHONPATH"] = str(shim)
    if data is not None:
        env["CLAUDE_PLUGIN_DATA"] = str(data)
    payload = json.dumps({"hook_event_name": "SessionStart", "source": "startup",
                          "session_id": "s1", "cwd": str(project)})
    done = subprocess.run(["bash", str(HOOKS / hook), *args], input=payload, text=True,
                          capture_output=True, env=env, timeout=180, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    try:
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    except (ValueError, KeyError):
        return done.stdout


# --- session start: a canvas that could not be read is not a canvas with nothing in it -------

def test_without_pyyaml_session_start_says_not_read_and_never_says_never(tmp_path):
    """RED BEFORE 0.337.9: both "never" lines, about files dated 2026-11-21."""
    out = _run("session-start.sh", _project(tmp_path), shim=_no_pyyaml(tmp_path))
    assert NOT_READ in out
    assert NEVER_ASSESSED not in out
    assert NEVER_MEASURED not in out


def test_with_myceliums_own_environment_session_start_reads_the_canvas(tmp_path):
    """RED BEFORE 0.337.9: both "never" lines, because session start never looked there."""
    data, _ = _own_environment(tmp_path)
    out = _run("session-start.sh", _project(tmp_path), shim=_no_pyyaml(tmp_path), data=data)
    assert NOT_READ not in out
    assert NEVER_ASSESSED not in out
    assert NEVER_MEASURED not in out


def test_with_myceliums_own_environment_a_real_never_is_still_said(tmp_path):
    """The environment is used to READ: an undated canvas read through it is still "never"."""
    data, _ = _own_environment(tmp_path)
    out = _run("session-start.sh", _project(tmp_path, dated=False),
               shim=_no_pyyaml(tmp_path), data=data)
    assert NOT_READ not in out
    assert NEVER_ASSESSED in out
    assert NEVER_MEASURED in out


def test_control_with_pyyaml_a_dated_canvas_says_neither(tmp_path):
    """Passes before and after: the ordinary machine."""
    out = _run("session-start.sh", _project(tmp_path))
    assert NOT_READ not in out
    assert NEVER_ASSESSED not in out
    assert NEVER_MEASURED not in out


def test_control_with_pyyaml_an_undated_canvas_is_still_never(tmp_path):
    """Passes before and after: the two absence lines are kept where the file was read."""
    out = _run("session-start.sh", _project(tmp_path, dated=False))
    assert NEVER_ASSESSED in out
    assert NEVER_MEASURED in out


def test_control_the_environment_is_not_used_when_path_python_reads_yaml(tmp_path):
    """Same order as _python.sh: python3 first. An environment that cannot run is never started."""
    data, own = _own_environment(tmp_path)
    own.write_text("#!/bin/sh\nexit 97\n")
    out = _run("session-start.sh", _project(tmp_path, dated=False), data=data)
    assert NEVER_ASSESSED in out  # read, by the python3 on PATH


def test_the_not_read_line_has_its_own_id_in_the_advisory_ledger():
    found = advisory_ledger.scan(f"{NOT_READ}: no Python with PyYAML is available to Mycelium")
    assert "canvas-not-read" in found
    assert "bvssh-never-assessed" not in found


# --- the contract's first part names the interpreter for the scripts the skills call ---------

def test_part_one_names_myceliums_own_python_where_the_hooks_fell_back_to_it(tmp_path):
    """RED BEFORE 0.337.9: the line did not exist."""
    data, own = _own_environment(tmp_path)
    out = _run("contract-part.sh", _project(tmp_path), "1", shim=_no_pyyaml(tmp_path), data=data)
    assert f"Mycelium's own Python is {own}" in out
    assert "in place of `python3`" in out


def test_control_part_one_says_nothing_of_it_on_an_ordinary_machine(tmp_path):
    data, _ = _own_environment(tmp_path)
    project = _project(tmp_path)
    assert "own Python" not in _run("contract-part.sh", project, "1")
    assert "own Python" not in _run("contract-part.sh", project, "1", data=data)


def test_control_the_other_parts_never_carry_the_line(tmp_path):
    data, _ = _own_environment(tmp_path)
    out = _run("contract-part.sh", _project(tmp_path), "2", shim=_no_pyyaml(tmp_path), data=data)
    assert out.startswith("MYCELIUM OPERATING CONTRACT, part 2")
    assert "own Python" not in out


def test_the_shipped_contract_fits_with_the_line_and_a_long_path():
    own = "/Users/someone-with-a-long-name/.claude/plugins/data/" + "d" * 60 + "/pyenv/bin/python"
    text = cp.CONTRACT.read_text(encoding="utf-8")
    parts = cp.split(text, "/plugin/root", own)
    assert len(parts) <= cp.MAX_PARTS
    assert all(len(p) <= cp.PART_LIMIT for p in parts)
    assert cp.python_line(own) in parts[0]
    assert [len(p) for p in parts[1:]] == [len(p) for p in cp.split(text, "/plugin/root")[1:]]


def test_in_process_the_flag_puts_the_line_in_part_one_only(capsys):
    assert cp.main(["--part", "1", "--own-python", "/data/pyenv/bin/python"]) == 0
    one = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    assert "Mycelium's own Python is /data/pyenv/bin/python" in one
    assert cp.main(["--part", "2", "--own-python", "/data/pyenv/bin/python"]) == 0
    two = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    assert "own Python" not in two


def test_a_first_section_too_large_for_part_one_still_fails_the_check():
    """Part 1 has less room than the others; a section that fits elsewhere but opens the
    contract and does not fit there is refused, not silently cut."""
    big = "## First\n" + "x" * (cp.PART_LIMIT - 500)
    try:
        cp.split(big, "/r")
    except ValueError as e:
        assert "over the" in str(e)
    else:
        raise AssertionError("an oversized first section was accepted")
