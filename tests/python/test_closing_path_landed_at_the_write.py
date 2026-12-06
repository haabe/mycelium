"""A watched input that lands is said at the write that lands it (v0.337.10).

derive_closing_path.py --write stamps `on_close` on each watched task and `reader` on each watched
assumption: "the session that closes it re-runs derive_closing_path.py and acts on the proposal".
Nothing read either stamp, so the landing was first noticed by a later session start (dogfood
2026-12-06: two tasks closed 2026-12-02, raised 2026-12-05). `--landed task|assumption` names
stored watched inputs that have landed and are not under `fired`; post-write-nudge.sh calls it
after a write to human-tasks.yml or opportunities.yml.

Each positive has its control: an input still open, an input already under `fired`, an input first
watched in a landed state, a parked or closed diamond, a project with no stored path, the other
kind's file.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "plugins" / "mycelium" / "scripts"
HOOK = ROOT / "plugins" / "mycelium" / "hooks" / "post-write-nudge.sh"


def _mod():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import derive_closing_path

    return derive_closing_path


ACTIVE = """active_diamonds:
- id: l1
  scale: L1
  phase: define
  confidence: 0.6
  theory_gates_status:
    evidence: pass
    four_risks: pending
    jtbd: pass
    cynefin: pass
    bias: pass
    corrections: pass
"""

OPPS = """opportunities:
- id: opp-1
  status: open
  diamond_ref: l1
  solutions:
  - id: sol-1a
    status: candidate
    assumptions:
    - id: a-1a-1
      statement: first leaf assumption
      verdict: null
"""

TASKS = """schema_version: 1
pending_tasks:
- id: ht-1
  status: waiting
  horizon: '2026-09-13'
  diamond_ref: l1
"""


def _project(root, active=ACTIVE, opps=OPPS, tasks=TASKS):
    (root / ".claude" / "diamonds").mkdir(parents=True, exist_ok=True)
    (root / ".claude" / "canvas").mkdir(parents=True, exist_ok=True)
    (root / ".claude" / "diamonds" / "active.yml").write_text(active)
    (root / ".claude" / "canvas" / "opportunities.yml").write_text(opps)
    (root / ".claude" / "canvas" / "human-tasks.yml").write_text(tasks)


def _main(root, capsys, *args):
    rc = _mod().main(["--project-dir", str(root), "--today", "2026-09-10", *args])
    return rc, capsys.readouterr().out


def _stored(root, capsys):
    """A project whose l1 has a stored closing path watching ht-1 and a-1a-1, both open."""
    _project(root)
    _main(root, capsys, "--diamond-id", "l1", "--write")


def _close_task(root, status="completed"):
    p = root / ".claude" / "canvas" / "human-tasks.yml"
    p.write_text(p.read_text().replace("status: waiting", f"status: {status}"))


def _score(root, verdict="held"):
    p = root / ".claude" / "canvas" / "opportunities.yml"
    p.write_text(p.read_text().replace("verdict: null", f"verdict: {verdict}"))


def _active_text(root):
    return (root / ".claude" / "diamonds" / "active.yml").read_text()


# ------------------------------------------------------------------ the read


def test_a_closed_watched_task_is_named_with_its_diamond(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    rc, out = _main(tmp_path, capsys, "--landed", "task")
    assert rc == 0
    assert out.startswith("CLOSING PATH INPUT LANDED: ht-1 (status completed)")
    assert "l1's closing path" in out and "--diamond-id l1 --write" in out
    assert "/mycelium:diamond-progress l1" in out and "`ruling:`" in out
    assert out.count("\n") == 1  # one line: the hook hands it on as it is


def test_control_an_open_watched_task_says_nothing(tmp_path, capsys):
    _stored(tmp_path, capsys)
    rc, out = _main(tmp_path, capsys, "--landed", "task")
    assert rc == 0 and out == ""


def test_a_scored_watched_assumption_is_named(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _score(tmp_path)
    _, out = _main(tmp_path, capsys, "--landed", "assumption")
    assert "a-1a-1 (verdict held)" in out and "l1's closing path" in out


def test_control_a_pending_verdict_says_nothing(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _score(tmp_path, "pending")
    _, out = _main(tmp_path, capsys, "--landed", "assumption")
    assert out == ""


def test_each_kind_reads_its_own_file_only(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    _, out = _main(tmp_path, capsys, "--landed", "assumption")
    assert out == ""  # the task landed; the assumption did not
    _score(tmp_path)
    _, out = _main(tmp_path, capsys, "--landed", "task")
    assert "ht-1" in out and "a-1a-1" not in out


def test_it_reads_and_writes_nothing(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    before = {p: p.read_text() for p in (tmp_path / ".claude").rglob("*.yml")}
    _main(tmp_path, capsys, "--landed", "task")
    assert before == {p: p.read_text() for p in (tmp_path / ".claude").rglob("*.yml")}


def test_it_goes_quiet_once_the_path_is_re_derived(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    _, out = _main(tmp_path, capsys, "--diamond-id", "l1", "--write")
    assert "CLOSING PATH FIRED for l1" in out
    _, out = _main(tmp_path, capsys, "--landed", "task")
    assert out == ""  # under `fired` now: the proposal has been made, this is not said again


def test_control_a_task_first_watched_already_closed_is_state_not_news(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    p = tmp_path / ".claude" / "diamonds" / "active.yml"
    assert 'state: "waiting"' in p.read_text()
    p.write_text(p.read_text().replace('state: "waiting"', 'state: "completed"'))
    _, out = _main(tmp_path, capsys, "--landed", "task")
    assert out == ""


def test_control_a_parked_or_closed_diamond_is_not_read(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    p = tmp_path / ".claude" / "diamonds" / "active.yml"
    live = p.read_text()
    for state in ("parked", "killed"):
        p.write_text(live.replace("  scale: L1\n", f"  scale: L1\n  state: {state}\n"))
        _, out = _main(tmp_path, capsys, "--landed", "task")
        assert out == "", state
    p.write_text(live)
    _, out = _main(tmp_path, capsys, "--landed", "task")
    assert "ht-1" in out


def test_no_stored_path_never_opens_the_canvas_file(tmp_path, capsys):
    """A project with no stored closing path pays for one read of active.yml and no more."""
    _project(tmp_path)
    (tmp_path / ".claude" / "canvas" / "human-tasks.yml").write_text("pending_tasks: [unclosed\n")
    rc, out = _main(tmp_path, capsys, "--landed", "task")
    assert rc == 0 and out == ""  # an unparseable file would have printed "cannot parse"


def test_no_diamonds_file_and_no_canvas_file_say_nothing(tmp_path, capsys):
    rc, out = _main(tmp_path, capsys, "--landed", "task")
    assert rc == 0 and out == ""
    _stored(tmp_path, capsys)
    (tmp_path / ".claude" / "canvas" / "human-tasks.yml").unlink()
    rc, out = _main(tmp_path, capsys, "--landed", "task")
    assert rc == 0 and out == ""


def test_two_inputs_on_one_diamond_share_a_sentence(tmp_path, capsys):
    _project(tmp_path, tasks=TASKS + "- id: ht-2\n  status: waiting\n  diamond_ref: l1\n")
    _main(tmp_path, capsys, "--diamond-id", "l1", "--write")
    _close_task(tmp_path)
    _, out = _main(tmp_path, capsys, "--landed", "task")
    assert "ht-1 (status completed), ht-2 (status completed) is named on l1's" in out
    assert out.count("--diamond-id l1 --write") == 1


def test_a_block_the_script_will_not_store_over_gets_advice_that_can_be_followed(tmp_path, capsys):
    """Hand-written content stops --write (v0.322.1), so "re-derive" would repeat for good."""
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    p = tmp_path / ".claude" / "diamonds" / "active.yml"
    p.write_text(p.read_text().replace("  closes_on:\n", "  closes_on:\n    my_note: by hand\n"))
    _, out = _main(tmp_path, capsys, "--landed", "task")
    assert "ht-1 (status completed) is named on l1's closing path" in out
    assert "hand-written content" in out and "decision log" in out
    assert "`ruling:`" not in out  # there is no fired entry to write it under
    _, out = _main(tmp_path, capsys, "--diamond-id", "l1", "--write")
    assert "CLOSING PATH NOT STORED for l1" in out and "my_note" in out  # the line it points to


def test_the_stored_derivation_still_fires_as_before(tmp_path, capsys):
    """The landing rule moved into one function both paths use; --write decides as it did."""
    _stored(tmp_path, capsys)
    _close_task(tmp_path, "cancelled")
    _score(tmp_path, "broke")
    _, out = _main(tmp_path, capsys, "--diamond-id", "l1", "--write")
    assert "ht-1 closed (cancelled)" in out and "a-1a-1 has a verdict (broke)" in out
    assert 'landed_as: "status cancelled"' in _active_text(tmp_path)


# ------------------------------------------------------------------ the hook


def _hook(root, file_name):
    payload = {"tool_name": "Edit", "session_id": "s1", "tool_input": {
        "file_path": str(root / ".claude" / "canvas" / file_name),
        "old_string": "status: waiting", "new_string": "status: completed"}}
    return subprocess.run(
        ["bash", str(HOOK)], input=json.dumps(payload), text=True, capture_output=True,
        check=False,
        env={"CLAUDE_PROJECT_DIR": str(root),
             "PATH": str(Path(sys.executable).parent) + ":/usr/bin:/bin"}).stdout


def test_the_hook_says_it_on_the_write_that_closes_the_task(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    out = _hook(tmp_path, "human-tasks.yml")
    said = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "CLOSING PATH INPUT LANDED: ht-1 (status completed)" in said


def test_the_hook_says_it_on_every_such_write_until_re_derived(tmp_path, capsys):
    """Not once per session: the canvas nudge beside it is, and this must outlive it."""
    _stored(tmp_path, capsys)
    _close_task(tmp_path)
    first, second = _hook(tmp_path, "human-tasks.yml"), _hook(tmp_path, "human-tasks.yml")
    assert "CLOSING PATH INPUT LANDED" in first and "CLOSING PATH INPUT LANDED" in second
    assert "Human tasks canvas edited" in first and "Human tasks canvas edited" not in second
    _main(tmp_path, capsys, "--diamond-id", "l1", "--write")
    assert "CLOSING PATH INPUT LANDED" not in _hook(tmp_path, "human-tasks.yml")


def test_the_hook_says_it_on_the_write_that_scores_the_assumption(tmp_path, capsys):
    _stored(tmp_path, capsys)
    _score(tmp_path)
    out = _hook(tmp_path, "opportunities.yml")
    assert "CLOSING PATH INPUT LANDED: a-1a-1 (verdict held)" in out


def test_control_the_hook_is_quiet_while_the_input_is_open_and_on_other_files(tmp_path, capsys):
    _stored(tmp_path, capsys)
    assert "CLOSING PATH INPUT LANDED" not in _hook(tmp_path, "human-tasks.yml")
    _close_task(tmp_path)
    assert "CLOSING PATH INPUT LANDED" not in _hook(tmp_path, "gist.yml")
    assert "CLOSING PATH INPUT LANDED" not in _hook(tmp_path, "opportunities.yml")
