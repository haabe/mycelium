#!/usr/bin/env python3
"""intake_status.py: check an intake file, and say what became of an imported item (v0.338.0).

Two jobs, both read-only. Nothing here writes a file.

  --check FILE    Is FILE a valid `mycelium.intake/v1` file? Applies the intake schema
                  (schemas/intake/intake.schema.json, read from beside this script) plus three
                  rules the schema cannot state: the file
                  is under 1 MB, assumption ids are unique, and every probe target names an
                  assumption in the file. /mycelium:import runs this before it shows anything.

  --id REF        What became of the item imported under external reference REF in this project?
  --list          The same for every imported item.

Both status forms print ONE JSON object, `mycelium.intake-status/v1`, for another tool to read.

WHY THE SCHEMA IS INTERPRETED HERE AND NOT WITH `jsonschema`. The environment /mycelium:setup
creates is only sure to hold PyYAML (jsonschema is added since 0.339.12 where the Python is 3.10
or newer), so a check that needed `jsonschema` would not run everywhere the import runs.
`_validate` reads the schema file and applies the keywords that file uses; a keyword it does not
know is an error, not a pass, so the schema cannot grow past this reader unnoticed.
tests/python/test_intake.py runs both on the same files and requires the same verdict.

WHY THE STATE IS READ THROUGH scale_locks.State. The entry locks already decide which opportunity
an L2 targets, which an L3 works, and whether a diamond is open. A second reader here would drift
from them, and the status and the locks would then disagree about the same project.

THE STATE RETURNED, in this order of precedence:
  1. the record's own ending or pause, if it has one (a killed purpose is killed with a child open);
  2. otherwise the most advanced thing below it: released, then in_work, then closed, then chosen,
     then placed (an opportunity) or purpose_stated / purpose_not_yet_stated (a purpose).
`descendants` always lists every diamond below the record, so a caller that wants its own reading
has what it needs.

AN ANSWER IS NEVER GUESSED FROM A FILE THAT COULD NOT BE READ. A missing diamonds file, a file that
does not parse, or two records carrying one reference give `error` and exit 2; `not_found` (exit 0)
means the project was read and no record carries the reference.

Exit codes: 0 answered (`not_found` included; a valid file for --check); 1 --check found problems;
2 could not answer (unreadable input, a duplicate reference, PyYAML missing).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

STATUS_SCHEMA = "mycelium.intake-status/v1"
INTAKE_SCHEMA = "mycelium.intake/v1"
MAX_BYTES = 1_000_000
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "schemas",
                           "intake", "intake.schema.json")

#: The record's own words for an ending or a pause. Taken first (precedence rule 1).
DIAMOND_ENDS = ("killed", "archived", "parked")
OPPORTUNITY_ENDS = ("discarded", "closed", "resolved", "addressed")
DELIVERY_SCALES = ("L4", "L5")

_KNOWN = {"$schema", "$id", "title", "description", "type", "additionalProperties", "required",
          "properties", "const", "enum", "pattern", "minLength", "maxLength", "items", "maxItems"}
_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}


# ------------------------------------------------------------------ --check

def _scalar_problem(value, schema: dict, path: str) -> str | None:
    """The first problem with a value's own kind and content, or None."""
    if "const" in schema and value != schema["const"]:
        return f"{path}: must be {json.dumps(schema['const'])}, is {json.dumps(value)[:80]}"
    if "enum" in schema and value not in schema["enum"]:
        return (f"{path}: must be one of {', '.join(map(str, schema['enum']))}; "
                f"is {json.dumps(value)[:80]}")
    want = schema.get("type")
    if want and (not isinstance(value, _TYPES[want])
                 or (want != "boolean" and isinstance(value, bool))):
        return f"{path}: must be {want}"
    return None


def _string_problems(value: str, schema: dict, path: str) -> list[str]:
    out = []
    if len(value) < schema.get("minLength", 0):
        out.append(f"{path}: is empty")
    if "maxLength" in schema and len(value) > schema["maxLength"]:
        out.append(f"{path}: longer than {schema['maxLength']} characters")
    if "pattern" in schema and not re.search(schema["pattern"], value):
        out.append(f"{path}: does not have the shape {schema['pattern']}")
    return out


def _object_problems(value: dict, schema: dict, path: str, out: list[str]) -> None:
    props = schema.get("properties", {})
    prefix = f"{path}." if path else ""
    out.extend(f"{prefix}{key}: missing" for key in schema.get("required", [])
               if key not in value)
    for key, item in value.items():
        if key in props:
            _validate(item, props[key], f"{prefix}{key}", out)
        elif schema.get("additionalProperties") is False:
            out.append(f"{prefix}{key}: not a key of {INTAKE_SCHEMA}")


def _validate(value, schema: dict, path: str, out: list[str]) -> None:
    unknown = set(schema) - _KNOWN
    if unknown:
        raise ValueError(f"intake schema uses a keyword this reader does not apply: "
                         f"{sorted(unknown)} at {path or 'the top level'}")
    problem = _scalar_problem(value, schema, path)
    if problem:
        out.append(problem)
        return
    if isinstance(value, str):
        out.extend(_string_problems(value, schema, path))
    elif isinstance(value, dict):
        _object_problems(value, schema, path, out)
    elif isinstance(value, list):
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append(f"{path}: more than {schema['maxItems']} entries")
        for i, item in enumerate(value):
            _validate(item, schema.get("items", {}), f"{path}[{i}]", out)


def _read_json(path: str) -> tuple[int, object]:
    """(0, document), or (1 | 2, [the reason])."""
    try:
        size = os.path.getsize(path)
        if size > MAX_BYTES:
            return 1, [f"the file is {size} bytes; an intake file is under {MAX_BYTES}"]
        with open(path, encoding="utf-8") as fh:
            return 0, json.load(fh)
    except OSError as exc:
        return 2, [f"cannot read {path}: {exc.strerror or exc}"]
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return 1, [f"not JSON: {exc}"]


def _cross_reference_problems(doc: dict) -> list[str]:
    """What the schema cannot state: ids are unique, and probe targets exist."""
    ids = [a["id"] for a in doc.get("assumptions", [])]
    out = [f"assumptions: the id {dup!r} is used more than once"
           for dup in sorted({i for i in ids if ids.count(i) > 1})]
    out.extend(f"{kind}[{i}].targets: {target!r} names no assumption in this file"
               for kind in ("finished_probes", "planned_probes")
               for i, probe in enumerate(doc.get(kind, []))
               for target in probe.get("targets", []) if target not in ids)
    return out


def check_file(path: str) -> tuple[int, list[str]]:
    """(exit code, lines). 0 valid, 1 problems found, 2 could not be checked at all."""
    code, doc = _read_json(path)
    if code:
        return code, doc
    try:
        with open(SCHEMA_PATH, encoding="utf-8") as fh:
            schema = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        return 2, [f"cannot read the intake schema at {os.path.normpath(SCHEMA_PATH)}: {exc}"]
    if isinstance(doc, dict) and doc.get("schema") != INTAKE_SCHEMA:
        return 1, [(f"schema: must be {INTAKE_SCHEMA!r}, is {json.dumps(doc.get('schema'))[:80]}. "
                    "A file for another version is not read in part")]
    out: list[str] = []
    try:
        _validate(doc, schema, "", out)
    except ValueError as exc:
        return 2, [str(exc)]
    out = out or _cross_reference_problems(doc)
    return (1, out) if out else (0, [])


# ------------------------------------------------------------------ status

class CannotAnswerError(Exception):
    pass


def _today() -> str:
    """Today on this machine's own clock, YYYY-MM-DD."""
    return dt.datetime.now(dt.timezone.utc).astimezone().date().isoformat()


def _ref_id(record: dict) -> str:
    ref = record.get("external_ref")
    return str(ref.get("id") or "") if isinstance(ref, dict) else ""


def _diamond_word(st, d: dict) -> str:
    """One word for where a diamond is, in Mycelium's own vocabulary."""
    did = str(d.get("id"))
    if did in st.completed_ids:
        return "completed"
    state = str(d.get("state") or "").lower()
    if did in st.archived_ids:
        return state if state in ("killed", "retargeted") else "archived"
    return state or "active"


def _row(st, sl, d: dict) -> dict:
    made = sl.decisions_of(d)
    return {"id": str(d.get("id")), "scale": str(d.get("scale") or ""),
            "state": _diamond_word(st, d),
            "last_decision": str(made[-1]["decision"]) if made else None}


def _below_opportunity(st, oid: str) -> list[dict]:
    """Every diamond below an opportunity: the L3s that work it, and whatever names them (or one
    of their descendants) as `parent`."""
    found = {str(d.get("id")): d for d in st.by_id.values()
             if str(d.get("scale")) == "L3" and st.l3_target(d) == oid}
    grew = True
    while grew:
        grew = False
        for d in st.by_id.values():
            did = str(d.get("id"))
            if did not in found and str(d.get("parent") or d.get("parent_id") or "") in found:
                found[did] = d
                grew = True
    return list(found.values())


def _advanced(st, sl, below: list[dict]) -> str:
    """The most advanced state among the diamonds below a record, or ''."""
    if any(str(d.get("scale")) in DELIVERY_SCALES
           and any(x["decision"] == "release" for x in sl.decisions_of(d)) for d in below):
        return "released"
    if any(st.is_open(d) for d in below):
        return "in_work"
    if below and any(x["decision"] == "close" for d in below for x in sl.decisions_of(d)):
        return "closed"
    return ""


def _date(value) -> str | None:
    return str(value) if value else None


def _answer_purpose(st, sl, l0: dict) -> dict:
    word = _diamond_word(st, l0)
    below = [d for d in st.by_id.values() if d is not l0]
    made = [str(x["decision"]) for x in sl.decisions_of(l0)]
    if word in DIAMOND_ENDS:
        state, since = word, _date(l0.get(f"{word}_at"))
    else:
        since = None
        state = _advanced(st, sl, below) or (
            "purpose_stated" if "state_purpose" in made else "purpose_not_yet_stated")
    return {"state": state, "since": since, "attached_to": "purpose",
            "reviews": made.count("review"),
            # `unknown` until a review records whether the purpose changed; nothing records it yet.
            "purpose_changed": "unknown",
            "descendants": [_row(st, sl, d) for d in below]}


def _answer_opportunity(st, sl, opp: dict) -> dict:
    oid = str(opp.get("id"))
    below = _below_opportunity(st, oid)
    status = str(opp.get("status") or "").lower()
    if status in OPPORTUNITY_ENDS:
        state = status
    else:
        chosen = any(str(d.get("scale")) == "L2" and st.holds_slot(d) and st.l2_target(d) == oid
                     for d in st.by_id.values())
        state = _advanced(st, sl, below) or ("chosen" if chosen else "placed")
    return {"state": state, "since": None, "attached_to": oid,
            "descendants": [_row(st, sl, d) for d in below]}


def _records(project_dir: str):
    """(State, scale_locks module, {reference id: [(kind, record), ...]})."""
    try:
        import scale_locks as sl  # noqa: PLC0415 - imported late so --check needs no PyYAML
    except ImportError as exc:
        raise CannotAnswerError(f"cannot load the lock code beside this script: {exc}") from exc
    if not os.path.isfile(os.path.join(project_dir, ".claude", "diamonds", "active.yml")):
        raise CannotAnswerError(
            f"no .claude/diamonds/active.yml under {project_dir}: not a Mycelium project, or the "
            "wrong folder (pass --project-dir)")
    try:
        st = sl.State(project_dir)
    except (sl.UnreadableError, sl.CannotCheckError) as exc:
        raise CannotAnswerError(str(exc)) from exc
    found: dict[str, list] = {}
    for d in st.by_id.values():
        if _ref_id(d):
            found.setdefault(_ref_id(d), []).append(("diamond", d))
    for opp in st.opportunities():
        if isinstance(opp, dict) and _ref_id(opp):
            found.setdefault(_ref_id(opp), []).append(("opportunity", opp))
    return st, sl, found


def _answer(st, sl, ref: str, hits: list) -> dict:
    if len(hits) > 1:
        names = ", ".join(str(r.get("id")) for _, r in hits)
        raise CannotAnswerError(f"{len(hits)} records carry the reference {ref}: {names}. One "
                                "reference names one record; remove it from all but one")
    kind, record = hits[0]
    body = (_answer_opportunity if kind == "opportunity" else _answer_purpose)(st, sl, record)
    ext = record.get("external_ref")
    return {"external_ref": ref, "imported_on": _date(ext.get("imported_on")),
            "source_tool": ext.get("source_tool"), **body}


def status(project_dir: str, ref: str | None) -> dict:
    st, sl, found = _records(project_dir)
    head = {"schema": STATUS_SCHEMA, "as_of": _today()}
    if ref is None:
        return {**head, "items": [_answer(st, sl, r, hits) for r, hits in sorted(found.items())]}
    if ref not in found:
        return {**head, "external_ref": ref, "state": "not_found"}
    return {**head, **_answer(st, sl, ref, found[ref])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--project-dir", default=os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--check", metavar="FILE", help="is FILE a valid intake file?")
    what.add_argument("--id", metavar="REF", help="what became of this external reference?")
    what.add_argument("--list", action="store_true", help="every imported item in this project")
    args = ap.parse_args(argv)
    if args.check:
        code, lines = check_file(args.check)
        if code == 0:
            print(f"VALID: {args.check} is a {INTAKE_SCHEMA} file.")
        else:
            head = "NOT VALID" if code == 1 else "COULD NOT CHECK"
            print(f"{head}: {args.check}")
            for line in lines:
                print(f"  - {line}")
        return code
    try:
        print(json.dumps(status(args.project_dir, args.id), indent=2, default=str))
    except CannotAnswerError as exc:
        print(json.dumps({"schema": STATUS_SCHEMA, "as_of": _today(),
                          "error": {"message": str(exc)}}, indent=2))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
