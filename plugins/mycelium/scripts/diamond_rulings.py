"""When each diamond was last assessed, on the machine's clock (v0.250.0).

`next_item.py` proposes /diamond-progress for a diamond "ruled on before the newest evidence". It
compared `progression_ruled_at`, a date the agent TYPES, with file modification times, to the DAY.
Two clocks at day precision fail in ordinary use: evidence landing later on the day of a ruling is
never "since" it, and a typed date ahead of the machine's (a model misjudging today, or a date the
user stated) silences the diamond until the clock catches up. E2E run 19 went a month of pilot
evidence without the delivering diamond being proposed, because its ruling carried a world date the
file clock never reached.

This records, on every write to diamonds/active.yml, the machine time at which a diamond's phase,
`progression_ruled_at` or `progression_history` length changed, and the session that changed it.
`next_item.py` then compares machine time with machine time, to the second, and ignores files the
ruling session itself wrote (the agent that ruled had them in front of it).

State: `.claude/state/diamond-rulings.json`, `{id: {sig, ts, session, evidence_n}}`; `evidence_n`
is how much evidence the project held at that assessment (v0.251.0). A diamond first seen gets
`ts: null`: never ruled, or ruled at an unknown time. next_item then uses the diamond's own fields.
Stdlib plus PyYAML; without PyYAML it records nothing and next_item falls back to the typed date.
"""
from __future__ import annotations

import datetime as _dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _state_dir

try:
    import _yaml_load  # the C parser when PyYAML has one (0.339.4)
    import yaml
except ImportError:  # SPEAKS: next_item falls back to the typed date, which is today's behaviour
    yaml = None

STATE = Path(".claude") / "state" / "diamond-rulings.json"


def signature(d: dict) -> str:
    """What changes when a diamond is assessed: where it is, its ruling date, its history length,
    and since v0.303.0 how many decisions it has recorded. The first field is read positionally by
    `scale_locks._last_good`, so it stays the phase, derived from the decision log when there is
    one (`scale_locks.phase_of`, DL-1368); the two change together."""
    hist = d.get("progression_history")
    decs = d.get("decisions")
    try:
        import scale_locks  # noqa: PLC0415 - optional: a partial install reads the field
        phase = scale_locks.phase_of(d)
    except ImportError:
        phase = str(d.get("phase") or "discover").lower()
    return "|".join((phase, str(d.get("progression_ruled_at") or "")[:10],
                     str(len(hist) if isinstance(hist, list) else 0),
                     str(len(decs) if isinstance(decs, list) else 0)))


def _sources(node, depth: int = 0) -> int:
    """How many evidence sources a canvas node lists, at any depth."""
    if depth > 40:  # noqa: PLR2004 - a canvas is never this deep; guards a pathological file
        return 0
    if isinstance(node, dict):
        n = len(node["evidence_sources"]) if isinstance(node.get("evidence_sources"), list) else 0
        return n + sum(_sources(v, depth + 1) for k, v in node.items() if k != "evidence_sources")
    if isinstance(node, list):
        return sum(_sources(v, depth + 1) for v in node)
    return 0


def evidence_count(root: Path) -> int | None:
    """Evidence in the project: research notes plus evidence sources listed on the canvas
    (v0.251.0). A COUNT, not a date, so it needs no clock. E2E run 21: "N evidence file(s) changed
    since" fired on every canvas edit, the agent's own synthesis included, so the item was always on
    and the human snoozed every diamond in turn, burying the one move go-live needed. An edit that
    adds no source adds no evidence. None when PyYAML is missing (the caller falls back)."""
    if yaml is None:
        return None
    n = sum(1 for f in (root / "research").glob("**/*") if f.is_file())
    for f in (root / ".claude" / "canvas").glob("*.yml"):
        try:
            n += _sources(_yaml_load.safe_load(f.read_text(encoding="utf-8")))
        except (yaml.YAMLError, OSError, UnicodeDecodeError):
            continue  # an unreadable canvas file is the schema check's finding, not this count's
    return n


def load(root: Path) -> dict:
    try:
        data = json.loads((root / STATE).read_text())
    except (OSError, ValueError):
        return {}  # no record yet: every diamond falls back to its typed date
    return data if isinstance(data, dict) else {}


def record(root: Path, session: str, now: str | None = None) -> dict:
    """Update the record from the current diamonds file. Returns the new record."""
    active = root / ".claude" / "diamonds" / "active.yml"
    if yaml is None or not active.exists():
        return {}
    try:
        doc = _yaml_load.safe_load(active.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError):
        return {}  # an unparseable file is the schema check's finding, reported at the same write
    now = now or _dt.datetime.now(tz=_dt.timezone.utc).isoformat()
    old = load(root)
    evidence = evidence_count(root)
    new = {}
    for d in doc.get("active_diamonds") or [] if isinstance(doc, dict) else []:
        if not isinstance(d, dict) or not d.get("id"):
            continue
        did, sig = str(d["id"]), signature(d)
        prev = old.get(did)
        if prev is None:
            # First sight is not an assessment (v0.250.2). A never-ruled diamond has no time; one
            # already ruled has an unknown one. Either way `ts` is None and next_item uses what
            # the diamond says ("never assessed", or the typed date). 0.250.0 set `now` for a
            # never-ruled diamond, which read as "last assessed" and hid it until evidence landed.
            new[did] = {"sig": sig, "ts": None, "session": session, "evidence_n": evidence}
        elif prev.get("sig") != sig:
            new[did] = {"sig": sig, "ts": now, "session": session, "evidence_n": evidence}
        else:
            new[did] = dict(prev)
        # The scale too (v0.266.0): with the phase in `sig`, it is the last good state the scale
        # lock judges a repair against when the diamonds file does not parse and git has none.
        new[did]["scale"] = str(d.get("scale") or "").upper()
        # And its exposures (v0.307.7, control audit P16): the last good state a repair is judged
        # against, so a repair cannot widen a running delivery unseen. JSON-safe: YAML dates.
        # Since v0.307.9 (DL-1371) a delivering diamond always carries the key, `[]` for none,
        # so a record without it is known to predate this and its exposures are unknown.
        if str(d.get("scale") or "").upper() in ("L3", "L4", "L5"):
            new[did]["exposures"] = json.loads(json.dumps(d.get("exposures") or [], default=str))
        else:
            new[did].pop("exposures", None)
    try:
        _state_dir.prepare(root / STATE)
        (root / STATE).write_text(json.dumps(new, indent=1, sort_keys=True))
    except OSError:
        return new  # an unwritable state dir: next_item falls back to the typed date
    return new


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    path = str(ti.get("file_path") or ti.get("path") or "")
    if not path.endswith("diamonds/active.yml"):
        return 0
    root = Path(path).resolve().parent.parent.parent
    record(root, str(data.get("session_id") or ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
