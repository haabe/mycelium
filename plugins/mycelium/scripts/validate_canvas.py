#!/usr/bin/env python3
"""
Mycelium canvas schema validator.

╔════════════════════════════════════════════════════════════════════╗
║ THIS SCRIPT IS CI-ONLY. IT IS NOT A RUNTIME HOOK.                  ║
║                                                                    ║
║ It requires PyYAML, jsonschema, and referencing — none of which    ║
║ are stdlib. Runtime hooks (.claude/hooks/*.sh) MUST NOT call this  ║
║ script. They use Python stdlib only.                               ║
║                                                                    ║
║ This script runs in:                                               ║
║   - .github/workflows/validate.yml (after pip install)             ║
║   - Local development (after `pip install -r requirements-ci.txt`) ║
║                                                                    ║
║ See .claude/state/README.md for the dependency philosophy:         ║
║   Runtime hooks: Python stdlib only, zero setup                    ║
║   CI validation: pip install full dependencies                     ║
╚════════════════════════════════════════════════════════════════════╝

ONE OPTIONAL RUNTIME CALLER (v0.250.0): hooks/canvas-schema-check.sh runs
scripts/canvas_write_check.py, which imports this module WHEN its dependencies
are installed and otherwise says once per session that it could not run. It
never requires them, so the zero-setup rule above still holds.

Validates each .claude/canvas/*.yml file against its corresponding schema in
$CLAUDE_PLUGIN_ROOT/schemas/canvas/<basename>.schema.json (plugin form; falls back
to .claude/schemas/canvas/ in legacy form). Schemas not present are silently
skipped (canvas can have weaker schemas in early development; tighten over time).

Resolves trace.upstream / trace.downstream target_id references across all
canvas files. Detects DAG cycles in the trace graph using Kahn's algorithm.

Run from CI or via local install:
    pip install -r requirements-ci.txt
    python3 .claude/scripts/validate_canvas.py

Exit codes:
    0 = all canvases pass schema + ID resolution + cycle check
    1 = at least one validation failure (full report on stdout)
    2 = missing CI dependencies (PyYAML, jsonschema, or referencing)
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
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

# Try imports — fail gracefully with clear message
try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install PyYAML")
    sys.exit(2)
import _yaml_load  # the C parser when PyYAML has one (0.339.4)

try:
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT202012
except ImportError:
    print("ERROR: jsonschema not installed. Run: pip install jsonschema referencing")
    sys.exit(2)

# THE PARTS (0.339.9). This file was 2,550 lines. The checks that need no schema and the
# advisory findings now live in six modules beside it, moved and not rewritten:
# validate_canvas_io (reading a file), validate_canvas_structure (references, cycles, YAML that
# parses, the roots of the opportunity tree) and four of advisory findings by what they read
# (_evidence, _opportunities, _records, _references). None of them imports this file. This file
# keeps the paths, everything that reads a schema, the run itself, and every name the parts
# define, so `import validate_canvas` and the command line work as before. A name added to a
# part is added to the imports below; tests/python/test_split_modules.py fails otherwise.
# SCHEMA_DIR and COMMON_SCHEMA are read here only, so a test replaces them here.
from validate_canvas_evidence import (  # noqa: F401
    _DATE_BEARING_SCALARS,
    _DATE_IN_TEXT,
    _DATED_LISTS,
    _INSTRUCTION_KEY,
    _RETIRED_KEY,
    _count_provenance,
    _instruction_findings,
    _newest_dated_entry,
    citation_register_findings,
    closed_with_discipline,
    has_pointer,
    provenance_dating_findings,
    purpose_stance_coverage,
    purpose_stance_findings,
    purpose_why_findings,
    source_class_target_findings,
    stale_instruction_list_findings,
    technical_capability_findings,
)
from validate_canvas_io import iso_dates, load_yaml
from validate_canvas_opportunities import (  # noqa: F401
    _ACTED_ON,
    _ACTED_ON_NAMED,
    _REVIEW_TRIGGER_SECTIONS,
    _SCENARIO_COVERAGE_NAMED,
    _SOURCE_WALK_DEPTH,
    _TRIGGER_SHOWN,
    LONG_SOURCE_CHARS,
    MINT_RULES_SINCE,
    SOURCE_CANVASES,
    _captured_on,
    _gap_recorded,
    _long_text,
    _scenario_link_inputs,
    _unscanned_in,
    _unscenarioed,
    acted_on_counts,
    acted_on_coverage,
    affects_entries_findings,
    opportunity_mover_findings,
    review_trigger_coverage,
    scenario_gap_coverage,
    scenario_link_findings,
    sub_opportunity_findings,
    unscanned_source_findings,
)
from validate_canvas_records import (  # noqa: F401
    _CONF_IN_PROSE,
    _CONF_TOLERANCE,
    _ENDED_STATES,
    _IDS_SHOWN,
    _STREAM_SOURCES,
    CLOSED_STATUSES,
    ID_PREFIX_RE,
    LIFECYCLE_REGISTER_GROUPS,
    TASK_STATUS_HOMES,
    _collect_id_prefixes,
    _home_for,
    _is_lifecycle_split,
    _misfile_finding,
    _misfiled_by_status,
    _phase_reader,
    _stream_source,
    calibration_coverage,
    cycle_record_findings,
    dpia_determination_findings,
    id_prefix_section_warnings,
    open_task_criterion_warnings,
    stale_blocker_findings,
    stream_measure_findings,
    task_list_findings,
)
from validate_canvas_references import (  # noqa: F401
    _ANCHOR,
    _LINE_ANCHOR,
    _NS_METRIC_ROOTS,
    _OFF_NORTH_STAR,
    _SEG_DATE,
    _XREF_DEPTH,
    _XREF_DIRS,
    _XREF_ID_FIELDS,
    _entry_named,
    _hand_typed,
    _moved_here,
    _plugin_engine_doc,
    _xref_files,
    _xref_matches,
    _xref_resolves,
    _xref_strings,
    cross_reference_findings,
    hand_typed_metric_findings,
    off_north_star_root_findings,
    opportunity_shape_summary,
)
from validate_canvas_structure import (  # noqa: F401
    _duplicate_mapping_keys,
    _ost_declared_roots,
    _ost_opportunity_root_errors,
    detect_cycles,
    duplicate_mapping_keys,
    ost_root_errors,
    resolve_trace_references,
    validate_all_yaml_parses,
)

# Path resolution — supports plugin form AND legacy form.
#
# Plugin form (post-v0.20.0): script is at $CLAUDE_PLUGIN_ROOT/scripts/X.py.
#   - Schema lives at $CLAUDE_PLUGIN_ROOT/schemas/canvas/.
#   - Canvas is project state at $CLAUDE_PROJECT_DIR/.claude/canvas/.
#
# Legacy form (pre-v0.20.0): script is at <repo>/.claude/scripts/X.py.
#   - Schema and canvas both under <repo>/.claude/.
#
# Env vars take precedence; fall back to relative-to-script auto-detect.

def _resolve_paths():
    """Return (CANVAS_DIR, SCHEMA_DIR) honoring env vars + auto-detect."""
    here = Path(__file__).resolve()
    plugin_root_candidate = here.parent.parent  # plugins/mycelium/
    legacy_repo_candidate = here.parent.parent.parent  # repo root in legacy

    plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if plugin_root:
        schema_dir = Path(plugin_root) / "schemas" / "canvas"
    elif (plugin_root_candidate / "schemas" / "canvas").exists():
        schema_dir = plugin_root_candidate / "schemas" / "canvas"
    else:
        schema_dir = legacy_repo_candidate / ".claude" / "schemas" / "canvas"

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    if project_dir:
        canvas_dir = Path(project_dir) / ".claude" / "canvas"
    else:
        cwd_canvas = Path.cwd() / ".claude" / "canvas"
        legacy_canvas = legacy_repo_candidate / ".claude" / "canvas"
        canvas_dir = cwd_canvas if cwd_canvas.exists() else legacy_canvas

    return canvas_dir, schema_dir


CANVAS_DIR, SCHEMA_DIR = _resolve_paths()
COMMON_SCHEMA = SCHEMA_DIR / "_common.schema.json"


def load_schema(path: Path):
    """Load a JSON Schema file."""
    with open(path) as f:
        return json.load(f)


def build_registry():
    """Build a referencing.Registry that resolves $ref to _common.schema.json."""
    if not COMMON_SCHEMA.exists():
        return Registry()

    common = load_schema(COMMON_SCHEMA)
    common_resource = Resource.from_contents(common, default_specification=DRAFT202012)
    # Register under the $id, a relative URL, AND the diamonds-relative URI:
    # schemas/diamonds/*.schema.json carry $id .../schemas/diamonds/<name>, so
    # their relative "_common.schema.json" refs resolve against that base
    # (RFC 3986) — without the third registration those refs are Unresolvable.
    common_id = common.get("$id", "_common.schema.json")
    diamonds_relative = common_id.replace("/canvas/", "/diamonds/")
    return (
        Registry()
        .with_resource(uri=common_id, resource=common_resource)
        .with_resource(uri="_common.schema.json", resource=common_resource)
        .with_resource(uri=diamonds_relative, resource=common_resource)
    )


def validate_canvas_against_schema(canvas_path: Path, registry: Registry):
    """
    Validate one canvas file against its schema (if present).
    Returns list of error strings (empty if pass).
    """
    schema_path = SCHEMA_DIR / f"{canvas_path.stem}.schema.json"

    if not schema_path.exists():
        # No schema for this canvas yet — silently pass (early-development tolerance)
        return []

    try:
        canvas_data = load_yaml(canvas_path)
    except (yaml.YAMLError, OSError) as exc:
        return [f"YAML parse error in {canvas_path.name}: {exc}"]

    if canvas_data is None:
        # Empty file — allowed
        return []

    try:
        schema = load_schema(schema_path)
    except (json.JSONDecodeError, OSError) as exc:
        return [f"Schema parse error in {schema_path.name}: {exc}"]

    validator = Draft202012Validator(schema, registry=registry)
    errors = []
    for error in sorted(validator.iter_errors(canvas_data), key=lambda e: e.path):
        path = ".".join(str(p) for p in error.absolute_path) or "(root)"
        errors.append(f"{canvas_path.name} :: {path} :: {error.message}")

    return errors


def _collect_derived_from_edges(node: dict, path_prefix: str, ctx: dict) -> None:
    """Treat `derived_from` as a trace edge. Prose values are skipped on purpose.

    `derived_from` is also written as a sentence — tcr-006 carries "principle 3 + observed
    dogfood requirement (not yet in invariants ...)" — and turning that into a dangling
    reference error would train people to stop writing the field at all.
    """
    derived = node.get("derived_from")
    if derived is None:
        return
    source = node.get("id") or path_prefix
    candidates = derived if isinstance(derived, list) else [derived]
    for candidate in candidates:
        if isinstance(candidate, str) and ID_PREFIX_RE.match(candidate.strip()):
            ctx["graph"][source].add(candidate.strip())


def _inside_closes_on(path_prefix: str) -> bool:
    """True under a diamond's `closes_on` block, which derive_closing_path.py writes and in which
    every id points at one defined elsewhere (v0.325.3). The v0.318.1 exemption above covers a
    pointer whose ref ends in its id, the shape of a task input; an assumption input points at its
    solution (`{id: a-006a-2, ref: "opportunities.yml#opp-006.sol-006a"}`), so two diamonds whose
    paths share an assumption failed validation with the script's own output (dogfood 2026-10-15,
    seven "duplicate id"s after one diamond was linked to its outcome). Outside the block, such a
    pointer still counts."""
    return any(seg.split("[", 1)[0] == "closes_on" for seg in path_prefix.split("."))


def _walk_canvas(node, path_prefix, ctx):  # noqa: C901
    """Recursive descent over a canvas tree; collects ids, trace edges, file_ids.

    `ctx` is a dict with keys: stem, graph, all_ids, file_ids. Bundling state
    avoids loop-variable closure issues (B023) and keeps the signature clean.
    Complexity is intrinsic — node shapes are dict/list and trace blocks have
    upstream/target_id structure that has to be unpacked.
    """
    if isinstance(node, dict):
        node_id = node.get("id")
        # v0.318.1: `{id: ht-130, ref: "human-tasks.yml#ht-130"}` POINTS at an id defined in another
        # file (derive_closing_path writes closes_on.inputs that way); it defines nothing here.
        # Counting it made one task feeding two diamonds a "duplicate id" in active.yml.
        ref = node.get("ref")
        if isinstance(ref, str) and "#" in ref and ref.rsplit("#", 1)[1] == node_id:
            node_id = None
        if node_id and isinstance(node_id, str) and not _inside_closes_on(path_prefix):
            ctx["all_ids"].add(f"{ctx['stem']}#{node_id}")
            ctx["file_ids"].append(node_id)

        trace_block = node.get("trace")
        if isinstance(trace_block, dict):
            upstream = trace_block.get("upstream") or []
            if isinstance(upstream, list):
                for edge in upstream:
                    if isinstance(edge, dict) and "target_id" in edge:
                        target = edge["target_id"]
                        source = node.get("id") or path_prefix
                        ctx["graph"][source].add(target)

        # `derived_from` IS A TRACE EDGE, and wiring the used name beats migrating to the
        # unused one. Measured 2026-08-31 on the dogfood canvas: `trace:` blocks appear ZERO
        # times across every canvas file, while `derived_from` appears 12 times — so the
        # canonical shape has never once been written, and the dangling-reference machinery
        # below has never had an edge to check. Agents reached for `derived_from` naturally;
        # nobody reached for `trace`. Treating it as an alias makes 12 real links checkable
        # today rather than after a migration to a shape with no adoption.
        #
        # ONLY ID-SHAPED VALUES BECOME EDGES. `derived_from` is also written as prose — e.g.
        # tcr-006 carries "principle 3 + observed dogfood requirement (not yet in invariants
        # ...)" — and turning a sentence into a dangling-reference error would train people
        # to stop writing the field. Prose is skipped, silently and on purpose.
        _collect_derived_from_edges(node, path_prefix, ctx)

        for k, v in node.items():
            if k != "trace":
                child_prefix = f"{path_prefix}.{k}" if path_prefix else k
                _walk_canvas(v, child_prefix, ctx)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            _walk_canvas(item, f"{path_prefix}[{i}]", ctx)


def collect_trace_graph(canvas_dir: Path | None = None):
    """Walk all canvas files; build trace graph + per-file id sets.

    Returns (graph, all_ids, errors). Errors include per-file ID uniqueness
    violations (corrections.md 2026-05-04 — G-V12 coverage proof in
    test_validate_canvas.py).

    Accepts optional canvas_dir (defaults to module-level CANVAS_DIR for
    backward compat with existing pytest fixtures).
    """
    if canvas_dir is None:
        canvas_dir = CANVAS_DIR

    graph = defaultdict(set)
    all_ids = set()
    errors = []

    if not canvas_dir.exists():
        return graph, all_ids, errors

    for canvas_path in sorted(canvas_dir.glob("*.yml")):
        try:
            data = load_yaml(canvas_path)
        except (yaml.YAMLError, OSError) as exc:
            # Best-effort: schema validator already reports bad YAML separately.
            print(
                f"  warn: skipping {canvas_path.name} during trace walk: {exc}",
                file=sys.stderr,
            )
            continue
        if data is None or not isinstance(data, dict):
            continue

        stem = canvas_path.stem
        all_ids.add(stem)

        # Per-file ID list — set would silently dedupe and miss collisions.
        file_ids: list[str] = []
        ctx = {"stem": stem, "graph": graph, "all_ids": all_ids, "file_ids": file_ids}
        _walk_canvas(data, stem, ctx)

        # Per-file ID uniqueness check.
        errors.extend(_duplicate_id_errors(canvas_path.name, file_ids))

    return graph, all_ids, errors


def _duplicate_id_errors(name: str, file_ids: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    for nid in file_ids:
        seen[nid] = seen.get(nid, 0) + 1
    return [
        f"{name} :: duplicate id '{dup}' "
        f"(appears {seen[dup]}x within file — ids must be unique per canvas)"
        for dup in sorted(nid for nid, count in seen.items() if count > 1)
    ]


def duplicate_ids_in_file(canvas_path: Path) -> list[str]:
    """The duplicate-id errors of ONE canvas file, as collect_trace_graph reports them.

    For canvas_write_check.py, which runs on the file just written (v0.339.10). Until then the
    check at the write reported schema errors and duplicate keys and not two entries with one
    id, which only the full run found: on the dogfood project a duplicate id sat in the working
    tree for days (2026-05-15), and a blind reader wrote one on 2026-12-27 and was told nothing.
    A file that cannot be read or parsed gives [] here; the schema check names that.
    """
    try:
        data = load_yaml(canvas_path)
    except (yaml.YAMLError, OSError):
        return []  # SPEAKS: validate_canvas_against_schema reports the unreadable file
    if not isinstance(data, dict):
        return []
    file_ids: list[str] = []
    ctx = {"stem": canvas_path.stem, "graph": defaultdict(set), "all_ids": set(),
           "file_ids": file_ids}
    _walk_canvas(data, canvas_path.stem, ctx)
    return _duplicate_id_errors(canvas_path.name, file_ids)


def validate_diamonds(canvas_dir: Path, registry: Registry) -> list[str]:
    """Fail-loud parse + schema check for the diamonds state directory.

    Coverage gap closed 2026-06-12: the dogfood repo's diamonds/active.yml sat
    committed-unparseable for >=3 days (unescaped interior double-quotes in a
    notes: scalar) with zero detection — diamonds/ was outside this script's
    canvas glob, active.yml had no schema, and every hook reading it degrades
    to defaults on parse failure (roadmap corrections.md 2026-06-12). This
    function gives the framework's most-read state file the same fail-loud
    parse guarantee as canvas files, plus schema validation for active.yml
    (schemas/diamonds/active.schema.json — pins scale/phase enums, confidence
    range, and the v0.43.0 definition_of_done shape).
    """
    diamonds_dir = canvas_dir.parent / "diamonds"
    if not diamonds_dir.is_dir():
        return []

    errors = []
    for path in sorted(diamonds_dir.glob("*.yml")):
        try:
            with open(path) as f:
                data = iso_dates(_yaml_load.safe_load(f))
        except yaml.YAMLError as exc:
            msg = str(exc).strip()
            errors.append(f"YAML parse error in diamonds/{path.name}: {msg}")
            continue
        except OSError as exc:
            errors.append(f"Cannot read diamonds/{path.name}: {exc}")
            continue

        schema_path = SCHEMA_DIR.parent / "diamonds" / f"{path.stem}.schema.json"
        if data is None or not schema_path.exists():
            continue
        try:
            schema = load_schema(schema_path)
        except (json.JSONDecodeError, OSError) as exc:
            errors.append(f"Schema parse error in diamonds/{schema_path.name}: {exc}")
            continue
        validator = Draft202012Validator(schema, registry=registry)
        for error in sorted(validator.iter_errors(data), key=lambda e: e.path):
            epath = ".".join(str(p) for p in error.absolute_path) or "(root)"
            errors.append(f"diamonds/{path.name} :: {epath} :: {error.message}")
    return errors


def enum_consistency_errors(canvas_dir: Path) -> list[str]:  # noqa: C901
    # C901 (12 > 10) accepted, not deferred. This is ONE concern — the
    # evidence_type/source_class swap detector — whose branch count comes from
    # the polymorphic-field walk it must perform, not from doing several things.
    # It is also the most delicately-scoped function in the file: v0.57.4 shipped
    # it over-reaching (21 false positives on a real canvas) and v0.57.5 narrowed
    # it to a disjoint-set check. Splitting it for a complexity metric would risk
    # re-opening that correction chain for no behavioural gain. Revisit only if a
    # genuine second concern is added, which is the point at which the split is
    # real rather than cosmetic.
    """The evidence_type <-> source_class SWAP detector (disjoint-set check).

    evidence_type is POLYMORPHIC by design (canvas-guidance.yml): the Gilad
    ladder in diamonds + confidence-provenance, gathering-method (interview|
    survey|analytics|...) in `_meta` blocks, signal-type (market_signal|...) in
    market provenance, plus intentional extensions (llm_positioning_mirror,
    dogfood_result, stated-intent). So it is NOT enum-locked globally — doing so
    was the v0.57.4 over-fire (false positives on legitimate polymorphic values
    in real dogfood canvases). What IS always an error is the SWAP: the
    source_class value set is disjoint from every legitimate evidence_type
    vocabulary, so a source_class value in an evidence_type field (or a Gilad
    evidence_type value in a source_class field) is a category error regardless
    of context. Diamonds additionally carry the strict Gilad enum via schema
    $ref (v0.57.3, active.schema.json).

    Surfaced 2026-07-19 (i-productified + roadmap dogfood). Enums read from
    _common (single source).
    """
    if not COMMON_SCHEMA.exists():
        return []
    common = load_schema(COMMON_SCHEMA)
    ev_enum = set(common["$defs"]["evidence_type"]["enum"])
    sc_enum = set(common["$defs"]["source_class"]["enum"])

    files = sorted(canvas_dir.glob("*.yml"))
    diamonds_dir = canvas_dir.parent / "diamonds"
    if diamonds_dir.is_dir():
        files += sorted(diamonds_dir.glob("*.yml"))

    errors: list[str] = []

    def walk(node, where, rel):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "evidence_type" and isinstance(v, str) and v in sc_enum:
                    errors.append(
                        f"{rel} :: {where}.evidence_type :: '{v}' is a source_class "
                        f"value in an evidence_type field — did you mean source_class? "
                        f"(evidence_type is polymorphic, but source_class values are "
                        f"never valid there)")
                elif k == "source_class" and isinstance(v, str) and v in ev_enum:
                    errors.append(
                        f"{rel} :: {where}.source_class :: '{v}' is a Gilad "
                        f"evidence_type value in a source_class field — did you mean "
                        f"evidence_type?")
                walk(v, f"{where}.{k}" if where else k, rel)
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{where}[{i}]", rel)

    for path in files:
        try:
            data = load_yaml(path)
        except (yaml.YAMLError, OSError):
            # Narrowed from `except Exception` (BLE001/S112). YAML parse errors
            # are reported by validate_all_yaml_parses / validate_diamonds;
            # don't double-report here. Naming the two reachable classes means a
            # genuine bug in this walk surfaces instead of being swallowed.
            continue
        rel = path.name if path.parent.name == "canvas" else f"diamonds/{path.name}"
        walk(data, "", rel)

    return errors


def schemaless_canvas_warnings(canvas_dir: Path) -> list[str]:
    """Name every canvas file that has no schema — visibility, not failure.

    Previously schema-less files passed silently (early-development
    tolerance), which read as 'validated' when nothing was checked beyond
    YAML parse. The tolerance stays (warnings don't fail the run); the
    silence goes (gap analysis 2026-06-12, finding: 'unvalidated canvas
    files silently pass').
    """
    return [
        f"{canvas_path.name}: no schema — parse-checked only"
        for canvas_path in sorted(canvas_dir.glob("*.yml"))
        if not (SCHEMA_DIR / f"{canvas_path.stem}.schema.json").exists()
    ]


def canvas_population_state(canvas_dir: Path) -> tuple[str, list[Path], list[Path]]:
    """Classify what a canvas directory actually holds, before validating anything.

    Extracted from main() so the three empty-looking states stay distinguishable
    and separately testable. They mean opposite things and used to share an exit
    code (code review 2026-08-03):

      "fresh"     — no .yml and nothing authored. A `/mycelium:setup` project
                    that has not written its canvas yet. Legitimate: N/A, exit 0,
                    because the shipped pre-push hook gates on the DIRECTORY
                    existing and any non-zero would block the first push.
      "broken"    — no .yml but the directory DOES hold authored files. A rename
                    to `.yaml`, or a layout change that moved the canvas. Not an
                    early project: the glob stopped matching and every validation
                    downstream would report N/A over a canvas nobody checked.
      "populated" — at least one .yml to validate.

    `.gitkeep` and other dotfiles do not count as authored content; treating them
    as content would fail exactly the fresh-project push the N/A state protects.
    """
    canvas_yml = sorted(canvas_dir.glob("*.yml"))
    other_files = [
        f for f in sorted(canvas_dir.iterdir())
        if f.is_file() and not f.name.startswith(".") and f.suffix != ".yml"
    ]
    if canvas_yml:
        return "populated", canvas_yml, other_files
    return ("broken" if other_files else "fresh"), canvas_yml, other_files


def triage_canvas_or_exit(canvas_dir: Path) -> list[Path]:
    """Decide whether there is anything to validate, and exit if not.

    Extracted from main() 2026-08-03. Four of these five branches are exits
    added by this review, and leaving them inline pushed main() past the
    complexity ceiling — which is the linter noticing that 'work out whether
    to run' and 'run' had become one function. Returns the .yml files to
    validate; every other outcome terminates here with its own message.
    """
    # N/A vs REFUSAL vs PASS — three states, and v0.75.0 collapsed two of them
    # (code review 2026-08-03). It made a present-but-empty canvas exit 1 while
    # leaving an ABSENT canvas exiting 0, which is backwards: absent is the
    # strictly less-informed case. And the empty case broke consumers, because
    # /mycelium:setup creates `.claude/canvas/` containing only `.gitkeep`, while
    # the shipped git-pre-push-example.sh gates on the DIRECTORY existing — so
    # every push from a freshly set-up project was blocked until the user
    # hand-wrote a YAML file or discovered --no-verify.
    #
    # Both are now N/A: a project that has not written its canvas yet is in a
    # legitimate early state, not a defect. This is the same distinction Check 53
    # was corrected to make the same week — migration and validation pressure
    # apply to canvases that EXIST. N/A is not a pass, and the message says so.
    if not canvas_dir.exists():
        print(f"Canvas validation: N/A — no canvas directory at {canvas_dir}. "
              "Nothing was validated, and nothing was supposed to be.")
        sys.exit(0)

    # EMPTY-BY-BIRTH vs EMPTY-BY-BREAKAGE (code review 2026-08-03). The N/A above
    # was extended to "canvas dir holds no .yml" and that covered two states with
    # opposite meanings:
    #
    #   a fresh /mycelium:setup    -> the dir holds only .gitkeep. Legitimate.
    #   a layout change or rename  -> the dir holds FILES, none of them *.yml.
    #
    # .github/workflows/validate.yml runs this bare, so the second state printed
    # N/A and exited 0: rename the canvas to .yaml, or move it one level down,
    # and CI goes green over a canvas nobody validated. That is the exact
    # green-over-nothing shape v0.77.0 was spent removing.
    #
    # Distinguish them by whether the directory holds ANYTHING a human wrote.
    # See canvas_population_state for the three states and why they differ.
    state, canvas_yml, other_files = canvas_population_state(canvas_dir)
    if state == "broken":
        print(f"Canvas validation FAILED: {canvas_dir} holds "
              f"{len(other_files)} file(s) but none match *.yml — "
              f"{', '.join(f.name for f in other_files[:5])}. "
              "A canvas that stopped matching the glob is a broken layout, "
              "not an empty project: renaming to .yaml or moving the files "
              "would otherwise make every validation report N/A and pass.")
        sys.exit(1)
    if state == "fresh":
        print(f"Canvas validation: N/A — {canvas_dir} holds no .yml files yet "
              "(a fresh /mycelium:setup leaves it empty). Nothing was validated. "
              "This is NOT a pass over a populated canvas.")
        sys.exit(0)

    # NO SILENT PASS OVER A POPULATED CANVAS (code review 2026-08-03). This
    # printed "(no schemas to validate against — silently passing)" and exited 0.
    # It is reachable with a FULL canvas whenever CLAUDE_PLUGIN_ROOT points at a
    # stale plugin-cache path, and it made check_empty_input_honesty's exemption
    # for this script false: there WAS a state that verified nothing and claimed
    # a pass. A missing schema directory over real canvas files is a broken
    # installation, not an early project — the empty-canvas cases above have
    # already returned by this point, so this can only be the broken one.
    if not SCHEMA_DIR.exists():
        print(f"Canvas validation FAILED: schema directory not found at "
              f"{SCHEMA_DIR}, but {canvas_dir} holds {len(canvas_yml)} canvas "
              "file(s). Refusing to report a pass over files nothing validated. "
              "Check CLAUDE_PLUGIN_ROOT — a stale plugin-cache path reaches this "
              "state with a healthy canvas.", file=sys.stderr)
        sys.exit(1)

    return canvas_yml


def print_advisory_warnings(canvas_dir):
    """Emit the WARN-tier findings that never fail a build.

    Extracted from main() so adding a new advisory check does not push main past the
    complexity limit — the shape that made the previous addition a lint failure rather
    than a review question.
    """
    coverage = purpose_stance_coverage(canvas_dir)
    if coverage:
        # NOT a WARN. A coverage line is not a defect, and printing it as one would
        # train readers to mute the tier that carries real contradictions.
        print(f"  COVERAGE (purpose stance): {coverage}")
    for label, findings in (
        ("purpose stance", purpose_stance_findings(canvas_dir)),
        ("cycle record", cycle_record_findings(canvas_dir)),
        ("task list", task_list_findings(canvas_dir)),
        ("purpose why", purpose_why_findings(canvas_dir)),
        ("tech capability", technical_capability_findings(canvas_dir)),
        ("evidence target", source_class_target_findings(canvas_dir)),
        ("dpia", dpia_determination_findings(canvas_dir)),
        ("stale instruction", stale_instruction_list_findings(canvas_dir)),
        ("provenance dating", provenance_dating_findings(canvas_dir)),
        ("do-not-cite", citation_register_findings(canvas_dir)),
        ("sub-opportunity", sub_opportunity_findings(canvas_dir)),
        ("scenario link", scenario_link_findings(canvas_dir)),
        ("affects entries", affects_entries_findings(canvas_dir)),
        ("opportunity mover", opportunity_mover_findings(canvas_dir)),
        ("unscanned source", unscanned_source_findings(canvas_dir)),
        ("stale blocker", stale_blocker_findings(canvas_dir)),
        ("stream measure", stream_measure_findings(canvas_dir)),
        ("cross-reference", cross_reference_findings(canvas_dir)),
        ("off-outcome root", off_north_star_root_findings(canvas_dir)),
        ("hand-typed metric", hand_typed_metric_findings(canvas_dir)),
    ):
        for w in findings:
            print(f"  WARN ({label}): {w}")
    shape = opportunity_shape_summary(canvas_dir)
    if shape:
        # A coverage line, not a WARN: a low opportunity-shape score is a question for a
        # human, never a verdict (the report's own rule), so it must not share the tier
        # that carries contradictions.
        print(f"  COVERAGE (opportunity shape): {shape}")
    for label, line in (("scenario gap", scenario_gap_coverage(canvas_dir)),
                        ("review trigger", review_trigger_coverage(canvas_dir)),
                        ("acted on", acted_on_coverage(canvas_dir)),
                        ("calibration", calibration_coverage(canvas_dir))):
        if line:
            print(f"  COVERAGE ({label}): {line}")


def main():
    # CLI: optional positional argv overrides canvas directory.
    # Previously the script defaulted to cwd + ignored positional argv —
    # confusing when invoked with a directory path that got silently dropped
    # (witnessed 2026-05-23: session-long "PASS" reports were against
    # framework canvas while user thought they were against roadmap canvas).
    canvas_dir = CANVAS_DIR
    if len(sys.argv) > 1:
        candidate = Path(sys.argv[1]).resolve()
        if not candidate.exists():
            print(f"Canvas directory not found: {candidate}", file=sys.stderr)
            sys.exit(2)
        canvas_dir = candidate

    all_errors = []

    canvas_yml = triage_canvas_or_exit(canvas_dir)

    # Fail-loud YAML parse check (instance 14 fix, 2026-05-23). Must run
    # before schema validation + trace walk so YAML errors surface even on
    # schemaless files.
    all_errors.extend(validate_all_yaml_parses(canvas_dir))

    registry = build_registry()

    # Validate each canvas against its schema
    for canvas_path in sorted(canvas_dir.glob("*.yml")):
        errors = validate_canvas_against_schema(canvas_path, registry)
        all_errors.extend(errors)

    # Diamonds state dir: fail-loud parse + active.yml schema (2026-06-12)
    all_errors.extend(validate_diamonds(canvas_dir, registry))

    # Enum-consistency walk (2026-07-19): evidence_type/source_class values must
    # be in their enum EVERYWHERE they appear, including undeclared entry-level
    # occurrences that additionalProperties waves past per-schema $refs.
    all_errors.extend(enum_consistency_errors(canvas_dir))
    all_errors.extend(ost_root_errors(canvas_dir))

    # Trace edge resolution + cycle detection
    graph, all_ids, collect_errors = collect_trace_graph(canvas_dir)
    all_errors.extend(collect_errors)
    all_errors.extend(resolve_trace_references(graph, all_ids))
    all_errors.extend(detect_cycles(graph))

    if all_errors:
        print(f"Canvas validation failed with {len(all_errors)} error(s):")
        for err in all_errors:
            print(f"  - {err}")
        sys.exit(1)

    # Schema-less files: warn (visible), never fail (early-development tolerance)
    warnings = schemaless_canvas_warnings(canvas_dir)
    for w in warnings:
        print(f"  WARN (no schema): {w}")

    for w in open_task_criterion_warnings(canvas_dir):
        print(f"  WARN (uncloseable task): {w}")

    for w in id_prefix_section_warnings(canvas_dir):
        print(f"  WARN (misfiled entry): {w}")

    print_advisory_warnings(canvas_dir)

    schemas_present = len(list(SCHEMA_DIR.glob("*.schema.json"))) - 1  # exclude _common
    canvases_present = len(canvas_yml)
    # The empty-canvas N/A used to live HERE, and it said "Nothing was validated"
    # (code review 2026-08-03) — untrue by this point, because validate_diamonds
    # and enum_consistency_errors have already run and could have failed the
    # build above. It is decided before any of that now, where the claim is
    # accurate, so this tail only ever reports a real pass over real files.

    print(
        f"Canvas validation: PASS ({canvases_present} canvas files, "
        f"{schemas_present} schemas, {len(warnings)} schema-less, "
        f"{len(all_ids)} traceable IDs)",
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
