"""The diamond nobody has assessed since evidence landed: which files count as evidence, what woke
a snoozed item, and the move the locks would allow.

Part of next_item.py, which imports every name here; callers go through next_item.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import datetime as _dt
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _git_safe

try:
    import _yaml_load  # the C parser when PyYAML has one (0.339.4)
    import yaml
except ImportError:  # spoken by _fired_proposals: fired proposals are then reported as unread
    yaml = None
try:
    import scale_locks as sl
except ImportError:  # a partial install: no door is proposed, and the ladder item still is
    sl = None
try:
    import diamond_rulings as dr
except ImportError:  # a partial install: _unassessed falls back to the typed ruling date
    dr = None
from next_item_ledger import _CLOSED, SNOOZE_ASKED, _state_closed

_NEXT = {"discover": "define", "define": "develop", "develop": "deliver", "deliver": "complete"}


def _can_move(d: dict, phase: str) -> bool:
    """Whether a diamond has a next move at all: open, not at its last phase, and not an L0 that
    records decisions, which does not move but records `review` (DL-1368 S2, v0.305.0)."""
    if phase in _CLOSED or phase not in _NEXT or _state_closed(d):
        return False
    return not (sl is not None and str(d.get("scale", "")).upper() == "L0" and sl.decisions_of(d))


_EVIDENCE = (".claude/canvas/*.yml", "research/**/*")


def _evidence_files(root: Path) -> list[Path]:
    return [f for pat in _EVIDENCE for f in root.glob(pat) if f.is_file()]


def _newest_evidence(root: Path) -> str:
    """The newest date any canvas file or research note was written (YYYY-MM-DD), or ''."""
    stamps = [f.stat().st_mtime for f in _evidence_files(root)]
    return (_dt.datetime.fromtimestamp(max(stamps), tz=_dt.timezone.utc).date().isoformat()
            if stamps else "")


def _last_writer(root: Path) -> dict[str, str]:
    """file path -> the session that last wrote it, from hooks/change-log.sh's record."""
    out: dict[str, str] = {}
    try:
        lines = (root / ".claude" / "state" / "change-log.jsonl").read_text().splitlines()
    except OSError:
        return out  # no record: every file counts as evidence, the conservative reading
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("file_path"):
            out[str(Path(e["file_path"]).resolve())] = str(e.get("session_id") or "")
    return out


def _landed_since(root: Path, ts: str, session: str) -> int:
    """Evidence files written after machine time `ts`, not counting what the ruling session wrote
    itself (the agent that ruled had those in front of it). v0.250.0."""
    try:
        cut = _dt.datetime.fromisoformat(ts).timestamp()
    except ValueError:
        return 0
    writer = _last_writer(root)
    return sum(1 for f in _evidence_files(root)
               if f.stat().st_mtime > cut and writer.get(str(f.resolve())) != session)


def _product_files(root: Path) -> list[Path]:
    """What the product is made of: every file git sees outside `.claude/` and the evidence
    folders, committed or not. Outside a git repo there is nothing to read, so nothing wakes."""
    _git_safe.harden(root)
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root,
                             capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return []  # SPEAKS: no wake is the old behaviour, the snooze holds as ruled
    if out.returncode != 0:
        return []
    evidence = {f.resolve() for f in _evidence_files(root)}
    names = [n for n in out.stdout.split("\0") if n and not n.startswith((".claude/", ".git/"))]
    return [f for f in (root / n for n in names) if f.is_file() and f.resolve() not in evidence]


#: A snooze "until asked" on a way into the ladder, or on the ladder itself, ends when the product
#: changes after it (v0.285.0). E2E relay L3-open and service run 10 on 0.283.0: the product was
#: being built outside the ladder, the founder snoozed the door "until asked", and Mycelium said
#: nothing for the rest of the run while the work went on.
WAKES_ON_WORK = ("door-", "unassessed", "target-l2:")


def _woken(root: Path, st: dict) -> dict[str, int]:
    """Items snoozed until asked whose product files changed after the ruling, not counting what
    the ruling session wrote itself: id -> how many files."""
    out: dict[str, int] = {}
    files: list[Path] | None = None
    for aid, x in st.items():
        if (x.get("snoozed_until") != SNOOZE_ASKED or not x.get("snooze_ts")
                or not str(aid).startswith(WAKES_ON_WORK)):
            continue
        try:
            cut = _dt.datetime.fromisoformat(str(x["snooze_ts"])).timestamp()
        except ValueError:
            continue
        files = _product_files(root) if files is None else files
        writer = _last_writer(root)
        n = sum(1 for f in files if f.stat().st_mtime > cut
                and writer.get(str(f.resolve())) != str(x.get("snooze_session") or ""))
        if n:
            out[str(aid)] = n
    return out


def _unassessed(root: Path, today: str) -> list[dict]:
    """Open diamonds whose phase nobody has assessed: never ruled on, or ruled on before the newest
    evidence landed (v0.249.0). E2E run 18, the first happy-path run built to test Mycelium's own
    behaviour: four diamonds sat in discover for three sessions with no ruling while research notes
    arrived every session, and nothing in Mycelium proposed the step that moves them. Only a FIRED
    closing path was ever proposed, so a diamond moved only if the driver remembered to move it.
    Delivering diamonds (L3 and up) come first: they carry the path to a release."""
    p = root / ".claude" / "diamonds" / "active.yml"
    if yaml is None or not p.exists():
        return []
    try:
        doc = _yaml_load.safe_load(p.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError):
        return []  # SPEAKS: _fired_proposals reads the same file and reports it unreadable
    newest = _newest_evidence(root)
    rulings = dr.load(root) if dr else {}
    state = _lock_state(root)
    evidence = dr.evidence_count(root) if dr else None
    out = []
    for d in doc.get("active_diamonds") or []:
        if not isinstance(d, dict) or not d.get("id"):
            continue
        phase = _where(d)
        if not _can_move(d, phase):
            continue
        ruled = str(d.get("progression_ruled_at") or "")[:10]
        rec = rulings.get(str(d["id"])) or {}
        if dr and rec.get("ts") and rec.get("sig") == dr.signature(d):
            # New EVIDENCE since the recorded assessment (v0.251.0): a count of research notes and
            # canvas evidence sources, so an edit that adds no source does not re-propose the
            # diamond. Records written before 0.251.0 carry no count and use file times (0.250.0).
            if evidence is not None and isinstance(rec.get("evidence_n"), int):
                n = evidence - rec["evidence_n"]
                what = "new evidence entr" + ("y" if n == 1 else "ies")
            else:
                n = _landed_since(root, rec["ts"], str(rec.get("session") or ""))
                what = "evidence file(s) changed"
            if n <= 0:
                continue
            ruled = ruled or rec["ts"][:10]
            # "Ruled on", not "assessed": the record moves only when a ruling is written to
            # active.yml (/mycelium:diamond-progress). /mycelium:diamond-assess recommends and
            # writes nothing, so "last assessed" contradicted a full assessment the builder had
            # just run (roadmap session 2026-10-05, l5-market).
            why = f"was last ruled on {rec['ts'][:10]}, and {n} {what} since"
        elif ruled and ruled >= newest:
            continue  # typed date, no machine record: ruled on since the newest evidence
        else:
            here = sl.position(d) if sl is not None else phase
            why = (f"has no ruling yet (it stands at: {here})" if not ruled
                   else f"was last ruled on {ruled}, and evidence has landed since")
        scale = str(d.get("scale") or "").upper()
        text, hint, waits = _move_text(state, d, phase, why)
        out.append({"id": f"unassessed:{d['id']}", "diamond": d["id"],
                    "since": ruled or str(d.get("created") or today)[:10],
                    # A move that can happen now leads one that waits on the world (v0.276.0).
                    "rank": (0 if scale in ("L3", "L4", "L5") else 1, bool(waits), ruled or ""),
                    "text": text, "hint": hint,
                    "command": f"/mycelium:diamond-progress {d['id']}",
                    "assessed_at": rec.get("ts") if rec.get("sig") == (
                        dr.signature(d) if dr else None) else None})
    return sorted(out, key=lambda r: r["rank"])


def _lock_state(root: Path):
    try:
        return sl.State(str(root)) if sl else None
    except Exception:  # noqa: BLE001  SPEAKS: _door_item reads the same locks and reports them
        return None


def _move_text(state, d: dict, phase: str, why: str) -> tuple[str, str, bool]:
    """A ladder row's text, the hint that follows the list, and whether the move waits."""
    scale = str(d.get("scale") or "").upper()
    waits = _waits_on(state, d, f"{phase}->{_NEXT[phase]}")
    nxt = (sl.decided_by(f"{phase}->{_NEXT[phase]}") if sl is not None
           else f"{phase} -> {_NEXT[phase]}")
    text = f"{d['id']} ({scale}) {why}. Its next decision is {nxt}."
    if waits:
        # Only the move waits (v0.276.1): E2E rung L4-open on 0.276.0 read "It waits on" as the
        # whole L3 waiting, snoozed it, and left a scorable test unscored for four sessions.
        text += f" That move waits on {waits}; scoring its test and its verdict do not."
    # The bar is drafted, not asked for (v0.276.0). E2E rung L4-define on 0.275.0: the L4 was
    # opened with no bar, its first assessment could only say needs-evidence, and two sessions
    # went on asking the founder to write a definition of done and a stance she had decided.
    hint = ("" if waits or scale not in ("L3", "L4", "L5") or d.get("definition_of_done")
            else f" {d['id']} has no bar yet: draft its `definition_of_done` (on an L4, its "
                 "`purpose_stance` too) from what the user has already decided, and put the "
                 "draft to them to confirm; do not ask them to write it.")
    return text, hint, bool(waits)


def _waits_on(state, d: dict, transition: str) -> str:
    """What a move waits on that no assessment can produce, or "" (v0.276.0). An L3 in Deliver
    cannot complete until its learning delivery has ended, and the pilot ending is the world's
    doing, not a ruling's. E2E rungs L4-define and L4-develop on 0.275.0: the L3's pilot notes
    arrived every session, so the L3 led the ladder, and the L4 whose next move was desk work sat
    under "Also waiting" until the budget ran out (1 of 3 reached develop). Founder, 2026-09-27:
    propose a move once what it needs is on record."""
    if state is None or str(d.get("scale") or "").upper() != "L3":
        return ""
    if transition == "deliver->complete":
        return "its learning delivery ending" if state.learning_delivery_end_missing(d) else ""
    return ""


def _where(d: dict) -> str:
    """Where a diamond is (v0.305.0, stage 5b): read from its decision log by scale_locks.phase_of.
    Only a partial install with no scale_locks falls back to the recorded label."""
    if sl is not None:
        return sl.phase_of(d)
    return str(d.get("phase") or "discover").lower()
