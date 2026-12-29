"""/mycelium:setup installs what validate_canvas.py imports, at the versions CI tests (v0.339.12).

Until 0.339.12 setup installed PyYAML only. `validate_canvas.py` also imports jsonschema and
referencing, so on a machine whose `python3` had no packages it failed from the environment
setup had just reported as installed (dogfood, 2026-12-04 and 2026-12-05).

These tests read the skill's text and requirements-ci.txt. They hold three things together:
the pins setup installs are the pins CI installs; the check setup runs asks for every module
the validator's import guard asks for; and PyYAML is installed in a step of its own, because
jsonschema 4.26.0 and referencing 0.37.0 need Python 3.10 and a failure there must not take
PyYAML, which the safety gates need, down with it.

Not shown: the install running. No test here downloads a package.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETUP = (ROOT / "plugins" / "mycelium" / "skills" / "setup" / "SKILL.md").read_text(encoding="utf-8")
CI_PINS = dict(
    re.findall(r"(?m)^(PyYAML|jsonschema|referencing)==(\S+)\s*$",
               (ROOT / "requirements-ci.txt").read_text(encoding="utf-8")))
VALIDATOR = (ROOT / "plugins" / "mycelium" / "scripts" / "validate_canvas.py").read_text(encoding="utf-8")

PIN = re.compile(r'"(PyYAML|jsonschema|referencing)==([^"]+)"')


def _install_lines() -> list[str]:
    return [ln for ln in SETUP.splitlines() if "-m pip install" in ln]


def test_ci_pins_all_three():
    assert set(CI_PINS) == {"PyYAML", "jsonschema", "referencing"}


def test_setup_installs_each_package_at_the_version_ci_pins():
    installed = dict(m for ln in _install_lines() for m in PIN.findall(ln))
    assert installed == CI_PINS


def test_every_pin_the_skill_writes_anywhere_is_the_ci_pin():
    # The advice for a person's own python3 carries pins too; a stale one there is a
    # different version from the one tested.
    for name, version in PIN.findall(SETUP):
        assert version == CI_PINS[name], f"{name}=={version} in setup, {CI_PINS[name]} in CI"


def test_pyyaml_is_installed_in_a_step_of_its_own():
    with_yaml = [ln for ln in _install_lines() if '"PyYAML==' in ln]
    assert len(with_yaml) == 1
    assert "jsonschema" not in with_yaml[0] and "referencing" not in with_yaml[0]


def test_the_check_asks_for_every_module_the_validator_imports():
    guarded = set(re.findall(r"(?m)^\s+(?:import|from) (yaml|jsonschema|referencing)\b", VALIDATOR))
    assert guarded == {"yaml", "jsonschema", "referencing"}, "the validator's imports moved"
    check = next(ln for ln in SETUP.splitlines() if "find_spec" in ln)
    for module in guarded:
        assert f"'{module}'" in check


def test_control_a_stale_pin_is_seen():
    stale = SETUP.replace('"jsonschema==' + CI_PINS["jsonschema"], '"jsonschema==0.0.1')
    assert stale != SETUP
    assert any(v != CI_PINS[n] for n, v in PIN.findall(stale))
