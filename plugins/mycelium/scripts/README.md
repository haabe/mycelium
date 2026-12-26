# Scripts — Utility Scripts

Standalone scripts for validation, maintenance, and upgrades.

## What's Here

- **[validate_canvas.py](validate_canvas.py)** — Validates canvas YAML files against schemas. Run in CI to catch structural errors. Since 0.339.9 its checks that need no schema and its advisory findings live in six modules beside it (`validate_canvas_io`, `_structure`, `_evidence`, `_opportunities`, `_records`, `_references`); run and import `validate_canvas.py`, never a part.
- **Scripts in parts (0.339.9).** `scale_locks.py`, `validate_canvas.py` and `next_item.py` each keep their name, command line and every name they define, and hold their text in modules named `<script>_<part>.py`. A part imports only parts before it and never its script; nothing else imports a part. To add a function, put it in the part it belongs to and add its name to the script's import of that part: `tests/python/test_split_modules.py` fails until both are done.
- **[scope_check.py](scope_check.py)** — Decides whether a write is inside the folders an open delivery cycle named (`in_scope_paths` on the L4 in `.claude/diamonds/active.yml`), and judges writes that name or change those folders. Called by `scope-gate.sh`; `--notices` is called by `session-start.sh`. Python stdlib plus PyYAML.
- **[upgrade.sh](upgrade.sh)** — Framework upgrade helper for moving between Mycelium versions.
- **[sync_derived.py](sync_derived.py)** — Rewrites mechanically-derived tokens (framework version, skill count) from their single source into the files that quote them. Run before a release; `--check` reports drift without writing. Python stdlib only.

`sync_derived.py` uses the Python standard library only. `validate_canvas.py` needs PyYAML and jsonschema, and says which is missing when one is.
