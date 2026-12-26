"""Checks of a canvas's structure that need no schema: references that resolve, cycles in the
trace graph, YAML that parses with no key written twice, and the roots of the opportunity tree.

Part of validate_canvas.py, which imports every name here; callers go through validate_canvas.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import sys
from collections import defaultdict, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install PyYAML")
    sys.exit(2)
import _yaml_load  # the C parser when PyYAML has one (0.339.4)


def resolve_trace_references(graph, all_ids):
    """Verify every target_id in the graph resolves to a known id.

    Target taxonomy (recognized prefixes for cross-canvas references):
        canvas_basename                          e.g. "opportunities"
        canvas_basename#entry_id                 e.g. "opportunities#opp-001"
        {decision-log,external,memory}#anything  external — assume valid

    Returns list of error strings.
    """
    external_namespaces = {"decision-log", "external", "memory"}
    errors = []
    for source, targets in graph.items():
        for target in targets:
            if "#" in target:
                base, _ = target.split("#", 1)
                if base in external_namespaces:
                    continue
                if target not in all_ids:
                    errors.append(
                        f"Trace edge from '{source}' references '{target}' "
                        f"— does not resolve to any known canvas entry",
                    )
            elif target not in all_ids and target not in external_namespaces:
                # A BARE ENTRY ID RESOLVES IF EXACTLY ONE CANVAS DEFINES IT. Added 2026-08-31
                # with the `derived_from` alias: those edges are written as bare ids
                # ("ai-002"), because the author knows the id and not which file holds it.
                # Requiring `purpose#ai-002` would have failed 12 real, correct links and
                # taught people to stop writing the field. AMBIGUITY IS STILL AN ERROR: if two
                # canvases define the same id the reference genuinely does not identify one,
                # and the message says which files collided.
                holders = sorted(k.split("#", 1)[0] for k in all_ids
                                 if "#" in k and k.split("#", 1)[1] == target)
                if len(holders) == 1:
                    continue
                if len(holders) > 1:
                    errors.append(
                        f"Trace edge from '{source}' references '{target}' — AMBIGUOUS, "
                        f"defined in {', '.join(holders)}. Qualify it as <canvas>#{target}.",
                    )
                    continue
                errors.append(
                    f"Trace edge from '{source}' references '{target}' "
                    f"— does not resolve to any canvas file",
                )
    return errors


def detect_cycles(graph):
    """
    Detect cycles in the trace graph using Kahn's algorithm.
    Returns list of error strings (empty if DAG).
    """
    in_degree = defaultdict(int)
    nodes = set(graph.keys())
    for targets in graph.values():
        for target in targets:
            in_degree[target] += 1
            nodes.add(target)

    queue = deque([n for n in nodes if in_degree[n] == 0])
    visited = 0

    while queue:
        node = queue.popleft()
        visited += 1
        for target in graph.get(node, []):
            in_degree[target] -= 1
            if in_degree[target] == 0:
                queue.append(target)

    if visited < len(nodes):
        # Find which nodes are in the cycle
        in_cycle = [n for n in nodes if in_degree[n] > 0]
        cycle_sample = ", ".join(sorted(in_cycle)[:10])
        return [f"Trace graph contains cycle(s) involving: {cycle_sample}"]
    return []


def _duplicate_mapping_keys(text: str) -> list[str]:
    """Report every mapping that holds the same scalar key twice.

    `yaml.safe_load` CANNOT see this. On a duplicate key it keeps the last
    value and discards the earlier one, so the data is already gone by the
    time any schema or trace check runs — the file parses, it just no longer
    says what it said. Composing the node stream is the only layer where the
    duplicate is still visible.

    There is no benign case in a canvas file: the second key always destroys
    the first, so a duplicate is a silent deletion by definition.

    Two real instances, both found 2026-08-18 in the dogfood repo, both of
    which had passed validation, pre-push and CI: an appended touch landed
    between a list entry's `- date:` line and its own body, duplicating two
    keys and emptying both entries; and an older duplicate `tested:` made a
    SCORED assumption test read as `null` — never-run — to every instrument
    that consumed it.
    """
    dups = []

    def walk(node):
        if isinstance(node, yaml.MappingNode):
            seen = set()
            for key_node, value_node in node.value:
                if isinstance(key_node, yaml.ScalarNode):
                    if key_node.value in seen:
                        line_no = key_node.start_mark.line + 1
                        dups.append(f"line {line_no}: duplicate key '{key_node.value}'")
                    seen.add(key_node.value)
                walk(value_node)
        elif isinstance(node, yaml.SequenceNode):
            for child in node.value:
                walk(child)

    for doc in yaml.compose_all(text):
        if doc is not None:
            walk(doc)
    return dups



# The write check (canvas_write_check.py) calls this as the file is written (v0.273.1).
duplicate_mapping_keys = _duplicate_mapping_keys

def validate_all_yaml_parses(canvas_dir: Path) -> list[str]:
    """Fail-loud YAML parse check on every canvas file.

    Returns list of error strings. Empty if all files parse cleanly.

    Closes cluster instance 14 of documented-rule-diverges-from-enforcement
    (validator silently skipped YAML parse failures): files without schemas
    previously passed silently at schema layer (line 135-137 returns []
    when no schema), and the trace walk warned-then-continued. Combined
    effect: broken YAML on a schemaless file ("Canvas validation: PASS").
    Witnessed 2026-05-23 on roadmap north-star.yml. This check runs first
    in main() and surfaces ALL parse errors before any other validation.
    """
    # Per-file isolation is required, not optional. Each canvas file needs
    # INDEPENDENT error handling so one parse failure doesn't crash the loop
    # AND the error must be attributed to the specific file. Moving the
    # try/except outside the loop would lose both properties. Performance
    # overhead is acceptable for the ~25-file canvas-dir scale.
    errors = []
    for canvas_path in sorted(canvas_dir.glob("*.yml")):
        try:
            text = canvas_path.read_text()
            _yaml_load.safe_load(text)
            # Duplicate keys are a SEPARATE failure from a parse failure: the
            # file above parsed fine. Checked here rather than in a new script
            # so every consumer gets it from the validator they already run.
            errors.extend(
                f"Silent data loss in {canvas_path.name}: {dup} "
                f"(the second value destroys the first)"
                for dup in _duplicate_mapping_keys(text)
            )
        except yaml.YAMLError as exc:
            # Strip trailing newlines from yaml error messages for cleaner output
            errors.append(f"YAML parse error in {canvas_path.name}: {str(exc).strip()}")
        except OSError as exc:
            errors.append(f"Cannot read {canvas_path.name}: {exc}")
    return errors


def _ost_declared_roots(data: dict) -> tuple[list[str] | None, list[str]]:
    """Resolve the declared roots. Returns (root_ids, errors).

    root_ids is None for a single-root file, where `rolls_up_to` has nothing to
    resolve against. Split out of `ost_root_errors` to keep both halves under the
    repo's complexity ceiling: a check that polices canvas quality should meet the
    code policy rather than raise it for itself (same call as v0.91.0's scan split).
    """
    errors = []
    singular = data.get("desired_outcome")
    roots = data.get("desired_outcomes")

    if singular is not None and roots is not None:
        errors.append(
            "opportunities.yml :: declares BOTH desired_outcome and desired_outcomes "
            "-- pick one. Two competing declarations of the tree root leave every "
            "consumer to guess which wins."
        )

    if roots is None or not isinstance(roots, list):
        return None, errors  # shape of a malformed list is the schema's job

    ids: list[str] = []
    for i, root in enumerate(roots):
        if not isinstance(root, dict):
            continue
        rid = root.get("id")
        if not rid:
            continue
        if rid in ids:
            errors.append(
                f"opportunities.yml :: desired_outcomes.{i} :: duplicate root id "
                f"'{rid}' -- rolls_up_to could not resolve unambiguously."
            )
        else:
            ids.append(rid)
    return ids, errors


def _ost_opportunity_root_errors(data: dict, ids: list[str] | None) -> list[str]:
    """Check each opportunity names a root that exists."""
    errors = []
    for i, opp in enumerate(data.get("opportunities") or []):
        if not isinstance(opp, dict):
            continue
        label = opp.get("name", "?")
        target = opp.get("rolls_up_to")

        if ids is None:
            if target:
                errors.append(
                    f"opportunities.yml :: opportunities.{i} ({label}) sets "
                    f"rolls_up_to='{target}' but the file declares no "
                    f"desired_outcomes -- the reference points at nothing."
                )
            continue

        if not target:
            errors.append(
                f"opportunities.yml :: opportunities.{i} ({label}) has no "
                f"rolls_up_to, and the file declares {len(ids)} roots "
                f"({', '.join(ids)}). An untagged opportunity in a multi-root "
                f"tree has no defined parent."
            )
        elif target not in ids:
            errors.append(
                f"opportunities.yml :: opportunities.{i} ({label}) rolls_up_to "
                f"'{target}', which is not a declared root. Declared: "
                f"{', '.join(ids) or '(none)'}."
            )
    return errors


def ost_root_errors(canvas_dir: Path) -> list[str]:
    """Every opportunity in a multi-root OST must name the root it serves.

    WHY THIS EXISTS. An OST rooted on a metric the project does not steer by
    will faithfully optimise the wrong thing: the tree stays busy while the
    stuck thing stays stuck. The dogfood project ran 29 open opportunities under
    a single root declaring `north_star_input_ref: off_north_star`, whose own
    note said user-surfaced opportunities belong in a separate tree — while five
    such opportunities sat in it, carrying real cohort-tester evidence.

    A SECOND FILE WAS THE OBVIOUS FIX AND IT IS WRONG TWICE. The ID references
    pointing into the canvas break (286 of them in the dogfood repo alone), and
    the new file is read by no script, gate or render — the built-not-wired
    defect this framework audits others for. So the split is logical: roots are
    declared together in `desired_outcomes`, and opportunities name theirs.

    Untagged opportunities in a multi-root file are an ERROR rather than a
    default-to-first, because defaulting is exactly how an opportunity ends up
    under a root nobody chose for it — the original problem, one layer down.
    """
    path = canvas_dir / "opportunities.yml"
    if not path.is_file():
        return []
    try:
        with open(path) as f:
            data = _yaml_load.safe_load(f)
    except (yaml.YAMLError, OSError):
        return []  # parse failures are reported by validate_all_yaml_parses
    if not isinstance(data, dict):
        return []

    ids, errors = _ost_declared_roots(data)
    return errors + _ost_opportunity_root_errors(data, ids)
