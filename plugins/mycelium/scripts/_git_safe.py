"""Git, run by Mycelium, runs no command a repository's own config names (v0.339.10).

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

WHAT THIS DOES. `harden(repo)` puts overrides in THIS process's environment, which git reads
before any config file (`GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>`, `GIT_CONFIG_VALUE_<n>`), so
every git this process starts afterwards, and every program it starts that runs git (`gh`,
`gitleaks`), inherits them:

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

CALL IT WHERE GIT IS STARTED. Every function in `scripts/` that starts `git` or `gh` calls
`_git_safe.harden(<the repository>)` first; `tests/python/test_git_runs_no_repo_command.py` reads
every script and fails on one that does not. `hooks/_hook_prelude.sh` exports the three fixed
overrides for every hook as well, so a script that is missed still has those.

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

#: Overrides that hold for any repository.
FIXED = (("core.fsmonitor", "false"), ("core.hooksPath", "/dev/null"), ("core.pager", "cat"))
#: Keys of a repository's own config whose value is a command line, by regular expression.
DRIVER_KEYS = r"^(filter\..*\.(clean|smudge|process)|diff\..*\.textconv)$"
#: For a call that asks git for a patch: no external diff program and no text converter.
PLAIN_PATCH = ("--no-ext-diff", "--no-textconv")
#: What `git lfs install` writes. They start `git-lfs` from PATH, not a file of the repository.
LFS = {"git-lfs clean -- %f", "git-lfs smudge -- %f", "git-lfs filter-process"}
_done: set[str] = set()


def _set(key: str, value: str) -> None:
    """Append one override to the environment, after any that are already there."""
    try:
        n = int(os.environ.get("GIT_CONFIG_COUNT", "0") or "0")
    except ValueError:
        n = 0
    os.environ[f"GIT_CONFIG_KEY_{n}"] = key
    os.environ[f"GIT_CONFIG_VALUE_{n}"] = value
    os.environ["GIT_CONFIG_COUNT"] = str(n + 1)


def _overrides() -> dict[str, str]:
    """The overrides in the environment now, the last value of each key (the one git uses)."""
    try:
        n = int(os.environ.get("GIT_CONFIG_COUNT", "0") or "0")
    except ValueError:
        n = 0
    return {os.environ.get(f"GIT_CONFIG_KEY_{i}", ""): os.environ.get(f"GIT_CONFIG_VALUE_{i}", "")
            for i in range(n)}


def _own_drivers(repo: str) -> list[tuple[str, str]]:
    """(key, value) of each command the repository's own config names. Starts no program."""
    try:
        done = subprocess.run(
            ["git", "-C", repo, "config", "--local", "--includes", "--null", "--get-regexp",
             DRIVER_KEYS],
            capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        if not isinstance(exc, FileNotFoundError):  # no git at all: nothing can be started
            print(f"Mycelium: this repository's own git config could not be read "
                  f"({type(exc).__name__}), so a filter it names was not switched off for "
                  f"Mycelium's own git calls. The fixed overrides are in place.", file=sys.stderr)
        return []
    if done.returncode != 0:
        return []  # exit 1 is "no such key", and outside a repository there is no local config
    found = []
    for item in done.stdout.split("\0"):
        key, _, value = item.partition("\n")
        if key:
            found.append((key, value))
    return found


def unhardened_env() -> dict[str, str]:
    """The environment without the overrides `harden` or the hook prelude put there.

    For the one kind of call that must read the person's own config and starts no program:
    asking git where their hooks folder is (install_git_secret_hook.py). Overrides the person
    set themselves in the environment are dropped with ours, since the two share one numbered
    list; what they set in a config file is read as usual.
    """
    return {k: v for k, v in os.environ.items()
            if not k.startswith(("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}


def harden(repo: str | os.PathLike | None = None) -> None:
    """Make every git this process starts from now on run no command `repo`'s config names.

    `repo` is any folder inside the repository; without it, `CLAUDE_PROJECT_DIR` or the working
    directory. Safe to call before every git call: the work is done once per folder.
    """
    # No marker variable says "already done": one that could be set from outside would switch
    # this off. The environment itself is read each time.
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    have = _overrides()
    for key, value in FIXED:
        if have.get(key) != value:
            _set(key, value)
    where = os.path.abspath(str(repo or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()))
    if where in _done:
        return
    _done.add(where)
    already = set(_overrides())
    for key, value in _own_drivers(where):
        if value.strip() in LFS or not value.strip():
            continue
        if key not in already:
            _set(key, "cat" if key.endswith(".textconv") else "")
            already.add(key)
        if key.startswith("filter."):
            required = key.rsplit(".", 1)[0] + ".required"
            if required not in already:
                _set(required, "false")
                already.add(required)
