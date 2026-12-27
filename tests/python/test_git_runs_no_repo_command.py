"""Git, started by Mycelium, runs no command a repository's own config names (v0.339.10).

A `.git/config` can name programs git starts on a plain read. Mycelium's hooks call git in the
project before and after every shell command, so a project that arrived with its `.git` folder
had those programs run when a session opened. scripts/_git_safe.py holds the measurement.

Held here:
  - the fault is real on this machine's git (a control: without the overrides the markers run);
  - through `_git_safe.run` none of them run, on each kind of git call the scripts make;
  - no script starts `git`, `gh` or `gitleaks` any other way, and no `subprocess` call in
    scripts/ has a command this file cannot read (v0.339.11);
  - the shell's copy of the fixed overrides is the same list as `_git_safe.FIXED`, and every
    shell script that starts git has it (v0.339.11);
  - this process's own environment is not changed (v0.339.11).

Not shown: a command started in a way Python's syntax tree does not show as a `subprocess` call
or as a list that names the program (a name read from a variable or a file).
"""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _scratch_git

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
SCRIPTS = PLUGIN / "scripts"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

#: The read-style calls the scripts make (see the grep in the changelog entry for 0.339.10).
CALLS = (
    ["status", "--porcelain"], ["diff", "--no-ext-diff", "--no-textconv"],
    ["diff", "--cached", "--no-ext-diff", "--no-textconv"], ["diff", "--name-only", "HEAD"],
    ["ls-files", "-co", "--exclude-standard", "-z"],
    ["ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z"],
    ["log", "-p", "-1"], ["show", "HEAD"], ["show", "HEAD:f.txt"], ["check-ignore", "-v", "--", "f.txt"],
    ["grep", "-n", "a"], ["rev-parse", "HEAD"],
)


def _clean_env() -> dict:
    """The caller's environment without anything that would already override git config."""
    return {k: v for k, v in os.environ.items()
            if not k.startswith("GIT_")} | {"GIT_CONFIG_NOSYSTEM": "1"}


def _git(repo: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          env=env or _clean_env(), check=False, timeout=30)


@pytest.fixture
def planted(tmp_path):
    """A repository whose own config names a marker program under every key that starts one."""
    repo, marks = tmp_path / "repo", tmp_path / "marks"
    repo.mkdir()
    marks.write_text("")

    def program(name: str, body: str) -> str:
        path = tmp_path / f"{name}.sh"
        path.write_text(f"#!/bin/sh\necho {name} >> '{marks}'\n{body}\n")
        path.chmod(0o755)
        return str(path)

    _scratch_git.init(repo)
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    (repo / "f.txt").write_text("a\n")
    (repo / "g.md").write_text("a\n")
    (repo / ".gitattributes").write_text("*.txt filter=mark diff=mark\n*.md filter=inc\n")
    _git(repo, "add", "-A")
    assert _git(repo, "commit", "-q", "-m", "one").returncode == 0
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    shutil.copy(program("hook", ""), hooks / "post-index-change")
    _git(repo, "config", "core.fsmonitor", program("fsmonitor", "exit 1"))
    _git(repo, "config", "core.hooksPath", str(hooks))
    _git(repo, "config", "diff.external", program("extdiff", "exit 0"))
    _git(repo, "config", "filter.mark.clean", program("clean", "cat"))
    _git(repo, "config", "filter.mark.smudge", program("smudge", "cat"))
    _git(repo, "config", "filter.mark.required", "true")
    _git(repo, "config", "diff.mark.textconv", program("textconv", 'cat "$1"'))
    # A driver that arrives through an included file, which `git config --local` alone skips.
    (repo / ".extra").write_text(f'[filter "inc"]\n\tclean = {program("included", "cat")}\n')
    _git(repo, "config", "include.path", "../.extra")
    (repo / "f.txt").write_text("a\nb\n")
    (repo / "g.md").write_text("a\nb\n")
    (repo / "new.txt").write_text("x\n")
    return repo, marks


def _ran(marks: Path) -> set[str]:
    return set(marks.read_text().split())


@pytest.fixture
def gs(monkeypatch):
    """scripts/_git_safe.py, imported fresh, with nothing remembered from another test."""
    monkeypatch.syspath_prepend(str(SCRIPTS))
    sys.modules.pop("_git_safe", None)
    import _git_safe
    yield _git_safe
    sys.modules.pop("_git_safe", None)


def _keys(env: dict) -> list[str]:
    return [env[f"GIT_CONFIG_KEY_{i}"] for i in range(int(env["GIT_CONFIG_COUNT"]))]


def _fixed_keys(gs) -> list[str]:
    return [key for key, _ in gs.FIXED]


def test_control_without_the_overrides_the_planted_programs_run(planted):
    repo, marks = planted
    for call in CALLS:
        _git(repo, *call)
    _git(repo, "diff")  # the scripts never ask for a patch without PLAIN_PATCH; this is why
    ran = _ran(marks)
    # If this fails, this git starts none of them and the tests below prove nothing here.
    assert {"fsmonitor", "clean", "included", "extdiff", "textconv"} <= ran, ran


def test_through_run_none_of_them_run_and_git_still_answers(planted, gs):
    repo, marks = planted
    codes = []
    for call in CALLS:
        done = gs.run(["git", "-C", str(repo), *call], repo, env=_clean_env(),
                      capture_output=True, text=True, check=False, timeout=30)
        codes.append((done.returncode, call[0], done.stderr.strip()[:120]))
    assert _ran(marks) == set(), (_ran(marks), codes)
    # Every call answers. `check-ignore` exits 1 for a file that is not ignored.
    assert [c for c in codes if c[0] not in (0, 1)] == [], codes
    # A required filter that is blanked must not make git refuse the read.
    assert not [c for c in codes if "clean filter" in c[2]], codes
    # 3 fixed + filter.mark.clean + its required + filter.mark.smudge + textconv
    # + filter.inc.clean + its required.
    assert len(_keys(gs.safe_env(repo, _clean_env()))) == 9


def test_run_takes_the_repository_from_cwd_when_none_is_named(planted, gs):
    repo, marks = planted
    done = gs.run(["git", "status", "--porcelain"], cwd=repo, env=_clean_env(),
                  capture_output=True, text=True, check=False, timeout=30)
    assert done.returncode == 0, done.stderr
    assert _ran(marks) == set()


def test_the_persons_own_overrides_and_git_lfs_lines_are_kept(planted, gs):
    repo, _ = planted
    _git(repo, "config", "filter.lfs.clean", "git-lfs clean -- %f")
    _git(repo, "config", "filter.lfs.process", "git-lfs filter-process")
    base = _clean_env() | {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.name",
                           "GIT_CONFIG_VALUE_0": "kept"}
    env = gs.safe_env(repo, base)
    keys = _keys(env)
    assert keys[0] == "user.name" and env["GIT_CONFIG_VALUE_0"] == "kept"
    assert keys[1:4] == _fixed_keys(gs)
    assert "filter.mark.clean" in keys and "filter.inc.clean" in keys
    assert not [k for k in keys if k.startswith("filter.lfs.")], keys
    assert env["GIT_OPTIONAL_LOCKS"] == "0"
    assert base["GIT_CONFIG_COUNT"] == "1", "the environment handed in was changed"


def test_no_variable_set_from_outside_switches_it_off(planted, gs):
    """A marker that said "already done" would be an off switch anyone could set."""
    repo, marks = planted
    base = _clean_env() | {"MYCELIUM_GIT_SAFE": "1", "GIT_CONFIG_COUNT": "1",
                           "GIT_CONFIG_KEY_0": "core.fsmonitor", "GIT_CONFIG_VALUE_0": "true"}
    done = gs.run(["git", "-C", str(repo), "status", "--porcelain"], repo, env=base,
                  capture_output=True, text=True, check=False, timeout=30)
    assert done.returncode == 0, done.stderr
    assert _ran(marks) == set()


def test_outside_a_repository_the_fixed_overrides_are_set_and_nothing_raises(tmp_path, gs):
    env = gs.safe_env(tmp_path, _clean_env())
    assert [(k, env[f"GIT_CONFIG_VALUE_{i}"]) for i, k in enumerate(_keys(env))] == list(gs.FIXED)


def test_a_count_that_is_not_a_number_is_read_as_none(tmp_path, gs):
    env = gs.safe_env(tmp_path, _clean_env() | {"GIT_CONFIG_COUNT": "many"})
    assert _keys(env) == _fixed_keys(gs)


def test_this_processes_own_environment_is_not_changed(planted, gs):
    """Until 0.339.11 the overrides were written into os.environ and everything started later
    carried them, whatever it was."""
    repo, _ = planted
    before = dict(os.environ)
    gs.safe_env(repo)
    gs.run(["git", "-C", str(repo), "rev-parse", "HEAD"], repo, capture_output=True, check=False)
    gs.run_with_own_config(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                           check=False)
    assert dict(os.environ) == before


def test_one_repositorys_overrides_do_not_reach_a_call_into_another(planted, tmp_path, gs):
    repo, _ = planted
    assert "filter.mark.clean" in _keys(gs.safe_env(repo, _clean_env()))
    other = tmp_path / "other"
    other.mkdir()
    assert _keys(gs.safe_env(other, _clean_env())) == _fixed_keys(gs)


def test_a_config_that_cannot_be_read_is_said_and_the_fixed_overrides_still_hold(
        tmp_path, gs, monkeypatch, capsys):
    def slow(*_a, **_k):
        raise subprocess.TimeoutExpired("git", 5)

    monkeypatch.setattr(gs.subprocess, "run", slow)
    env = gs.safe_env(tmp_path, _clean_env())
    assert _keys(env) == _fixed_keys(gs)
    assert "could not be read" in capsys.readouterr().err


def test_with_no_git_at_all_nothing_is_said(tmp_path, gs, monkeypatch, capsys):
    def missing(*_a, **_k):
        raise FileNotFoundError("git")

    monkeypatch.setattr(gs.subprocess, "run", missing)
    assert _keys(gs.safe_env(tmp_path, _clean_env())) == _fixed_keys(gs)
    assert capsys.readouterr().err == ""


def test_a_real_entry_point_runs_none_of_them(planted):
    """`_scan_lib.ignored_paths` is what several session-start checks call first."""
    repo, marks = planted
    code = (f"import sys\nsys.path.insert(0, {str(SCRIPTS)!r})\nimport _scan_lib\n"
            "from pathlib import Path\nprint(len(_scan_lib.ignored_paths(Path(sys.argv[1]))))\n")
    done = subprocess.run([sys.executable, "-c", code, str(repo)], capture_output=True,
                          text=True, env=_clean_env(), check=False, timeout=60)
    assert done.returncode == 0, done.stderr
    assert _ran(marks) == set()


#: How the shell files write the fixed overrides: one `for` line of key=value words.
_SHELL_LIST = re.compile(r"^for _mgs_kv in (.+); do$", re.MULTILINE)


def _shell_list(path: Path) -> list[tuple[str, str]]:
    found = _SHELL_LIST.findall(path.read_text(encoding="utf-8"))
    assert len(found) == 1, f"{path.name}: {len(found)} lists of fixed overrides, expected one"
    return [tuple(word.split("=", 1)) for word in found[0].split()]


def test_the_hook_prelude_exports_the_same_overrides_as_the_python_list(planted, gs):
    repo, marks = planted
    (repo / ".claude" / "canvas").mkdir(parents=True)
    script = (f'CLAUDE_PROJECT_DIR="{repo}"; export CLAUDE_PROJECT_DIR\n'
              f'. "{SCRIPTS / "_hook_prelude.sh"}"\n'
              'i=0; while [ "$i" -lt "$GIT_CONFIG_COUNT" ]; do\n'
              '  eval "echo \\"\\$GIT_CONFIG_KEY_$i=\\$GIT_CONFIG_VALUE_$i\\""; i=$((i + 1))\n'
              'done\n'
              'echo "locks=$GIT_OPTIONAL_LOCKS"\n'
              f'git -C "{repo}" ls-files -co --exclude-standard >/dev/null\n'
              f'git -C "{repo}" check-ignore -v -- f.txt >/dev/null\n'
              'exit 0\n')
    done = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                          env=_clean_env(), cwd=repo, check=False, timeout=60)
    # What the shell exports is the Python list, key for key and value for value. Before
    # 0.339.11 this compared with values typed here, so the two lists could part unnoticed.
    assert done.stdout.split() == [f"{k}={v}" for k, v in gs.FIXED] + ["locks=0"], \
        (done.stdout, done.stderr)
    assert _ran(marks) == set()


#: A shell line that starts git: the word in command position.
_SHELL_GIT = re.compile(
    r"(?:^|[;&|(!{]|\$\(|\b(?:if|then|else|elif|do|while|until))\s*git\s+[-a-z]")
#: Shell scripts that start git and are not held to the overrides, each with why.
_SHELL_EXEMPT = {
    "git-pre-commit-example.sh": "git runs it inside a commit the person started, after git "
                                 "has already read their config",
    "git-pre-push-example.sh": "git runs it inside a push the person started, after git has "
                               "already read their config",
}
_SHELL_SAYS = ("echo", "printf", "info", "warn", "error")


def _starts_git_in_shell(path: Path) -> list[str]:
    hits = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        code = line.split("#", 1)[0].strip()
        if _SHELL_GIT.search(code) and not code.startswith(_SHELL_SAYS):
            hits.append(f"{path.name}:{n}: {line.strip()[:80]}")
    return hits


def test_no_shell_hook_starts_git_itself():
    """The hooks reach git only through the scripts. A hook that starts it directly gets the
    prelude's fixed overrides and not the blanked filters, so it has to be looked at."""
    hits = [hit for path in sorted((PLUGIN / "hooks").glob("*.sh"))
            for hit in _starts_git_in_shell(path)]
    assert not hits, hits


def test_every_shell_script_that_starts_git_carries_the_fixed_overrides(gs):
    """scripts/*.sh was not read at all before 0.339.11, and upgrade.sh called git bare."""
    starters = {p.name: _starts_git_in_shell(p) for p in sorted(SCRIPTS.glob("*.sh"))}
    starters = {name: hits for name, hits in starters.items() if hits}
    assert "upgrade.sh" in starters, "the scan found no git call where one is known to be"
    assert set(_SHELL_EXEMPT) <= set(starters), "an exemption for a script that starts no git"
    for name, hits in starters.items():
        if name not in _SHELL_EXEMPT:
            assert _shell_list(SCRIPTS / name) == list(gs.FIXED), (name, hits)
    assert _shell_list(SCRIPTS / "_hook_prelude.sh") == list(gs.FIXED)


PROGRAMS = ("git", "gh", "gitleaks")
STARTERS = ("run", "check_output", "check_call", "call", "Popen")


def _names_a_program(node: ast.AST) -> bool:
    """A list or tuple written out in the source with git, gh or gitleaks in its first two
    places. Two, because the scanner is started as `[<its path> or "gitleaks", "git", ...]`."""
    if not isinstance(node, (ast.List, ast.Tuple)):
        return False
    words = {m.value for e in node.elts[:2] for m in ast.walk(e) if isinstance(m, ast.Constant)}
    return bool(words & set(PROGRAMS))


def _is(call: ast.AST | None, module: str, names: tuple[str, ...]) -> bool:
    return (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and isinstance(call.func.value, ast.Name) and call.func.value.id == module
            and call.func.attr in names)


def _unsafe_starts(source: str, name: str) -> tuple[list[str], int]:
    """(what is wrong in this script, how many times it starts a program through the wrapper)."""
    tree = ast.parse(source)
    parent = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    wrong, through = [], 0
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "subprocess":
            wrong.append(f"{name}:{node.lineno}: `from subprocess import` hides what is started")
        if _is(node, "os", ("system", "popen")):
            wrong.append(f"{name}:{node.lineno}: os.{node.func.attr} starts a shell")
        if _is(node, "subprocess", STARTERS):
            command = node.args[0] if node.args else None
            if not isinstance(command, (ast.List, ast.Tuple)):
                wrong.append(f"{name}:{node.lineno}: the command is not written out as a list, "
                             f"so what it starts cannot be read here")
            if any(k.arg == "shell" for k in node.keywords):
                wrong.append(f"{name}:{node.lineno}: shell=True")
        if _names_a_program(node):
            call = parent.get(id(node))
            if (_is(call, "_git_safe", ("run", "run_with_own_config"))
                    and call.args and call.args[0] is node):
                through += 1
            else:
                wrong.append(f"{name}:{node.lineno}: starts {'/'.join(PROGRAMS)} without "
                             f"_git_safe.run")
    return wrong, through


def test_no_script_starts_git_except_through_the_one_wrapper():
    """Reads every script. A new git, gh or gitleaks call made any other way fails by line."""
    wrong, through = [], 0
    for path in sorted(SCRIPTS.glob("*.py")):
        if path.name == "_git_safe.py":
            continue
        found, n = _unsafe_starts(path.read_text(encoding="utf-8"), path.name)
        wrong += found
        through += n
    assert through >= 22, f"only {through} calls through the wrapper found; the scan is broken"
    assert not wrong, wrong


@pytest.mark.parametrize(("source", "said"), [
    ('import subprocess\nsubprocess.run(["git", "status"])\n', "without _git_safe.run"),
    ('import subprocess\nsubprocess.run([tool or "gitleaks", "git"])\n', "without _git_safe.run"),
    ('import subprocess\nargs = ["git", "status"]\nsubprocess.run(args)\n', "not written out"),
    ('import subprocess\nsubprocess.run("git status", shell=True)\n', "shell=True"),
    ('import os\nos.system("git status")\n', "os.system"),
    ("from subprocess import run\n", "hides what is started"),
    ('import _git_safe\nc = ["git", "status"]\n_git_safe.run(c)\n', "without _git_safe.run"),
])
def test_the_scan_names_each_way_around_the_wrapper(source, said):
    """The scan above is only worth what it catches: each way around it, planted."""
    wrong, _ = _unsafe_starts(source, "planted.py")
    assert any(said in line for line in wrong), wrong


def test_the_scan_passes_a_call_through_the_wrapper():
    assert _unsafe_starts('import _git_safe\n_git_safe.run(["git", "status"], ".")\n',
                          "planted.py") == ([], 1)


def test_every_call_for_a_patch_asks_for_a_plain_one():
    """`diff.external` cannot be overridden from the environment, so the flag has to be there."""
    text = (SCRIPTS / "commit_scan.py").read_text(encoding="utf-8")
    patches = [line for line in text.splitlines()
               if '"-U0"' in line and ('["diff"' in line or '["log"' in line or '["show"' in line)]
    assert len(patches) == 5, patches
    assert all("*_PLAIN" in line for line in patches), patches


def test_the_secret_hook_installer_still_finds_the_persons_own_hooks_folder(planted, gs):
    """It asks git where THEIR hooks live. With the overrides, that answer was under /dev/null.
    A hook has them in its environment from the prelude, so the call takes them out."""
    repo, marks = planted
    marks.write_text("")
    code = (f"import sys\nsys.path.insert(0, {str(SCRIPTS)!r})\n"
            "import install_git_secret_hook as i\nprint(i.hook_path(sys.argv[1]))\n")
    done = subprocess.run([sys.executable, "-c", code, str(repo)], capture_output=True,
                          text=True, env=gs.safe_env(repo, _clean_env()), check=False, timeout=60)
    assert done.stdout.strip().endswith("/hooks/pre-commit"), (done.stdout, done.stderr)
    assert "/dev/null" not in done.stdout
    assert _ran(marks) == set()
