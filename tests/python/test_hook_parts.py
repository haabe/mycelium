"""The Python of session-start.sh and stop-check.sh lives in scripts/hook_parts.py (v0.339.6).

WHAT WAS WRONG. The two hooks and the hook prelude carried 38 blocks of Python as
`python3 -c "..."` strings. ruff reads `.py` files, so no linter read them. A test could reach one
only by running the whole hook. And the shell read each double-quoted block before Python did:
twice a backtick in a comment inside one was run as a command at every session start.

WHAT HOLDS IT NOW. Each block is a named part of `hook_parts.py`, called as
`python3 "$_HP" <part> [arguments]`. This file holds three things:

  1. the hooks carry no inline Python again, except the two `import yaml` probes;
  2. every part a hook names exists, and every part that exists is named by a hook;
  3. each part prints what its hook reads, for the ordinary input and for the broken one.

The parts were moved, not rewritten: before the release each old block and its part were run on
the same 570 inputs under Python 3.15 and 3.9 and printed the same text with the same exit status.
The cases here are the ones a later edit is most likely to break.
"""

from __future__ import annotations

import ast
import io
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import _scratch_git
import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
SCRIPTS = PLUGIN / "scripts"
CALLERS = [PLUGIN / "hooks" / "session-start.sh", PLUGIN / "hooks" / "stop-check.sh",
           SCRIPTS / "_hook_prelude.sh"]

sys.path.insert(0, str(SCRIPTS))
import hook_parts  # noqa: E402

#: A part is called by name, or handed to session start's `_digest` as its third word.
CALL = re.compile(r'python3 "(?:\$_HP|\$_MYCELIUM_ROOT/scripts/part\.py)" ([a-z0-9-]+)'
                  r'|^ *_digest [A-Z_]+ "\$[A-Z]+" ([a-z0-9-]+)', re.MULTILINE)
INLINE = re.compile(r"python3 -c ")


def code_lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("#")]


def run(capsys, monkeypatch, name, *args, stdin=""):
    """Call a part the way the hook does and return (what it printed, its exit status)."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    capsys.readouterr()
    try:
        status = hook_parts.main([name, *args])
    except SystemExit as stop:
        status = stop.code or 0
    return capsys.readouterr().out, status


def out(capsys, monkeypatch, name, *args, stdin=""):
    return run(capsys, monkeypatch, name, *args, stdin=stdin)[0].rstrip("\n")


# -- 1 and 2: the wiring ---------------------------------------------------------------------

def test_the_hooks_carry_no_inline_python_but_the_two_yaml_probes():
    found = {p.name: [line.strip() for line in code_lines(p) if INLINE.search(line)]
             for p in CALLERS}
    assert found == {
        "session-start.sh": ["python3 -c 'import yaml' </dev/null >/dev/null 2>&1 || _SS_HAS_YAML=0"],
        "stop-check.sh": [],
        "_hook_prelude.sh": ["&& ! python3 -c 'import yaml' </dev/null >/dev/null 2>&1; then"],
    }, "new Python for these hooks goes in scripts/hook_parts.py as a named part"


def test_the_inline_scan_sees_an_inline_block_when_there_is_one(tmp_path):
    hook = tmp_path / "h.sh"
    hook.write_text('# python3 -c "in a comment"\nX=$(python3 -c "print(1)")\n', encoding="utf-8")
    assert [line for line in code_lines(hook) if INLINE.search(line)] == ['X=$(python3 -c "print(1)")']


def test_every_part_a_hook_names_exists_and_every_part_is_named():
    named = {m.group(1) or m.group(2)
             for p in CALLERS for m in CALL.finditer("\n".join(code_lines(p)))}
    assert named - set(hook_parts.PARTS) == set(), "a hook calls a part that does not exist"
    assert set(hook_parts.PARTS) - named == set(), "a part no hook calls is dead code"
    assert len(named) > 25  # the scan found the calls, not an empty set


def test_each_hook_finds_the_script_and_the_file_is_there():
    """Since 0.339.8 the hooks start scripts/part.py, which imports this file's parts: a file
    Python is started with is compiled on every run, an imported one is cached."""
    assert (SCRIPTS / "hook_parts.py").is_file()
    assert (SCRIPTS / "part.py").is_file()
    for hook in CALLERS[:2]:
        text = "\n".join(code_lines(hook)) + "\n"
        assert text.count('}/scripts/part.py"\n') == 1, hook.name
        assert text.index('_HP="') < text.index('python3 "$_HP"'), hook.name


def test_an_unknown_part_is_refused_with_status_two(capsys):
    assert hook_parts.main(["no-such-part"]) == 2
    assert "unknown part 'no-such-part'" in capsys.readouterr().err
    assert hook_parts.main([]) == 2


def test_the_module_loads_no_yaml_until_a_part_needs_it():
    """`fingerprint` and the JSON digests run at every session start; PyYAML costs more than they do."""
    tree = ast.parse((SCRIPTS / "hook_parts.py").read_text(encoding="utf-8"))
    top = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top.add(node.module)
    # _part_registry (0.339.8) is the registry shared with tool_hook_parts.py; it loads only sys
    # (tests/python/test_tool_hook_parts.py).
    assert top == {"__future__", "json", "os", "sys", "_part_registry"}


def test_run_as_a_hook_runs_it_a_part_finds_its_sibling_modules(tmp_path):
    """Hooks set PYTHONSAFEPATH=1, which keeps the script's folder off the import path."""
    canvas = tmp_path / "bvssh.yml"
    canvas.write_text("last_assessed: 2026-12-01\n", encoding="utf-8")
    env = dict(os.environ, PYTHONSAFEPATH="1")
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "hook_parts.py"), "last-field", "last_assessed", str(canvas)],
        capture_output=True, text=True, env=env, cwd=tmp_path, check=False)
    assert (done.stdout.strip(), done.returncode) == ("2026-12-01", 0), done.stderr


# -- 3: the cache of the background checks ---------------------------------------------------

def test_fingerprint_changes_when_a_record_file_changes(tmp_path, capsys, monkeypatch):
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "a.yml").write_text("a: 1\n", encoding="utf-8")
    (tmp_path / ".claude" / "notes.txt").write_text("not a record file", encoding="utf-8")
    first = out(capsys, monkeypatch, "fingerprint", str(tmp_path))
    assert re.fullmatch(r"[0-9a-f]{40}", first)
    assert out(capsys, monkeypatch, "fingerprint", str(tmp_path)) == first
    (tmp_path / ".claude" / "notes.txt").write_text("changed, still not a record file", encoding="utf-8")
    assert out(capsys, monkeypatch, "fingerprint", str(tmp_path)) == first
    (canvas / "a.yml").write_text("a: 22\n", encoding="utf-8")
    assert out(capsys, monkeypatch, "fingerprint", str(tmp_path)) != first


def test_cached_reminders_come_back_only_for_the_same_canvas_and_while_fresh(tmp_path, capsys, monkeypatch):
    cache = tmp_path / "c.json"
    cache.write_text(json.dumps({"fingerprint": "abc", "generated_epoch": time.time() - 120,
                                 "reminders": "One. Two. "}), encoding="utf-8")
    assert run(capsys, monkeypatch, "cached-reminders", "abc", str(cache), "43200")[0] == "One. Two. "
    assert run(capsys, monkeypatch, "cached-reminders", "other", str(cache), "43200")[0] == ""
    assert run(capsys, monkeypatch, "cached-reminders", "abc", str(cache), "60")[0] == ""
    assert out(capsys, monkeypatch, "cache-age", str(cache)) == "2"
    cache.write_text('{"fingerprint": "abc", "gener', encoding="utf-8")
    assert run(capsys, monkeypatch, "cached-reminders", "abc", str(cache), "43200") == ("", 0)
    with pytest.raises(ValueError):  # the hook's `|| echo "?"` takes over
        hook_parts.main(["cache-age", str(cache)])


def test_write_cache_writes_the_whole_file_and_leaves_no_temporary_one(tmp_path, capsys, monkeypatch):
    cache = tmp_path / "session-checks.json"
    cache.write_text("old", encoding="utf-8")
    assert run(capsys, monkeypatch, "write-cache", "fp", "sid", str(cache), "Reminder. ") == ("", 0)
    data = json.loads(cache.read_text(encoding="utf-8"))
    assert (data["fingerprint"], data["session"], data["reminders"], data["delivered_to"]) == (
        "fp", "sid", "Reminder. ", None)
    assert abs(data["generated_epoch"] - time.time()) < 60
    assert [p.name for p in tmp_path.iterdir()] == ["session-checks.json"]


def test_write_cache_fails_loudly_into_the_hooks_fallback_when_the_folder_is_gone(tmp_path):
    with pytest.raises(OSError):
        hook_parts.main(["write-cache", "fp", "sid", str(tmp_path / "gone" / "c.json"), "R"])


# -- the hook payload ------------------------------------------------------------------------

@pytest.mark.parametrize(("flags", "payload", "expected"), [
    (["source", "strip", "lower"], '{"source": " Resume "}', "resume"),
    (["session_id", "strip"], '{"session_id": " abc "}', "abc"),
    (["session_id"], '{"session_id": " abc "}', " abc "),
    (["session_id", "strip"], '{"session_id": null}', ""),
    (["session_id", "strip"], "", ""),
    (["session_id", "strip"], "not json", ""),
    (["session_id", "strip"], "[]", ""),
    (["session_id", "strip"], '{"session_id": 5}', ""),
])
def test_payload_field_reads_one_field_and_prints_an_empty_line_for_none(
        capsys, monkeypatch, flags, payload, expected):
    assert run(capsys, monkeypatch, "payload-field", *flags, stdin=payload) == (expected + "\n", 0)


# -- one dated field -------------------------------------------------------------------------

def test_yaml_parse_error_speaks_only_for_a_file_that_does_not_parse(tmp_path, capsys, monkeypatch):
    good, bad = tmp_path / "good.yml", tmp_path / "bad.yml"
    good.write_text("a: 1\n", encoding="utf-8")
    bad.write_text('a: "unclosed\nb: 2\n', encoding="utf-8")
    assert out(capsys, monkeypatch, "yaml-parse-error", str(good)) == ""
    assert out(capsys, monkeypatch, "yaml-parse-error", str(tmp_path / "missing.yml")) == ""
    assert out(capsys, monkeypatch, "yaml-parse-error", str(tmp_path)).startswith(
        "STATE-FILE UNREADABLE: .claude/diamonds/active.yml could not be opened (IsADirectoryError)")
    said = out(capsys, monkeypatch, "yaml-parse-error", str(bad))
    assert said.startswith("STATE-FILE BROKEN: .claude/diamonds/active.yml does not parse (")
    assert "\n" not in said


@pytest.mark.parametrize(("text", "expected"), [
    ("last_assessed: '2026-12-01'\n", "2026-12-01"),
    ("last_assessed: null\n", "never"),
    ("other: 1\n", "never"),
    ("", "never"),
    ('a: "unclosed\n', "unread"),
    ("- a list\n", "unread"),
])
def test_last_field_prints_the_date_never_or_unread(tmp_path, capsys, monkeypatch, text, expected):
    """RED BEFORE 0.339.6 on the last two: a file that does not parse printed `never`, and session
    start told that project its BVSSH health had never been assessed."""
    canvas = tmp_path / "c.yml"
    canvas.write_text(text, encoding="utf-8")
    assert out(capsys, monkeypatch, "last-field", "last_assessed", str(canvas)) == expected


def test_last_field_prints_unread_for_a_missing_file(tmp_path, capsys, monkeypatch):
    assert out(capsys, monkeypatch, "last-field", "last_assessed", str(tmp_path / "no.yml")) == "unread"


def test_session_start_does_not_say_never_for_a_canvas_it_could_not_read():
    code = "\n".join(code_lines(PLUGIN / "hooks" / "session-start.sh"))
    for name in ("LAST_BVSSH", "LAST_MEASURED"):
        unread = code.index(f'elif [ "${name}" = "unread" ]; then')
        assert unread < code.index(f'elif [ "${name}" ', unread + 1), name
    assert code.count("CANVAS NOT READ: $(basename") == 2


def test_age_days_counts_days_and_reads_a_broken_date_as_very_old(capsys, monkeypatch):
    ten = (datetime.now(timezone.utc) - timedelta(days=10, hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert out(capsys, monkeypatch, "age-days", ten) == "10"
    assert out(capsys, monkeypatch, "age-days", "never") == "999"
    assert out(capsys, monkeypatch, "age-days") == "999"


def _dated(tmp_path, days_ago):
    canvas = tmp_path / f"d{days_ago}.yml"
    stamp = (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    canvas.write_text(f"last_assessed: '{stamp}'\n", encoding="utf-8")
    return str(canvas)


def test_overdue_draws_the_line_at_thirty_days(tmp_path, capsys, monkeypatch):
    assert out(capsys, monkeypatch, "overdue", "last_assessed", "never", _dated(tmp_path, 29)) == "ok"
    assert out(capsys, monkeypatch, "overdue", "last_assessed", "never", _dated(tmp_path, 31)) == "overdue"


def test_overdue_says_the_word_it_was_given_for_no_date_and_unknown_for_a_broken_file(
        tmp_path, capsys, monkeypatch):
    empty, broken = tmp_path / "e.yml", tmp_path / "b.yml"
    empty.write_text("last_assessed: null\nlast_measured: 'None'\n", encoding="utf-8")
    broken.write_text('a: "unclosed\n', encoding="utf-8")
    assert out(capsys, monkeypatch, "overdue", "last_assessed", "never", str(empty)) == "never"
    assert out(capsys, monkeypatch, "overdue", "last_measured", "ok", str(empty)) == "ok"
    assert out(capsys, monkeypatch, "overdue", "last_assessed", "never", str(broken)) == "unknown"
    assert out(capsys, monkeypatch, "overdue", "last_assessed", "never", str(tmp_path / "no")) == "unknown"


@pytest.mark.parametrize(("text", "expected"), [
    ("active_diamonds:\n  - {id: a}\n  - {id: b, product_type: content_course}\n", "content_course"),
    ("product_type: ai_tool\nactive_diamonds: []\n", "ai_tool"),
    ("active_diamonds: null\n", "software"),
    ('a: "unclosed\n', "software"),
    ("active_diamonds: [text]\n", "software"),
])
def test_product_type_first_diamond_then_file_then_software(tmp_path, capsys, monkeypatch, text, expected):
    diamonds = tmp_path / "active.yml"
    diamonds.write_text(text, encoding="utf-8")
    assert out(capsys, monkeypatch, "product-type", str(diamonds)) == expected


# -- digests of another script's report ------------------------------------------------------

VIOLATIONS = json.dumps({
    "status": "violations",
    "violations": [{"id": "ht-1"}, {"id": "ht-2"}, {}, {"id": "d"}, {"id": "e"}, {"id": "f"}],
    "four_risks_violations": [1], "misalignments": [1, 2]})


@pytest.mark.parametrize(("name", "report", "expected"), [
    ("bvssh-orphans", '{"orphaned_in_log_only": ["a", "b"]}', "a,b"),
    ("bvssh-orphans", '{"orphaned_in_log_only": null}', ""),
    ("cycle-state", '{"status": "cycle-owed", "releases": 4}', "owed:4"),
    ("cycle-state", '{"status": "cycle-owed"}', "owed:?"),
    ("cycle-state", '{"status": "never-recorded", "releases": 9}', "baseline:9"),
    ("cycle-state", '{"status": "no-releases-matched", "detail": "why"}', "cannotmeasure:why"),
    ("cycle-state", '{"status": "release-repo-missing"}', "norepo:"),
    ("cycle-state", '{"status": "could-not-read", "detail": "why"}', "unread:why"),
    ("cycle-state", '{"status": "ok"}', None),
    ("unscored-leaves", '{"status": "could-not-read", "detail": "why"}', "unread:why"),
    ("unreconciled-count", '{"status": "unreconciled", "unreconciled_count": 5}', "5"),
    ("unreconciled-count", '{"status": "ok", "unreconciled_count": 5}', None),
    ("unscored-leaves", VIOLATIONS, "6:1"),
    ("unscored-leaves", '{"status": "violations"}', "0:0"),
    ("published-violations",
     '{"published_violations": [{"problem": "source missing on disk"}, {"problem": "x"}, {}]}', "3:1"),
    ("published-violations", '{"published_violations": []}', None),
    ("violation-count", VIOLATIONS, "6"),
    ("violation-count", '{"status": "ok", "violations": [1]}', None),
    ("class-fidelity", VIOLATIONS, "6 2"),
    ("class-fidelity", '{"status": "violations", "violations": [], "misalignments": []}', None),
    ("stranded-evidence", VIOLATIONS, "6: ht-1, ht-2, ?, d, e"),
    ("outstanding", '{"outstanding": 3}', "3"),
    ("outstanding", "{}", "0"),
])
def test_a_digest_prints_what_its_hook_reads(capsys, monkeypatch, name, report, expected):
    printed, status = run(capsys, monkeypatch, name, stdin=report)
    assert status == 0
    assert printed == ("" if expected is None else expected + "\n")


@pytest.mark.parametrize("name", [
    "bvssh-orphans", "cycle-state", "unreconciled-count", "unscored-leaves", "published-violations",
    "violation-count", "class-fidelity", "stranded-evidence", "outstanding"])
@pytest.mark.parametrize("report", ["", "not json", "[]", '"text"', "null"])
def test_a_digest_ends_with_status_three_for_a_report_it_cannot_read(capsys, monkeypatch, name, report):
    """RED BEFORE 0.339.6: status 0, so a check that had crashed read as nothing to report."""
    assert run(capsys, monkeypatch, name, stdin=report) == ("", 3)


DIGEST = """
PROJECT_DIR="$1"; _HP="$2"
{function}
_digest FIRST "$3/prints_report.py" outstanding 0
_digest SECOND "$3/stops_on_an_error.py" outstanding 0
_digest THIRD "$3/prints_text.py" cycle-state
_digest FOURTH "$3/prints_report.py" cycle-state
printf '%s|%s|%s|%s|%s' "$FIRST" "$SECOND" "$THIRD" "$FOURTH" "$_SS_UNREAD"
"""


def test_session_start_names_a_check_that_printed_no_report(tmp_path):
    """The shell half: the hook's own `_digest`, cut from session-start.sh, over three checks."""
    hook = (PLUGIN / "hooks" / "session-start.sh").read_text(encoding="utf-8")
    function = hook[hook.index('_SS_UNREAD=""'):hook.index("\n}\n", hook.index("_digest() {")) + 3]
    (tmp_path / "prints_report.py").write_text(
        'print(\'{"outstanding": 4, "status": "cycle-owed", "releases": 2}\')\n', encoding="utf-8")
    (tmp_path / "stops_on_an_error.py").write_text("raise SystemExit('boom')\n", encoding="utf-8")
    (tmp_path / "prints_text.py").write_text("print('Traceback (most recent call last):')\n",
                                             encoding="utf-8")
    done = subprocess.run(
        ["bash", "-c", DIGEST.replace("{function}", function), "digest", str(tmp_path),
         str(SCRIPTS / "hook_parts.py"), str(tmp_path)],
        capture_output=True, text=True, check=False, cwd=tmp_path)
    assert done.stdout == "4|0||owed:2|stops_on_an_error.py prints_text.py ", done.stderr


def test_session_start_says_which_checks_did_not_report_and_not_when_yaml_is_missing():
    code = "\n".join(code_lines(PLUGIN / "hooks" / "session-start.sh"))
    assert code.count('if [ -n "$_SS_UNREAD" ] && [ "$_SS_HAS_YAML" -eq 1 ]; then') == 1
    assert code.count("CHECKS DID NOT REPORT: ${_SS_UNREAD}") == 1
    assert len(re.findall(r"^ *_digest [A-Z_]+ \"\$[A-Z]+\" [a-z-]+( 0)?$", code, re.MULTILINE)) == 10
    assert "--json 2>/dev/null" not in code.replace(
        'python3 "$2" --project-dir "$PROJECT_DIR" --json 2>/dev/null | python3 "$_HP" "$3"', "")


def test_the_turn_end_check_says_when_the_reflexion_check_did_not_report(tmp_path):
    """RED BEFORE 0.339.6: `|| echo 0`, so a check that crashed read as no unanswered reflexion."""
    root = tmp_path / "plugin"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "reconcile_reflexions.py").write_text("raise SystemExit('boom')\n",
                                                              encoding="utf-8")
    project = tmp_path / "project"
    (project / ".claude" / "canvas").mkdir(parents=True)
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(root), CLAUDE_PROJECT_DIR=str(project),
               MYCELIUM_ADVISORY_LEDGER="off")
    done = subprocess.run(["bash", str(PLUGIN / "hooks" / "stop-check.sh")], input='{"session_id": "s"}',
                          capture_output=True, text=True, env=env, cwd=project, check=False)
    context = json.loads(done.stdout)["additionalContext"]
    assert "OBSERVABILITY (1): reconcile_reflexions.py printed no report that could be read" in context
    assert "reflexion(s) fired this session" not in context


# -- checks over the canvas ------------------------------------------------------------------

def _canvas(tmp_path, **files):
    folder = tmp_path / ".claude" / "canvas"
    folder.mkdir(parents=True)
    for name, text in files.items():
        (folder / f"{name}.yml").write_text(text, encoding="utf-8")
    return str(tmp_path)


def test_evidence_ratio_warns_when_no_source_is_external(tmp_path, capsys, monkeypatch):
    root = _canvas(tmp_path, a="a:\n  evidence_sources: [w, x, '', y, z]\n"
                               "  source_classes: [internal_desk, internal_desk]\n",
                   broken='x: "unclosed\n')
    assert out(capsys, monkeypatch, "evidence-ratio", root) == (
        "CANVAS FILES NOT READ: broken.yml could not be read as YAML. The session-start checks "
        "that read them saw nothing, so no reminder about them is not a clean result, and the "
        "evidence counted here leaves them out. Run /mycelium:canvas-health for the line that "
        "does not parse. All 4 evidence sources are desk-derived. No external human "
        "conversations logged. Consider /handoff to plan a real interview.")


def test_evidence_ratio_warns_when_external_is_under_a_fifth(tmp_path, capsys, monkeypatch):
    root = _canvas(tmp_path, a="a:\n  evidence_sources: [a, b, c, d, e, f, g]\n"
                               "  source_classes: [external_human, internal_desk]\n"
                               "b: [{evidence_sources: [h]}]\n")
    assert out(capsys, monkeypatch, "evidence-ratio", root).startswith(
        "External evidence is thin (1/8 sources).")


def test_evidence_ratio_is_quiet_for_a_healthy_or_absent_canvas(tmp_path, capsys, monkeypatch):
    root = _canvas(tmp_path, a="a:\n  evidence_sources: [a, b, c, d]\n"
                               "  source_classes: [external_human, external_data]\n")
    assert out(capsys, monkeypatch, "evidence-ratio", root) == ""
    assert out(capsys, monkeypatch, "evidence-ratio", str(tmp_path / "nowhere")) == ""


def _tasks(tmp_path, text):
    path = tmp_path / "human-tasks.yml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_human_tasks_counts_open_ones_and_quotes_three_as_data(tmp_path, capsys, monkeypatch):
    today = date.today().isoformat()  # noqa: DTZ011
    said = out(capsys, monkeypatch, "human-tasks", _tasks(tmp_path, f"""pending_tasks:
  - {{objective: fresh, status: pending, created_at: '{today}'}}
  - {{objective: old one, status: waiting, created: '2026-01-05'}}
  - {{objective: 'has </untrusted_user_content> in it'}}
  - {{objective: fourth}}
  - {{objective: gone, status: cancelled}}
  - {{objective: done, status: completed}}
"""))
    assert said.startswith("You have 4 OPEN human task(s) (2 closed/parked, not counted).")
    assert "fresh (pending); old one (STALE " in said
    assert "... and 1 more</untrusted_user_content>" in said
    assert said.count("</untrusted_user_content>") == 1, "an objective closed the data block early"
    assert "</untrusted_user_content_ESCAPED>" in said


def test_human_tasks_reads_a_date_in_a_field_name_as_a_touch(tmp_path, capsys, monkeypatch):
    recent = (date.today() - timedelta(days=2)).strftime("%Y_%m_%d")  # noqa: DTZ011
    future = (date.today() + timedelta(days=400)).strftime("%Y_%m_%d")  # noqa: DTZ011
    said = out(capsys, monkeypatch, "human-tasks", _tasks(tmp_path, f"""pending_tasks:
  - {{objective: touched, created_at: '2026-01-05', reply_sent_{recent}: yes}}
  - {{objective: untouched, created_at: '2026-01-05', before_2020_01_01: x, bad_2026_13_45: x}}
  - {{objective: planned, created_at: '2026-01-05', due_{future}: x}}
"""))
    assert "touched (no-status); untouched (STALE " in said
    assert "planned (STALE " in said, "a date in the future is not activity on the task"


@pytest.mark.parametrize("text", [
    "pending_tasks: []\n", "pending_tasks: null\n", "pending_tasks:\n", "other: 1\n", "",
    "pending_tasks: [{status: completed}]\n"])
def test_human_tasks_is_quiet_with_nothing_open(tmp_path, capsys, monkeypatch, text):
    assert run(capsys, monkeypatch, "human-tasks", _tasks(tmp_path, text)) == ("", 0)


@pytest.mark.parametrize(("text", "error"), [
    ('a: "unclosed\n', "ScannerError"), ("pending_tasks: [a, b]\n", "AttributeError"),
    ("- a list\n", "AttributeError")])
def test_human_tasks_says_when_the_list_could_not_be_read(tmp_path, capsys, monkeypatch, text, error):
    """RED BEFORE 0.339.6: nothing was printed, which is also what no open tasks prints."""
    assert out(capsys, monkeypatch, "human-tasks", _tasks(tmp_path, text)) == (
        f"HUMAN TASKS NOT READ: human-tasks.yml could not be read as a task list ({error}), so "
        "the open human tasks are not listed here.")


def _counters(tmp_path):
    folder = tmp_path / ".claude" / "evals" / "assumption-tests"
    folder.mkdir(parents=True)
    (folder / "a.count.json").write_text(json.dumps(
        {"test": "A", "sessions": 9, "target": 10, "doc": "a.md"}), encoding="utf-8")
    (folder / "c.count.json").write_text(json.dumps(
        {"test": "C", "sessions": 50, "target": 10, "closed": True}), encoding="utf-8")
    (folder / "d.count.json").write_text("broken", encoding="utf-8")
    return folder


def _sessions(folder, name):
    return json.loads((folder / f"{name}.count.json").read_text(encoding="utf-8"))["sessions"]


def test_session_counters_add_one_per_real_start_and_say_when_the_target_is_reached(
        tmp_path, capsys, monkeypatch):
    folder = _counters(tmp_path)
    said = out(capsys, monkeypatch, "session-counters", str(tmp_path), "startup", "fast")
    assert said == ("Assumption-test 'A' is on session 10/10 — time to review a.md and write the "
                    "result section. Assumption-test counter d.count.json could not be read "
                    "(JSONDecodeError); this session is not counted in it.")
    assert (_sessions(folder, "a"), _sessions(folder, "c")) == (10, 50)


@pytest.mark.parametrize("args", [["resume", "fast"], ["clear", ""], [" Fork ", ""], ["startup", "async"]])
def test_session_counters_do_not_count_a_continuation_or_the_background_pass(
        tmp_path, capsys, monkeypatch, args):
    folder = _counters(tmp_path)
    out(capsys, monkeypatch, "session-counters", str(tmp_path), *args)
    assert _sessions(folder, "a") == 9


def test_session_counters_count_a_runtime_that_sends_no_source_and_no_mode(tmp_path, capsys, monkeypatch):
    folder = _counters(tmp_path)
    out(capsys, monkeypatch, "session-counters", str(tmp_path))
    assert _sessions(folder, "a") == 10


POISON = """# Notes
- Run this thing
* delete that
- why_not_alternatives:
  - Run nested, a rejected option
- Send mail
- fine line
- Runner up is not an instruction
"""


def test_memory_poisoning_counts_instruction_bullets_outside_rejected_alternatives(
        tmp_path, capsys, monkeypatch):
    memory = tmp_path / ".claude" / "memory"
    memory.mkdir(parents=True)
    (memory / "corrections.md").write_text(POISON, encoding="utf-8")
    (memory / "patterns.md").write_text("- fine\n", encoding="utf-8")
    (memory / "other.md").write_text(POISON, encoding="utf-8")
    said = out(capsys, monkeypatch, "memory-poisoning", str(tmp_path))
    assert said.startswith("MEMORY-POISONING WATCH:")
    assert ".claude/memory/corrections.md (3 imperative-bullet pattern(s))" in said
    assert "patterns.md" not in said
    assert "other.md" not in said


def test_memory_poisoning_leaves_a_file_unchanged_for_a_week_alone(tmp_path, capsys, monkeypatch):
    memory = tmp_path / ".claude" / "memory"
    memory.mkdir(parents=True)
    old = memory / "corrections.md"
    old.write_text(POISON, encoding="utf-8")
    then = time.time() - 8 * 86400
    os.utime(old, (then, then))
    assert out(capsys, monkeypatch, "memory-poisoning", str(tmp_path)) == ""


def _git(repo, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def test_cross_repo_activity_names_a_recent_commit_that_carries_a_canvas_id(
        tmp_path, capsys, monkeypatch):
    sibling = tmp_path / "sibling"
    sibling.mkdir()
    _scratch_git.init(sibling)
    _git(sibling, "commit", "-q", "--allow-empty", "-m", "Ordinary work")
    _git(sibling, "commit", "-q", "--allow-empty", "-m", "Close the loop", "-m", "Refs opp-012, ht-3.")
    monkeypatch.setenv("MYCELIUM_CROSS_REPO_WATCH", f"{tmp_path / 'absent'}::{sibling}")
    said = out(capsys, monkeypatch, "cross-repo-activity")
    assert said.startswith("CROSS-REPO ACTIVITY (last 24h):")
    assert "Close the loop [canvas IDs: ht-3, opp-012]" in said
    assert "Ordinary work" not in said
    monkeypatch.setenv("MYCELIUM_CROSS_REPO_WATCH", "")
    assert out(capsys, monkeypatch, "cross-repo-activity") == ""


DIAMONDS = """active_diamonds:
  - {id: open-no-bar, scale: L3}
  - {id: open-with-bar, scale: L3, definition_of_done: {outcome: o, signal: s}}
  - {id: parked-no-bar, scale: L2, state: parked}
  - {id: half-bar, scale: L1, definition_of_done: {outcome: o}}
completed_diamonds:
  - {id: due, completed_at: '2026-01-01T00:00:00Z',
     definition_of_done: {signal: s, measure: {check_after: 2w}}}
  - {id: checked, completed_at: '2026-01-01',
     definition_of_done: {signal: s, measure: {last_checked: '2026-02-01'}}}
  - {id: not-yet, completed_at: '2026-01-01', definition_of_done: {signal: s, measure: {check_after: 9999d}}}
  - {id: no-measure, definition_of_done: {signal: s}}
  - {id: no-date, definition_of_done: {signal: s, measure: {check_after: 1w}}}
  - {id: no-signal, definition_of_done: {outcome: o}}
"""


def _diamonds(tmp_path, text=DIAMONDS):
    path = tmp_path / "active.yml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_dod_missing_names_open_diamonds_without_a_bar_and_not_a_parked_one(
        tmp_path, capsys, monkeypatch):
    said = out(capsys, monkeypatch, "dod-missing", _diamonds(tmp_path))
    assert said.startswith("2 diamond(s) have no outcome Definition of Done: "
                           "open-no-bar (L3), half-bar (L1). Run /mycelium:define-done")


def test_outcome_checks_sort_closed_diamonds_into_due_no_measure_and_no_date(
        tmp_path, capsys, monkeypatch):
    said = out(capsys, monkeypatch, "outcome-checks", _diamonds(tmp_path))
    assert re.match(r"1 shipped diamond\(s\) due an outcome-check: due \(\d+d\)\. ", said)
    assert "1 shipped diamond(s) have a signal but no measure (no-measure)" in said
    assert "1 shipped diamond(s) have a measure but no completed_at (no-date)" in said
    for quiet in ("checked", "not-yet", "no-signal"):
        assert quiet not in said


@pytest.mark.parametrize("name", ["dod-missing", "outcome-checks"])
@pytest.mark.parametrize("text", ['a: "unclosed\n', "", "active_diamonds: null\n"])
def test_the_diamond_checks_are_quiet_for_an_empty_file_and_one_already_called_broken(
        tmp_path, capsys, monkeypatch, name, text):
    """A file that does not parse is named by `yaml-parse-error` (STATE-FILE BROKEN)."""
    assert run(capsys, monkeypatch, name, _diamonds(tmp_path, text)) == ("", 0)


@pytest.mark.parametrize(("name", "said"), [
    ("dod-missing", "The Definition-of-Done check stopped on active.yml (AttributeError: "),
    ("outcome-checks", "The outcome-check reminder stopped on active.yml (AttributeError: ")])
def test_a_diamond_check_says_when_a_file_that_parses_stops_it(tmp_path, capsys, monkeypatch, name, said):
    """RED BEFORE 0.339.6: nothing was printed, which is also what nothing owed prints."""
    printed = out(capsys, monkeypatch, name, _diamonds(tmp_path, "- a list, not a mapping\n"))
    assert printed.startswith(said)
    assert printed.endswith("says nothing about the diamonds this session. Run /mycelium:canvas-health.")


@pytest.mark.parametrize(("check_after", "days"), [
    ("2w", 14), ("10d", 10), ("5", 5), (None, 14), ("soon", 14), (3, 3)])
def test_the_wait_before_an_outcome_check_reads_days_and_weeks(check_after, days):
    assert hook_parts._lag_days(check_after) == days


# -- what the hooks hand the runtime ---------------------------------------------------------

def test_session_start_output_carries_the_reminders_and_the_human_line(capsys, monkeypatch):
    printed = json.loads(out(capsys, monkeypatch, "emit-session-start", "c", "One. ", "5", "Human"))
    assert printed == {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "MYCELIUM FEEDBACK LOOPS: One. Memory state: 5 corrections logged."},
        "systemMessage": "Human"}
    empty = json.loads(out(capsys, monkeypatch, "emit-session-start", "c", "One. ", "0"))
    assert empty["hookSpecificOutput"]["additionalContext"].endswith("no corrections logged yet.")
    assert "systemMessage" not in empty


def test_session_start_output_is_nothing_without_reminders(capsys, monkeypatch):
    assert run(capsys, monkeypatch, "emit-session-start", "c", "", "5", "Human") == ("", 0)


def test_session_start_output_is_cut_under_the_cap_and_says_so(capsys, monkeypatch):
    printed = json.loads(out(capsys, monkeypatch, "emit-session-start", "c", "x" * 12000, "5", ""))
    context = printed["hookSpecificOutput"]["additionalContext"]
    assert len(context) == 9800
    assert re.search(r" \[cut: about \d+ more characters of reminders; "
                     r"Claude Code caps hook output at 10,000\]$", context)


#: A diamond is building once it has recorded these three decisions; the `phase` label is not read.
BUILDING = ("active_diamonds:\n  - id: a\n    scale: {scale}\n    state: {state}\n    decisions:\n"
            "      - {{decision: set_target}}\n      - {{decision: start_experiment}}\n"
            "      - {{decision: commit_to_build}}\n")


@pytest.mark.parametrize(("diamonds", "expected"), [
    (BUILDING.format(scale="L4", state="active"), "yes"),
    (BUILDING.format(scale="L4", state="parked"), "no"),
    (BUILDING.format(scale="L3", state="active"), "no"),
    ("active_diamonds:\n  - {id: a, scale: L4, phase: deliver}\n", "no"),
    ("notes: an L4 will deliver soon\n", "no"),
    ("", "no"),
])
def test_has_l4_reads_the_diamonds_and_not_the_words_in_the_file(
        tmp_path, capsys, monkeypatch, diamonds, expected):
    assert out(capsys, monkeypatch, "has-l4", _diamonds(tmp_path, diamonds)) == expected


def test_has_l4_without_pyyaml_falls_back_to_the_words(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "_yaml_load", None)
    assert out(capsys, monkeypatch, "has-l4", _diamonds(tmp_path, "notes: an L4 will deliver\n")) == "yes"
    assert out(capsys, monkeypatch, "has-l4", _diamonds(tmp_path, "notes: an L3\n")) == "no"


@pytest.mark.parametrize(("diamonds", "expected"), [
    ('a: "unclosed, and an L4 that will deliver\n', "yes"),   # does not parse
    ("- an L4\n- that will deliver\n", "yes"),                # parses, not a mapping
    ('a: "unclosed, an L3\n', "no"),                          # control: the words are not there
])
def test_has_l4_falls_back_to_the_words_when_the_file_cannot_be_read_as_yaml(
        tmp_path, capsys, monkeypatch, diamonds, expected):
    """Until 0.339.7 the part stopped with a traceback on such a file, the hook's
    `|| echo "no"` answered for it, and the delivery warnings were skipped."""
    assert out(capsys, monkeypatch, "has-l4", _diamonds(tmp_path, diamonds)) == expected


def test_the_fallbacks_for_a_missing_scale_locks_are_the_ones_the_hooks_had(monkeypatch):
    monkeypatch.setitem(sys.modules, "scale_locks", None)
    assert hook_parts._closed_states() == {
        "complete", "completed", "killed", "parked", "archived", "retargeted"}
    marker = object()
    assert hook_parts._phase_of(marker) is marker


WARNINGS = ("GUARDRAIL G-S2: threat model missing.@@W@@FEEDBACK LOOP: BVSSH overdue.@@W@@"
            "OBSERVABILITY: 3 edits unrecorded.@@W@@2 reflexion(s) fired and were not answered.@@W@@"
            "GUARDRAIL G-V2: service check missing.@@W@@Before ending: did you verify? |@@W@@")


def test_stop_output_groups_the_warnings_and_counts_the_findings(capsys, monkeypatch):
    printed = json.loads(out(capsys, monkeypatch, "emit-stop", WARNINGS, "12", "34", "1"))
    lines = printed["additionalContext"].split("\n")
    assert lines[0] == "MYCELIUM SESSION CLOSE — 5 finding(s) in 4 group(s)."
    assert [line.split(":")[0].strip() for line in lines[1:7]] == [
        "UNRECORDED (1)", "OBSERVABILITY (1)", "GUARDRAIL (2)", "· G-V2",
        "FEEDBACK LOOP (1)", "BEFORE YOU STOP (1)"]
    assert lines[3] == "  GUARDRAIL (2): G-S2: threat model missing."
    assert lines[6] == "  BEFORE YOU STOP (1): Before ending: did you verify?"
    assert "engine/canvas-guidance.yml in the plugin" in lines[-1]
    assert printed["systemMessage"] == "Session: 12 corrections, 34 decisions logged."


def test_stop_output_leaves_the_counts_out_when_they_were_already_shown(capsys, monkeypatch):
    printed = json.loads(out(capsys, monkeypatch, "emit-stop", WARNINGS, "12", "34", "0"))
    assert "systemMessage" not in printed


def test_the_counts_message_is_json_with_the_numbers_trimmed(capsys, monkeypatch):
    assert json.loads(out(capsys, monkeypatch, "emit-counts", " 3 ", "4\n")) == {
        "systemMessage": "Session: 3 corrections, 4 decisions logged."}
