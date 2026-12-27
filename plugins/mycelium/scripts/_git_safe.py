"""Git, run by Mycelium, runs no command a repository's own config names (v0.339.10, v0.339.11).

THE FAULT. A repository's `.git/config` can name programs that git itself starts: `core.fsmonitor`
on `status`, `diff`, `ls-files`, `check-ignore` and `grep`; a `filter.<name>.clean` on `status`
and `diff` of a changed file; `diff.external` and a `diff.<name>.textconv` on `diff` and
`log -p`; a `post-index-change` hook under `core.hooksPath` on `status`. Mycelium's hooks call git
in the project before and after every shell command, and at session start, so in a project that
arrived with its `.git` folder (a zip from a client, a copied folder, a restored backup) those
programs ran as soon as a session opened, before the builder had run git themselves. A clone does
not carry `.git/config`, so a cloned project is not affected. Measured on git 2.98.0 on
2026-12-27 in a scratch repository: every one of the keys above ran its marker on the calls
listed, and none ran with the overrides below.

WHAT THIS DOES. `run(cmd, repo, ...)` starts `cmd` with overrides in the environment OF THAT ONE
CALL, which git reads before any config file (`GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>`,
`GIT_CONFIG_VALUE_<n>`). A program that itself runs git (`gh`, `gitleaks`) inherits them from
the call. `safe_env(repo)` returns that environment for a caller that needs it:

  - `core.fsmonitor=false`, `core.hooksPath=/dev/null`, `core.pager=cat`, and
    `GIT_OPTIONAL_LOCKS=0` so a read never rewrites the index;
  - for the repository named: every `filter.*.clean|smudge|process` that its OWN config sets
    (files it includes are read too) is set to empty, and that filter's `required` to false, so
    git treats the file as having no filter; every `diff.*.textconv` is set to `cat`, which
    gives the file's own text. Their names are the repository's to choose, so they are read
    first, with `git config --local`, which starts no program.
  - `diff.external` and `diff.*.command` CANNOT be overridden this way: set to empty, git
    stops with "cannot run" (measured the same day). A call that asks git for a patch passes
    `PLAIN_PATCH` (`--no-ext-diff --no-textconv`) instead. Only commit_scan.py asks for
    patches; gitleaks passes `--no-ext-diff` itself (8.30.1, read from its trace) and not
    `--no-textconv`, which is why the `cat` override above is needed as well.

Config the person set for their own account or machine (`~/.gitconfig`, the system file) is not
touched: it is theirs, and the repository cannot write it. The three command lines Git LFS writes
are left alone when a repository's own config carries them word for word, since they start the
`git-lfs` on the person's PATH and nothing from the repository.

THIS PROCESS'S OWN ENVIRONMENT IS NOT CHANGED (v0.339.11). Until then `harden(repo)` wrote the
overrides into `os.environ`, so everything the process started afterwards carried them, whatever
it was, and the overrides for one repository stayed in place for a call into another. Now each
call gets its own. Nothing else the process starts is touched.

ONE WAY IN. No script in `scripts/` starts `git`, `gh` or `gitleaks` except through `run` or
`run_with_own_config` here. `tests/python/test_git_runs_no_repo_command.py` reads every script
and fails, by file and line, on a command list that names one of them anywhere else, and on a
`subprocess` call whose command is not written out as a list (which it could not read).
`hooks/_hook_prelude.sh` exports the fixed overrides for every hook as well, because a shell
script has no other way to hold them; the same test compares its list with `FIXED` below.

WHAT A PROJECT SEES. In a repository whose own config sets a filter or a diff program that is not
Git LFS, the hooks' git reads files without it: a file the filter would have normalised can read
as changed to a hook. Nothing the builder runs themselves is changed; their own `git status` uses
their config as before.

KNOWN LIMITS. Git calls that reach the network (`core.sshCommand`, `credential.helper`) are not
covered: no hook makes one. `scripts/git-pre-commit-example.sh` and `git-pre-push-example.sh` run
inside a `git commit` or `git push` the person started, where git has already read their config.
A key added to git later that starts a program is not covered until it is added here.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

#: Overrides that hold for any repository. hooks/_hook_prelude.sh carries the same three for the
#: shell; the test named above fails when the two lists differ.
FIXED = (("core.fsmonitor", "false"), ("core.hooksPath", "/dev/null"), ("core.pager", "cat"))
#: Keys of a repository's own config whose value is a command line, by regular expression.
DRIVER_KEYS = r"^(filter\..*\.(clean|smudge|process)|diff\..*\.textconv)$"
#: For a call that asks git for a patch: no external diff program and no text converter.
PLAIN_PATCH = ("--no-ext-diff", "--no-textconv")
#: What `git lfs install` writes. They start `git-lfs` from PATH, not a file of the repository.
LFS = {"git-lfs clean -- %f", "git-lfs smudge -- %f", "git-lfs filter-process"}
_OURS = ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")
#: The commands each repository's own config names, read once per folder in this process.
_drivers: dict[str, list[tuple[str, str]]] = {}


def _count(env: Mapping[str, str]) -> int:
    try:
        return max(int(env.get("GIT_CONFIG_COUNT", "0") or "0"), 0)
    except ValueError:
        return 0


def _set(env: dict[str, str], key: str, value: str) -> None:
    """Append one override to `env`, after any that are already there."""
    n = _count(env)
    env[f"GIT_CONFIG_KEY_{n}"] = key
    env[f"GIT_CONFIG_VALUE_{n}"] = value
    env["GIT_CONFIG_COUNT"] = str(n + 1)


def _overrides(env: Mapping[str, str]) -> dict[str, str]:
    """The overrides in `env`, the last value of each key (the one git uses)."""
    return {env.get(f"GIT_CONFIG_KEY_{i}", ""): env.get(f"GIT_CONFIG_VALUE_{i}", "")
            for i in range(_count(env))}


def _with_fixed(base: Mapping[str, str] | None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    have = _overrides(env)
    for key, value in FIXED:
        if have.get(key) != value:
            _set(env, key, value)
    return env


def _own_drivers(repo: str) -> list[tuple[str, str]]:
    """(key, value) of each command the repository's own config names. Starts no program."""
    if repo in _drivers:
        return _drivers[repo]
    found: list[tuple[str, str]] = []
    _drivers[repo] = found
    try:
        done = subprocess.run(
            ["git", "-C", repo, "config", "--local", "--includes", "--null", "--get-regexp",
             DRIVER_KEYS],
            capture_output=True, text=True, timeout=5, check=False, env=_with_fixed(None))
    except (OSError, subprocess.SubprocessError) as exc:
        if not isinstance(exc, FileNotFoundError):  # no git at all: nothing can be started
            print(f"Mycelium: this repository's own git config could not be read "
                  f"({type(exc).__name__}), so a filter it names was not switched off for "
                  f"Mycelium's own git calls. The fixed overrides are in place.", file=sys.stderr)
        return []
    if done.returncode != 0:
        return found  # exit 1 is "no such key", and outside a repository there is no local config
    for item in done.stdout.split("\0"):
        key, _, value = item.partition("\n")
        if key:
            found.append((key, value))
    return found


def safe_env(repo: str | os.PathLike | None = None,
             base: Mapping[str, str] | None = None) -> dict[str, str]:
    """A new environment in which git runs no command `repo`'s own config names.

    `repo` is any folder inside the repository; without it, `CLAUDE_PROJECT_DIR` or the working
    directory. `base` is the environment to start from; without it, this process's own, which
    is read and not changed. No variable says "already done": one that could be set from
    outside would switch this off. What `base` already holds is read each time.
    """
    env = _with_fixed(base)
    where = os.path.abspath(str(repo or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()))
    already = set(_overrides(env))
    for key, value in _own_drivers(where):
        if value.strip() in LFS or not value.strip():
            continue
        if key not in already:
            _set(env, key, "cat" if key.endswith(".textconv") else "")
            already.add(key)
        if key.startswith("filter."):
            required = key.rsplit(".", 1)[0] + ".required"
            if required not in already:
                _set(env, required, "false")
                already.add(required)
    return env


def run(cmd: Sequence[str], repo: str | os.PathLike | None = None, *,
        env: Mapping[str, str] | None = None, **kwargs) -> subprocess.CompletedProcess:
    """`subprocess.run(cmd, ...)` for git, gh or gitleaks, with the overrides for `repo`.

    `repo` as in `safe_env`; when it is left out and `cwd` is given, `cwd` is the repository.
    `env`, when given, is the environment to start from. Every other argument goes to
    `subprocess.run` unchanged, and so does what it raises.
    """
    return subprocess.run(  # noqa: PLW1510 - `check` is the caller's to pass
        list(cmd), env=safe_env(repo or kwargs.get("cwd"), env), **kwargs)


def own_config_env(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment without the overrides `safe_env` or the hook prelude put there."""
    return {k: v for k, v in (os.environ if base is None else base).items()
            if not k.startswith(_OURS)}


def run_with_own_config(cmd: Sequence[str], **kwargs) -> subprocess.CompletedProcess:
    """Run git WITHOUT the overrides, so that it answers from the person's own config.

    For the one kind of call that must read that config and starts no program: asking git where
    the person's hooks folder is (install_git_secret_hook.py). A hook has the fixed overrides
    in its environment from the prelude, so they are taken out for this call. Overrides the
    person set themselves in the environment go with ours, since the two share one numbered
    list; what they set in a config file is read as usual.
    """
    return subprocess.run(  # noqa: PLW1510 - `check` is the caller's to pass
        list(cmd), env=own_config_env(kwargs.pop("env", None)), **kwargs)
