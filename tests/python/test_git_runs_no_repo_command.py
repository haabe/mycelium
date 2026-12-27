"""Git, started by Mycelium, runs no command a repository's own config names (v0.339.10).

A `.git/config` can name programs git starts on a plain read. Mycelium's hooks call git in the
project before and after every shell command, so a project that arrived with its `.git` folder
had those programs run when a session opened. scripts/_git_safe.py holds the measurement.

Three things are held here:
  - the fault is real on this machine's git (a control: without the overrides the markers run);
  - with `_git_safe.harden()` none of them run, on each kind of git call the scripts make;
  - every function in scripts/ that starts `git` or `gh` calls `harden` first, and every hook
    gets the fixed overrides from the prelude.
"""

from __future__ import annotations

import ast
import os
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


def test_control_without_the_overrides_the_planted_programs_run(planted):
    repo, marks = planted
    for call in CALLS:
        _git(repo, *call)
    _git(repo, "diff")  # the scripts never ask for a patch without PLAIN_PATCH; this is why
    ran = _ran(marks)
    # If this fails, this git starts none of them and the tests below prove nothing here.
    assert {"fsmonitor", "clean", "included", "extdiff", "textconv"} <= ran, ran


def test_with_harden_none_of_them_run_and_git_still_answers(planted):
    repo, marks = planted
    code = (
        "import json, subprocess, sys\n"
        f"sys.path.insert(0, {str(SCRIPTS)!r})\n"
        "import _git_safe\n"
        "repo, calls = sys.argv[1], json.loads(sys.argv[2])\n"
        "_git_safe.harden(repo)\n"
        "_git_safe.harden(repo)\n"  # twice: the second call adds nothing
        "import os\n"
        "print(os.environ['GIT_CONFIG_COUNT'])\n"
        "for c in calls:\n"
        "    r = subprocess.run(['git', '-C', repo, *c], capture_output=True, text=True)\n"
        "    print(r.returncode, c[0], r.stderr.strip()[:120])\n"
    )
    import json
    done = subprocess.run([sys.executable, "-c", code, str(repo), json.dumps(CALLS)],
                          capture_output=True, text=True, env=_clean_env(), check=False,
                          timeout=120)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert _ran(marks) == set(), (_ran(marks), done.stdout)
    # 3 fixed + filter.mark.clean + its required + filter.mark.smudge + textconv
    # + filter.inc.clean + its required.
    assert lines[0] == "9", lines[0]
    # Every call answers. `check-ignore` exits 1 for a file that is not ignored.
    assert [line for line in lines[1:] if line.split()[0] not in ("0", "1")] == [], lines
    assert len(lines) == 1 + len(CALLS)
    # A required filter that is blanked must not make git refuse the read.
    assert "clean filter" not in done.stdout


def test_the_persons_own_overrides_and_git_lfs_lines_are_kept(planted, monkeypatch):
    repo, _ = planted
    _git(repo, "config", "filter.lfs.clean", "git-lfs clean -- %f")
    _git(repo, "config", "filter.lfs.process", "git-lfs filter-process")
    for key in [k for k in os.environ if k.startswith("GIT_CONFIG_")]:
        monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "user.name")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "kept")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.syspath_prepend(str(SCRIPTS))
    sys.modules.pop("_git_safe", None)
    import _git_safe

    _git_safe.harden(repo)
    n = int(os.environ["GIT_CONFIG_COUNT"])
    keys = [os.environ[f"GIT_CONFIG_KEY_{i}"] for i in range(n)]
    assert keys[0] == "user.name" and os.environ["GIT_CONFIG_VALUE_0"] == "kept"
    assert keys[1:4] == ["core.fsmonitor", "core.hooksPath", "core.pager"]
    assert "filter.mark.clean" in keys and "filter.inc.clean" in keys
    assert not [k for k in keys if k.startswith("filter.lfs.")], keys
    assert os.environ["GIT_OPTIONAL_LOCKS"] == "0"
    sys.modules.pop("_git_safe", None)


def test_no_variable_set_from_outside_switches_it_off(planted):
    """A marker that said "already hardened" would be an off switch anyone could set."""
    repo, marks = planted
    code = (f"import sys, subprocess\nsys.path.insert(0, {str(SCRIPTS)!r})\nimport _git_safe\n"
            "_git_safe.harden(sys.argv[1])\n"
            "subprocess.run(['git', '-C', sys.argv[1], 'status', '--porcelain'], capture_output=True)\n")
    env = _clean_env() | {"MYCELIUM_GIT_SAFE": "1", "GIT_CONFIG_COUNT": "1",
                          "GIT_CONFIG_KEY_0": "core.fsmonitor", "GIT_CONFIG_VALUE_0": "true"}
    done = subprocess.run([sys.executable, "-c", code, str(repo)], capture_output=True,
                          text=True, env=env, check=False, timeout=60)
    assert done.returncode == 0, done.stderr
    assert _ran(marks) == set()


def test_outside_a_repository_harden_sets_the_fixed_overrides_and_does_not_raise(tmp_path):
    code = (f"import sys, os\nsys.path.insert(0, {str(SCRIPTS)!r})\nimport _git_safe\n"
            f"_git_safe.harden({str(tmp_path)!r})\nprint(os.environ['GIT_CONFIG_COUNT'])\n")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          env=_clean_env(), check=False, timeout=60)
    assert done.returncode == 0 and done.stdout.strip() == "3", (done.stdout, done.stderr)


def test_a_real_entry_point_runs_none_of_them(planted):
    """`_scan_lib.ignored_paths` is what several session-start checks call first."""
    repo, marks = planted
    code = (f"import sys\nsys.path.insert(0, {str(SCRIPTS)!r})\nimport _scan_lib\n"
            "from pathlib import Path\nprint(len(_scan_lib.ignored_paths(Path(sys.argv[1]))))\n")
    done = subprocess.run([sys.executable, "-c", code, str(repo)], capture_output=True,
                          text=True, env=_clean_env(), check=False, timeout=60)
    assert done.returncode == 0, done.stderr
    assert _ran(marks) == set()


def test_the_hook_prelude_exports_the_fixed_overrides(planted):
    repo, marks = planted
    (repo / ".claude" / "canvas").mkdir(parents=True)
    script = (f'CLAUDE_PROJECT_DIR="{repo}"; export CLAUDE_PROJECT_DIR\n'
              f'. "{SCRIPTS / "_hook_prelude.sh"}"\n'
              'echo "$GIT_CONFIG_COUNT $GIT_CONFIG_KEY_0 $GIT_CONFIG_KEY_1 $GIT_OPTIONAL_LOCKS"\n'
              f'git -C "{repo}" ls-files -co --exclude-standard >/dev/null\n'
              f'git -C "{repo}" check-ignore -v -- f.txt >/dev/null\n'
              'exit 0\n')
    done = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                          env=_clean_env(), cwd=repo, check=False, timeout=60)
    assert done.stdout.split()[:4] == ["3", "core.fsmonitor", "core.hooksPath", "0"], \
        (done.stdout, done.stderr)
    assert _ran(marks) == set()


def _starts_git(node: ast.AST) -> bool:
    """A list or tuple literal whose first element is the word git or gh."""
    return (isinstance(node, (ast.List, ast.Tuple)) and node.elts
            and isinstance(node.elts[0], ast.Constant) and node.elts[0].value in ("git", "gh"))


def _calls_harden(func: ast.AST) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr in ("harden", "unhardened_env") for n in ast.walk(func))


def test_every_function_that_starts_git_hardens_first():
    """Reads every script. A new git call without `_git_safe.harden` fails here by name."""
    found, missing = 0, []
    for path in sorted(SCRIPTS.glob("*.py")):
        if path.name == "_git_safe.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        inside: set[int] = set()
        for func in funcs:
            literals = [n for n in ast.walk(func) if _starts_git(n)]
            inside |= {id(n) for n in literals}
            # the innermost function is what counts; an outer one that only contains it is not
            own = [n for n in literals
                   if not any(n is m for inner in ast.walk(func)
                              if inner is not func
                              and isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef))
                              for m in ast.walk(inner))]
            if own:
                found += 1
                if not _calls_harden(func):
                    missing.append(f"{path.name}:{func.name}")
        loose = [n for n in ast.walk(tree) if _starts_git(n) and id(n) not in inside]
        if loose:
            missing.append(f"{path.name}: git started outside a function (line {loose[0].lineno})")
    assert found >= 18, f"only {found} functions that start git were found; the scan is broken"
    assert not missing, missing
    # gitleaks starts git too, and its command line does not begin with the word.
    text = (SCRIPTS / "commit_scan.py").read_text(encoding="utf-8")
    body = text[text.index("def _gitleaks("):text.index("def _gitleaks(") + 900]
    assert "_git_safe.harden(repo)" in body


def test_no_shell_hook_starts_git_itself():
    """The hooks reach git only through the scripts above. A hook that starts it directly gets
    the prelude's fixed overrides and not the blanked filters, so it has to be looked at."""
    import re
    starts = re.compile(r"(^|[;&|(]\s*|\$\(\s*)git\s+(-C\s|[a-z-]+)")
    hits = []
    for path in sorted((PLUGIN / "hooks").glob("*.sh")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0]
            if starts.search(code.strip()) and "echo" not in code and "printf" not in code:
                hits.append(f"{path.name}:{n}: {line.strip()[:80]}")
    assert not hits, hits


def test_every_call_for_a_patch_asks_for_a_plain_one():
    """`diff.external` cannot be overridden from the environment, so the flag has to be there."""
    text = (SCRIPTS / "commit_scan.py").read_text(encoding="utf-8")
    patches = [line for line in text.splitlines()
               if '"-U0"' in line and ('["diff"' in line or '["log"' in line or '["show"' in line)]
    assert len(patches) == 5, patches
    assert all("*_PLAIN" in line for line in patches), patches


def test_the_secret_hook_installer_still_finds_the_persons_own_hooks_folder(planted):
    """It asks git where THEIR hooks live. Hardened, that answer was under /dev/null."""
    repo, marks = planted
    marks.write_text("")
    code = (f"import sys\nsys.path.insert(0, {str(SCRIPTS)!r})\nimport _git_safe\n"
            "import install_git_secret_hook as i\n_git_safe.harden(sys.argv[1])\n"
            "print(i.hook_path(sys.argv[1]))\n")
    done = subprocess.run([sys.executable, "-c", code, str(repo)], capture_output=True,
                          text=True, env=_clean_env(), check=False, timeout=60)
    assert done.stdout.strip().endswith("/hooks/pre-commit"), (done.stdout, done.stderr)
    assert "/dev/null" not in done.stdout
    assert _ran(marks) == set()
