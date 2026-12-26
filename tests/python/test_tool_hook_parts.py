"""No shell file of the plugin carries Python of its own; the parts are in two tested files (v0.339.8).

WHAT WAS WRONG. 0.339.6 moved the Python of session-start.sh and stop-check.sh into
scripts/hook_parts.py and tested that for those two hooks only. Fourteen other hooks still held 24
blocks as `python3 -c "..."` strings or here-documents, and three shell libraries the hooks load
held 6 more. No linter read them. Three of them had the shell paste the project path into the
Python source between quotes, so in a project folder with an apostrophe in its name change-log.sh,
diamond-state-audit.sh and read-log.sh wrote nothing and said nothing. gate.sh asks the read log
whether corrections.md was read.

WHAT HOLDS IT NOW. This file holds four things:

  1. no shell file under hooks/ or scripts/ carries inline Python, except the one-line test for
     whether a module is installed, each listed here;
  2. every part a shell file names exists, and every part that exists is named by one;
  3. each part prints what its hook reads, for the ordinary input and for the broken one;
  4. the three logging hooks write their rows in a folder with an apostrophe in its name, and
     the two refusals that are plain shell print JSON a parser reads, whatever the path holds.

The parts were moved, not rewritten: before the release every hook was run from the released
plugin and from the changed one on the same 1,295 inputs, on a healthy project and on one whose
record does not parse, and printed the same text, ended with the same status and left the same
state files. One case was changed on purpose and is tested below: next-action-check on input that
is JSON but not an object.
"""

from __future__ import annotations

import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
HOOKS, SCRIPTS = PLUGIN / "hooks", PLUGIN / "scripts"
SHELL_FILES = sorted(HOOKS.glob("*.sh")) + sorted(SCRIPTS.glob("*.sh"))

sys.path.insert(0, str(SCRIPTS))
import hook_parts  # noqa: E402
import part as launcher  # noqa: E402
import tool_hook_parts as thp  # noqa: E402

#: An interpreter handed code on its command line or on stdin, in each spelling the hooks used.
INLINE = re.compile(r"""(?:python3?|"\$[A-Za-z_]+"|\$[A-Z_]+|_mycelium_py "\$py") +(?:-c |- )""")
#: The one-line "is this module installed" tests. Anything else goes in a parts file.
PROBES = {
    "session-start.sh": ["python3 -c 'import yaml' </dev/null >/dev/null 2>&1 || _SS_HAS_YAML=0"],
    "_hook_prelude.sh": ["&& ! python3 -c 'import yaml' </dev/null >/dev/null 2>&1; then"],
    "_python.sh": ["if python3 -c 'import yaml' >/dev/null 2>&1; then"],
    "git-pre-push-example.sh": [
        'if python3 -c "import jsonschema" >/dev/null 2>&1; then',
        'elif python3 -c "import pytest" >/dev/null 2>&1; then',
        '$PYRUN -c "import xdist" >/dev/null 2>&1 && _PYTEST_PAR="-n auto"',
    ],
}
#: A part is called through scripts/part.py, by its path or by the two short names the hooks
#: set for it, or handed to session start's `_digest` as its third word.
CALL = re.compile(r'(?:/part\.py"|"\$_THP"|"\$_HP") ([a-z0-9-]+)'
                  r'|^ *_digest [A-Z_]+ "\$[A-Z]+" ([a-z0-9-]+)', re.MULTILINE)


def code_lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("#")]


def run(capsys, monkeypatch, name, *args, stdin="", env=None):
    """Call a part the way a hook does and return (what it printed, its exit status)."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    for key, value in (env or {}).items():
        monkeypatch.setenv(key, value)
    capsys.readouterr()
    status = thp.main([name, *args])
    return capsys.readouterr().out, status


def out(capsys, monkeypatch, name, *args, stdin="", env=None):
    return run(capsys, monkeypatch, name, *args, stdin=stdin, env=env)[0].rstrip("\n")


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# -- 1 and 2: the wiring ---------------------------------------------------------------------

def test_no_shell_file_carries_inline_python_but_the_module_probes():
    found = {p.name: [line.strip() for line in code_lines(p) if INLINE.search(line)]
             for p in SHELL_FILES}
    assert {name: lines for name, lines in found.items() if lines} == PROBES, (
        "new Python for a hook goes in scripts/tool_hook_parts.py (or hook_parts.py) as a named part")
    assert len(SHELL_FILES) > 40  # the scan read the hooks, not an empty folder


@pytest.mark.parametrize("line", [
    'X=$(python3 -c "print(1)")',
    "python3 - \"$INPUT\" <<'PY'",
    '_mycelium_py "$py" -c \'',
    '_mycelium_py "$py" - >> "$target" 2>/dev/null <<\'PY\' || true',
    '"$py" -c "import json"',
    "$PYRUN -c 'import x'",
])
def test_the_inline_scan_sees_each_spelling(tmp_path, line):
    hook = tmp_path / "h.sh"
    hook.write_text('# python3 -c "in a comment"\n' + line + "\n", encoding="utf-8")
    assert [seen for seen in code_lines(hook) if INLINE.search(seen)] == [line]


def test_the_inline_scan_passes_a_call_to_a_script():
    assert not INLINE.search('python3 "$_THP" input-cwd 2>/dev/null')
    assert not INLINE.search('OUT=$(python3 "$HELPER" "$STATE_FILE" "$PROJECT_DIR" <<<"$INPUT")')


def test_every_part_a_shell_file_names_exists_and_every_part_is_named():
    named = {m.group(1) or m.group(2)
             for p in SHELL_FILES for m in CALL.finditer("\n".join(code_lines(p)))}
    parts = set(thp.PARTS) | set(hook_parts.PARTS)
    assert named - parts == set(), "a hook calls a part that does not exist"
    assert parts - named == set(), "a part no shell file calls is dead code"
    assert len(named & set(thp.PARTS)) > 25  # the scan found the calls, not an empty set


def test_the_two_files_of_parts_share_no_name():
    """scripts/part.py finds a part by its name alone, in whichever file holds it."""
    assert set(thp.PARTS) & set(hook_parts.PARTS) == set()


def test_no_shell_file_starts_a_file_of_parts_directly():
    """Started directly, a file of parts is compiled on every call (about 3 ms each, six parts
    to a Write). scripts/part.py imports it, so the compiled form is kept."""
    direct = {p.name: [line.strip() for line in code_lines(p) if 'hook_parts.py"' in line]
              for p in SHELL_FILES}
    assert {name: lines for name, lines in direct.items() if lines} == {}


def test_the_launcher_runs_a_part_from_either_file_and_refuses_an_unknown_one(tmp_path):
    def start(*args, stdin=""):
        done = subprocess.run([sys.executable, str(SCRIPTS / "part.py"), *args], input=stdin,
                              capture_output=True, text=True, cwd=tmp_path, check=False,
                              env=dict(os.environ, PYTHONSAFEPATH="1"))
        return done.stdout.strip(), done.returncode, done.stderr
    assert start("input-cwd", stdin='{"cwd": "/somewhere"}')[:2] == ("/somewhere", 0)
    assert start("product-type", str(tmp_path / "absent.yml"))[:2] == ("software", 0)
    said, status, err = start("no-such-part")
    assert (said, status) == ("", 2)
    assert "part.py: unknown part 'no-such-part'" in err
    assert start()[1] == 2


def test_the_launcher_hands_the_part_its_arguments_and_returns_its_status(
        tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "s1"}'))
    assert launcher.main(["nudge-key", "/p/purpose.yml"]) == 0
    assert capsys.readouterr().out == "s1|purpose.yml\n"
    assert launcher.main(["product-type", str(tmp_path / "absent.yml")]) == 0
    assert capsys.readouterr().out == "software\n"
    assert launcher.main(["no-such-part"]) == 2
    assert launcher.main([]) == 2
    monkeypatch.setattr(sys, "argv", ["part.py", "system-message", "said"])
    assert launcher.main() == 0
    assert json.loads(capsys.readouterr().out) == {"systemMessage": "Mycelium: said"}


def test_the_launcher_stays_short_and_loads_the_tool_parts_first():
    """It is the one file compiled on every call, and the tool-call parts are the frequent ones."""
    text = (SCRIPTS / "part.py").read_text(encoding="utf-8")
    assert len(text.splitlines()) < 45
    assert _top_imports(SCRIPTS / "part.py") == {"os", "sys"}
    assert text.index("import tool_hook_parts") < text.index("import hook_parts  ")


def test_a_hook_that_uses_the_short_name_sets_it_before_it_uses_it():
    users = 0
    for hook in SHELL_FILES:
        text = "\n".join(code_lines(hook))
        if '"$_THP"' not in text:
            continue
        users += 1
        assert text.count('_THP="$(dirname "${BASH_SOURCE[0]}")/../scripts/part.py"') == 1, hook.name
        assert text.index('_THP="') < text.index('python3 "$_THP"'), hook.name
    assert users == 3  # post-write-nudge.sh, preflight.sh, reflexion-gate.sh


def test_an_unknown_part_is_refused_with_status_two_and_names_its_file(capsys):
    assert thp.main(["no-such-part"]) == 2
    assert "tool_hook_parts.py: unknown part 'no-such-part'" in capsys.readouterr().err
    assert thp.main([]) == 2
    assert hook_parts.main(["log-change"]) == 2
    assert "hook_parts.py: unknown part 'log-change'" in capsys.readouterr().err


def _top_imports(path: Path) -> set[str]:
    top = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Import):
            top |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top.add(node.module)
    return top


def test_the_file_run_on_every_tool_call_loads_little():
    """These parts run on every tool call; PyYAML alone costs more than most of them."""
    assert _top_imports(SCRIPTS / "tool_hook_parts.py") == {
        "__future__", "json", "os", "re", "sys", "datetime", "_part_registry"}
    assert _top_imports(SCRIPTS / "_part_registry.py") == {"__future__", "sys"}


def test_run_as_a_hook_runs_it_a_part_finds_the_registry(tmp_path):
    """Hooks set PYTHONSAFEPATH=1, which keeps the script's folder off the import path."""
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "tool_hook_parts.py"), "input-cwd"],
        input='{"cwd": "/somewhere"}', capture_output=True, text=True,
        env=dict(os.environ, PYTHONSAFEPATH="1"), cwd=tmp_path, check=False)
    assert (done.stdout.strip(), done.returncode) == ("/somewhere", 0), done.stderr


# -- 3: the three logs -----------------------------------------------------------------------

WRITE = json.dumps({"tool_name": "Write", "session_id": "s1",
                    "tool_input": {"file_path": "/p/src/a.py", "content": "x"}})
NOT_READABLE = ["{{{ nope", "[1, 2]", "", '"text"']


def test_log_change_writes_one_row(tmp_path, capsys, monkeypatch):
    log = tmp_path / "change-log.jsonl"
    assert run(capsys, monkeypatch, "log-change", str(log), stdin=WRITE) == ("", 0)
    (row,) = rows(log)
    assert (row["tool"], row["file_path"], row["session_id"]) == ("Write", "/p/src/a.py", "s1")
    assert row["ts"].endswith("Z")


@pytest.mark.parametrize("stdin", [*NOT_READABLE, '{"tool_name": "Write", "tool_input": {}}',
                                   '{"tool_input": "text"}'])
def test_the_loggers_write_nothing_for_input_they_cannot_use(tmp_path, capsys, monkeypatch, stdin):
    for name, extra in (("log-change", []), ("audit-diamond-edit", []), ("log-read", [str(tmp_path)])):
        log = tmp_path / (name + ".jsonl")
        assert run(capsys, monkeypatch, name, str(log), *extra, stdin=stdin) == ("", 0), name
        assert not log.exists(), name


def test_a_log_that_cannot_be_written_changes_nothing(tmp_path, capsys, monkeypatch):
    gone = tmp_path / "no-such-folder" / "log.jsonl"
    assert run(capsys, monkeypatch, "log-change", str(gone), stdin=WRITE) == ("", 0)


@pytest.mark.parametrize(("path", "logged"), [
    ("/p/.claude/diamonds/active.yml", "/p/.claude/diamonds/active.yml"),
    (".claude/diamonds/active.yml", "/.claude/diamonds/active.yml"),
    ("/p/.claude/canvas/purpose.yml", None),
    ("/p/diamonds/active.yml", None),
])
def test_the_diamond_audit_logs_only_an_edit_under_the_diamonds_folder(
        tmp_path, capsys, monkeypatch, path, logged):
    log = tmp_path / "audit.jsonl"
    edit = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": path}})
    run(capsys, monkeypatch, "audit-diamond-edit", str(log), stdin=edit)
    if logged is None:
        assert not log.exists()
        return
    (row,) = rows(log)
    assert (row["event"], row["file_path"], row["tool"]) == ("direct_diamond_state_edit", logged, "Edit")


def _project(tmp_path):
    (tmp_path / ".claude/memory").mkdir(parents=True)
    (tmp_path / ".claude/memory/corrections.md").write_text("# c\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("n\n", encoding="utf-8")
    return tmp_path


def test_log_read_logs_a_read_as_given_and_a_shell_read_as_inferred(tmp_path, capsys, monkeypatch):
    p = _project(tmp_path)
    log = p / "read-log.jsonl"
    read = json.dumps({"tool_name": "Read", "session_id": "s", "tool_input": {"file_path": "x/y.md"}})
    run(capsys, monkeypatch, "log-read", str(log), str(p), stdin=read)
    shell = json.dumps({"tool_name": "Bash", "tool_input": {
        "command": "cat .claude/memory/corrections.md notes.md | head -3"}})
    run(capsys, monkeypatch, "log-read", str(log), str(p), stdin=shell)
    first, second, third = rows(log)
    assert (first["file_path"], "inferred" in first) == ("x/y.md", False)
    real = os.path.realpath(p)
    assert [second["file_path"], third["file_path"]] == [
        os.path.join(real, ".claude/memory/corrections.md"), os.path.join(real, "notes.md")]
    assert second["inferred"] is True
    assert third["inferred"] is True


@pytest.mark.parametrize("command", [
    "rm notes.md",                          # no read verb: a deletion is not a consultation
    "git add notes.md && mkdir out",
    "cat missing.md",                       # the path must exist
    "cat /etc/hosts.txt",                   # and resolve inside the project
    "echo hi > notes.md",                   # a redirect target is a write
    "",
])
def test_a_shell_command_that_reads_no_project_file_is_not_logged(tmp_path, command):
    assert thp.bash_paths(command, str(_project(tmp_path))) == []


def test_a_shell_read_names_each_file_once_and_drops_the_redirect_target(tmp_path):
    p = _project(tmp_path)
    found = thp.bash_paths("grep -n c notes.md notes.md > .claude/memory/corrections.md", str(p))
    assert found == [os.path.join(os.path.realpath(p), "notes.md")]


# -- 3: one value out of the input -----------------------------------------------------------

@pytest.mark.parametrize(("response", "expected"), [
    ({"exit_code": 0, "success": True}, "0"),
    ({"exit_code": 1}, "1"),
    ({"success": False}, "1"),
    ({"error": "bad"}, "1"),
    ({"is_error": True}, "1"),
    ({}, "0"),
    (None, "0"),
    ("text", "0"),
])
def test_codex_is_failure_reads_the_four_signs(capsys, monkeypatch, response, expected):
    stdin = json.dumps({"tool_response": response})
    assert out(capsys, monkeypatch, "codex-is-failure", stdin=stdin) == expected


@pytest.mark.parametrize("stdin", NOT_READABLE)
def test_the_value_parts_print_their_default_for_input_they_cannot_read(capsys, monkeypatch, stdin):
    assert out(capsys, monkeypatch, "codex-is-failure", stdin=stdin) == "0"
    for name in ("input-cwd", "input-command", "input-exit-code"):
        assert run(capsys, monkeypatch, name, stdin=stdin) == ("\n", 0), name
    assert run(capsys, monkeypatch, "nudge-key", "/p/a.py", stdin=stdin) == ("\n", 0)
    assert run(capsys, monkeypatch, "denial-row", stdin=stdin) == ("", 0)


def test_the_reflexion_values(capsys, monkeypatch):
    stdin = json.dumps({"cwd": "/p", "tool_input": {"command": "false"},
                        "tool_response": {"exit_code": 0}})
    assert out(capsys, monkeypatch, "input-cwd", stdin=stdin) == "/p"
    assert out(capsys, monkeypatch, "input-command", stdin=stdin) == "false"
    assert out(capsys, monkeypatch, "input-exit-code", stdin=stdin) == "0"  # 0 is a value, not "none"
    for response in ("text", None, {}):
        stdin = json.dumps({"tool_input": "text", "tool_response": response})
        assert out(capsys, monkeypatch, "input-exit-code", stdin=stdin) == ""
        assert out(capsys, monkeypatch, "input-command", stdin=stdin) == ""


def test_input_file_path_reads_either_key_and_fails_for_the_hooks_fallback(capsys, monkeypatch):
    assert out(capsys, monkeypatch, "input-file-path",
               stdin='{"tool_input": {"file_path": "/a"}}') == "/a"
    assert out(capsys, monkeypatch, "input-file-path", stdin='{"tool_input": {"file": "/b"}}') == "/b"
    assert out(capsys, monkeypatch, "input-file-path", stdin="{}") == ""
    done = subprocess.run([sys.executable, str(SCRIPTS / "tool_hook_parts.py"), "input-file-path"],
                          input="{{{", capture_output=True, text=True, check=False)
    assert (done.stdout, done.returncode) == ("", 1)  # post-write-nudge.sh answers `|| echo ""`


def test_nudge_key_is_session_and_file_name_or_nothing(capsys, monkeypatch):
    assert out(capsys, monkeypatch, "nudge-key", "/p/.claude/canvas/purpose.yml",
               stdin='{"session_id": "s1"}') == "s1|purpose.yml"
    assert out(capsys, monkeypatch, "nudge-key", "/p/a.yml", stdin='{"session_id": null}') == ""


@pytest.mark.parametrize(("stdin", "expected"), [
    ('{"tool_use_id": "toolu_1", "tool_name": "Write"}', "toolu_1\tWrite\n"),
    ('{"tool_use_id": "toolu_1"}', "toolu_1\t\n"),
    ('{"tool_use_id": "toolu_1", "tool_name": 7}', "toolu_1\t\n"),
    ('{"tool_name": "Write"}', ""),          # no id: a leading tab would hand the name to TOOL_ID
    ('{"tool_use_id": ""}', ""),
    ("[1]", ""),
    ("{{{", "!unreadable\t\n"),
])
def test_tool_id_and_name(capsys, monkeypatch, stdin, expected):
    assert run(capsys, monkeypatch, "tool-id-and-name", stdin=stdin) == (expected, 0)


# -- 3: what a hook says ---------------------------------------------------------------------

def test_the_message_parts_print_one_json_object_each(capsys, monkeypatch):
    said = json.loads(out(capsys, monkeypatch, "post-tool-context", 'a "quoted"\nline'))
    assert said == {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                           "additionalContext": 'a "quoted"\nline'}}
    for decision in ("deny", "ask"):
        said = json.loads(out(capsys, monkeypatch, "permission-decision", decision, "why's that"))
        assert said == {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                               "permissionDecision": decision,
                                               "permissionDecisionReason": "why's that"}}
    assert json.loads(out(capsys, monkeypatch, "system-message", "ack used")) == {
        "systemMessage": "Mycelium: ack used"}


def test_join_system_messages_joins_and_fails_for_the_hooks_fallback(capsys, monkeypatch):
    joined = json.loads(out(capsys, monkeypatch, "join-system-messages",
                            '{"systemMessage": "ack."}', '{"systemMessage": "check.", "k": 1}'))
    assert joined == {"systemMessage": "ack. check.", "k": 1}
    alone = json.loads(out(capsys, monkeypatch, "join-system-messages", "{}", '{"k": 1}'))
    assert alone == {"k": 1}
    done = subprocess.run([sys.executable, str(SCRIPTS / "tool_hook_parts.py"),
                           "join-system-messages", "not json", '{"k": 1}'],
                          capture_output=True, text=True, check=False)
    assert (done.stdout, done.returncode) == ("", 1)  # exposure-gate.sh then prints the checker's own


def test_the_override_message_names_the_hooks_and_the_tool(capsys, monkeypatch):
    said = json.loads(out(capsys, monkeypatch, "gate-override-message", "gate.sh scope-gate.sh", "Write"))
    assert said["systemMessage"].startswith(
        "Mycelium: gate.sh scope-gate.sh refused this Write call, and it ran anyway.")
    assert "allowManagedModsOnly" in said["systemMessage"]
    context = said["hookSpecificOutput"]["additionalContext"]
    assert said["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    assert context.startswith("Mycelium gate override: gate.sh scope-gate.sh REFUSED this Write call")
    assert context.endswith("ask whether they want this change kept.")
    unnamed = json.loads(out(capsys, monkeypatch, "gate-override-message", "gate.sh", ""))
    assert "refused this a tool call call" in unnamed["systemMessage"]


def test_the_reflexion_prompt_says_when_the_firing_was_not_logged(capsys, monkeypatch):
    plain = json.loads(out(capsys, monkeypatch, "reflexion-prompt", ""))["hookSpecificOutput"]
    assert plain["hookEventName"] == "PostToolUseFailure"
    assert plain["additionalContext"].startswith("REFLEXION REQUIRED: A command failed.")
    assert plain["additionalContext"].endswith("just fix and move on.")
    for logged in ("1", "0"):
        same = json.loads(out(capsys, monkeypatch, "reflexion-prompt", logged))
        assert same["hookSpecificOutput"] == plain
    unlogged = json.loads(out(capsys, monkeypatch, "reflexion-prompt", "unlogged"))
    assert unlogged["hookSpecificOutput"]["additionalContext"].endswith("Record the decision now.")


# -- 3: the fire logs and the denial ledger --------------------------------------------------

def test_fire_row_carries_the_label_and_cuts_the_detail(capsys, monkeypatch):
    env = {"MYC_HOOK": "gate.sh", "MYC_OUTCOME": "blocked", "MYC_DETAIL": "d" * 500, "MYC_SID": "s1"}
    row = json.loads(out(capsys, monkeypatch, "fire-row", env=env))
    assert (row["hook"], row["outcome"], row["session_id"]) == ("gate.sh", "blocked", "s1")
    assert row["detail"] == "d" * 200
    bare = json.loads(out(capsys, monkeypatch, "fire-row",
                          env={"MYC_HOOK": "x.sh", "MYC_OUTCOME": "fired", "MYC_DETAIL": "", "MYC_SID": ""}))
    assert set(bare) == {"ts", "hook", "outcome"}


def test_denial_row_needs_a_usable_id(capsys, monkeypatch):
    env = {"MYC_HOOK": "gate.sh", "MYC_SID": ""}
    row = json.loads(out(capsys, monkeypatch, "denial-row", env=env,
                         stdin='{"tool_use_id": "toolu_1", "session_id": "from-input"}'))
    assert (row["tool_use_id"], row["hook"], row["session_id"]) == ("toolu_1", "gate.sh", "from-input")
    env["MYC_SID"] = "from-env"
    row = json.loads(out(capsys, monkeypatch, "denial-row", env=env,
                         stdin='{"tool_use_id": "toolu_1", "session_id": "from-input"}'))
    assert row["session_id"] == "from-env"
    for stdin in ('{"tool_use_id": 7}', '{"tool_use_id": ""}', "{}",
                  json.dumps({"tool_use_id": "x" * 129})):
        assert run(capsys, monkeypatch, "denial-row", env=env, stdin=stdin) == ("", 0), stdin


def test_denied_by_names_each_refusing_hook_once(capsys, monkeypatch):
    ledger = "\n".join([
        json.dumps({"tool_use_id": "toolu_1", "hook": "gate.sh"}),
        "not json",
        json.dumps({"tool_use_id": "toolu_2", "hook": "other.sh"}),
        json.dumps({"tool_use_id": "toolu_1", "hook": "scope-gate.sh"}),
        json.dumps({"tool_use_id": "toolu_1", "hook": "gate.sh"}),
        json.dumps({"tool_use_id": "toolu_1"}),
    ]) + "\n"
    assert out(capsys, monkeypatch, "denied-by", env={"MYC_ID": "toolu_1"},
               stdin=ledger) == "gate.sh scope-gate.sh"
    assert out(capsys, monkeypatch, "denied-by", env={"MYC_ID": "toolu_9"}, stdin=ledger) == ""


# -- 3: gate.sh ------------------------------------------------------------------------------

def test_gate_block_row(capsys, monkeypatch):
    row = json.loads(out(capsys, monkeypatch, "gate-block-row", "no preflight",
                         stdin='{"session_id": "s1"}'))
    assert (row["hook"], row["reason"], row["session_id"]) == ("gate.sh", "no preflight", "s1")
    for stdin in ("{{{", "[1]", "null", ""):
        row = json.loads(out(capsys, monkeypatch, "gate-block-row", "r", stdin=stdin))
        assert row["session_id"] == "", stdin


def test_stamp_hash_prints_the_hash_and_fails_for_the_hooks_fallback(tmp_path, capsys, monkeypatch):
    stamp = tmp_path / "stamp"
    stamp.write_text('{"corrections_hash": "abc"}', encoding="utf-8")
    assert out(capsys, monkeypatch, "stamp-hash", str(stamp)) == "abc"
    for text in ("{}", "not json"):
        stamp.write_text(text, encoding="utf-8")
        done = subprocess.run([sys.executable, str(SCRIPTS / "tool_hook_parts.py"), "stamp-hash",
                               str(stamp)], capture_output=True, text=True, check=False)
        assert (done.stdout, done.returncode) == ("", 1)  # gate.sh answers `|| echo ""`


def _gate(tmp_path, read_at=None, path=None):
    """A project whose corrections.md changed at a known time, with a stamp and maybe a read."""
    p = _project(tmp_path)
    corrections = p / ".claude/memory/corrections.md"
    changed = time.time() - 100
    os.utime(corrections, (changed, changed))
    stamp = tmp_path / "stamp"
    stamp.write_text(json.dumps({"timestamp": "t", "corrections_hash": "old"}), encoding="utf-8")
    os.utime(stamp, (changed - 500, changed - 500))
    if read_at is not None:
        (p / ".claude/state").mkdir()
        ts = thp.datetime.fromtimestamp(changed + read_at, thp.timezone.utc).isoformat()
        row = {"ts": ts.replace("+00:00", "Z"), "file_path": path or str(corrections)}
        (p / ".claude/state/read-log.jsonl").write_text(
            "not json\n" + json.dumps({"ts": "bad", "file_path": str(corrections)}) + "\n"
            + json.dumps(row) + "\n", encoding="utf-8")
    return p, corrections, stamp


def test_the_corrections_check_says_nolog_without_a_read_log(tmp_path, capsys, monkeypatch):
    p, corrections, stamp = _gate(tmp_path)
    assert out(capsys, monkeypatch, "corrections-read-since-change",
               str(p), str(corrections), str(stamp), "new") == "nolog"


def test_a_read_before_the_change_is_unread_and_the_stamp_is_left_alone(tmp_path, capsys, monkeypatch):
    p, corrections, stamp = _gate(tmp_path, read_at=-50)
    assert out(capsys, monkeypatch, "corrections-read-since-change",
               str(p), str(corrections), str(stamp), "new") == "unread"
    assert json.loads(stamp.read_text(encoding="utf-8"))["corrections_hash"] == "old"


@pytest.mark.parametrize("path", [None, ".claude/memory/corrections.md"])
def test_a_read_after_the_change_is_read_and_the_stamp_takes_the_hash_and_keeps_its_time(
        tmp_path, capsys, monkeypatch, path):
    p, corrections, stamp = _gate(tmp_path, read_at=10, path=path)
    before = stamp.stat().st_mtime
    assert out(capsys, monkeypatch, "corrections-read-since-change",
               str(p), str(corrections), str(stamp), "new") == "read"
    assert json.loads(stamp.read_text(encoding="utf-8")) == {"timestamp": "t", "corrections_hash": "new"}
    assert stamp.stat().st_mtime == pytest.approx(before, abs=0.01)  # the stamp's age is the gate's clock
    assert [f.name for f in tmp_path.iterdir() if f.name.startswith(".mycelium-stamp.")] == []


def test_a_read_of_another_file_is_not_a_read_of_corrections(tmp_path, capsys, monkeypatch):
    p, corrections, stamp = _gate(tmp_path, read_at=10, path="notes.md")
    assert out(capsys, monkeypatch, "corrections-read-since-change",
               str(p), str(corrections), str(stamp), "new") == "unread"


def test_the_corrections_check_fails_for_the_hooks_error_word_when_the_stamp_is_gone(tmp_path):
    p, corrections, stamp = _gate(tmp_path, read_at=10)
    stamp.unlink()
    done = subprocess.run([sys.executable, str(SCRIPTS / "tool_hook_parts.py"),
                           "corrections-read-since-change", str(p), str(corrections), str(stamp), "n"],
                          capture_output=True, text=True, check=False)
    assert (done.stdout, done.returncode) == ("", 1)  # gate.sh answers `|| echo "error"`


# -- 3: preflight.sh -------------------------------------------------------------------------

def _cache(tmp_path, **fields):
    cache = tmp_path / "session-checks.json"
    cache.write_text(json.dumps(dict({"session": "s1", "reminders": "TWO THINGS",
                                      "generated_epoch": 1798278755.38}, **fields)), encoding="utf-8")
    return cache


def test_reminders_come_once_and_only_to_their_own_session(tmp_path, capsys, monkeypatch):
    cache = _cache(tmp_path)
    assert run(capsys, monkeypatch, "undelivered-reminders", "s1", str(cache)) == ("TWO THINGS", 0)
    assert run(capsys, monkeypatch, "undelivered-reminders", "s2", str(cache)) == ("", 0)
    assert run(capsys, monkeypatch, "mark-delivered", "s1", str(cache)) == ("", 0)
    assert json.loads(cache.read_text(encoding="utf-8"))["delivered_to"] == "s1"
    assert run(capsys, monkeypatch, "undelivered-reminders", "s1", str(cache)) == ("", 0)
    assert [f.name for f in tmp_path.iterdir()] == ["session-checks.json"]  # no temporary file left
    assert run(capsys, monkeypatch, "undelivered-reminders", "s1",
               str(_cache(tmp_path, reminders=""))) == ("", 0)


def test_a_cache_that_cannot_be_read_is_said_and_not_taken_for_delivered(tmp_path, capsys, monkeypatch):
    cache = tmp_path / "session-checks.json"
    said, status = run(capsys, monkeypatch, "undelivered-reminders", "s1", str(cache))
    assert (said.startswith("__UNREADABLE__ FileNotFoundError: "), status) == (True, 0)
    cache.write_text("{half", encoding="utf-8")
    said, _ = run(capsys, monkeypatch, "undelivered-reminders", "s1", str(cache))
    assert said.startswith("__UNREADABLE__ JSONDecodeError: ")
    assert len(said) <= len("__UNREADABLE__ JSONDecodeError: ") + 120


def test_cache_epoch_is_whole_seconds_and_fails_for_the_hooks_fallback(tmp_path, capsys, monkeypatch):
    assert out(capsys, monkeypatch, "cache-epoch", str(_cache(tmp_path))) == "1798278755"
    assert out(capsys, monkeypatch, "cache-epoch", str(_cache(tmp_path, generated_epoch=None))) == "0"
    done = subprocess.run([sys.executable, str(SCRIPTS / "tool_hook_parts.py"), "cache-epoch",
                           str(tmp_path / "absent.json")], capture_output=True, text=True, check=False)
    assert (done.stdout, done.returncode) == ("", 1)  # preflight.sh answers `|| date +%s`


# -- 3: next-item-repeat.sh ------------------------------------------------------------------

def _state(tmp_path, **fields):
    state = tmp_path / "next-item.json"
    state.write_text(json.dumps(dict({"id": "item-1", "text": "NEXT ITEM: long form",
                                      "text_human": "Rule on item one.",
                                      "emitted_at": "2026-12-20"}, **fields)), encoding="utf-8")
    return state


def test_the_item_is_said_once_more_and_then_not_again(tmp_path, capsys, monkeypatch):
    state, ledger = _state(tmp_path), tmp_path / "ledger.jsonl"
    said = json.loads(out(capsys, monkeypatch, "next-item-repeat", str(state), str(ledger)))
    assert said == {"systemMessage": "Still open from session start. Rule on item one."}
    assert json.loads(state.read_text(encoding="utf-8"))["repeated_at_stop"] is True
    assert run(capsys, monkeypatch, "next-item-repeat", str(state), str(ledger)) == ("", 0)


def test_an_older_state_file_is_said_from_its_long_text(tmp_path, capsys, monkeypatch):
    state = _state(tmp_path, text_human=None)
    said = json.loads(out(capsys, monkeypatch, "next-item-repeat", str(state), str(tmp_path / "none")))
    assert said["systemMessage"] == "Still open from session start. NEXT ITEM: long form"


@pytest.mark.parametrize(("ruled_on", "said"), [("2026-12-20", False), ("2026-12-21", False),
                                               ("2026-12-19", True)])
def test_an_item_ruled_since_it_was_emitted_is_not_repeated(tmp_path, capsys, monkeypatch, ruled_on, said):
    state, ledger = _state(tmp_path), tmp_path / "ledger.jsonl"
    ledger.write_text("not json\n" + json.dumps({"kind": "ruled", "id": "other", "date": "2026-12-25"})
                      + "\n" + json.dumps({"kind": "ruled", "id": "item-1", "date": ruled_on}) + "\n",
                      encoding="utf-8")
    printed, _ = run(capsys, monkeypatch, "next-item-repeat", str(state), str(ledger))
    assert bool(printed) is said
    assert json.loads(state.read_text(encoding="utf-8"))["repeated_at_stop"] is True


def test_a_state_file_that_cannot_be_read_is_said(tmp_path, capsys, monkeypatch):
    state = tmp_path / "next-item.json"
    state.write_text("{half", encoding="utf-8")
    said = json.loads(out(capsys, monkeypatch, "next-item-repeat", str(state), str(tmp_path / "l")))
    assert said["systemMessage"] == (f"Mycelium next-item repeat could not read {state} "
                                     "(JSONDecodeError); the item from session start stands.")


# -- 3: next-action-check.sh -----------------------------------------------------------------

SKILL = {"type": "tool_use", "name": "Skill", "input": {"skill": "mycelium:bias-check"}}


def _text(text):
    return {"type": "text", "text": text}


def _transcript(tmp_path, *entries):
    path = tmp_path / "transcript.jsonl"
    path.write_text("not json\n" + "\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
    return str(path)


def _user(content, **extra):
    return dict({"type": "user", "message": {"content": content}}, **extra)


def _assistant(*blocks):
    return {"type": "assistant", "message": {"content": list(blocks)}}


def _stop(capsys, monkeypatch, tmp_path, transcript, **extra):
    monkeypatch.setenv("PROJECT_DIR", str(tmp_path))
    printed = out(capsys, monkeypatch, "next-action-check",
                  stdin=json.dumps(dict({"transcript_path": transcript}, **extra)))
    return json.loads(printed) if printed else None


def _fires(tmp_path):
    log = tmp_path / ".claude/state/next-action-check-fires.jsonl"
    return [(r["outcome"], r["detail"]) for r in rows(log)] if log.exists() else []


def test_a_skill_turn_with_no_next_line_is_blocked_and_the_block_is_logged(tmp_path, capsys, monkeypatch):
    transcript = _transcript(tmp_path, _user("go"), _assistant(SKILL, _text("done.")))
    said = _stop(capsys, monkeypatch, tmp_path, transcript)
    assert said["decision"] == "block"
    assert "this turn ran /mycelium:bias-check and the last message names no next action" in said["reason"]
    assert _fires(tmp_path) == [("blocked", "mycelium:bias-check")]


def test_a_next_line_without_its_trigger_is_blocked_under_its_own_outcome(tmp_path, capsys, monkeypatch):
    transcript = _transcript(tmp_path, _user("go"), _assistant(SKILL, _text("ok\nNext: run x")))
    said = _stop(capsys, monkeypatch, tmp_path, transcript)
    assert "its Next: line does not say what it rests on" in said["reason"]
    assert _fires(tmp_path) == [("blocked-no-per", "mycelium:bias-check")]


@pytest.mark.parametrize("closing", ["ok\nNext: run x (per: purpose.yml)",
                                     "**Next:** nothing until Friday (per DL-1)"])
def test_a_next_line_with_its_trigger_passes(tmp_path, capsys, monkeypatch, closing):
    transcript = _transcript(tmp_path, _user("go"), _assistant(SKILL, _text(closing)))
    assert _stop(capsys, monkeypatch, tmp_path, transcript) is None
    assert _fires(tmp_path) == []


def test_a_turn_that_ran_no_skill_is_not_checked(tmp_path, capsys, monkeypatch):
    transcript = _transcript(tmp_path, _user("go"), _assistant(SKILL, _text("done.")),
                             _user("thanks"), _assistant(_text("no line here")))
    assert _stop(capsys, monkeypatch, tmp_path, transcript) is None


def test_a_slash_command_counts_as_a_skill_and_its_body_is_not_a_new_turn(tmp_path, capsys, monkeypatch):
    transcript = _transcript(
        tmp_path, _user("<command-name>/mycelium:xai-check</command-name>"),
        _user("the skill body", isMeta=True),
        _user([{"type": "tool_result", "content": "x"}]),
        _assistant(_text("finished")))
    said = _stop(capsys, monkeypatch, tmp_path, transcript)
    assert "this turn ran /mycelium:xai-check" in said["reason"]


def test_the_closing_text_comes_from_the_input_when_it_is_there(tmp_path, capsys, monkeypatch):
    """The transcript is written late; the Stop input carries the message that just ended."""
    lagging = _transcript(tmp_path, _user("go"), _assistant(SKILL, _text("done.")))
    assert _stop(capsys, monkeypatch, tmp_path, lagging,
                 last_assistant_message="x\nNext: do y (per: z)") is None
    current = _transcript(tmp_path, _user("go"), _assistant(SKILL, _text("Next: a (per: b)")))
    assert _stop(capsys, monkeypatch, tmp_path, current,
                 last_assistant_message="no line")["decision"] == "block"


def test_the_check_stands_down_when_it_already_blocked_or_has_no_transcript(tmp_path, capsys, monkeypatch):
    transcript = _transcript(tmp_path, _user("go"), _assistant(SKILL, _text("done.")))
    assert _stop(capsys, monkeypatch, tmp_path, transcript, stop_hook_active=True) is None
    assert _stop(capsys, monkeypatch, tmp_path, None) is None


@pytest.mark.parametrize("stdin", NOT_READABLE)
def test_the_check_says_when_its_input_cannot_be_read(capsys, monkeypatch, stdin):
    """Changed on purpose in 0.339.8: for JSON that is not an object the old block ended in a
    traceback on stderr and said nothing, which reads the same as "looked and found the line"."""
    assert json.loads(out(capsys, monkeypatch, "next-action-check", stdin=stdin)) == {
        "systemMessage": "Mycelium next-action check did not run this turn: hook input was not JSON."}


def test_the_check_says_when_the_transcript_cannot_be_read(tmp_path, capsys, monkeypatch):
    said = _stop(capsys, monkeypatch, tmp_path, str(tmp_path / "absent.jsonl"))
    assert said == {"systemMessage": "Mycelium next-action check did not run this turn: "
                                     "transcript at transcript_path could not be read."}


# -- 4: through the hooks themselves ---------------------------------------------------------

def _hook(name, project, payload, plugin=PLUGIN, **extra):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(project), CLAUDE_PLUGIN_ROOT=str(plugin),
               TMPDIR=str(project), **extra)
    return subprocess.run(["bash", str(Path(plugin) / "hooks" / name)], input=json.dumps(payload),
                          capture_output=True, text=True, env=env, cwd=project, timeout=60, check=False)


def test_the_three_logs_are_written_in_a_folder_with_an_apostrophe_in_its_name(tmp_path):
    """Until 0.339.8 none of the three wrote a row there, and none said so."""
    p = _project(tmp_path / "it's mine")
    (p / ".claude/state").mkdir()
    (p / ".claude/diamonds").mkdir()
    read = {"tool_name": "Read", "session_id": "s",
            "tool_input": {"file_path": str(p / ".claude/memory/corrections.md")}}
    edit = {"tool_name": "Edit", "session_id": "s",
            "tool_input": {"file_path": str(p / ".claude/diamonds/active.yml")}}
    assert _hook("read-log.sh", p, read).returncode == 0
    for name in ("change-log.sh", "diamond-state-audit.sh"):
        assert _hook(name, p, edit).returncode == 0, name
    state = p / ".claude/state"
    assert [r["file_path"] for r in rows(state / "read-log.jsonl")] == [read["tool_input"]["file_path"]]
    assert [r["file_path"] for r in rows(state / "change-log.jsonl")] == [edit["tool_input"]["file_path"]]
    assert [r["event"] for r in rows(state / "diamond-state-audit.jsonl")] == ["direct_diamond_state_edit"]


def _plugin_without(tmp_path, helper):
    plugin = tmp_path / "plugin"
    shutil.copytree(HOOKS, plugin / "hooks")
    shutil.copytree(SCRIPTS, plugin / "scripts",
                    ignore=shutil.ignore_patterns(helper, "part.py", "tool_hook_parts.py",
                                                  "__pycache__"))
    return plugin


@pytest.mark.parametrize(("hook", "helper", "state"), [
    ("framework-guard.sh", "framework_guard.py", ".claude/state/upstream.json"),
    ("scope-gate.sh", "scope_check.py", None),
])
def test_without_its_helper_and_without_the_parts_file_the_hook_still_refuses_in_json(
        tmp_path, hook, helper, state):
    """The refusal is plain shell: it is reached when scripts are missing, so it needs none."""
    plugin = _plugin_without(tmp_path, helper)
    p = tmp_path / "project"
    (p / ".claude/state").mkdir(parents=True)
    (p / ".claude/diamonds").mkdir()
    (p / "app").mkdir()
    if state:
        (p / state).write_text('{"active": true}', encoding="utf-8")
    (p / ".claude/diamonds/active.yml").write_text(
        "active_diamonds:\n  - id: d1\n    scale: L4\n    in_scope_paths: [app/]\n"
        "    decisions:\n      - {decision: commit_to_build, date: 2026-12-01}\n", encoding="utf-8")
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Write", "permission_mode": "default",
               "cwd": str(p), "session_id": "s1",
               "tool_input": {"file_path": str(p / "other/new.py"), "content": "x"}}
    done = _hook(hook, p, payload, plugin=plugin, HOME=str(p))
    assert done.returncode == 0, done.stderr[:300]
    said = json.loads(done.stdout)["hookSpecificOutput"]
    assert (said["hookEventName"], said["permissionDecision"]) == ("PreToolUse", "deny")
    assert f"{helper} not found at {plugin}/scripts/{helper} NOR at" in said["permissionDecisionReason"]


@pytest.mark.parametrize("hook", ["framework-guard.sh", "scope-gate.sh"])
def test_the_plain_shell_refusal_is_json_whatever_the_plugin_path_holds(hook):
    """The path goes into a JSON string by hand, so a quote, a backslash, a tab or a line break
    in it must not break the object. Run on the lines themselves, under the system's own bash."""
    lines = code_lines(HOOKS / hook)
    start = next(i for i, line in enumerate(lines) if "=${CLAUDE_PLUGIN_ROOT-<CLAUDE_PLUGIN_ROOT not set>}" in line)
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("printf '{\"hookSpecificOutput\""))
    block = "\n".join(lines[start:end + 1])
    for root, shown in (('/a "b"\\c', '/a "b"\\c'), ("/a\tb\nc", "/abc"), ("/it's", "/it's"), ("", "")):
        done = subprocess.run(["/bin/bash", "-c", block], capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "CLAUDE_PLUGIN_ROOT": root}, check=False)
        reason = json.loads(done.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        assert f"not found at {shown}/scripts/" in reason, root
    done = subprocess.run(["/bin/bash", "-c", block], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"]}, check=False)
    assert "not found at <CLAUDE_PLUGIN_ROOT not set>/scripts/" in json.loads(done.stdout)[
        "hookSpecificOutput"]["permissionDecisionReason"]
