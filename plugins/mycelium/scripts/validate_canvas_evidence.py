"""Advisory findings on purpose and evidence: purpose stance and the why, technical capabilities,
source classes that point at something, instruction lists gone stale, undated provenance, and the
citation register.

Part of validate_canvas.py, which imports every name here; callers go through validate_canvas.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_canvas_io import load_yaml


def purpose_stance_findings(canvas_dir):
    """WARN-tier: does any sub-element contradict the product's own why/how/what?

    Delegated to scripts/check_purpose_stance.py so the same logic serves the validator (advisory)
    and a transition gate (--strict). WARN AND NEVER FAIL here, deliberately: every project
    predating `purpose_properties` would otherwise break on a defect it did not introduce — the
    same consumer-breakage reasoning as the other WARN-tier checks in this file.
    """
    try:
        spec = importlib.util.spec_from_file_location(
            "_cps", Path(__file__).with_name("check_purpose_stance.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.purpose_stance_findings(canvas_dir)
    except Exception as exc:  # noqa: BLE001 — a broken advisory check must never fail a build
        # ...and it says that it did not run (0.339.9). Until then this returned an empty list,
        # which reads as "no solution contradicts the purpose". The coverage line below speaks
        # when the module cannot be loaded; a failure inside the check itself was said nowhere.
        return [f"not checked: check_purpose_stance.py could not run ({type(exc).__name__}: {exc})"]


def purpose_stance_coverage(canvas_dir):
    """The purpose-stance check's own denominator, or None if the project never opted in.

    THE GAP THIS CLOSES (dogfood 2026-09-14). `check_purpose_stance.py` prints how many
    solutions it exempted, but only from its own `main()`. This file imported the module,
    took `purpose_stance_findings()` and dropped the count — so the documented path
    reported "Canvas validation: PASS" with no purpose-stance line at all, on a canvas
    where 53 of 72 solutions were exempt at derivation. **The surface that reports the
    verdict was reporting it without the denominator**, which is the same blind-green
    shape the purpose-stance check itself exists to catch.
    """
    try:
        spec = importlib.util.spec_from_file_location(
            "_cps", Path(__file__).with_name("check_purpose_stance.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.purpose_stance_coverage(canvas_dir)
    except Exception as exc:  # noqa: BLE001 — never fail a build, but never go quiet
        # THE HANDLER SPEAKS, and the reason is this function's own subject. Returning
        # None here would be indistinguishable from "the project never opted in", so a
        # broken import would print nothing and read as a clean canvas — which is the
        # exact silent-denominator defect this function was added to close, reintroduced
        # inside the fix. Caught by check_fail_open.py on the first push attempt.
        return f"unavailable — the purpose-stance check could not be loaded ({exc})"


def purpose_why_findings(canvas_dir):
    """WARN-tier: does purpose.yml carry a `why` at all?

    THE GAP THIS CLOSES (dogfood 2026-08-31). `interview/SKILL.md` promises that a user who
    cannot yet name the change "proceeds, flagged for the deeper Phase-1 purpose questions".
    NOTHING DID THE FLAGGING: no script read `purpose["why"]` to test that it was present, and
    no hook did either. So "permissive at entry" was indistinguishable from "permanently empty,
    and nobody will ever say so" — the same shape as the staleness hash that could never
    mismatch, one level up.

    WARN AND NEVER FAIL. An absent `why` at first contact is legitimate: Sinek's own diagnosis
    is that people start from what they are building. It stops being legitimate once work is
    derived from it, and THAT case is a hard schema requirement (`dependentSchemas` in
    purpose.schema.json), not this advisory.
    """
    path = canvas_dir / "purpose.yml"
    if not path.exists():
        return []  # no purpose canvas at all is a different state, not this one
    try:
        doc = load_yaml(path) or {}
    except Exception:  # noqa: BLE001 — parse failures belong to the fail-loud pass
        return []
    why = doc.get("why") if isinstance(doc, dict) else "skip"
    if why == "skip" or (why.strip() if isinstance(why, str) else why):
        return []   # EMPTY COUNTS AS ABSENT: legacy-templated canvases carry `why: ""`
    return [
        ("purpose.yml has no `why`. That is allowed at entry — most people start from what "
         "they are building — but nothing else will remind you, so it is said here rather "
         "than left to a promise. Answer it with /mycelium:interview. Note that "
         "`purpose_properties` cannot be derived until it is present: binding properties "
         "taken from an absent purpose are taken from nothing.")
    ]


def technical_capability_findings(canvas_dir):
    """WARN-tier: does each required capability say what happens when it is absent?

    THE GAP (founder, 2026-08-31). `technical_capabilities_required` was recorded as wired
    because the `derived_from` links inside it had become trace edges. The founder pushed
    back: *"shouldn't the outer field be the one being wired? that's the data object being
    used?"* — and that is right. Traversing generic link attributes inside an object is not
    the same as anything reading the object for what it MEANS. This function reads it by
    name, for its meaning: a list of capabilities the framework requires from its substrate.

    WHAT IT CHECKS, and both are the same failure in different clothes — a dependency that
    is silent about its own absence:
      * a capability with no `fallback_if_absent` does not say what breaks without it;
      * a capability whose `substrate_status` omits a substrate its SIBLINGS record. The
        matrix is only useful if every row covers the same columns; a row missing one is a
        portability claim nobody made and nobody can check.

    WARN, never fail. The matrix is a judgement about other people's tools and will always
    be partly stale.
    """
    path = canvas_dir / "purpose.yml"
    if not path.exists():
        return []
    try:
        doc = load_yaml(path) or {}
    except Exception:  # noqa: BLE001 — parse failures belong to the fail-loud pass
        return []
    caps = doc.get("technical_capabilities_required") if isinstance(doc, dict) else None
    if not isinstance(caps, list) or not caps:
        return []

    out = []
    covered = {}
    for cap in caps:
        if not isinstance(cap, dict):
            continue
        cid = cap.get("id", "<no id>")
        if not cap.get("fallback_if_absent"):
            out.append(
                f"technical_capabilities_required {cid}: no `fallback_if_absent`. A required "
                f"capability that does not say what breaks without it is a silent dependency — "
                f"nothing downstream can tell a degraded run from a full one.")
        status = cap.get("substrate_status")
        covered[cid] = set(status) if isinstance(status, dict) else set()

    every_substrate = set().union(*covered.values()) if covered else set()
    for cid, subs in covered.items():
        missing = sorted(every_substrate - subs)
        if missing:
            out.append(
                f"technical_capabilities_required {cid}: `substrate_status` omits "
                f"{', '.join(missing)}, which sibling capabilities record. A row missing a "
                f"column is a portability claim nobody made and nobody can check.")
    return out


def has_pointer(node):
    """Is an evidence pointer recorded ANYWHERE in this task record?

    FIXED 2026-09-01. The first version looked in exactly two places — top-level keys and
    `touch_log[]` — and the convention in live use has three: `partial_findings[]` carries
    `evidence_logged_to` on ht-037, ht-038 and ht-059. All three were reported as gaps that
    their own data did not have. THE FALSE POSITIVES NAMED THE MISSING CONVENTION: the rule
    was never "a pointer in one of two blessed blocks", it is "a pointer recorded in the
    task record", and hardcoding the locations is what manufactured the finding. Walking the
    structure also means the next block someone invents is covered without another patch.
    """
    if isinstance(node, dict):
        return any("evidence_logged_to" in str(k) or has_pointer(v) for k, v in node.items())
    if isinstance(node, list):
        return any(has_pointer(v) for v in node)
    return False

def closed_with_discipline(task):
    """A fully-disciplined closure HAS answered "did it produce evidence?" — with a null.

    `_common.schema.json#/$defs/closure_discipline` makes `closure_basis` and
    `reopen_trigger` mandatory companions once a `closure_reason` is claimed. That trio is
    the project's existing mechanism for recording that nothing came of something, why, and
    what would make the judgement wrong. A task carrying all three has closed the loop this
    check exists to find open; demanding an evidence pointer as well would be asking it to
    point at evidence it is explicitly recording the absence of.

    ALL THREE ARE REQUIRED. A bare `closure_reason` is the un-disciplined case the schema
    already treats as incomplete, and accepting it here would let silence pass as an answer.
    """
    return all(isinstance(task.get(k), str) and task[k].strip()
               for k in ("closure_reason", "closure_basis", "reopen_trigger"))


def source_class_target_findings(canvas_dir):
    """WARN-tier: a task declared what evidence it would produce — did it say where it landed?

    THE GAP (founder ruling 2026-08-31: "wire it properly"). `source_class_target` sits on 20
    human-tasks — a clean enum value, `external_human`, declaring the KIND of evidence the task
    intends to produce. `check_source_class_fidelity.py` already reads `source_class`. The
    target was never connected to anything: the machinery existed and the field was one hop
    from it, unwired only by omission.

    WHAT IT CHECKS, and it is the loop from intent to outcome rather than the label itself: a
    COMPLETED task that declared a target evidence class should record where that evidence
    went. Measured at the ruling: 15 completed tasks carried the target and only 5 recorded a
    pointer. TEN DECLARED AN INTENDED EVIDENCE CLASS AND NEVER SAID WHETHER THEY PRODUCED IT —
    which makes the field an intention nobody can check, the shape this release series exists
    to remove.

    PENDING TASKS ARE NOT FLAGGED. A task still running has not produced its evidence yet, and
    warning about it would fire on every open task from the day it is created.

    WARN, never fail: the pointer is a convention, and some evidence legitimately lands
    somewhere this check cannot follow.
    """
    path = canvas_dir / "human-tasks.yml"
    if not path.exists():
        return []
    try:
        doc = load_yaml(path) or {}
    except Exception:  # noqa: BLE001 — parse failures belong to the fail-loud pass
        return []
    if not isinstance(doc, dict):
        return []

    out = []
    for task in doc.get("completed_tasks") or []:
        if not isinstance(task, dict) or "source_class_target" not in task:
            continue
        if has_pointer(task) or closed_with_discipline(task):
            continue
        out.append(
            f"{task.get('id', '<no id>')}: completed, and declared "
            f"`source_class_target: {task.get('source_class_target')}` — but records no "
            f"`evidence_logged_to`. The kind of evidence it intended to produce is stated; "
            f"whether it produced any is not, so the target cannot be checked against an "
            f"outcome.")
    return out


_DATE_IN_TEXT = re.compile(r"(20\d{2})[-_](\d{2})[-_](\d{2})")
_INSTRUCTION_KEY = re.compile(r"next_moves|next_steps|action_items", re.IGNORECASE)
# A key that says it is retired is not a stale instruction — it is an archived one. Measured
# 2026-09-01: without this, the check fires on `next_moves_SUPERSEDED_..._KEPT_FOR_THE_RECORD`,
# a field whose NAME declares it dead. Flagging that teaches authors that recording what an
# instruction replaced is punished, which is the opposite of the behaviour wanted.
_RETIRED_KEY = re.compile(
    r"superseded|archived|historic|kept_for_the_record|obsolete|old_", re.IGNORECASE)
_DATE_BEARING_SCALARS = ("updated_at", "completed_at", "reopened_at", "sent_at", "created_at")
_DATED_LISTS = ("touch_log", "partial_findings")


def _newest_dated_entry(record):
    """The newest date anywhere in this record, by the conventions projects actually use."""
    found = []
    for key, value in record.items():
        match = _DATE_IN_TEXT.search(key)          # dated keys: `foo_2026_08_14`
        if match:
            found.append("-".join(match.groups()))
        if key in _DATE_BEARING_SCALARS and isinstance(value, str):
            match = _DATE_IN_TEXT.search(value)
            if match:
                found.append("-".join(match.groups()))
        if key in _DATED_LISTS and isinstance(value, list):
            for entry in value:
                if isinstance(entry, dict) and isinstance(entry.get("date"), str):
                    match = _DATE_IN_TEXT.search(entry["date"])
                    if match:
                        found.append("-".join(match.groups()))
    return (max(found), len(found)) if found else (None, 0)


def stale_instruction_list_findings(canvas_dir):
    """WARN-tier: an instruction list that the record around it has moved past.

    THE GAP (dogfood report, 2026-09-01, user-caught). Asked who to contact about a live
    opportunity, an agent read a task's `next_moves` list and named the wrong person. The task's
    own body said otherwise IN CAPITALS, in a dated entry written nineteen days after the list.
    Three of the list's five items were dead.

    WHY NO EXISTING GUARD CATCHES IT, which is the whole reason it is worth a check. Nothing was
    inferred, nothing was absent, and nothing was unsourced — so the absence-claim guard, the
    read-before-research nudge and the citation checks all pass. The agent trusted a SUMMARY over
    the detail that superseded it, inside a file it had already read in full. Every shipped guard
    watches what an agent ASSERTS; this watches what it READS.

    AND THE CANVAS DESIGN PRODUCES IT. Entries are append-only and dated; an instruction list is
    neither. The record grows, the instruction list does not. `next_moves` is the worst field for
    this to land in, because a stale claim buried in prose gets weighed while a stale instruction
    gets executed.

    TWO SHAPES, AND THE SECOND IS THE COMMON ONE. Measured across the reporting project: two
    lists carried their own date, five carried none at all. An undated instruction list cannot be
    compared to anything, which is exactly how it goes stale invisibly — the same reasoning as
    "an empty list is a measurement; an absent field is not", one field over.

    NOT A LEXICAL CHECK. It compares dates and reads no prose, so it needs no natural-language
    understanding and cannot be fooled by wording. `next_moves` is not a framework field — no
    schema defines it — so this watches a SHAPE that projects invent rather than a term the
    framework owns.
    """
    out = []
    for path in sorted(Path(canvas_dir).glob("*.yml")):
        try:
            doc = load_yaml(path) or {}
        except Exception:  # noqa: BLE001,S112 — parse failures belong to the fail-loud pass,
            # which reports "YAML parse error in <file>" and exits 1 over the same file. This
            # advisory declines to speak precisely because that pass already has.
            continue
        if not isinstance(doc, dict):
            continue
        for records in (v for v in doc.values() if isinstance(v, list)):
            for record in records:
                if isinstance(record, dict):
                    out.extend(_instruction_findings(path.name, record))
    return out


def _instruction_findings(filename, record):
    newest, count = _newest_dated_entry(record)
    if not newest:
        return []   # nothing dated to compare against; silence is correct
    if closed_with_discipline(record):
        # A record closed with reason + basis + reopen_trigger has recorded that it is DONE, and a
        # reader acts on that closure rather than on a leftover instruction list. Reusing the rule
        # v0.160.0 established for evidence pointers instead of minting a second one.
        # MEASURED 2026-09-01: this removes the dogfood project's only finding — a completed task
        # carrying `candidate_next_moves_UNVERIFIED` — which was the check's sole false positive.
        # The failure this exists for happened on a LIVE task about a LIVE opportunity.
        return []
    rid = record.get("id") or record.get("cycle_id") or "<no id>"
    out = []
    for key in record:
        if not _INSTRUCTION_KEY.search(key) or _RETIRED_KEY.search(key):
            continue
        if key.endswith("_updated"):
            # `next_moves_updated` is the DATE MARKER for a list, not a list. Caught by its own
            # test: without this the marker matched the instruction pattern, carried no date in
            # its own name, and was reported as an undated instruction list — the check flagging
            # the very field supplied to satisfy it.
            continue
        match = _DATE_IN_TEXT.search(key)
        own = "-".join(match.groups()) if match else None
        if own is None:
            explicit = record.get(f"{key}_updated")
            if isinstance(explicit, str):
                match = _DATE_IN_TEXT.search(explicit)
                own = "-".join(match.groups()) if match else None
        if own is None:
            out.append(
                f"{filename}#{rid}: `{key}` carries no date, and the record around it holds "
                f"{count} dated entries (newest {newest}). An undated instruction list cannot be "
                f"checked against the record it summarises, which is how it goes stale unnoticed. "
                f"Date it (`{key}_updated`, or a date in the key) or fold it into a dated entry.")
        elif own < newest:
            out.append(
                f"{filename}#{rid}: `{key}` is dated {own} and the record has moved since — "
                f"newest dated entry {newest}. An instruction list older than the record it "
                f"summarises is something a reader in a hurry will execute. Re-read it against "
                f"the newer entries before acting on it, and rewrite or retire it.")
    return out


def _count_provenance(node):
    """(provenance blocks seen, how many carry a date) anywhere in this document.

    Recursive because the dogfood canvas nests provenance well below the top level; counting
    only top-level entries would report a denominator far smaller than the real one.
    """
    seen = ok = 0
    if isinstance(node, dict):
        prov = node.get("provenance")
        if isinstance(prov, dict):
            seen += 1
            stamp = str(prov.get("captured_at") or prov.get("validated_at") or "")
            # THE DATE IS OFTEN ON THE NODE, NOT INSIDE THE BLOCK. Measured on the dogfood
            # canvas 2026-09-03: this check reported 98 undated blocks, of which 95 carried a
            # valid date one level up — `purpose.yml :: evidence.sources[]` writes
            # `date: 2026-04-16` beside a `provenance:` holding a snapshot pointer. Reading
            # only inside the block called those UNCHECKABLE when the decay date was sitting
            # in plain sight, and pointed the ratio at the one file with nothing wrong while
            # burying the three entries that are genuinely undated. A 97% false-positive rate
            # on a line printed every push teaches its reader to skip the class, which is the
            # exact failure this check's own docstring says it was shaped to avoid.
            if not _DATE_IN_TEXT.search(stamp):
                stamp = str(node.get("date") or node.get("captured_at")
                            or node.get("validated_at") or "")
            ok += 1 if _DATE_IN_TEXT.search(stamp) else 0
        children = node.values()
    elif isinstance(node, list):
        children = node
    else:
        return 0, 0
    for child in children:
        child_seen, child_ok = _count_provenance(child)
        seen += child_seen
        ok += child_ok
    return seen, ok


def provenance_dating_findings(canvas_dir):
    """WARN-tier: ONE coverage line for how much provenance carries a date at all.

    THE FAILURE, found in the dogfood canvas 2026-09-01. Eleven landscape entries written over
    eleven days shipped with no `captured_at`. They were not STALE — they were UNCHECKABLE, which
    is worse, because a stale entry eventually trips a decay threshold and asks to be revisited
    while an undated one never does. `canvas-health` step 7 scans provenance blocks for a date and
    compares what it finds; an absent date is silently skipped, so the entries were invisible to
    the exact mechanism meant to catch them.

    WHY THIS IS ONE LINE AND NOT ONE PER ENTRY. Measured before shipping: 98 of 346 provenance
    blocks across a real 25-file canvas carry no date, 93 of them in a single file. A per-entry
    warning would fire ninety-odd times and teach its reader to skip the whole class — the failure
    `canvas-health` already recorded when a rule fired on 80% of a corpus. A ratio states the
    denominator and demands nothing, which is the honest instrument for a gap this size.

    It is deliberately NOT a schema requirement: `provenance` is shared by every canvas through
    `_common.schema.json`, so requiring `captured_at` there would fail files that have nothing to
    do with evidence decay.
    """
    total = dated = 0
    per_file = {}
    for path in sorted(Path(canvas_dir).glob("*.yml")):
        try:
            doc = load_yaml(path) or {}
        except Exception:  # noqa: BLE001,S112 — parse failures belong to the fail-loud pass,
            # which names the file and exits 1. This advisory declines because that pass spoke.
            continue
        seen, ok = _count_provenance(doc)
        total += seen
        dated += ok
        if seen - ok:
            per_file[path.name] = seen - ok

    if not total or not per_file:
        return []
    worst = ", ".join(f"{f} ({n})" for f, n in sorted(per_file.items(), key=lambda kv: -kv[1])[:3])
    return [(
        f"{dated} of {total} provenance blocks carry a `captured_at` or `validated_at` date; "
        f"{total - dated} carry neither. An undated block is not stale, it is UNCHECKABLE — every "
        f"decay threshold skips it silently, so it never asks to be revisited. Most affected: "
        f"{worst}. This is a ratio, not a to-do: date the ones whose age would change a decision."
    )]


def citation_register_findings(canvas_dir):
    """WARN-tier: does a canvas line repeat a claim the project already ruled against?

    Delegated to scripts/check_citations.py so one definition serves the validator, the
    canvas-health skill and any future gate — the same arrangement as cycle_record_findings.

    WHY THE VALIDATOR AND NOT THE PRE-PUSH GATE SET. The scan is an advisory reporter: over a
    project with no register it must refuse rather than pass (empty-input honesty), and the
    shipped pre-push hook treats any non-zero as failure — so gating on it would block every push
    from a project that has simply never written one. Here it reports and never fails, which gives
    it an automatic reader at push time without that cost.

    THE FAILURE IT EXISTS FOR (2026-09-01, twice in one session): a ruled-on citation written into
    two canvas files without the register being read, then a narrow register entry paraphrased into
    a broad one and acted on, rewriting four surfaces that were already correct.
    """
    try:
        spec = importlib.util.spec_from_file_location(
            "_cc", Path(__file__).with_name("check_citations.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        findings, _, entries = mod.scan(Path(canvas_dir).parent.parent)
    except Exception:  # noqa: BLE001 — a broken advisory check must never fail a build
        return []
    if entries == -1:
        # A malformed register is LOUDER than an absent one: someone believed these rules were
        # live and every one of them is inert.
        return [(f"`.claude/harness/do-not-cite.yml` EXISTS but could not be parsed, so every "
                 f"rule in it is inert. {findings[0][2]['verbatim']}")]
    if not entries:
        return []   # no register is a not-configured state here; the standalone script says so
    return [
        f"{name}:{num} repeats a claim this project has ruled on ({entry.get('verdict', '?')}) — "
        f'matched "{token}". Register says, verbatim: '
        f"{' '.join((entry.get('verbatim') or '').split())}"
        for name, num, entry, token in findings
    ]
