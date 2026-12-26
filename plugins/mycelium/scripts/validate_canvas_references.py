"""Advisory findings on what the canvas points at: file#anchor references that resolve, the shape
of the opportunity tree, roots off the north star, and metric values typed by hand.

Part of validate_canvas.py, which imports every name here; callers go through validate_canvas.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from check_opportunity_shape import summarise as _shape_summarise
except ImportError:                        # a partial install keeps the validator whole
    _shape_summarise = None
try:
    from check_key_shape import stem_of as _stem_of
except ImportError:                        # same: without it, a folded key resolves as before
    _stem_of = None
try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install PyYAML")
    sys.exit(2)
import _yaml_load  # the C parser when PyYAML has one (0.339.4)

_ANCHOR = re.compile(r"\b([a-z][a-z0-9-]*\.yml)#([A-Za-z0-9_][A-Za-z0-9_.\-]*)")
_LINE_ANCHOR = re.compile(r"^L\d+$")
_XREF_DIRS = ("canvas", "diamonds", "harness")
_XREF_DEPTH = 14


def _xref_files(canvas_dir):
    """name -> parsed document for every project yml a `file.yml#key` anchor can name."""
    base = Path(canvas_dir).parent
    out = {}
    for sub in _XREF_DIRS:
        for path in sorted((base / sub).glob("*.yml")):
            try:
                out[path.name] = _yaml_load.safe_load(path.read_text()) or {}
            except (yaml.YAMLError, OSError):
                continue
    return out


def _xref_strings(node, out, depth=0):
    if depth > _XREF_DEPTH:
        return
    if isinstance(node, dict):
        for v in node.values():
            _xref_strings(v, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            _xref_strings(v, out, depth + 1)
    elif isinstance(node, str) and "#" in node:
        out.append(node)


#: Fields an entry is addressed by (v0.287.0 adds `leaf_id` and `artifact_class`): archived
#: solutions key their entries by `leaf_id`, the upstream surface registry by `artifact_class`.
#: v0.328.5 adds `cycle_id`, the identifier cycle-history.yml's schema requires: without it
#: every `cycle-history.yml#cycle-NNN` pointer was reported dangling while its row was there.
_XREF_ID_FIELDS = ("id", "type", "leaf_id", "artifact_class", "cycle_id")


def _entry_named(node: dict, seg: str) -> bool:
    """An entry named `seg` by an id-like field, or a dated note whose `kind` plus `date` spell it
    (v0.287.0): the key-shape guard tells agents to turn `<name>_2026_09_09:` into a notes entry
    with `kind` and `date`, and every pointer to the old key then dangled."""
    if any(str(node.get(f)) == seg for f in _XREF_ID_FIELDS):
        return True
    kind = node.get("kind")
    if kind is None:
        return False
    date = str(node.get("date") or "").replace("-", "_")
    if seg in ((str(kind), f"{kind}_{date}") if date else (str(kind),)):
        return True
    # v0.333.0: the OLD key spelled any way the canvas wrote it. The fold names `kind` with
    # check_key_shape.stem_of, which casefolds and drops a date wherever it sits, so
    # `disclosure_posture_RULED_2026_09_13` and `CORRECTION_2026_09_04_THE_VERDICT_...` fold
    # correctly and their pointers still dangled (dogfood 2026-11-06: 25 respelled by hand).
    # The date in the segment must equal the note's, so a same-named note of another day
    # does not answer for it.
    m = _SEG_DATE.search(seg)
    if _stem_of is None or not (date and m and m.group(0).replace("-", "_") == date):
        return False
    return _stem_of(seg) == str(kind)


_SEG_DATE = re.compile(r"\d{4}[-_]\d{2}[-_]\d{2}")


def _moved_here(node, segs, i, depth=0) -> bool:
    """An entry a restructure moved keeps its old address (v0.287.0): `moved_from` holds the path
    it had, `former_key` the key. 9 of the 13 pointers left dangling on the dogfood canvas on
    2026-09-29 named entries moved into a list this way; the entries were there all along."""
    if depth > _XREF_DEPTH:
        return False
    if isinstance(node, dict):
        mf = str(node.get("moved_from") or "")
        rest = ".".join(segs[i:])
        if mf and (mf == rest or mf.endswith("." + rest)
                   or any(mf == ".".join(segs[j:]) for j in range(i + 1))):
            return True
        if i == len(segs) - 1 and str(node.get("former_key") or "") == segs[i]:
            return True
        return any(_moved_here(v, segs, i, depth + 1) for v in node.values())
    if isinstance(node, list):
        return any(_moved_here(v, segs, i, depth + 1) for v in node)
    return False


def _xref_matches(node, seg, depth=0):
    """Every subtree named `seg`: a mapping key, or an entry named by an id-like field."""
    hits = []
    if depth > _XREF_DEPTH:
        return hits
    if isinstance(node, dict):
        if _entry_named(node, seg):
            hits.append(node)
        for k, v in node.items():
            if k == seg:
                hits.append(v)
            hits.extend(_xref_matches(v, seg, depth + 1))
    elif isinstance(node, list):
        for v in node:
            hits.extend(_xref_matches(v, seg, depth + 1))
    return hits


def _xref_resolves(doc, path):
    segs = [s for s in path.strip(".").split(".") if s]
    nodes = [doc]
    for i, seg in enumerate(segs):
        hits = [hit for n in nodes for hit in _xref_matches(n, seg)]
        if not hits:
            # From the file's root: an entry moved into a sibling list (`kill_criterion.x` into
            # `definition_of_done.log`) is not under the node the path failed at.
            return _moved_here(doc, segs, i)
        nodes = hits
    return True


def _plugin_engine_doc(name: str):
    """The plugin's own engine/<name>, for a pointer at a framework file that shares its name with
    a project file (v0.287.0): `surface-registry.yml#channel-evidence` means the plugin's
    registry, and was checked only against the project's harness file of the same name."""
    path = Path(__file__).resolve().parents[1] / "engine" / name
    try:
        return _yaml_load.safe_load(path.read_text()) or {} if path.is_file() else None
    except (yaml.YAMLError, OSError):
        return None  # SPEAKS: the pointer is then reported as dangling, exactly as before


def cross_reference_findings(canvas_dir):
    """WARN-tier: a `file.yml#key` anchor must name a key, id or type that exists in that file.

    v0.215.0, from two consumer projects on the same day (2026-09-02): a status citing a
    register key that was never written; a summary naming a key renamed a fortnight earlier.
    The summary is what a reader in a hurry consults, so when its pointer dangles it is the
    dangling version that gets acted on. Measured on the dogfood canvas before shipping: 380
    distinct anchors, 25 unresolved, and the largest cluster was anchors written as the short
    form of a key that carries a date in its name (`#finding_9` for
    `finding_9_fourth_mine_..._2026_08_07`), which is the key-shape defect seen from the
    other end. Segments resolve at any depth, by key, by `id` or by `type`, because that is
    how the canvas writes them (`purpose.yml#community_feedback` names the entries typed so).
    A target file outside canvas/, diamonds/ and harness/ is not checked. Report only.
    """
    files = _xref_files(canvas_dir)
    if not files:
        return []
    seen = {}
    for name, doc in files.items():
        strings = []
        _xref_strings(doc, strings)
        for s in strings:
            for m in _ANCHOR.finditer(s):
                target, anchor = m.group(1), m.group(2)
                if target not in files or _LINE_ANCHOR.match(anchor):
                    continue
                if s[m.end():m.end() + 1] == "[":
                    continue  # `file.yml#releases[].id` names a schema field, not an entry
                seen.setdefault((target, anchor), name)
    out = []
    for (target, anchor), origin in sorted(seen.items()):
        engine = _plugin_engine_doc(target)
        if not _xref_resolves(files[target], anchor) and not (
                engine is not None and _xref_resolves(engine, anchor)):
            out.append(f"{origin}: `{target}#{anchor}` names nothing in {target} "
                       f"(no key, id or type `{anchor.strip('.').split('.')[0]}`"
                       f"{' on that path' if '.' in anchor.strip('.') else ''}); "
                       f"the pointer is what a hurried reader acts on")
    return out


def opportunity_shape_summary(canvas_dir):
    """One line: how many OST entries read as user needs, by root. Never a WARN.

    The report itself is `check_opportunity_shape.py` (v0.215.0, prototyped in the dogfood
    repo 2026-09-02). This is the smallest reader the validator can carry without turning a
    lexical proxy into a gate.
    """
    path = Path(canvas_dir) / "opportunities.yml"
    if not path.exists():
        return ""
    if _shape_summarise is None:
        return ""
    try:
        return _shape_summarise(path)
    except Exception:                      # noqa: BLE001 — a coverage line must never fail the validator
        return ""


_OFF_NORTH_STAR = "off_north_star"


def off_north_star_root_findings(canvas_dir):
    """WARN-tier: a root that declares itself off-outcome must carry a review date and a condition.

    v0.217.0, register row off-north-star-root-licenses-a-parking-lot (2026-09-02). The
    `off_north_star` label on a root is displayed by design (ost-render), and an assumption
    test on the dogfood canvas found it IS read every time the tree renders; the defect is
    what it licenses. 58 of 73 opportunities sat under such a root for months, correctly
    labelled and therefore invisible as a problem, until the founder closed it in one line:
    roots are outcomes. Remedy (2) of the row, keeping the visibility and removing the
    permanence: an off-outcome root carries `review_by` and `review_condition`, and
    check_target_progress reports the date when it passes. A root without both is reported
    here. Report only; the decision about the root is the founder's.
    """
    path = Path(canvas_dir) / "opportunities.yml"
    if not path.exists():
        return []
    try:
        data = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []
    roots = data.get("desired_outcomes") if isinstance(data, dict) else None
    opps = data.get("opportunities") if isinstance(data, dict) else None
    out = []
    for root in roots or []:
        if not isinstance(root, dict) or root.get("north_star_input_ref") != _OFF_NORTH_STAR:
            continue
        rid = str(root.get("id", "?"))
        under = sum(1 for o in (opps or []) if isinstance(o, dict) and o.get("rolls_up_to") == rid)
        missing = [k for k in ("review_by", "review_condition") if not root.get(k)]
        if missing:
            out.append(f"opportunities.yml#{rid}: root is `off_north_star` with {under} "
                       f"opportunit{'y' if under == 1 else 'ies'} under it and no "
                       f"{' or '.join(f'`{k}`' for k in missing)}; a root that serves no outcome "
                       f"needs a date and a condition on which it is resolved or retired, or it "
                       f"is a parking lot with a label")
    return out


_NS_METRIC_ROOTS = ("metric", "input_metrics")


def _hand_typed(node, label, out, depth=0):
    if depth > _XREF_DEPTH:
        return
    if isinstance(node, dict):
        if "source_ref" in node or "manual" in node:
            return
        for k, v in node.items():
            _hand_typed(v, f"{label}.{k}", out, depth + 1)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _hand_typed(v, f"{label}[{i}]", out, depth + 1)
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        out.append((label, node))


def hand_typed_metric_findings(canvas_dir):
    """WARN-tier: a numeric north-star value with no `source_ref` and no stated `manual` reason.

    v0.219.0, register row canvas-field-ships-without-the-computation-that-fills-it (dogfood
    2026-06-07, registered 2026-08-18): a canvas field with a measurable signal can ship with no
    computation behind it, validate, and read "not measured yet" indefinitely; every consumer
    inherits a null it cannot tell from a real zero. `north-star.yml` → Waste prevented named
    its own source in prose ("tracked via cycle-history.yml terminal_state counts") and read 0
    for 17 days after that source moved. The 0.218.0 `source_ref` pointer is the computation
    carrier; this is the ratchet that asks each numeric value to carry one or to say why not
    (`{value: 0, manual: "needs a live API call"}`). Report only.
    """
    path = Path(canvas_dir) / "north-star.yml"
    if not path.exists():
        return []
    try:
        data = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []
    if not isinstance(data, dict):
        return []
    rows = []
    metric = data.get("metric")
    if isinstance(metric, dict) and "current_value" in metric:
        _hand_typed({"current_value": metric["current_value"]}, "metric", rows)
    for i, m in enumerate(data.get("input_metrics") or []):
        if isinstance(m, dict) and "current_value" in m:
            _hand_typed({"current_value": m["current_value"]},
                        f"input_metrics[{m.get('id') or m.get('name') or i}]", rows)
    return [f"north-star.yml#{label} = {value}: hand-typed, no `source_ref` and no `manual` "
            f"reason; a number nothing computes reads as measured and rots unseen"
            for label, value in rows]
