"""Reading a canvas file for the validator: YAML to plain data, dates as ISO strings.

Part of validate_canvas.py, which imports every name here; callers go through validate_canvas.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _yaml_load  # the C parser when PyYAML has one (0.339.4)


def iso_dates(obj):
    """YAML dates as ISO strings (v0.248.1). An unquoted `created: 2026-09-24` is how every author,
    human or agent, writes a date, and yaml.safe_load turns it into a date object that the schemas'
    `iso_timestamp` (a string pattern) then rejected. The first E2E happy-path run (run 18) failed
    Mycelium's own validator on the L0 the interview had just written. The file was right; the
    validator was reading YAML as if it were JSON."""
    if isinstance(obj, (datetime.date, datetime.datetime)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: iso_dates(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [iso_dates(v) for v in obj]
    return obj


def load_yaml(path: Path):
    """Load a YAML file, with dates as ISO strings. Returns the parsed object or raises."""
    with open(path) as f:
        return iso_dates(_yaml_load.safe_load(f))
