"""A parked diamond's exposure record still speaks for work that is live (v0.338.1).

Dogfood 2026-12-15: the L5 that carried the record of a public plugin was parked, with the plugin
still public. From that write on the release check said no record covered anything, and the report
no longer read the record's end date. A park pauses a question; it takes nothing down.

Each test that is not a control fails on 0.338.0.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parents[2] / "plugins" / "mycelium" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scale_locks as sl  # noqa: E402
import test_release_reads_the_exposure_record as rel  # noqa: E402 - its project and release

LIVE = dict(rel.OUTSIDE, started="2026-09-22")


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setenv("MYCELIUM_TODAY", "2026-09-25")


def _parked(record: dict, **extra) -> dict:
    return {**rel._l3(record), "state": "parked", "parked_at": "2026-09-24", **extra}


def test_a_release_is_covered_by_a_parked_diamonds_live_record(tmp_path, monkeypatch, capsys):
    project = rel._project(tmp_path, [_parked(LIVE)])
    code, err = rel._deploy(project, monkeypatch, capsys)
    assert code == 0, err


def test_a_record_of_something_already_live_before_it_was_recorded_counts_too(tmp_path):
    record = {**rel.OUTSIDE, "reconstructed": True}
    record.pop("started", None)
    assert sl._exposure_now(sl.State(rel._project(tmp_path, [_parked(record)])))[0]


def test_a_parked_record_past_its_end_date_is_still_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("MYCELIUM_TODAY", "2027-06-01")
    lines = sl.exposure_report(rel._project(tmp_path, [_parked(LIVE)]))
    assert any("ran past its end date" in x for x in lines), lines


def test_parking_does_not_say_the_work_may_no_longer_meet_people(tmp_path):
    """The line the dogfood project was shown at the write that parked its L5."""
    project = rel._project(tmp_path, [rel._l3(LIVE)])
    sl.exposure_change_line(project)  # the baseline: ready
    active = Path(project) / ".claude" / "diamonds" / "active.yml"
    doc = yaml.safe_load(active.read_text())
    [own] = [d for d in doc["active_diamonds"] if d["id"] == "l3-a"]
    own["state"] = "parked"
    active.write_text(yaml.safe_dump(doc))
    assert sl.exposure_change_line(project) == ""


@pytest.mark.parametrize("diamond", [
    _parked({k: v for k, v in rel.OUTSIDE.items() if k != "started"}),
    _parked({**LIVE, "ended": {"how": "withdrawn", "on": "2026-09-24"}}),
    {**_parked(LIVE), "state": "archived"},
    {**_parked(LIVE), "state": "killed"},
], ids=["never-started", "ended", "archived", "killed"])
def test_control_these_cover_nothing(tmp_path, monkeypatch, capsys, diamond):
    project = rel._project(tmp_path, [diamond])
    assert not sl._exposure_now(sl.State(project))[0]
    assert rel._deploy(project, monkeypatch, capsys)[0] == 2


def test_the_park_step_asks_about_live_work():
    skill = (SCRIPTS.parent / "skills" / "diamond-progress" / "SKILL.md").read_text()
    park = skill[skill.index("- State → `parked`"):][:1500]
    assert "`exposures` record with no `ended`" in park
