#!/usr/bin/env python3
"""check_cycle_recording.py — catch framework work that shipped without a cycle record.

THE DEFECT THIS EXISTS FOR (found in dogfood 2026-08-06):

    `engine/cycle-learning.md#when-to-record` listed four triggers, ALL of them
    keyed to the leaf lifecycle (leaf archived, leaf launched, post-launch
    review, rework follow-up). None matches framework-self-development.

    The only place in the whole codebase that opens a `meta-dogfood` cycle is
    `skills/diamond-progress/SKILL.md` — and it fires at a DIAMOND PHASE
    TRANSITION. Framework work does not move diamonds through phases. It ships
    releases.

    So framework work was recordable in principle and unrecordable in practice.

Measured consequence in the dogfood project: 48 minor releases across 49 days
(2026-06-18 -> 2026-08-06) — two validator checks, two engine layers, three
skills, four guards — with zero diamond phase transitions, therefore zero
triggers, therefore zero cycles. Nine of its twelve prior cycles had landed in
one 19-day window while the cycle machinery was itself being built. The ledger
was tracking ATTENTION, not work, and nothing could tell the difference between
"no cycle was owed" and "a cycle was owed and nobody noticed" — anti-pattern #9
(Fail-Open on Absent Input) applied to the learning ledger itself.

WHAT IT CHECKS
    How many MINOR releases (vX.Y.0) shipped since the newest `completed_at`
    in `cycle-history.yml`. At or above the threshold, a `meta-dogfood` cycle
    is owed and this fails loud.

    Minor, not patch, deliberately. A patch is maintenance, and the 2026-06-18
    ruling that steady-state ops earns no cycle still stands.

WHERE A RELEASE IS READ FROM (0.319.2)
    From the release repository's VERSION TAGS when it has any (`v1.4.0` or
    `1.4.0`), and from commit subjects only when it has none. A minor release
    is a new major.minor line among the tags, dated by that line's first tag,
    whether or not that first tag ends in `.0`. A tag is the
    release record: one per release, made by the act of releasing, in a form
    that does not depend on how anyone words a commit. Commit subjects are the
    weaker record and were the only one read until 0.319.2: the pattern below
    had to follow this project's own subject style twice (0.310.0) and counts a
    version that a subject merely opens with. The output always says which
    record was read. `--release-pattern` still forces the subject scan, since a
    pattern is a statement about subjects.

WHAT IT DELIBERATELY DOES NOT DO
    It does not write the record, and it does not guess where the arc begins
    or ends. Both are judgements. A script that guessed would have to invent
    the effort estimate — which is the ONE required calibration field on a
    meta-dogfood record (see the narrowed Framework-on-Framework Exemption),
    so a guessed arc would fabricate the only number the record exists to
    carry. It asserts the arc was CONSIDERED, the same shape as
    `check_bvssh_reconcile.py`.

    It is also not satisfiable by touching the file: the pass condition is a
    cycle whose `completed_at` is newer than the releases, not a modification
    timestamp. Editing `cycle-history.yml` without adding a cycle changes
    nothing here. That is on purpose — a check whose cheapest green is a
    whitespace commit belongs to the blind-green family it was built against.

ABSENT-INPUT DISCIPLINE (anti-pattern #9 — fail loud, but only on real gaps)
    - Not a git repo, or git unavailable      -> exit 2, LOUD. "I could not
      look" must never render as "nothing to report".
    - No `cycle-history.yml`                   -> exit 0. A project that has
      never recorded a cycle is not in violation; it has not started.
    - No release commits found at all          -> exit 0, and SAY SO with the
      `no-releases-matched` token. This is the branch most likely to be a
      broken pattern rather than a true absence, so it prints the pattern it
      used and the number of commits it scanned. Silence here would reproduce
      the exact defect the check is named for. Reached only on the subject
      scan: when the repository has version tags and no new minor line was
      tagged in the window, that is a measured zero and is reported as `ok`
      with the number of tags read. On the subject scan itself, a window whose
      subjects name only PATCH versions is also a measured zero and reads `ok`
      with the count of those subjects; `no-releases-matched` is kept for a
      window where no subject names any version (and for --release-pattern,
      which says nothing about how patches are written).
    - Cycles exist, releases exist, arc short  -> exit 0 with the count.
    - Arc at or over threshold                 -> exit 1.

Usage:
    check_cycle_recording.py [--project-dir DIR] [--release-repo DIR] [--threshold N]
                             [--release-pattern REGEX] [--json]

    Where releases are counted: --release-repo, else
    `thresholds.yml#thresholds.cycle_recording_arc.release_repo` (0.310.0; a path,
    relative to the project), else the project itself. A dogfood consumer whose
    releases ship from another repo sets the canvas key, because session-start passes
    --project-dir only.

Exit codes:
    0 — no cycle owed (or nothing to assess)
    1 — a meta-dogfood cycle is owed
    2 — argument/input error, or the probe could not run

Python stdlib + PyYAML (already a framework dependency).
"""

import argparse
import datetime
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - dependency is declared framework-wide
    print("check_cycle_recording: PyYAML is required", file=sys.stderr)
    sys.exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _git_safe
import _yaml_load  # the C parser when PyYAML has one (0.339.4)

DEFAULT_THRESHOLD = 5

# Cap on release tokens printed inline. The full set is always available via
# --json; a wall of 48 versions in a reminder is noise, not evidence.
MAX_RELEASES_SHOWN = 12
MAX_GATE_ROWS_SHOWN = 6

# Matches a minor release token in a commit subject: "v0.97.0" anywhere, or an
# unprefixed "0.310.0" at the start of the subject. A `v` token is matched
# anywhere because one commit can announce two releases — "v0.95.0 + v0.95.1:
# ..." is real history, and upstream v0.95.2 exists BECAUSE an earlier step read
# only the first.
#
# THE UNPREFIXED FORM WAS ADDED IN 0.310.0. Upstream release subjects dropped
# the `v` at 0.228.0 ("0.228.0: ..."), and the `v`-only pattern matched none of
# them: pointed at upstream, the dogfood run of 2026-10-02 read 26 releases and
# stopped at v0.227.0 while about 80 had shipped. A pattern matching a shrinking
# share of its input gives a plausible number, not an error. It is anchored to
# the subject start so a version merely MENTIONED mid-subject ("what 0.307.0
# still read") is not counted as a release.
MINOR_RELEASE_RE = re.compile(r"(?:^|\bv)(\d+)\.(\d+)\.0\b")

# A version tag: the whole tag name is a three-part version, with or without `v`.
# Anchored at both ends so `v1.4.0-rc1`, `release-1.4.0` and `docs-v2` are not
# releases. A repository that tags some other way has no version tags as far as
# this check can tell, and is counted from its commit subjects as before.
VERSION_TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")

# Any release version in a commit subject, patch included, with the same anchoring
# as MINOR_RELEASE_RE: a `v` token anywhere, or an unprefixed version opening the
# subject. Used ONLY to tell a measured zero from a blind one on the subject scan
# of a repository without version tags. Subjects naming v0.310.1 .. v0.310.7 since
# the last cycle mean releases were read and none was minor, which is an ordinary
# pass; before this, that window returned `no-releases-matched` and session-start
# told the user the check could not see their releases (dogfood 2026-10-03).
# Not applied under --release-pattern: a custom pattern says how THIS project writes
# minor releases, and nothing says how it writes patches.
ANY_VERSION_SUBJECT_RE = re.compile(r"(?:^|\bv)(\d+)\.(\d+)\.(\d+)\b")


def _git(project_dir: Path, *args: str) -> str:
    """Run git, raising RuntimeError on failure rather than returning ''.

    An empty string from a failed git call is indistinguishable from a
    repository with no matching commits. That conflation is the whole class
    this script exists to catch, so it must not appear in the script itself.
    """
    _git_safe.harden(project_dir)
    try:
        result = subprocess.run(
            ["git", "-C", str(project_dir), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,  # returncode inspected below; a raise here would lose stderr
        )
    except FileNotFoundError as exc:
        raise RuntimeError("git executable not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("git call timed out after 30s") from exc
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed (exit {result.returncode}): "
            f"{result.stderr.strip() or '<no stderr>'}"
        )
    return result.stdout


def _short(exc) -> str:
    """One line for an error that is carried into a status: the first line of its text,
    and the line of the file when the parser gave one. A YAML error's full text quotes
    the file, which belongs on stderr and not in a session-start sentence."""
    lines = str(exc).strip().splitlines()
    text = lines[0] if lines else type(exc).__name__
    # Where the broken construct starts when the parser knows it (an unclosed quote is
    # found at the end of the file, and is opened on the line a person has to go to).
    mark = getattr(exc, "context_mark", None) or getattr(exc, "problem_mark", None)
    if mark is not None:
        text += f" (line {mark.line + 1})"
    return text


def newest_cycle_completion(cycle_file: Path):
    """Return (iso_date_string, cycle_id) of the newest completed cycle, or None."""
    try:
        data = _yaml_load.safe_load(cycle_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise RuntimeError(f"could not read {cycle_file.name}: {_short(exc)}") from exc

    if not isinstance(data, dict):
        raise TypeError(f"{cycle_file.name} did not parse to a mapping")

    cycles = data.get("cycles")
    if not isinstance(cycles, list):
        return None

    newest = None
    for entry in cycles:
        if not isinstance(entry, dict):
            continue
        completed = entry.get("completed_at")
        if completed is None:
            continue
        # PyYAML may hand back a date/datetime for an unquoted timestamp.
        stamp = completed if isinstance(completed, str) else str(completed)
        stamp = stamp.strip()
        if not stamp:
            continue
        if newest is None or stamp > newest[0]:
            # `cycle_id` is the schema's field name; `id` accepted as a fallback
            # so a hand-written record does not silently label itself <unnamed>.
            ident = entry.get("cycle_id") or entry.get("id") or "<unnamed>"
            newest = (stamp, str(ident))
    return newest


def _subjects_since(project_dir: Path, since_iso):
    """Commit subjects since `since_iso` (None means whole history), blanks dropped."""
    args = ["log", "--format=%s"]
    if since_iso:
        args.append(f"--since={since_iso}")
    return [line for line in _git(project_dir, *args).splitlines() if line.strip()]


def _version_subjects(subjects) -> int:
    """How many subjects name a release version of any kind (patch included)."""
    return sum(1 for subject in subjects if ANY_VERSION_SUBJECT_RE.search(subject))


def minor_releases_since(project_dir: Path, since_iso, pattern: re.Pattern, subjects=None):
    """Return (releases, commits_scanned). `since_iso` None means whole history.

    `subjects` lets the caller pass a list it already read, so the release count and
    the version-subject count come from one `git log`.
    """
    if subjects is None:
        subjects = _subjects_since(project_dir, since_iso)

    # Count each release ONCE. A release commit can be followed by others that
    # name the same version ("v0.95.0 + v0.95.1" and later "fixes v0.95.0"), and
    # counting mentions would inflate the arc. Keyed on the captured numbers when
    # the pattern has them, so "v0.97.0" and "0.97.0" are one release.
    releases, seen = [], set()
    for subject in subjects:
        for match in pattern.finditer(subject):
            key = match.groups() or (match.group(0),)
            if key not in seen:
                seen.add(key)
                releases.append(match.group(0))
    return releases, len(subjects)


def version_tags(repo: Path):
    """Return [(tag name, (major, minor, patch), created unix time)] for each version tag.

    `creatordate` is the tag's own date for an annotated tag and the commit's date
    for a lightweight one, so both kinds are placed in time without a second call.
    """
    out = _git(repo, "for-each-ref", "--format=%(refname:short)%09%(creatordate:unix)", "refs/tags")
    tags = []
    for line in out.splitlines():
        name, _, stamp = line.partition("\t")
        match = VERSION_TAG_RE.match(name.strip())
        if match and stamp.strip().isdigit():
            tags.append((name.strip(), tuple(int(g) for g in match.groups()), int(stamp)))
    return tags


def _since_unix(repo: Path, since_iso: str) -> int:
    """The moment `git log --since=<stamp>` would cut at, as unix time.

    Asked of git itself so the tag count and the subject scan read one stamp the
    same way, whatever form `completed_at` was written in.
    """
    out = _git(repo, "rev-parse", f"--since={since_iso}").strip()
    prefix = "--max-age="
    if not out.startswith(prefix) or not out[len(prefix):].isdigit():
        raise RuntimeError(f"git could not read {since_iso!r} as a date (got {out!r})")
    return int(out[len(prefix):])


def minor_releases_from_tags(repo: Path, since_iso, tags):
    """Return one tag per minor line FIRST tagged at or after `since_iso`, newest first.

    A minor release is a new (major, minor) line appearing among the tags, read
    from that line's earliest tag. NOT "a tag ending in .0": a line can be first
    released as a patch. Measured on this framework's own history while writing
    this (2026-10-11): 0.192, 0.194 and 0.196 were each first tagged as `.1`, with
    no `.0` tag, and a count of `.0` tags alone read three releases fewer than
    shipped. A later patch on a line first tagged before the window is not a
    release here, and `v1.4.0` and `1.4.0` on one repository are one line.
    `since_iso` None means whole history.
    """
    cutoff = _since_unix(repo, since_iso) if since_iso else None
    first = {}
    for name, (major, minor, patch), created in tags:
        line = (major, minor)
        if line not in first or (created, patch) < first[line][:2]:
            first[line] = (created, patch, name)
    return [
        name for created, _patch, name in sorted(first.values(), reverse=True)
        if cutoff is None or created >= cutoff
    ]


def scan_releases(repo: Path, since_iso, pattern: re.Pattern, *, subjects_forced: bool) -> dict:
    """Count minor releases since `since_iso`, from tags when the repository has them.

    TAGS FIRST, SUBJECTS AS THE FALLBACK (0.319.2). "Has version tags" is asked of the
    whole repository, never of the window: a repository that tags its releases and has
    tagged none since the last cycle has released nothing, and falling back to subjects
    there would count versions that commits merely mention.
    """
    tags = [] if subjects_forced else version_tags(repo)
    if tags:
        return {"releases": minor_releases_from_tags(repo, since_iso, tags), "commits_scanned": 0,
                "release_source": "tags", "tags_scanned": len(tags)}
    subjects = _subjects_since(repo, since_iso)
    releases, commits_scanned = minor_releases_since(repo, since_iso, pattern, subjects)
    # None, not 0, under a forced pattern: "not looked for" must not read as "none seen".
    version_subjects = None if subjects_forced else _version_subjects(subjects)
    return {"releases": releases, "commits_scanned": commits_scanned,
            "release_source": "commit-subjects", "tags_scanned": 0,
            "version_subjects": version_subjects}


def _source_label(found: dict, *, subjects_forced: bool) -> str:
    """Which RECORD supplied the count. The two can disagree, and a count that does
    not say which it read cannot be checked against either."""
    if found["release_source"] == "tags":
        return f" [read from {found['tags_scanned']} version tag(s)]"
    if subjects_forced:
        return " [read from commit subjects: --release-pattern given]"
    return " [read from commit subjects: the release repository has no version tags]"


def _arc_entry(project_dir: Path):
    """Return (cycle_recording_arc entry or None, why it is None).

    The reason is returned rather than swallowed because each absence means a
    different thing to the reader of the fallback label, and one of them is a
    broken file: a thresholds.yml with no `thresholds` table (dogfood
    2026-09-15 to 2026-10-02, a range edit deleted the key and every reader
    fell back with the label "unset" for 17 days).
    """
    path = project_dir / ".claude" / "canvas" / "thresholds.yml"
    if not path.is_file():
        return None, "no thresholds.yml"
    try:
        data = _yaml_load.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        # A malformed thresholds file is a real problem, but it belongs to
        # validate_canvas.py. Fall back visibly rather than crashing here.
        return None, "thresholds.yml unreadable"
    table = data.get("thresholds") if isinstance(data, dict) else None
    if not isinstance(table, dict):
        return None, "thresholds.yml has no `thresholds` table"
    entry = table.get("cycle_recording_arc")
    if not isinstance(entry, dict):
        return None, "cycle_recording_arc unset"
    return entry, ""


def load_threshold(project_dir: Path, override):
    """Threshold precedence: CLI override > thresholds.yml > module default."""
    if override is not None:
        return override, "--threshold"

    entry, why = _arc_entry(project_dir)
    if entry is not None:
        for key, label in (("calibrated", "calibrated"), ("default", "declared default")):
            value = entry.get(key)
            if isinstance(value, int) and value > 0:
                return value, f"thresholds.yml#cycle_recording_arc.{key} ({label})"
        why = "cycle_recording_arc unset"
    return DEFAULT_THRESHOLD, f"default ({why})"


def load_release_repo(project_dir: Path):
    """Return the configured release repo as a Path, or None when none is configured.

    `thresholds.yml#thresholds.cycle_recording_arc.release_repo` (added 0.310.0).
    `--release-repo` existed for the consumer case from the start, and nothing
    passed it: session-start runs this with `--project-dir` only, so a dogfood
    consumer counted its OWN commit subjects and read "OK, 1 minor release"
    while about 111 had shipped upstream (dogfood 2026-10-02). Configuring it in
    the project's own canvas reaches every caller, the hook included, without
    each one having to know. A relative path resolves against the project.
    """
    entry, _ = _arc_entry(project_dir)
    value = entry.get("release_repo") if entry is not None else None
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value.strip()).expanduser()
    return path if path.is_absolute() else project_dir / path


def resolve_release_repo(project_dir: Path, cli_value):
    """Return (release repo, where it came from). Precedence: CLI > canvas > the project.

    The source is None only when the project itself is the release repo, which is the
    one case the disclosure in the output may omit.
    """
    if cli_value:
        return Path(cli_value).resolve(), "--release-repo"
    configured = load_release_repo(project_dir)
    if configured is not None:
        return configured.resolve(), "thresholds.yml#cycle_recording_arc.release_repo"
    return project_dir, None


def _report_no_matches(as_json, commits_scanned, since_label, pattern) -> int:
    """The branch most likely to be a broken pattern rather than a true absence.

    It gets a distinct token and shows its working, because an empty result that
    means both "none" and "never matched" is the exact defect this file is named for.
    """
    detail = (
        f"no-releases-matched — 0 minor releases in {commits_scanned} commit subject(s) "
        f"since {since_label}; pattern was {pattern.pattern!r}"
    )
    if as_json:
        # STATUS IS ITS OWN TOKEN, NOT "ok" (2026-08-16). This branch means "the
        # check could not measure here", which is a different state from "measured
        # and found nothing owed". Folding it into "ok" made the honesty above
        # unreachable: session-start.sh reacts only to named statuses, so a project
        # whose releases ship from a DIFFERENT repo got silence from a check that had
        # correctly reported it could not see them. Measured in the dogfood repo the
        # same day: two minor releases shipped upstream, this returned ok/0.
        print(json.dumps({"status": "no-releases-matched", "releases": 0, "detail": detail}))
    else:
        print(f"check_cycle_recording: OK — {detail}")
    return 0


def _report_measured_zero(scan: dict, as_json: bool) -> int:
    """A release record was read and holds no minor release in the window: a measured zero.

    Two ways to get here. Version tags exist and no new minor line was tagged (0.319.2);
    or, in a repository without version tags, commit subjects in the window name
    release versions and every one is a patch. NOT the `no-releases-matched` state.
    That one means "the pattern may never have matched, I cannot tell"; here releases
    were seen and none was minor, which is the ordinary pass.
    """
    payload = {
        "status": "ok",
        "releases": 0,
        "threshold": scan["threshold"],
        "threshold_source": scan["threshold_source"],
        "since": scan["since_label"],
        "release_source": scan.get("release_source", "tags"),
        "release_tokens": [],
        "tags_scanned": scan.get("tags_scanned", 0),
        "commits_scanned": scan.get("commits_scanned", 0),
    }
    seen = scan.get("version_subjects")
    if seen:
        payload["version_subjects"] = seen
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        patches = (f" {seen} commit subject(s) name a patch release, and patches earn no cycle."
                   if seen else "")
        print(
            f"check_cycle_recording: OK — 0 minor release(s) since {scan['since_label']}, "
            f"under threshold {scan['threshold']} ({scan['threshold_source']}).{patches}"
        )
    return 0


def _report_never_recorded(as_json, releases, commits_scanned, threshold, threshold_source) -> int:
    """NEVER-RECORDED is its own state, not a very wide arc.

    Without this branch the framework repo — 86 minor releases, zero cycles — is
    told it owes ONE cycle spanning its entire history. That demand cannot be met,
    and a check that opens with an unmeetable demand gets muted, which leaves it
    decorative: the same end state as the drift it was built to stop, reached by a
    different route. So it still exits 1 (framework work HAS shipped unrecorded,
    and saying otherwise would be the fail-open this file argues against), but asks
    for the one step actually available. The release total is context, not the size
    of the demand.
    """
    count = len(releases)
    if as_json:
        print(json.dumps({
            "status": "never-recorded",
            "releases": count,
            "threshold": threshold,
            "threshold_source": threshold_source,
            "commits_scanned": commits_scanned,
        }, indent=2))
    else:
        print(
            f"check_cycle_recording: FAIL — never-recorded — {count} minor release(s) on "
            f"record and no completed cycle. This is a baseline gap, NOT an arc {count} "
            f"releases wide.\n"
            f"  Record ONE `meta-dogfood` cycle to establish the baseline, bounding its arc\n"
            f"  where you judge the arc to be. Every later run measures from that cycle's\n"
            f"  completed_at, so this is a one-time step, not a backlog of {count}.\n"
            f"  Run /mycelium:retrospective."
        )
    return 1


def report(scan: dict, *, as_json: bool) -> int:
    """Render the verdict and return the exit code.

    Takes the scan result as one mapping rather than eight parameters — the
    fields travel together and always have.
    """
    releases = scan["releases"]
    commits_scanned = scan["commits_scanned"]
    newest = scan["newest"]
    since_label = scan["since_label"]
    pattern = scan["pattern"]
    threshold = scan["threshold"]
    threshold_source = scan["threshold_source"]

    release_source = scan.get("release_source", "commit-subjects")
    if not releases:
        if release_source == "tags" or scan.get("version_subjects"):
            return _report_measured_zero(scan, as_json)
        return _report_no_matches(as_json, commits_scanned, since_label, pattern)
    if newest is None:
        return _report_never_recorded(
            as_json, releases, commits_scanned, threshold, threshold_source
        )

    distinct = sorted(set(releases))
    owed = len(releases) >= threshold

    if as_json:
        print(json.dumps({
            "status": "cycle-owed" if owed else "ok",
            "releases": len(releases),
            "threshold": threshold,
            "threshold_source": threshold_source,
            "since": since_label,
            "release_source": release_source,
            "release_tokens": distinct,
            "tags_scanned": scan.get("tags_scanned", 0),
            "commits_scanned": commits_scanned,
        }, indent=2))
    elif owed:
        extra = len(distinct) - MAX_RELEASES_SHOWN
        shown = ", ".join(distinct[:MAX_RELEASES_SHOWN])
        if extra > 0:
            shown += f" (+{extra} more)"
        print(
            f"check_cycle_recording: FAIL — {len(releases)} minor releases since "
            f"{since_label}, threshold {threshold} ({threshold_source}).\n"
            f"  A cycle record is owed. Run /mycelium:retrospective to record it.\n"
            f"  Releases: {shown}\n"
            f"  This check does NOT write the record — where the arc begins and ends is a\n"
            f"  judgement, and the record carries what the arc was expected to take."
        )
    else:
        print(
            f"check_cycle_recording: OK — {len(releases)} minor release(s) since "
            f"{since_label}, under threshold {threshold} ({threshold_source})."
        )

    return 1 if owed else 0


# ---------------------------------------------------------------------------
# FIELD COVERAGE (v0.121.0) — SEPARATE FROM THE RELEASE-CADENCE CHECK ABOVE.
#
# This function shares a file with the cadence scan and shares NOTHING else: no
# threshold, no release counting, no git history. That separation is deliberate and
# was requested. The cadence half asks "has a cycle been recorded lately", keyed on
# minor releases, and its unit is contested — wiring it while the unit is wrong would
# ship a green CI row over a stale log. Coverage asks a different question with no
# threshold to get wrong: OF THE CYCLES THAT EXIST, how many carry the fields the spec
# says feed /framework-health?
#
# WHY IT IS WARN-ONLY AND NEVER FAILS. Measured on the dogfood repo 2026-08-23:
# gates_fired and regressions appeared on ZERO of sixteen records. Failing on that
# would break every project that has ever run /retrospective, and a check that is
# noisy from the first run gets muted.
#
# THE 14-DAY RULE ON REWORK IS NOT A COURTESY. `rework` is populated fourteen days
# after completion by design. Counting a cycle that closed on Tuesday as missing it
# would alarm on evidence that could not exist yet — the failure this project logged
# as "absence is only a finding once it could have been filled". So recent cycles are
# excluded from the rework denominator and the exclusion is reported, not hidden.
REWORK_WINDOW_DAYS = 14


def _observed_only(closed):
    """Drop records reconstructed after the fact.

    SAME PRINCIPLE AS THE 14-DAY REWORK LAG BELOW: do not alarm on evidence that cannot exist.
    A `reconstructed_post_hoc` record is a backfill of work that shipped before the trigger
    existed, so nobody was watching which gates fired or whether a regression followed. Those
    observations were never made and cannot be recovered; writing `gates_fired: []` would not
    record a measurement, it would add a fabricated zero to framework-health's denominator and
    deflate measured gate effectiveness.

    DERIVED, NOT INVENTED. engine/cycle-learning.md already exempts reconstructed records from
    every calibration aggregate, for the stated reason that "a reconstructed estimate is a number
    invented today to grade work done months ago". Extending that to the two observational fields
    is this file applying the doc's own reasoning; the doc records the extension explicitly.
    The precedent is exact: v0.98.1 exists because a rule shipped and instantly created three
    violating reconstructed rows, and this is the same three rows meeting a different rule.

    `demand_type` IS NOT EXEMPT and is deliberately excluded from this filter. Seddon's type
    classifies WHY work was asked for, not what was observed while it ran, and that stays
    determinable from the record long afterwards.
    """
    return [c for c in closed if not c.get("reconstructed_post_hoc")]


def _missing_field_finding(closed, field, feeds, excluded=0):
    """One coverage line for a spec field, or None when every cycle carries it."""
    absent = [c.get("cycle_id", "?") for c in closed if field not in c]
    if not absent:
        return None
    note = (f" {excluded} reconstructed record(s) are excluded from this count: the observation "
            f"was never made and cannot be recovered." if excluded else "")
    return (
        f"{len(absent)} of {len(closed)} closed cycles carry no `{field}` "
        f"(feeds {feeds}). An empty list or zero is a measurement; an absent "
        f"field is not. Oldest affected: {absent[0]}, newest: {absent[-1]}.{note}"
    )


def _rework_finding(closed, today):
    """Rework coverage, measured ONLY on cycles old enough to have it.

    `rework` is populated on a 14-day lag by design, so counting a cycle that closed
    on Tuesday as missing it would alarm on evidence that cannot exist yet.
    """
    eligible, undated = [], 0
    for c in closed:
        try:
            done = datetime.date.fromisoformat(str(c.get("completed_at") or "")[:10])
        except ValueError:
            undated += 1
            continue
        if (today - done).days >= REWORK_WINDOW_DAYS:
            eligible.append(c)
    # v0.333.0: `rework: null` is NOT a measurement. The schema types the field nullable so that
    # "not captured" can be recorded, and its rule for regressions is "Zero recorded is a
    # measurement; absent is not". Testing for the key alone counted the null as covered: on the
    # dogfood canvas 2026-11-06 the line read 35 of 51 and missed 19 null rows.
    missing = [c.get("cycle_id", "?") for c in eligible if c.get("rework") is None]
    if not missing:
        return None
    note = f" ({undated} cycle(s) skipped: unreadable completed_at)" if undated else ""
    return (
        f"{len(missing)} of {len(eligible)} cycles closed more than "
        f"{REWORK_WINDOW_DAYS} days ago carry no measured `rework` block (absent, or null for "
        f"not captured){note}. Cycles closed "
        f"more recently are excluded — the field is populated on a {REWORK_WINDOW_DAYS}-day "
        f"lag by design, and flagging them would alarm on evidence that cannot exist yet."
    )


def cycle_field_coverage(cycle_file, today=None):
    """WARN-tier findings about spec fields the recorded cycles do not carry.

    Returns a list of human-readable strings; empty when coverage is complete or when
    there is nothing to measure. Never raises on a malformed file: a coverage report
    that breaks the validator is worse than one with a gap.
    """
    try:
        data = _yaml_load.safe_load(cycle_file.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return []
    cycles = data.get("cycles") if isinstance(data, dict) else None
    if not isinstance(cycles, list):
        return []

    closed = [c for c in cycles
              if isinstance(c, dict) and c.get("terminal_state") != "in_flight"]
    if not closed:
        return []

    if today is None:
        today = datetime.datetime.now(datetime.timezone.utc).date()

    # Observational fields are measured only on records where someone was actually watching.
    observed = _observed_only(closed)
    dropped = len(closed) - len(observed)

    findings = [
        _missing_field_finding(observed, "gates_fired",
                               "/mycelium:framework-health Gate effectiveness", dropped),
        _missing_field_finding(observed, "regressions",
                               "/mycelium:framework-health Regression rate", dropped),
        # Added v0.130.0. demand_type shipped in v0.129.0 WITH its consumer, which was the
        # fix for gates_fired's producer-without-reader defect — but it shipped without the
        # absence WARN its two siblings above have, so a missing demand_type was SILENT where
        # theirs are noisy. A field that is only quiet when unpopulated is how 0-of-16
        # compliance goes unnoticed for months.
        _missing_field_finding(closed, "demand_type",
                               "/mycelium:framework-health Demand mix"),
        _rework_finding(observed, today),
    ]
    return [f for f in findings if f]


# Keys in `calibration_summary` that are a pure function of the `cycles` list, with the rule
# that derives each. Every key is optional in the summary; only keys the summary CARRIES are
# compared, so a project that keeps a two-line summary is never told to grow it.
def _summary_expected(cycles):
    terminal = Counter(str(c.get("terminal_state")) for c in cycles)
    classes = Counter(str(c.get("cycle_class")) for c in cycles if c.get("cycle_class"))
    outcomes = Counter(
        str(c["actual"].get("outcome"))
        for c in cycles
        if isinstance(c.get("actual"), dict) and c["actual"].get("outcome")
    )
    return {
        "total_cycles": len(cycles),
        "launched": terminal.get("launched", 0),
        "killed": terminal.get("killed", 0),
        "archived": terminal.get("archived", 0),
        "in_flight_observation": terminal.get("in_flight", 0),
        "reconstructed_post_hoc_count": sum(
            1 for c in cycles if c.get("reconstructed_post_hoc") is True
        ),
        "cycle_class_distribution": dict(classes),
        "outcome_distribution": dict(outcomes),
    }


def _summary_mismatches(summary, expected):
    """Each (key, summary value, list value) where the summary carries the key and disagrees."""
    out = []
    for key, want in expected.items():
        if key not in summary:
            continue
        have = summary[key]
        if isinstance(want, dict):
            if not isinstance(have, dict):
                out.append((key, have, want))
                continue
            # A sub-key the summary carries and the list never produces is a claim of N
            # where the list gives 0 — compared, not skipped.
            out.extend(
                (f"{key}.{sub}", have[sub], want.get(sub, 0))
                for sub in sorted(have)
                if have[sub] != want.get(sub, 0)
            )
        elif have != want:
            out.append((key, have, want))
    return out


def cycle_integrity_findings(cycle_file):
    """WARN-tier: does the record agree with itself?

    TWO DEFECTS, BOTH FOUND BY /framework-health ON 2026-09-14 AND NEITHER FOR THE FIRST TIME.

    1. `calibration_summary` is a hand-maintained aggregate of the `cycles` list in the SAME
       FILE, and it has read wrong against that list four times (2026-06-05, 08-28, 09-02,
       09-14). On 2026-09-02 the stale figure was handed to two blind adversarial readers who
       built their central argument on it. Every instance was found by an audit cadence, none
       at write time, because nothing compared the two halves. This compares them, for every
       summary key that is a pure count over the list, and names each disagreement with both
       numbers. Keys the summary does not carry are not demanded.

    2. A `gates_fired` row with `result: pass` and a non-empty `caught` contradicts the field's
       own definition (`engine/cycle-learning.md`: fail = the gate caught a gap; caught is
       empty when it passed clean). The first record ever to carry the field coded six catches
       as `pass`; the next three coded catches as `fail`. Framework-health then reads a 50% or
       an 80% gate failure rate from the same four records depending on which convention it
       believes. The row is reported, never re-coded: the author rules, the check only says the
       two fields disagree.

    WARN and never fail, and never raise on a malformed file, for the reasons
    `cycle_field_coverage` gives. Returns human-readable strings; empty when consistent.
    """
    try:
        data = _yaml_load.safe_load(cycle_file.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return []
    if not isinstance(data, dict):
        return []
    cycles = [c for c in (data.get("cycles") or []) if isinstance(c, dict)]
    if not cycles:
        return []
    findings = []

    summary = data.get("calibration_summary")
    if isinstance(summary, dict):
        bad = _summary_mismatches(summary, _summary_expected(cycles))
        if bad:
            detail = "; ".join(
                f"`{k}` reads {have}, the list gives {want}" for k, have, want in bad
            )
            findings.append(
                f"cycle-history.yml: `calibration_summary` disagrees with its own `cycles` list "
                f"on {len(bad)} field(s): {detail}. The summary is what a reader in a hurry "
                f"consults; recompute it from the list (counts over all {len(cycles)} entries; "
                f"reconstructed_post_hoc_count counts rows flagged true)."
            )

    contradictory = _contradictory_gate_rows(cycles)
    if contradictory:
        shown = ", ".join(contradictory[:MAX_GATE_ROWS_SHOWN])
        if len(contradictory) > MAX_GATE_ROWS_SHOWN:
            shown += " ..."
        findings.append(
            f"cycle-history.yml: {len(contradictory)} `gates_fired` row(s) read `result: pass` "
            f"with a non-empty `caught` ({shown}). By the field's definition a gate that "
            f"surfaced something failed; write `fail`, or empty `caught`. Left as written: the "
            f"author rules, and framework-health reports the gate dimension both ways until then."
        )
    return findings


def _contradictory_gate_rows(cycles):
    """`cycle/gate` for every gates_fired row coded pass beside a non-empty caught."""
    return [
        f"{c.get('cycle_id', '?')}/{row.get('gate', '?')}"
        for c in cycles
        for row in c.get("gates_fired") or []
        if isinstance(row, dict)
        and row.get("result") == "pass"
        and str(row.get("caught") or "").strip()
    ]


#: Which recorded field feeds each calibratable threshold, and which cycle class it may be
#: calibrated on. Product thresholds calibrate on product-leaf cycles only: the dogfood
#: register (2026-09-01) measured 15 meta-dogfood cycles against 0 product-leaf and named
#: calibrating a PRODUCT threshold on framework-maintenance cycles a category error.
_CALIBRATION_INPUT = {
    "confidence_calibration": ("product-leaf", "risk_accuracy"),
    # bakeoff_delta was mapped to ice_accuracy from 0.216.0 to 0.319.x and REMOVED in 0.320.0,
    # with the threshold itself (see _RETIRED_THRESHOLDS below). It asked for the ICE gap that
    # "makes a clear winner" to be tuned against outcomes, and no source read lets an ICE gap
    # pick a winner at any width. Since 0.320.0 nothing here is calibrated from ice_accuracy;
    # the field is still recorded (engine/cycle-learning.md).
    # ice_advance was mapped to ice_accuracy from 0.216.0 to 0.318.x and REMOVED in 0.319.0,
    # with the threshold itself (see _RETIRED_THRESHOLDS below). It asked for a cutoff on the
    # ICE total to be tuned against outcomes, and no source read gives the total a cutoff.
    # cycle_recording_arc was mapped to effort_accuracy from 0.216.0 to 0.309.6 and REMOVED in
    # 0.310.0. engine/adaptive-thresholds.md has no calibration rule for it, and estimate error
    # does not measure how many releases may pass between cycles, so the finding asked for a
    # step nobody could perform (dogfood DL-1375: "calibration is due" on 12 rows, no rule to
    # apply). Add it back with a rule, not before; the threshold keeps its declared default.
}
#: Thresholds that were retired, and the one line a project still carrying the key is told.
#: The key is never an error: thresholds.schema.json accepts it, so an existing thresholds.yml
#: keeps validating, and nothing reads the value.
_RETIRED_THRESHOLDS = {
    "ice_advance": (
        "retired in 0.319.0 and read by nothing; the key can be removed. It put a number "
        "(default 100) on the ICE total, and no source does: Gilad calls the scores "
        '"meaningless" except for comparing ideas (ICE Done Right p. 4), and his only cutoff is '
        "on Confidence before delivery, which the L4 entry lock already reads "
        "(engine/diamond-rules.md)"
    ),
    "bakeoff_delta": (
        "retired in 0.320.0 and read by nothing; the key can be removed. It was the ICE gap "
        "(default 20%) that decided when competing leaves were compared and which one won, and "
        "no source has it: a leaf bakeoff is decided by the assumption-test verdicts, and the "
        "ICE total only orders which assumption is tested first "
        "(orchestration/leaf-bakeoff.md)"
    ),
}
#: A solution status that is a terminal state in engine/cycle-learning.md's sense
#: (launched, archived, killed), in the spellings canvases actually use.
_TERMINAL_STATUS = re.compile(
    r"^(shipped|launched|launch-validated|discarded|killed|archived|validated|rejected|not-built)",
    re.IGNORECASE)
_LEAF_ID = re.compile(r"^sol-", re.IGNORECASE)


def _load_yaml(path):
    try:
        return _yaml_load.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def calibration_input_counts(cycle_file):
    """threshold -> number of cycles carrying the input it calibrates from (class-filtered,
    reconstructed rows excluded, as engine/cycle-learning.md excludes them from aggregates)."""
    data = _load_yaml(Path(cycle_file))
    cycles = data.get("cycles") if isinstance(data, dict) else None
    counts = dict.fromkeys(_CALIBRATION_INPUT, 0)
    for c in cycles or []:
        if not isinstance(c, dict) or c.get("reconstructed_post_hoc") is True:
            continue
        cal = c.get("calibration") if isinstance(c.get("calibration"), dict) else {}
        for name, (klass, field) in _CALIBRATION_INPUT.items():
            if (klass is None or c.get("cycle_class") == klass) and cal.get(field) is not None:
                counts[name] += 1
    return counts


def calibration_due_findings(canvas_dir):
    """WARN-tier: a threshold whose calibration became possible and did not happen, and a
    threshold whose own file says why it is uncalibrated with a reason the record contradicts.

    v0.216.0, from the register row adaptive-thresholds-calibration-loop-cannot-close
    (2026-09-01, corrected the same day). The framework ships the FIELDS (`based_on_n`,
    `minimum_n`) and five consumers of thresholds.yml, and nothing computed the step between:
    `_meta.calibration_status` on the dogfood canvas blamed a cycle count of 17 against a
    minimum of 10 for three months. Two findings, both ratchets in the shape check_fail_open
    uses: (1) the eligible input count has reached `minimum_n` while `based_on_n` is still 0;
    (2) `based_on_n` is 0, the count is BELOW the minimum, and the count is also below the
    total cycle count, so the honest reason is "no eligible cycles carry the input", not
    "too few cycles". Never calibrates anything: the output is a prompt with the numbers in
    it, and calibrating a product threshold on meta cycles is a category error.

    0.319.0: a third finding, one line for a threshold that was retired and is still in the
    file (`_RETIRED_THRESHOLDS`). It does not depend on the cycle ledger, so it is reported
    before the ledger is looked for.

    0.320.0: `bakeoff_delta` joins the retired thresholds. It was the last threshold calibrated
    from `ice_accuracy`, so a canvas carrying it gets the retired line and never "calibration
    is due" or "uncalibrated because" for it.

    Since dogfood 2026-10-10, finding (2) is printed only when `_meta.calibration_status`
    blames the cycle count (`_note_blames_count`); otherwise the standing state is one COVERAGE
    line from calibration_coverage, because a WARN that no edit can clear was repeating on
    every push after its note had been corrected.
    """
    canvas = Path(canvas_dir)
    thresholds = _load_yaml(canvas / "thresholds.yml")
    table = thresholds.get("thresholds") if isinstance(thresholds, dict) else None
    retired = [f"thresholds.yml#{name}: {_RETIRED_THRESHOLDS[name]}"
               for name in (table if isinstance(table, dict) else {})
               if name in _RETIRED_THRESHOLDS]
    cycle_file = canvas / "cycle-history.yml"
    if not cycle_file.exists():
        return retired
    if not isinstance(table, dict):
        # 0.310.0. A thresholds.yml that EXISTS without a `thresholds` table used to
        # return [] here, the same as a project with nothing to calibrate. On the
        # dogfood canvas a range edit deleted the key (2026-09-15) and this ratchet,
        # built so the calibration step "cannot be skipped silently", went silent for
        # 17 days while validate_canvas passed. No file at all is still silent: that
        # is a project that has not set thresholds, not a broken one.
        if (canvas / "thresholds.yml").exists():
            return [(
                "thresholds.yml has no `thresholds` table, so no threshold can be checked "
                "for calibration and every reader falls back to its default. A deleted or "
                "mis-indented `thresholds:` key reads exactly like this"
            )]
        return []
    out = retired
    note = _calibration_note(thresholds)
    for row in _calibration_rows(table, cycle_file):
        name, have, total, minimum, scope, field = row[1:]
        if row[0] == "due":
            out.append(f"thresholds.yml#{name}: calibration is due — {have} {scope} carry "
                       f"`calibration.{field}` against minimum_n {minimum}, and based_on_n is "
                       f"still 0. Run the framework-health calibration step; the value is not "
                       f"computed here")
        elif _note_blames_count(note, scope, field):
            out.append(f"thresholds.yml#{name}: uncalibrated because {have} of {total} cycles "
                       f"are {scope} carrying `calibration.{field}` (minimum_n {minimum}), not "
                       f"because the cycle count is low; the `_meta.calibration_status` note "
                       f"blames the count and is stale: rewrite it to name the cycle class")
    return out


#: Words in `_meta.calibration_status` that put the reason on the number of cycles.
_BLAMES_COUNT = re.compile(
    r"minimum_n|minimum n\b|below (the )?minimum|(too )?few(er)? cycles|not enough cycles|"
    r"insufficient cycles|cycle count", re.IGNORECASE)


def _calibration_note(thresholds) -> str:
    meta = thresholds.get("_meta") if isinstance(thresholds, dict) else None
    note = meta.get("calibration_status") if isinstance(meta, dict) else None
    return note if isinstance(note, str) else ""


def _note_blames_count(note: str, scope: str, field: str) -> bool:
    """True when the note puts the reason on the cycle count and names neither the cycle class
    nor the calibration field: the note the "uncalibrated because" WARN calls stale.

    Dogfood 2026-10-10: the WARN used to print from the counts alone, so a note
    corrected on 2026-09-15 to the very reason the WARN gives was still called stale on every
    push, and the act that ends the state (product-leaf cycles recorded with an estimate and an
    actual) is not one an edit can supply. A note that names the class or the field is the
    corrected note; no note at all blames nothing.
    """
    if not note or not _BLAMES_COUNT.search(note):
        return False
    flat = re.sub(r"[-_]", " ", note.lower())
    klass = re.sub(r"[-_]", " ", scope.lower())
    klass = klass[: -len(" cycles")] if klass.endswith(" cycles") else ""  # "cycles": no class
    names_class = bool(klass) and klass in flat
    return not names_class and field.lower() not in note.lower()


def _calibration_rows(table: dict, cycle_file: Path) -> list[tuple]:
    """("due" | "uncalibrated", name, have, total, minimum_n, scope, field) for every threshold
    calibrated from cycle data whose based_on_n is still 0: due when the eligible count has
    reached minimum_n, uncalibrated when it has not but the total cycle count has."""
    counts = calibration_input_counts(cycle_file)
    total = len(_load_yaml(cycle_file).get("cycles") or [])
    rows = []
    for name, entry in table.items():
        if not isinstance(entry, dict) or name not in _CALIBRATION_INPUT:
            continue
        based_on, minimum = entry.get("based_on_n"), entry.get("minimum_n")
        if not isinstance(minimum, int) or based_on not in (0, None):
            continue
        klass, field = _CALIBRATION_INPUT[name]
        scope = f"{klass} cycles" if klass else "cycles"
        if counts[name] >= minimum:
            rows.append(("due", name, counts[name], total, minimum, scope, field))
        elif total >= minimum:
            rows.append(("uncalibrated", name, counts[name], total, minimum, scope, field))
    return rows


def calibration_coverage(canvas_dir):
    """COVERAGE-tier: one line for every threshold uncalibrated for want of eligible cycles,
    when the `_meta.calibration_status` note does not blame the cycle count (that case is the
    WARN in calibration_due_findings). None when there is nothing to say.

    A standing state, not a defect: what ends it is cycles of the named class recorded with the
    input, which no edit to thresholds.yml supplies. Printed as a WARN, it repeated on every
    push after the note was corrected (dogfood 2026-10-10) and taught the reader to scroll past
    the WARN list.
    """
    canvas = Path(canvas_dir)
    cycle_file = canvas / "cycle-history.yml"
    thresholds = _load_yaml(canvas / "thresholds.yml")
    table = thresholds.get("thresholds") if isinstance(thresholds, dict) else None
    if not cycle_file.exists() or not isinstance(table, dict):
        return None
    note = _calibration_note(thresholds)
    parts = [f"{name}: {have} of {total} cycles are {scope} carrying `calibration.{field}` "
             f"(minimum_n {minimum})"
             for state, name, have, total, minimum, scope, field
             in _calibration_rows(table, cycle_file)
             if state == "uncalibrated" and not _note_blames_count(note, scope, field)]
    if not parts:
        return None
    return (f"{len(parts)} threshold(s) uncalibrated, and the cycle count is not why: "
            + "; ".join(parts) + ". Recording such cycles with an estimate before the work and "
            "an actual after it is what ends this; no edit to thresholds.yml does")


def terminal_leaf_without_cycle_findings(canvas_dir):
    """WARN-tier: a solution leaf in a terminal state with no cycle record naming it.

    engine/cycle-learning.md line 7: every leaf that reaches a terminal state generates a
    cycle record. The dogfood canvas (2026-09-01) had three `sol-` leaves at VALIDATED or
    DISCARDED and no cycle for any, which is why `calibration.ice_accuracy` had no input and
    `ice_advance` (a threshold retired in 0.319.0) sat at based_on_n 0 with the precondition
    long met: the loop was never fed.
    Measured before shipping: 22 terminal solutions without a cycle on that canvas, 4 with.
    The finding names the leaf and its status; recording the cycle is the remedy, and a
    reconstructed record with null calibration fields is the honest shape for old ones.
    """
    canvas = Path(canvas_dir)
    opps = _load_yaml(canvas / "opportunities.yml")
    cycles = _load_yaml(canvas / "cycle-history.yml")
    if not isinstance(opps, dict) or not isinstance(cycles, dict):
        return []
    leaves = {str(c.get("leaf_id")) for c in (cycles.get("cycles") or []) if isinstance(c, dict)}
    out = []
    for opp in opps.get("opportunities") or []:
        if not isinstance(opp, dict):
            continue
        for sol in opp.get("solutions") or []:
            if not isinstance(sol, dict):
                continue
            sid, status = str(sol.get("id", "")), str(sol.get("status") or "")
            if _LEAF_ID.match(sid) and _TERMINAL_STATUS.match(status) and sid not in leaves:
                out.append(f"opportunities.yml#{sid}: status `{status}` is terminal and no "
                           f"cycle-history.yml row carries leaf_id {sid}; the calibration loop "
                           f"was not fed (engine/cycle-learning.md: every terminal leaf "
                           f"generates a cycle record)")
    return out


def _could_not_look(exc, *, as_json: bool) -> int:
    """LOUD. "I could not look" must never be reported as "nothing found"."""
    if as_json:
        # session-start reads --json with stderr discarded (0.339.7): until then
        # this branch printed nothing on stdout, and the hook could say only that
        # the check "did not report", not which file stopped it.
        print(json.dumps({"status": "could-not-read", "detail": _short(exc)}))
    print(f"check_cycle_recording: ERROR — {exc}", file=sys.stderr)
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fail when framework releases have accumulated with no meta-dogfood cycle."
    )
    parser.add_argument(
        "--project-dir", "--root", dest="project_dir", default=".",
        help=(
            "project root holding .claude/canvas (default: cwd). `--root` is an alias so "
            "check_empty_input_honesty.py can aim this at an empty tree; without it the "
            "guard reports this script as untestable, and its empty-input behaviour would "
            "go unverified -- which is the anti-pattern #9 shape one level up."
        ),
    )
    parser.add_argument(
        "--release-repo",
        default=None,
        help=(
            "repo whose release history counts (default: --project-dir). Set this when the "
            "cycle ledger and the framework work live in DIFFERENT repos — a dogfood consumer "
            "installs the plugin and records cycles locally while the releases ship upstream."
        ),
    )
    parser.add_argument(
        "--threshold", type=int, default=None,
        help="minor releases before a cycle is owed",
    )
    parser.add_argument(
        "--release-pattern", default=None,
        help=(
            "override the minor-release regex for commit subjects. Giving one also forces "
            "the subject scan in a repository that has version tags."
        ),
    )
    parser.add_argument("--json", action="store_true", help="emit machine-readable output")
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    if not project_dir.is_dir():
        print(f"check_cycle_recording: not a directory: {project_dir}", file=sys.stderr)
        return 2

    release_repo, repo_source = resolve_release_repo(project_dir, args.release_repo)
    if not release_repo.is_dir():
        detail = f"{repo_source} is not a directory: {release_repo}"
        if args.json:
            # A configured path is machine-specific and will be missing on other
            # machines. session-start reads this with stderr discarded, so an
            # error on stderr alone would reach nobody: say it as a status.
            print(json.dumps({"status": "release-repo-missing", "detail": detail}))
        print(f"check_cycle_recording: {detail}", file=sys.stderr)
        return 2

    pattern = MINOR_RELEASE_RE
    if args.release_pattern:
        try:
            pattern = re.compile(args.release_pattern)
        except re.error as exc:
            print(f"check_cycle_recording: bad --release-pattern: {exc}", file=sys.stderr)
            return 2

    threshold, threshold_source = load_threshold(project_dir, args.threshold)

    cycle_file = project_dir / ".claude" / "canvas" / "cycle-history.yml"
    if not cycle_file.is_file():
        # PRECONDITION FAILURE (exit 2), not a pass.
        #
        # A fresh project genuinely may have no ledger, so the first version
        # returned 0 here and called it an honest skip. check_empty_input_honesty.py
        # rejected that, and it is right for a reason worth keeping: exit 0 asserts
        # "I looked and everything is fine", which is false when nothing was looked
        # at. Exit 2 says "I could not assess", which is what actually happened.
        #
        # Safe to do: this script is ADVISORY via session-start, which reads --json
        # and reacts only to named statuses, so the exit code changes no consumer
        # behaviour. It is not a CI gate and cannot redden a fresh project's build.
        msg = (
            f"cannot assess: no {cycle_file.relative_to(project_dir)} under {project_dir}. "
            f"A project that has never recorded a cycle has no baseline to measure an arc "
            f"from. NOTHING WAS ASSESSED — this is not a pass."
        )
        if args.json:
            print(json.dumps({"status": "precondition-failed", "reason": msg}))
        else:
            print(f"check_cycle_recording: ERROR — {msg}", file=sys.stderr)
        return 2

    try:
        newest = newest_cycle_completion(cycle_file)
        found = scan_releases(
            release_repo, newest[0] if newest else None, pattern,
            subjects_forced=bool(args.release_pattern),
        )
    except (RuntimeError, TypeError) as exc:
        return _could_not_look(exc, as_json=args.json)

    since_label = (
        f"{newest[1]} completed {newest[0]}" if newest
        else "the start of history (no completed cycle on record)"
    )
    # Always disclose which repo supplied the releases. Scanning the wrong repo
    # produces a plausible number rather than an error — the roadmap repo mentions
    # 10 upstream versions in its own commit subjects while 29 actually shipped —
    # so the count must never appear without saying where it came from.
    if release_repo != project_dir:
        since_label += f" [releases counted in {release_repo}, from {repo_source}]"
    since_label += _source_label(found, subjects_forced=bool(args.release_pattern))

    return report(
        {
            **found,
            "newest": newest,
            "since_label": since_label,
            "pattern": pattern,
            "threshold": threshold,
            "threshold_source": threshold_source,
        },
        as_json=args.json,
    )


if __name__ == "__main__":
    sys.exit(main())
