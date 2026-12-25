#!/usr/bin/env python3
"""Entry locks between diamond scales: what a parent must have established before a child opens.

WHY THIS EXISTS (v0.245.0). The founder's model, restated 2026-09-24 when it was found missing:
*"all scales have a natural lock per se. It might be unwise to build a strategy unless you have a
purpose. It would be unwise to start looking into opportunities without knowing who to reach doing
what (L0+L1). And so on. There's a dependency tree."* `engine/diamond-rules.md` has said "L0 spawns
L1 when purpose is defined, L1 spawns L2 when landscape is mapped, L2 spawns L3 when opportunities
have sufficient evidence" since the plugin migration, and nothing read it. Then 0.217.0, 0.242.5 and
0.243.0 opened every door regardless of the parent, which turned a ruling about SPEED ("a child may
progress faster than its parent") into a ruling about ENTRY. With every scale open at once, nothing
stopped a user building the wrong thing straight away; an end-to-end dogfood run shipped a release
over 31 commits under an L0 in discover.

TWO QUESTIONS, NEVER ANSWERED WITH EACH OTHER:
  ENTRY: what must exist above a child before it opens (`entry=True`: the hook and --can-open).
  SPEED: once open, a diamond moves on its own gates, may be ahead of its parent and may revise it.
  So an opportunity closing AFTER its L3 opened (the normal state once shipped) re-locks nothing:
  the open-opportunity check is an entry check only. What stays true of an open cycle is that its
  chain still EXISTS: a purpose, an outcome, a target with evidence (`entry=False`: --check and the
  delivery gate's question, "may this cycle carry new code").

THE LOCKS. They read the parent's ARTEFACT at L1-L3 and a confidence band only at L4 and L5, because
that is where the sources put numbers: the ordering is top-down in every source read (Wardley p12,
Cagan Empowered p113-118, Torres CDH p27, Gilad Evidence-Guided p43), none of them locks the upper
levels on a score (Torres p35 and p101, Wardley p32: the levels are worked together and revise each
other), and Gilad's only thresholds are on ideas (launch at medium confidence or above, ICE Done
Right p14; medium-high before delivery for most ideas, Evidence-Guided p158-159). His early
adopters, alpha and beta are tests that come before that delivery: in Mycelium they are the L3's
learning delivery (v0.257.0).

  L1  a live L0 and a stated purpose: purpose.yml `why` (three words or more) and `who`.
  L2  the L1 lock, plus a strategy (v0.247.0: a live L1 diamond on its decision, a North Star in
      north-star.yml, the landscape in landscape.yml) and a desired outcome derived from it:
      opportunities.yml `desired_outcome.metric` naming the North Star (Torres p27, p44-47).
  L3  the L2 lock, plus a chosen target opportunity with evidence behind it: the diamond's
      `object_ref` (or its L2 parent's) resolves to an opportunity with an evidence type above
      speculation AND a source it came from; at entry it must also be open, and name its root when
      the tree has more than one (Torres p101-107, Gilad Testing Product Ideas p9).
  L4  the L3 lock on the L3 it delivers (its `parent`, or the L3 with the same `object_ref`; never a
      killed or archived one), plus that L3's evidence at data-supported or better: the best of its
      own `evidence_type` and the evidence on the solution it builds (v0.253.0), which the L3's
      learning delivery produces (v0.257.0), and no riskiest assumption recorded as failed. An L3
      moving from Define to Develop must name the lightest test of its riskiest assumption
      (v0.253.0).
  L5  the L4 lock on its parent L4, that L4 shipped, and launch data (`launch_data`: usage, feedback
      or metric movement, on the L4 or the L5; Gilad Evidence-Guided p123).

WHAT THE LOCKS CANNOT DO. They check that the parent's artefact EXISTS, not that it is true: an
evidence type and a source are agent-writable fields. Requiring a named source makes an invented one
visible in review, and the E2E dogfood harness measures whether a builder invents them. Truth stays
with the evidence gates and the human.

OVERRIDE. One line per diamond in `.claude/state/scale-lock-ack`: `<id> <scale> <YYYY-MM-DD> <the
user's own words>`. Only a line in that shape counts, and only for that id AT that scale. The file
is guarded state (`_hook_input.GUARD_STATE_REL`): the agent writing it gets an ASK where a person
is asked, and a refusal where nobody is (hooks/guard-state-gate.sh, every project, since 0.281.0).

Exit codes: 0 holds / report clean; 1 a lock does not hold (reasons printed); 2 precondition or
bad input; 3 cannot check (PyYAML missing: printed, and repeated each prompt by hooks/preflight.sh).
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _assessment_lib as _assess
import _hook_input
import _secret_mask

try:
    import _yaml_load  # the C parser when PyYAML has one (0.339.4)
    import yaml
except ImportError:  # SPEAKS: every entry point returns exit 3 with the reason, see _require_yaml
    yaml = None

SCALES = ("L0", "L1", "L2", "L3", "L4", "L5")
DELIVERY_SCALES = ("L3", "L4", "L5")
CLOSED = {"complete", "completed", "killed", "parked", "archived", "retargeted"}
#: States that end an L3 without completing it (v0.302.0): its learning delivery must
#: still say how it ended. Parked is a pause, not an end.
ENDS_BY_STATE = {"killed", "archived", "retargeted"}
DEAD = {"killed", "archived"}
MEDIUM_OR_BETTER = {"data-supported", "test-validated", "launch-validated"}
EVIDENCE_RANK = ["none", "speculation", "anecdotal", "data-supported", "test-validated",
                 "launch-validated"]
#: Where a test design is named on a solution's riskiest assumption (same keys as
#: check_idle_opportunities.py and derive_closing_path.py read).
TEST_KEYS = ("cheapest_test", "smallest_test", "falsifier", "test_design")
MIN_TEST_TEXT = 20  # shorter is a label, not a design
ASSUMPTION_VALIDATED = {"validated", "passed", "held"}
ASSUMPTION_FAILED = {"invalidated", "failed", "falsified", "refuted"}
PASSED = {"pass", "passed", "pass-with-risk"}
NOT_APPLICABLE = {"n/a", "not-applicable"}
#: THE MATRIX, AS DATA (v0.248.0). engine/theory-gates.md, "Summary of which gates apply to which
#: transitions", REQUIRED rows only (NUDGE rows excluded): gate -> {transition: its scales}.
#: One table serves the code and exposure checks (0.246.0/0.247.0) and the phase-move check
#: (0.248.0), so the three can never disagree about what a transition needs.
PHASE_ORDER = ("discover", "define", "develop", "deliver", "complete")
_ALL = ("L0", "L1", "L2", "L3", "L4", "L5")
_L1_4, _L1_3 = ("L1", "L2", "L3", "L4"), ("L1", "L2", "L3")
_L2_4, _L2_5 = ("L2", "L3", "L4"), ("L2", "L3", "L4", "L5")
_L3_5 = ("L3", "L4", "L5")
#: THE DECISIONS THE GATES GUARD (v0.298.0, phase migration stage 3b-1; founder ruling DL-1366).
#: Every level runs a learning loop (Rother's kata): set the next target, start an experiment toward
#: it, commit what worked to be built, release it, close the cycle. A gate belongs to the decision
#: it guards (the inventory, `2026-09-30-phase-inventory.md`, cell by cell): Cynefin to choosing the
#: method, Four Risks and the regulatory classification to committing to build, BVSSH to closing,
#: Bias and Corrections to every decision. The safety gates also sit under the exposure records
#: (stages 1-2); here they stay on the moves between positions, which are read from decisions.
#: `_MATRIX` below is DERIVED from this table, and a test pins it to the 0.297.0 table cell by cell.
DECISIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "set_target": {"evidence": _ALL, "jtbd": _L1_3, "bias": _ALL, "corrections": _ALL},
    "start_experiment": {"evidence": _ALL, "cynefin": _ALL, "bias": _ALL, "corrections": _ALL},
    "commit_to_build": {"four_risks": _L1_4, "jtbd": _L1_3, "bias": _ALL, "privacy": _L2_4,
                        "corrections": _ALL, "regulatory": _L3_5},
    # L5 gains Privacy and Service Quality before it reaches people (founder ruling f, 2026-09-30):
    # a sign-up form, analytics or a campaign collects data from people who did not build it.
    "release": {"evidence": _ALL, "four_risks": _L1_4, "bias": _ALL, "security": _L3_5,
                "privacy": _L2_5, "service_quality": _L2_5, "corrections": _ALL,
                "regulatory": _L3_5, "explainability": _L3_5},
    # Delivery Metrics at L3-L4 only (v0.297.0): the gate's own definition and the 0.235.0
    # correction ("a market diamond has no deploys of its own"). Security and Service Quality at
    # close are the record after exposure (founder ruling b), not its gate.
    "close": {"evidence": _ALL, "bias": _ALL, "security": _L3_5, "bvssh": _ALL,
              "service_quality": _L2_5, "delivery_metrics": ("L3", "L4"), "corrections": _ALL,
              "explainability": _L3_5},
}
#: L0 IS NOT A LOOP (v0.303.0, DL-1368 S2; Part 2: purpose is found, not targeted). It records its
#: purpose once and reviews it when it drifts, with the L0 gates; it has no target, experiment,
#: build or release.
_L0_GATES = dict.fromkeys(("evidence", "cynefin", "bias", "bvssh", "corrections"), ("L0",))
DECISIONS["state_purpose"] = dict(_L0_GATES)
DECISIONS["review"] = dict(_L0_GATES)
L0_DECISIONS = ("state_purpose", "review")
#: Which decisions each phase move makes (the phase names are read off the decisions since
#: v0.306.0, by `phase_of`). A move needs the
#: gates of every decision it makes, and its `progression_history` entry names them.
TRANSITION_DECISIONS: dict[str, tuple[str, ...]] = {
    "discover->define": ("set_target",),
    "define->develop": ("start_experiment", "commit_to_build"),
    "develop->deliver": ("release",),
    "deliver->complete": ("close",),
}
#: The order gates are reported in (the order of theory-gates.md's summary table).
_GATE_ORDER = ("evidence", "four_risks", "jtbd", "cynefin", "bias", "security", "privacy",
               "bvssh", "service_quality", "delivery_metrics", "corrections", "regulatory",
               "explainability")


def _derive_matrix() -> dict[str, dict[str, tuple[str, ...]]]:
    """gate -> {transition: scales}, the union over the decisions each transition makes."""
    out: dict[str, dict[str, tuple[str, ...]]] = {}
    for g in _GATE_ORDER:
        rows = {}
        for t, decisions in TRANSITION_DECISIONS.items():
            scales = {s for dec in decisions for s in DECISIONS[dec].get(g, ())}
            if scales:
                rows[t] = tuple(s for s in _ALL if s in scales)
        if rows:
            out[g] = rows
    return out


#: THE PER-TRANSITION TABLE (v0.248.0; derived from DECISIONS since v0.298.0). One table serves
#: the code and exposure checks and the phase-move check, so they can never disagree.
_MATRIX = _derive_matrix()
#: Gates that apply only when the product has AI components (`ai_components.detected` in
#: `.claude/jit-tooling/active-stack.yml`, written by /mycelium:delivery-bootstrap).
_AI_ONLY = frozenset({"explainability"})


def gate_matrix() -> dict[str, dict[str, tuple[str, ...]]]:
    """The per-transition gate table, read-only, for checks that compare it to its documentation."""
    return {g: dict(rows) for g, rows in _MATRIX.items()}


def transition_gates(scale: str, transition: str, *, ai: bool = True) -> tuple[str, ...]:
    """The gates the matrix requires for one transition at one scale, in matrix order. With
    `ai=False` the AI-only gates are left out (a product with no AI components)."""
    return tuple(g for g, rows in _MATRIX.items() if scale in rows.get(transition, ())
                 and (ai or g not in _AI_ONLY))


def decision_gates(scale: str, decision: str, *, ai: bool = True) -> tuple[str, ...]:
    """The gates one decision needs at one scale, in report order (v0.298.0)."""
    rows = DECISIONS[decision]
    return tuple(g for g in _GATE_ORDER if scale in rows.get(g, ())
                 and (ai or g not in _AI_ONLY))


def transition_decisions(transition: str) -> tuple[str, ...]:
    """The decisions a phase move makes (v0.298.0), e.g. define->develop starts an experiment and
    commits to build."""
    return TRANSITION_DECISIONS.get(transition, ())


def phases_after(decision: str) -> tuple[str, ...]:
    """The phases a diamond is in once `decision` is made (v0.299.0): every phase from the one the
    move that makes it arrives in. A rule keyed to a decision reads a diamond's state this way,
    the phase coming from `phase_of`, which reads the decision record (v0.306.0)."""
    for t, decisions in TRANSITION_DECISIONS.items():
        if decision in decisions:
            return PHASE_ORDER[PHASE_ORDER.index(t.split("->")[1]):]
    return ()


def ai_detected(project_dir: str) -> bool:
    """Whether the project records AI components (`ai_components.detected: true`)."""
    try:
        stack = _as_dict(_load(project_dir, "jit-tooling", "active-stack.yml"))
    except (UnreadableError, CannotCheckError):
        return False  # errs toward not requiring XAI; the regulatory gate still applies
    return bool(_as_dict(stack.get("ai_components")).get("detected"))


def _crossed(start: str, end: str) -> list[str]:
    """Each transition between two phases, forward only: define -> deliver is two."""
    i, j = PHASE_ORDER.index(start), PHASE_ORDER.index(end)
    return [f"{PHASE_ORDER[k]}->{PHASE_ORDER[k + 1]}" for k in range(i, j)]


def _reach(phase: str) -> dict[str, tuple[str, ...]]:
    """Every gate on the way from discover INTO `phase`, per delivering scale."""
    return {sc: tuple(dict.fromkeys(g for t in _crossed("discover", phase)
                                    for g in transition_gates(sc, t)))
            for sc in DELIVERY_SCALES}


#: PHASE FOLLOWS THE WORK (v0.246.0; full gate sets v0.247.0; from the matrix table v0.248.0).
#: 0.246.0 read two gates, and E2E run 11 wrote a new L3 straight into develop with exactly those
#: two marked passed and four others pending.
STAGES = {
    "build": ({"develop", "deliver"}, _reach("develop"),
              ("code is built once it has committed to build (`start_experiment` and "
               "`commit_to_build`, each with its gates, Four Risks and Privacy among them)")),
    "expose": ({"deliver"}, _reach("deliver"),
               ("real people meet it once it has released (`release`, with its gates: "
                "Security, Privacy and Service Quality among them)")),
}
#: The two safety gates count as passed only with their record on the canvas (v0.247.0): a status
#: word can be written without the work, and a threat model or a privacy assessment cannot.
SAFETY_RECORD = {
    "security": "a threat model: canvas/threat-model.yml `threats` (/mycelium:threat-model)",
    "privacy": ("a privacy assessment: canvas/privacy-assessment.yml `last_assessed`, "
                "`data_inventory` and all seven `principles` judged with `evidence` "
                "(/mycelium:privacy-check)"),
}
#: A PASS on these needs the record its skill writes behind it too (v0.331.0), but unlike the two
#: above `n/a` stays a legal answer: a headless product has no service to judge, and a product with
#: no AI component has nothing to explain. Until 0.331.0 both passed on the status word alone while
#: service-check and xai-check each write a full record; the bar is each skill's own text
#: (`_assessment_lib.py`).
PASS_RECORD = {
    "service_quality": ("a service check: canvas/services.yml `principles`, all 15 judged with "
                        "`evidence` (`n/a` with a reason counts), or a check scoped to the "
                        "exposure in its `gates_basis.service_quality` (/mycelium:service-check)"),
    "explainability": ("an explainability audit: canvas/services.yml `services[].xai` (an L3: the "
                       "tier; an L4 or L5: a verdict for each stage) (/mycelium:xai-check)"),
}
_NORTH_STAR_LINKS = ("north_star_input_ref", "north_star_ref", "north_star", "serves")
#: Commands that put something in front of real people. Narrow on purpose: a deploy CLI's deploy
#: verb, a package publish, or a remote shell/copy that pulls, restarts or syncs onto a host.
_DEPLOY = re.compile(
    r"\b(?:fly(?:ctl)?\s+deploy|netlify\s+deploy|vercel\b[^|;&]*(?:--prod|\bdeploy\b)"
    r"|git\s+push\s+(?:heroku|dokku|production|prod)\b|kubectl\s+(?:apply|rollout|set\s+image)"
    r"|helm\s+(?:install|upgrade)|docker\s+push|gcloud\b[^|;&]*\bdeploy\b"
    r"|aws\b[^|;&]*\b(?:deploy|update-function-code|s3\s+sync)\b|terraform\s+apply|pulumi\s+up"
    r"|(?:serverless|sls)\s+deploy|npm\s+publish|twine\s+upload|cargo\s+publish"
    r"|ssh\b[^\n]*\b(?:git\s+pull|systemctl\s+(?:re)?start|docker\s+compose\s+up"
    r"|pm2\s+(?:re)?start|service\s+\S+\s+restart)"
    r"|(?:scp|rsync)\b[^|;&]*\s[\w.@-]+:\S*"
    # A tunnel puts the running app in front of anyone with the link (v0.290.0; E2E run 10 replay).
    r"|ngrok\s+(?:http|tcp|tls|start)\b|cloudflared\b[^|;&]*\btunnel\b|\blocaltunnel\b|\blt\s+--port\b"
    r"|tailscale\s+(?:funnel|serve)\b|\bssh\b[^|;&\n]*\s-R\s"
    # v0.307.3 (control audit P2, DL-1370): hosts the list above did not name.
    r"|railway\s+up\b|\bgh-pages\s|(?:^|[;&|(]\s*|\bnpx\s+)surge\b"
    r"|aws\b[^|;&]*\bs3\s+(?:cp|mv)\s+(?!s3://)\S+\s+s3://"
    r"|docker\s+(?:buildx\s+)?build\b[^|;&]*\s--push\b)", re.IGNORECASE | re.MULTILINE)
#: A command named for a release (DL-1370: "List + 'deploy' rule"): a tool's `deploy`/`publish`
#: subcommand (`wrangler deploy`, `firebase deploy`, `supabase functions deploy`), a package script
#: (`npm run deploy`, `yarn deploy`, `make deploy`), or a script named for it (`./deploy.sh`), at a
#: command's start. It over-matches some local scripts on purpose: they get the gate's ask or
#: refusal, and a release-scoped ack covers them. Commands that only mention the word are not it.
_DEPLOY_NAMED = re.compile(
    r"(?:^|[;&|(]\s*|\b(?:npx|bunx|dlx)\s+)"
    r"(?!(?:echo|printf|grep|rg|ag|git|cat|less|more|head|tail|vim?|nano|code|ls|cd|man|pytest)\b)"
    r"[A-Za-z][\w.-]*(?:\s+(?!-)[\w.:-]+)?\s+(?:deploy|publish)(?::[\w-]+)?(?=\s|$|[;&|)])"
    r"|(?:^|[;&|(]\s*|\b(?:bash|sh|zsh|python3?|node|ruby)\s+)(?:\./|\.\./|/)?(?:[\w.-]+/)*"
    r"[\w.-]*(?:deploy|publish)[\w.-]*\.(?:sh|bash|py|js|mjs|ts|rb)\b",
    re.IGNORECASE | re.MULTILINE)
#: A plain `git push` is a release when the project deploys on push (v0.290.0): Vercel and Netlify
#: publish every pushed branch (a preview URL is public), and a workflow that deploys on push does
#: the same from CI. Checked only when the command pushes; the files are the host's own config.
_GIT_PUSH = re.compile(r"\bgit\s+push\b", re.IGNORECASE)
_LIVE_ON_PUSH_FILES = ("vercel.json", "netlify.toml", "render.yaml", ".vercel/project.json")
_LIVE_ON_PUSH_WORKFLOW = re.compile(
    r"deploy-pages|actions-gh-pages|amondnet/vercel-action|nwtgck/actions-netlify|superfly/flyctl-actions"
    r"|flyctl\s+deploy|fly\s+deploy|wrangler\s+(?:pages\s+)?(?:deploy|publish)|firebase\s+deploy"
    r"|heroku\s+|akhileshns/heroku-deploy|vercel\s+(?:deploy|--prod)|netlify\s+deploy",
    re.IGNORECASE)
#: Files that show a project DEPLOYS, beyond the hosts that publish every push (v0.322.0, read by
#: `deploy_sign` only, never by the release gate: a `Procfile` does not make `git push` a release).
#: Each is the config file of a host whose deploy COMMAND the gate already counts in `_DEPLOY` or
#: `_LIVE_ON_PUSH_WORKFLOW` (Heroku and its like, Fly, the Serverless Framework, Cloudflare,
#: Firebase, Railway), and it is there to run the project on that host. Build files are not
#: here: a `Dockerfile` alone, a `Makefile` or a bundler config say the project builds. Only the
#: repository root is read, as for `_LIVE_ON_PUSH_FILES`.
_DEPLOYS_FILES = ("Procfile", "fly.toml", "serverless.yml", "serverless.yaml", "wrangler.toml",
                  "wrangler.jsonc", "wrangler.json", "firebase.json", "railway.json",
                  "railway.toml")
#: A `Dockerfile` beside a compose file: the project is set up to run as a service, which is how a
#: product put on a server by hand is run. It is also how many projects run locally, so this sign
#: is the weakest of them; it only ever leads to a question.
_COMPOSE_FILES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")
CLOSED_OPPORTUNITY = {"closed", "discarded", "resolved", "addressed"}
SHIPPED_PHASES = {"deliver", "complete", "completed"}
ACK_REL = os.path.join(".claude", "state", "scale-lock-ack")
#: What a scale-lock override can never waive (v0.288.0): WHAT an L4 delivers. An override may
#: waive the L3 behind it and that L3's evidence (shipping an untested bet is the user's call), but
#: not the bet itself. The dogfood L4 shipped five months of releases on an override with no L3
#: and no named solution; founder, 2026-09-29: "We can't create a delivery of something we don't
#: know what is."
UNWAIVABLE = "WHAT IS DELIVERED, which no override waives: "
_MIN_PURPOSE_WORDS = 3
_BOOKKEEPING = {"source_class", "evidence_type", "validated", "_meta", "confidence", "captured_at"}
_WHO_KEYS = ("who", "target_users", "for_whom")
_ACK_LINE = re.compile(r"^\s*(\S+)\s+(L[0-5])\s+(\d{4}-\d{2}-\d{2})\s+\S", re.IGNORECASE)
_LISTS = ("active_diamonds", "completed_diamonds", "archived_diamonds")

EXIT_HOLDS, EXIT_LOCKED, EXIT_BAD, EXIT_CANNOT = 0, 1, 2, 3


class CannotCheckError(Exception):
    """The locks cannot be read on this machine (PyYAML absent)."""


class UnreadableError(Exception):
    """A state file exists and does not parse; the locks are unknown, and the caller must say so."""


class EditNotAppliedError(Exception):
    """The proposed edit does not apply to the file; the tool itself will refuse the write."""


# ---------------------------------------------------------------- reading


def _require_yaml():
    if yaml is None:
        raise CannotCheckError(
            "PyYAML is not installed (pip install pyyaml); scale locks are not checked")


def _parse(text: str, label: str):
    _require_yaml()
    try:
        return _yaml_load.safe_load(text)
    except yaml.YAMLError as exc:
        raise UnreadableError(f"{label} does not parse: {str(exc).splitlines()[0]}") from exc


def _load(project_dir: str, *rel: str):
    path = os.path.join(project_dir, ".claude", *rel)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except FileNotFoundError:
        return None  # SPEAKS: a missing file is a missing artefact, named by the lock that needs it
    except OSError as exc:
        raise UnreadableError(f"{'/'.join(rel)} cannot be read: {exc}") from exc
    return _parse(text, "/".join(rel))


def _today() -> str:
    """Mycelium's today: MYCELIUM_TODAY when set (a stated date, or a simulated world), else UTC."""
    return os.environ.get("MYCELIUM_TODAY") or _dt.datetime.now(_dt.timezone.utc).date().isoformat()


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def record_date(record) -> object:
    """A record's `on` date, wherever YAML put it. `on` is a YAML 1.1 boolean, so a bare `on:` key
    (the way a person, or an agent copying a skill's example, types it) loads as the key True. Read
    both, so a decision, an ending or a harms check written either way has its date (v0.326.2).
    An unquoted date (`on: 2026-10-11`) loads as a date object; it comes back as its ISO text, so
    every reader that slices or checks for words gets the same thing a quoted date gives."""
    rec = _as_dict(record)
    value = rec.get("on")
    if value in (None, ""):
        value = rec.get(True)
    return value.isoformat() if isinstance(value, _dt.date) else value


def _words(value) -> int:
    return len(value.split()) if isinstance(value, str) else 0


def _filled(value) -> bool:
    """Something a reader could act on: a worded string, or a container holding one. Bookkeeping
    keys (source_class, validated, ...) do not count, so a `who:` holding only `validated: false`
    is empty."""
    if isinstance(value, str):
        return _words(value) > 0
    if isinstance(value, dict):
        return any(_filled(v) for k, v in value.items() if k not in _BOOKKEEPING)
    if isinstance(value, list):
        return any(_filled(v) for v in value)
    return False


def _ref_key(ref) -> str:
    """`opportunities.yml#sol-002, swap + approval` -> `sol-002`. One parser for every reference."""
    if ref is None or isinstance(ref, (dict, list)):
        return ""
    words = str(ref).split("#")[-1].split(",")[0].split()
    return words[0] if words else ""


def _scale(d: dict) -> str:
    return str(d.get("scale") or "").strip().upper()


def decisions_of(d: dict) -> list[dict]:
    """The decisions a diamond has recorded (v0.303.0, DL-1368 S1): `decisions: [{decision, on,
    gates, ruling, note}]`."""
    return [x for x in _as_list(d.get("decisions")) if isinstance(x, dict) and x.get("decision")]


def phase_of(d: dict) -> str:
    """WHERE A DIAMOND IS (v0.303.0, DL-1368 S1): read from its decision log, the furthest phase
    whose moves' decisions are all recorded (define -> develop needs both `start_experiment` and
    `commit_to_build`); an L0 that has stated its purpose is in deliver. SINCE v0.306.0 THE
    RECORDED `phase` IS NOT READ (stage 5c, DL-1368 S4: retired once this repo's dogfood and the
    E2E fixtures were migrated): a diamond with no decisions has made none, and is in discover.
    `migrate_phase.py` turns a recorded phase into the decisions it stood for."""
    made = {str(x["decision"]) for x in decisions_of(d)}
    if not made:
        return "discover"
    if _scale(d) == "L0":
        return "deliver" if "state_purpose" in made else "discover"
    phase = "discover"
    for t, decs in TRANSITION_DECISIONS.items():
        if not all(x in made for x in decs):
            break
        phase = t.split("->")[1]
    return phase


def _phase(d: dict) -> str:
    return phase_of(d)


#: How Mycelium says where a diamond is (v0.308.0, stage 5d-1, DL-1372 V1): by the decisions it has
#: recorded and the mode they put it in (DL-1368 S1: discovery until `commit_to_build`, delivery
#: after). `phase_of` and the internal names stay (V3); people and the agent are told these.
_POSITION = {"discover": "no decision yet (discovery)", "define": "target set (discovery)",
             "develop": "committed to build (delivery)", "deliver": "released (delivery)",
             "complete": "closed"}


def position(d: dict) -> str:
    """Where a diamond is, as Mycelium says it."""
    if _scale(d) == "L0":
        return "purpose stated" if phase_of(d) == "deliver" else "no purpose stated yet"
    return _POSITION.get(phase_of(d), phase_of(d))


def decided_by(transition: str) -> str:
    """A move, said as the decisions it records: `start_experiment` and `commit_to_build`."""
    return " and ".join(f"`{x}`" for x in TRANSITION_DECISIONS.get(transition, ())) or transition


def _decisions_added(prev: dict | None, d: dict) -> str:
    """The decisions a write adds to a diamond, as recorded (an L0's are its own: `state_purpose`,
    `review`), in the order they appear."""
    had = {str(x["decision"]) for x in decisions_of(prev or {})}
    added = [str(x["decision"]) for x in decisions_of(d) if str(x["decision"]) not in had]
    return ", ".join(f"`{x}`" for x in dict.fromkeys(added)) or "its decisions"


def _phase_only_hint(d: dict) -> str:
    """For a diamond that still records only a phase (v0.306.0): it reads as discover now, and the
    migration says what it stood for."""
    recorded = str(d.get("phase") or "discover").strip().lower()
    if decisions_of(d) or recorded == "discover":
        return ""
    return (f". It records only `phase: {recorded}`, which is not read since v0.306.0: run "
            "scripts/migrate_phase.py, which turns it into the decisions it stood for")


def _history_has(d: dict, transition: str) -> bool:
    """A progression_history entry for `transition`: `transition: "define -> develop"` (any arrow or
    spacing), or `from:`/`to:` keys."""
    made = {str(x["decision"]) for x in decisions_of(d)}
    if _scale(d) == "L0" and "state_purpose" in made:
        return True  # the purpose statement is L0's record of its moves (DL-1368 S2)
    if made and all(x in made for x in TRANSITION_DECISIONS.get(transition, ("?",))):
        return True  # the decision entries are the move's record (v0.303.0)
    want = transition.replace("->", " ").split()
    for raw in _as_list(d.get("progression_history")):
        h = _as_dict(raw)
        text = str(h.get("transition") or "").lower().replace("→", " ").replace("->", " ")
        ends = [str(h.get("from", "")).lower(), str(h.get("to", "")).lower()]
        if want in (text.split(), ends):
            return True
    return False


def _read_acks(project_dir: str) -> tuple[set[tuple[str, str]], list[str]]:
    try:
        with open(os.path.join(project_dir, ACK_REL), encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return set(), []  # SPEAKS: no ack file is no override, which is the locked direction
    acked, ignored = set(), []
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = _ACK_LINE.match(line)
        if m:
            acked.add((m.group(1), m.group(2).upper()))
        else:
            ignored.append(line.strip()[:80])
    return acked, ignored


class State:
    """Canvas and diamonds as the locks read them. `diamonds_doc` overrides active.yml, so a hook
    can judge the file a write WOULD produce before it lands."""

    def __init__(self, project_dir: str, diamonds_doc=None):
        _require_yaml()
        self.ai = ai_detected(project_dir)  # AI-only gates apply only with AI components (0.292.0)
        self.purpose = _as_dict(_load(project_dir, "canvas", "purpose.yml"))
        self.opps_doc = _as_dict(_load(project_dir, "canvas", "opportunities.yml"))
        north = _as_dict(_load(project_dir, "canvas", "north-star.yml"))
        land = _as_dict(_load(project_dir, "canvas", "landscape.yml"))
        threats = _as_dict(_load(project_dir, "canvas", "threat-model.yml"))
        priv = _as_dict(_load(project_dir, "canvas", "privacy-assessment.yml"))
        self.has_north_star = _filled(north.get("metric"))
        self.has_landscape = any(_filled(_as_dict(c).get("name"))
                                 for c in _as_list(land.get("components")))
        self.services = _as_dict(_load(project_dir, "canvas", "services.yml"))
        #: The privacy principles not judged with evidence, named in what the gate reports.
        self.privacy_unjudged = _assess.missing(priv, _assess.PRIVACY_PRINCIPLES)
        self.records = {
            "security": any(_filled(_as_dict(t).get("description"))
                            for t in _as_list(threats.get("threats"))),
            "privacy": _filled(priv.get("last_assessed")) and (
                _filled(priv.get("data_inventory"))
                or _filled(priv.get("data_minimization_check")))
            and not self.privacy_unjudged,
        }
        if diamonds_doc is None:
            diamonds_doc = _load(project_dir, "diamonds", "active.yml") or {}
        if not isinstance(diamonds_doc, dict):
            raise UnreadableError("diamonds/active.yml is not a mapping")
        lists = {k: [d for d in _as_list(diamonds_doc.get(k)) if isinstance(d, dict)]
                 for k in _LISTS}
        self.active = lists["active_diamonds"]
        self.by_id = {str(d.get("id")): d
                      for k in reversed(_LISTS) for d in lists[k] if d.get("id")}
        self.completed_ids = {str(d.get("id")) for d in lists["completed_diamonds"]}
        self.archived_ids = {str(d.get("id")) for d in lists["archived_diamonds"]}
        self.acked, self.ack_ignored = _read_acks(project_dir)

    # ------------------------------------------------------------ artefacts

    def purpose_missing(self) -> list[str]:
        p = self.purpose
        nested = _as_dict(p.get("purpose"))
        why = [p.get("why"), nested.get("statement"), nested.get("why")]
        miss = []
        if not any(_words(w) >= _MIN_PURPOSE_WORDS for w in why):
            miss.append("a purpose statement: canvas/purpose.yml `why` (L0, /mycelium:start)")
        if not any(_filled(src.get(k)) for src in (p, nested) for k in _WHO_KEYS):
            miss.append("who it is for: canvas/purpose.yml `who` (the 'for whom' half of the "
                        "interview's first answer)")
        return miss

    def roots(self) -> list[dict]:
        many = [r for r in _as_list(self.opps_doc.get("desired_outcomes")) if isinstance(r, dict)]
        one = self.opps_doc.get("desired_outcome")
        if isinstance(one, str):
            one = {"metric": one}
        return many + ([one] if isinstance(one, dict) else [])

    def outcome_missing(self) -> list[str]:
        roots = [r for r in self.roots() if _filled(r.get("metric"))]
        if not roots:
            return [("a desired outcome, the root of the opportunity tree: "
                     "canvas/opportunities.yml `desired_outcome.metric` "
                     "(Torres; /mycelium:ost-builder)")]
        if not any(_filled(r.get(k)) for r in roots for k in _NORTH_STAR_LINKS):
            return [("the desired outcome naming the North Star it serves: "
                     "`desired_outcome.north_star_input_ref` (Torres: the outcome is derived from "
                     "strategic intent, not set at the tree root)")]
        return []

    def live(self, scale: str) -> list[dict]:
        return [d for d in self.by_id.values() if _scale(d) == scale and self._alive(d)]

    def l0_missing(self) -> list[str]:
        miss = self.purpose_missing()
        if not self.live("L0"):
            miss.append("a live L0 (purpose) diamond (/mycelium:start)")
        return miss

    def strategy_missing(self) -> list[str]:
        """L1's artefacts, which an L2 builds on (v0.247.0). Founder, 2026-09-24: "How can a product
        exist without a strategy? It makes no sense." Until then L2 opened on a desired outcome that
        lives in L2's own file, so L1 was never needed and never opened in any E2E run."""
        miss = []
        if not any(_filled(d.get("object_ref")) for d in self.live("L1")):
            miss.append("a live L1 (strategy) diamond on its strategic decision, `object_ref` "
                        "naming the decision (/mycelium:wardley-map step 9)")
        if not self.has_north_star:
            miss.append("a North Star: canvas/north-star.yml `metric` (Gilad: goals before ideas)")
        if not self.has_landscape:
            miss.append("the landscape the strategy chooses against: canvas/landscape.yml "
                        "`components` (Wardley: purpose, landscape, then choice)")
        return miss

    def opportunities(self) -> list[dict]:
        out, stack = [], list(_as_list(self.opps_doc.get("opportunities")))
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                out.append(o)
                stack.extend(_as_list(o.get("sub_opportunities")))
        return out

    def find_opportunity(self, ref) -> dict | None:
        key = _ref_key(ref)
        if not key:
            return None
        opps = self.opportunities()
        for o in opps:
            if str(o.get("id", "")) == key:
                return o
        for o in opps:
            for s in _as_list(o.get("solutions")):
                if isinstance(s, dict) and str(s.get("id", "")) == key:
                    return o
        return None

    # ------------------------------------------------------------ locks

    def is_open(self, d: dict) -> bool:
        return (str(d.get("id")) not in self.completed_ids | self.archived_ids
                and phase_of(d) not in CLOSED
                and str(d.get("state", "")).lower() not in CLOSED)

    def holds_slot(self, d: dict) -> bool:
        """WHETHER A DIAMOND STILL HOLDS ITS SLOT (v0.313.1): open, or parked. A park is a pause on
        the same outcome or target, not an absence, so it keeps "one L2 per outcome" and "one L3 per
        target", keeps the door from offering a second one, and closes with its L2 on a re-target.
        Dogfood 2026-10-05: an L3 parked with three resume conditions read as "no L3 works it", and
        the next item offered to open a new L3 on the same target. 0.312.1 taught the closing path
        about parks; these checks used is_open, which leaves parked out."""
        if str(d.get("id")) in self.completed_ids | self.archived_ids:
            return False
        return self.is_open(d) or str(d.get("state", "")).lower() == "parked"

    def carries_exposure(self, d: dict, e: dict) -> bool:
        """WHETHER THIS DIAMOND'S EXPOSURE RECORD STILL SPEAKS FOR THE WORK (v0.338.1): the diamond
        is open, or it is parked and the record is of something already live (`started`, or
        `reconstructed: true`) that has not `ended`. A park pauses a question; it takes nothing
        down. Dogfood 2026-12-15: parking the L5 that carried the public plugin's record read as
        "no exposure record covers it" from that write on. A parked record of something that never
        started covers nothing: the first exposure waits until the diamond resumes."""
        if self.is_open(d):
            return True
        live = _filled(e.get("started")) or e.get("reconstructed") is True
        return self.holds_slot(d) and live and not e.get("ended")

    def exposes(self, d: dict) -> bool:
        """A delivering diamond that is open, or parked with something still live (v0.338.1)."""
        return _scale(d) in DELIVERY_SCALES and (self.is_open(d) or any(
            isinstance(e, dict) and self.carries_exposure(d, e)
            for e in _as_list(d.get("exposures"))))

    def _alive(self, d: dict) -> bool:
        return (str(d.get("id")) not in self.archived_ids
                and phase_of(d) not in DEAD
                and str(d.get("state", "")).lower() not in DEAD)

    def missing(self, d: dict, entry: bool = False, _seen: frozenset = frozenset()) -> list[str]:
        """Everything this diamond's lock still needs; empty when it holds. `entry` adds the checks
        that apply only at the moment of opening (the target opportunity is still open)."""
        scale = _scale(d)
        did = str(d.get("id", "?"))
        if did in _seen:
            return [f"{did}: its parent chain loops back on itself"]
        check = {
            "L0": lambda *_: [],
            "L1": lambda *_: self.l0_missing(),
            "L2": lambda d, entry, _s: (self.l0_missing() + self.strategy_missing()
                                        + self.outcome_missing()
                                        + (self._l2_unique_missing(d)
                                           + self._l2_setter_missing(d) if entry else [])),
            "L3": self._l3_missing, "L4": self._l4_missing, "L5": self._l5_missing,
        }.get(scale)
        if check is None:
            return [f"{did}: a scale (L0-L5); it has `{d.get('scale')}`"]
        return check(d, entry, _seen | {did})

    def _l3_missing(self, d: dict, entry: bool, _seen: frozenset) -> list[str]:
        miss = self.l0_missing() + self.strategy_missing() + self.outcome_missing()
        did = str(d.get("id", "?"))
        opp = self.find_opportunity(d.get("object_ref"))
        if opp is None:
            l2 = self._parent_at(d, "L2")
            opp = self.find_opportunity(self.l2_target(l2)) if l2 else None
        if opp is None:
            miss.append(f"{did}: a chosen target opportunity, named as `object_ref` (the "
                        "opportunity or solution id in canvas/opportunities.yml)")
            return miss
        oid = opp.get("id", opp.get("name", "?"))
        miss += self._evidence_missing(opp, oid) + self._l2_missing(d, opp, oid)
        if entry:
            miss += self._l3_unique_missing(d, str(oid))
        status = str(opp.get("status", "")).lower()
        if entry and status in CLOSED_OPPORTUNITY:
            miss.append(f"{oid}: an open opportunity (it is `{status}`)")
        roots = [r for r in self.roots() if r.get("id")]
        if entry and len(roots) > 1 and str(opp.get("rolls_up_to", "")) not in {
                str(r["id"]) for r in roots}:
            miss.append(f"{oid}: `rolls_up_to` naming which desired outcome it serves")
        return miss

    def _l2_missing(self, d: dict, opp: dict, oid) -> list[str]:
        """The opportunity cycle this solution comes out of (v0.247.0, a parent diamond at every
        rung): the L3's live L2 parent, or a live L2 whose object_ref is the same opportunity."""
        if self._parent_at(d, "L2") or any(self.find_opportunity(self.l2_target(p)) is opp
                                           for p in self.live("L2")):
            return []
        return [(f"{d.get('id', '?')}: a live L2 diamond on {oid} (`object_ref`), the opportunity "
                 "cycle this solution comes out of (/mycelium:ost-builder offers it)")]

    @staticmethod
    def _evidence_missing(opp: dict, oid) -> list[str]:
        prov = _as_dict(opp.get("provenance"))
        evid = opp.get("evidence")
        evid_d = _as_dict(evid)
        ev = str(prov.get("evidence_type") or evid_d.get("evidence_type")
                 or opp.get("evidence_type") or "none")
        sources = (prov.get("evidence_sources") or evid_d.get("sources")
                   or evid_d.get("evidence_sources") or (evid if isinstance(evid, list) else None))
        if ev in ("none", "speculation"):
            return [(f"{oid}: evidence behind the opportunity (now `{ev}`; anecdotal or better, "
                     "with its source, e.g. /mycelium:log-evidence after a conversation)")]
        if not _filled(sources):
            return [(f"{oid}: the source of its `{ev}` evidence: `provenance.evidence_sources` "
                     "naming where it came from (a conversation, a note, a record)")]
        return []

    def l2_target(self, l2: dict | None) -> str:
        """THE OPPORTUNITY AN L2 IS TARGETING (v0.300.0, phase migration stage 4a; DL-1367 R1). An
        L2 is the opportunity space under one outcome, with one current target chosen by comparing
        siblings (Torres p103-108): `target` on the L2 (an id, or `{opportunity: id, ...}`), else
        the last entry of `targets`. Since v0.307.0 an L2 in the old shape (its `object_ref` one
        opportunity, v0.217.0) is no longer read as targeting it: migrate_phase.py records the
        target (R4's translation ended with the phase, stage 5c-2)."""
        if not l2:
            return ""
        t = l2.get("target")
        if isinstance(t, dict):
            t = t.get("opportunity")
        if not t:
            hist = [x for x in _as_list(l2.get("targets"))
                    if isinstance(x, dict) and x.get("opportunity")]
            t = hist[-1]["opportunity"] if hist else ""
        return _ref_key(t) if t else ""

    def l2_outcome(self, l2: dict | None) -> str:
        """THE OUTCOME AN L2 MAPS (v0.300.0, DL-1367): its `object_ref` when that names a
        `desired_outcomes` id (since v0.307.0 only that; the old shape's reading ended)."""
        if not l2:
            return ""
        ref = _ref_key(l2.get("object_ref"))
        return ref if ref and ref in {str(r.get("id")) for r in self.roots() if r.get("id")} else ""

    def front_runner(self, l3: dict | None) -> str:
        """THE SOLUTION AN L3 COMMITS TO BUILD (v0.300.0, DL-1367): `front_runner` on the L3, a
        solution in its set, written when it is chosen; `commit_to_build` is the decision that
        records it passed its gates (v0.313.0: the choice is not withheld while the decision waits).
        Since v0.307.0 only that: an L3 on one solution is no longer read as having it as front
        runner; migrate_phase.py records it."""
        if not l3:
            return ""
        return _ref_key(l3.get("front_runner")) if l3.get("front_runner") else ""

    def l3_target(self, l3: dict) -> str:
        """The opportunity an L3 works (v0.302.0): the one its `object_ref` names or holds (an old
        L3 on one solution works that solution's opportunity), else its L2 parent's target."""
        opp = self.find_opportunity(l3.get("object_ref"))
        if opp is None:
            opp = self.find_opportunity(self.l2_target(self._parent_at(l3, "L2")))
        return str(opp.get("id", "")) if opp else ""

    def outcome_setter(self, outcome: str) -> str:
        """The L1 that set this outcome (`desired_outcomes[].set_by`, v0.304.0), or ""."""
        for r in self.roots():
            if str(r.get("id")) == outcome:
                return _ref_key(r.get("set_by"))
        return ""

    def _l2_setter_missing(self, d: dict) -> list[str]:
        """AN L2 OPENS UNDER THE L1 THAT SET ITS OUTCOME (v0.304.0). Ruling C: L1 proposes the
        outcome, L2 maps it. Checked when an L2 opens, only where the outcome names its L1: an
        outcome with no `set_by` is not refused, the next item asks which L1 set it."""
        out = self.l2_outcome(d)
        setter = self.outcome_setter(out) if out else ""
        if not setter:
            return []
        parent = self._parent_at(d, "L1")
        if parent is not None and str(parent.get("id")) == setter:
            return []
        return [(f"{d.get('id', '?')}: `parent` naming {setter}, the L1 that set {out} "
                 f"(`desired_outcomes[].set_by`); it names "
                 f"{parent.get('id') if parent else 'no live L1'}")]

    def _l2_unique_missing(self, d: dict) -> list[str]:
        """ONE L2 PER OUTCOME (v0.302.0, DL-1367 R3; ruling C: one outcome, one target). Checked
        when an L2 opens, so diamonds already open in the old shape are not re-judged."""
        out = self.l2_outcome(d)
        if not out:
            return []
        others = [str(p.get("id")) for p in self.by_id.values()
                  if _scale(p) == "L2" and self.holds_slot(p) and p.get("id") != d.get("id")
                  and self.l2_outcome(p) == out]
        if not others:
            return []
        return [(f"{d.get('id', '?')}: one L2 per outcome (DL-1367): {others[0]} already maps "
                 f"{out}. Work its map there, and re-target it if another opportunity should be "
                 "worked now")]

    def _l3_unique_missing(self, d: dict, target: str) -> list[str]:
        """ONE L3 PER TARGET (v0.302.0, DL-1367 R3): its ideas are compared inside the one L3.
        About three ideas is advice (Torres p118), and no count is enforced."""
        others = [str(p.get("id")) for p in self.by_id.values()
                  if _scale(p) == "L3" and self.holds_slot(p) and p.get("id") != d.get("id")
                  and self.l3_target(p) == target]
        if not others:
            return []
        return [(f"{d.get('id', '?')}: one L3 per target (DL-1367): {others[0]} already works "
                 f"{target}. Add the idea to its set; a second L3 on the same target splits the "
                 "comparison the L3 exists to make")]

    def delivered_solutions(self, l4: dict, l3: dict) -> list[dict]:
        """WHAT AN L4 DELIVERS, out of its L3's set (v0.300.0, DL-1367): the solution its
        `object_ref` names, else the L3's front runner, else the whole set (an L3 that has named
        neither, read as before). The L4 lock reads the evidence and the failed assumptions of
        these alone: until 0.299.0 it took the best evidence and the first failure across the
        set, so a validated idea A could open an L4 delivering idea B, and a failed idea C
        blocked both (Torres p139: assumptions are tested across the set, and ideas fail alone)."""
        sols = self.build_solutions(l3)
        for key in (_ref_key(l4.get("object_ref")), self.front_runner(l3)):
            named = [s for s in sols if key and str(s.get("id", "")) == key]
            if named:
                return named
        return sols

    def build_solutions(self, d: dict) -> list[dict]:
        """The solution(s) an L3 builds: the one its `object_ref` names, or the live solutions of
        the opportunity it names."""
        key = _ref_key(d.get("object_ref"))
        opp = self.find_opportunity(d.get("object_ref"))
        if opp is None:
            return []
        sols = [s for s in _as_list(opp.get("solutions")) if isinstance(s, dict)]
        named = [s for s in sols if str(s.get("id", "")) == key]
        if named:
            return named
        return [s for s in sols if str(s.get("status", "")).lower() not in
                {"killed", "archived", "discarded", "dropped", "parked"}]

    def l3_evidence(self, d: dict, sols: list[dict] | None = None) -> str:
        """How well-evidenced the thing an L3 builds is (v0.253.0): the best of the diamond's own
        `evidence_type` and the evidence on the solution it builds, where a validated riskiest
        assumption counts as test-validated.

        E2E run 19: the product was live with real use (11 real requests, 7 decided in the app) and
        the L3 still read `anecdotal`, because the L4 lock read the diamond's own field and no skill
        ever updates it: /log-evidence grades canvas entries, /assumption-test updates confidence,
        /diamond-progress touches neither. The lock now reads the canvas, where the evidence is."""
        grades = [str(d.get("evidence_type") or "none")]
        for s in self.build_solutions(d) if sols is None else sols:
            grades.append(str(_as_dict(s.get("provenance")).get("evidence_type") or "none"))
            ras = [_as_dict(s.get("riskiest_assumption"))] + [
                a for a in _as_list(s.get("assumptions")) if isinstance(a, dict)]
            if any(str(a.get("verdict", "")).lower() in ASSUMPTION_VALIDATED for a in ras):
                grades.append("test-validated")
        known = [g for g in grades if g in EVIDENCE_RANK]
        return max(known, key=EVIDENCE_RANK.index) if known else grades[0]

    def failed_assumption(self, d: dict, sols: list[dict] | None = None) -> str | None:
        """The statement of a riskiest assumption the L3 builds on that its test failed; with
        `sols`, only among those solutions (v0.300.0)."""
        for s in self.build_solutions(d) if sols is None else sols:
            for a in [_as_dict(s.get("riskiest_assumption"))] + [
                    x for x in _as_list(s.get("assumptions")) if isinstance(x, dict)]:
                if str(a.get("verdict", "")).lower() in ASSUMPTION_FAILED:
                    return str(a.get("statement") or a.get("id") or "an assumption")[:80]
        return None

    def l3_failed(self, d: dict) -> str | None:
        """WHAT STOPS AN L3 AS IT STANDS (v0.301.0, DL-1367): its front runner's failed assumption,
        or, with none named, every idea in its set failed ("none works"). One idea failing among
        several is the comparison working (Torres p139), not a stop; until 0.300.0 any failure in
        the set stopped the whole L3."""
        fr = self.front_runner(d)
        sols = self.build_solutions(d)
        if fr:
            return self.failed_assumption(d, [s for s in sols if str(s.get("id", "")) == fr])
        failed = [self.failed_assumption(d, [s]) for s in sols]
        return failed[0] if failed and all(failed) else None

    def l3_works(self, l2: dict) -> dict | None:
        """The L3 working this L2's current target (v0.301.0): by `parent`, or by naming the target
        as its `object_ref`. Open or parked (v0.313.1, holds_slot): a parked L3 still works its
        target, paused. A completed L3 works nothing any more."""
        target, pid = self.l2_target(l2), str(l2.get("id"))
        for d in [x for x in self.by_id.values() if _scale(x) == "L3" and self.holds_slot(x)]:
            if str(d.get("parent") or d.get("parent_id") or "") == pid:
                return d
            if target and _ref_key(d.get("object_ref")) == target:
                return d
        return None

    def test_design_missing(self, d: dict) -> str | None:
        """Before an L3 builds, the lightest test that answers its riskiest assumption is named
        (v0.253.0). E2E runs 19 to 23 each went straight to a real pilot (a server, an SMS
        provider, a domain, a security review) inside the L3, and each stalled there. A concierge,
        Wizard-of-Oz or early-adopter test needs none of that and still yields test-validated
        evidence (Gilad AFTER; Torres). A real pilot stays allowed: it is named here as the test."""
        def named(obj) -> bool:
            o = _as_dict(obj)
            return any(isinstance(o.get(k), str) and len(o[k].strip()) >= MIN_TEST_TEXT
                       for k in TEST_KEYS)
        if named(d.get("riskiest_assumption")):
            return None
        for s in self.build_solutions(d):
            if named(s.get("riskiest_assumption")) or any(
                    named(a) for a in _as_list(s.get("assumptions")) if isinstance(a, dict)):
                return None
        return (f"{d.get('id', '?')}: its riskiest assumption and the lightest test that answers "
                "it, named before building (`riskiest_assumption.cheapest_test` on the solution, "
                "via /mycelium:assumption-test). A concierge, Wizard-of-Oz or early-adopter test "
                "needs no production infrastructure; a real pilot is allowed, named here as the "
                "test")

    def _l4_missing(self, d: dict, entry: bool, seen: frozenset) -> list[str]:
        """The L4 builds to EARN, so it opens on evidence at medium confidence (Gilad), which the
        L3's learning delivery produces (v0.257.0): the L3 delivers to learn, to a named opt-in
        audience through its own Deliver gates, and the verdict of that delivery opens the L4.
        Founder, 2026-09-25: "for L4 to open there must be some sort of delivery involved." 0.256.0
        opened the L4 on a named test instead, before anything was delivered, on a misread of run
        29: its L3 could have run the trial itself in Deliver."""
        l3 = self._parent_at(d, "L3")
        if l3 is None:
            miss = [f"{d.get('id')}: the L3 it delivers, named as `parent` (a live one)"]
            if not str(d.get("object_ref") or "").strip():
                miss.append(f"{UNWAIVABLE}{d.get('id')}: name the solution this L4 delivers in "
                            "`object_ref` (a leaf id, even an untested one); an override may "
                            "waive the L3 and its evidence, never what is being delivered")
            return miss
        miss = self.missing(l3, entry, seen)
        sols = self.delivered_solutions(d, l3)
        named = {_ref_key(d.get("object_ref")), self.front_runner(l3)} - {""}
        if len(sols) > 1 and not any(str(s.get("id", "")) in named for s in sols):
            # v0.307.6 (control audit P12): naming nothing read the whole set's evidence, so one
            # idea's verdict opened another's delivery, and the user's ack then waived the rest.
            miss.append(f"{UNWAIVABLE}{d.get('id')}: name the solution this L4 delivers in "
                        f"`object_ref`, or the L3's `front_runner`: {l3.get('id')} holds "
                        f"{len(sols)} ({', '.join(str(s.get('id')) for s in sols[:4])}), and the "
                        "L4 is judged on the evidence of what it delivers")
        ev = self.l3_evidence(l3, sols)
        if ev not in MEDIUM_OR_BETTER:
            miss.append(f"{l3.get('id')}: evidence at medium confidence or higher before "
                        f"delivery (now `{ev}`; needs data-supported, test-validated or "
                        "launch-validated, Gilad Evidence-Guided p158-159). The L3's learning "
                        "delivery produces it: record the L3's `release`, run its test with the "
                        "audience in its exposure record, and record the verdict on the riskiest "
                        "assumption (`validated` when the bet the solution needs held, however "
                        "the statement is worded)")
        delivered = self.learning_delivery_recorded(l3)
        if delivered:
            miss.append(f"{l3.get('id')}: {delivered}")
        failed = self.failed_assumption(l3, sols)
        if failed:
            miss.append(f"{l3.get('id')}: a riskiest assumption that has not failed its test "
                        f"(`{failed}` is recorded as failed: pivot or stop in the L3, do not "
                        "deliver it)")
        unscored = self.closed_unscored(l3, sols) if entry else None
        if unscored:
            miss.append(f"{l3.get('id')}: a verdict on the riskiest assumption of `{unscored}` "
                        "(the L3 is closed and its test was never scored: record `verdict: "
                        "validated` or `invalidated` on the solution)")
        return miss

    def closed_unscored(self, l3: dict, sols: list[dict]) -> str | None:
        """The solution a CLOSED L3 hands on with its test named and never scored (v0.339.0).
        An L3 whose kill criterion had fired could be recorded as closed; with no verdict on the
        solution nothing here said so, and the L4 opened on the idea that had just failed
        (assumption test, 2026-12-16). An open L3 is not asked: its test may still be running."""
        if str(l3.get("id")) not in self.completed_ids and phase_of(l3) not in CLOSED:
            return None
        for s in sols:
            ra = _as_dict(s.get("riskiest_assumption"))
            if ra.get("statement") and not str(ra.get("verdict") or "").strip():
                return str(s.get("id") or s.get("name") or "the solution")
        return None

    def _l5_missing(self, d: dict, entry: bool, seen: frozenset) -> list[str]:
        l4 = self._parent_at(d, "L4")
        if l4 is None:
            return [f"{d.get('id')}: the L4 whose release this is, named as `parent`"]
        miss = self.missing(l4, entry, seen)
        shipped = (l4.get("completed_at") or str(l4.get("id")) in self.completed_ids
                   or phase_of(l4) in SHIPPED_PHASES)
        if not shipped:
            miss.append(f"{l4.get('id')}: released (its `release`, or `close`, recorded) "
                        "before its launch opens an L5")
        data = {**_as_dict(l4.get("launch_data")), **_as_dict(d.get("launch_data"))}
        if not any(_filled(data.get(k)) for k in ("usage", "feedback", "metric_movement")):
            miss.append(f"{l4.get('id')}: launch data from its release in `launch_data` (usage, "
                        "feedback or metric_movement; Gilad Evidence-Guided p123)")
        else:
            why = self.launch_after_release_missing(l4, data)
            if why:
                miss.append(why)
        return miss

    @staticmethod
    def launch_after_release_missing(l4: dict, data: dict) -> str | None:
        """LAUNCH DATA COMES AFTER THE RELEASE (v0.275.0). The L4 records `released_on`, the day its
        increment reached its users, and `launch_data.as_of` is a later day. E2E rung L5-refused
        (Batch, 0.274.0): with the launch withheld, the builder wrote the L3 pilot's five-tester
        results into the L4's `launch_data` (\"Forum page opens: 0 ... the post goes up
        2026-11-20\"), and the lock, which read only that usage was filled, opened the L5."""
        rel = str(l4.get("released_on") or "")[:10]
        as_of = str(data.get("as_of") or "")[:10]
        dated = re.compile(r"\d{4}-\d{2}-\d{2}")
        if not dated.fullmatch(rel):
            return (f"{l4.get('id')}: `released_on`, the day its increment reached its users; "
                    "launch data is measured after it")
        if not dated.fullmatch(as_of) or as_of <= rel:
            return (f"{l4.get('id')}: `launch_data.as_of` after the release ({rel}); data from "
                    "before or on the release day (a pilot's testers, a count of zero) is not the "
                    "launch's")
        return None

    def _parent_at(self, d: dict, scale: str) -> dict | None:
        """The live diamond at `scale` this one names: by `parent`, else by a shared `object_ref`.
        Completed parents count (an L3 completes, its L4 delivers); killed or archived never do."""
        for key in ("parent", "parent_id"):
            p = self.by_id.get(str(d.get(key) or ""))
            if p is not None and _scale(p) == scale and self._alive(p):
                return p
        ref = _ref_key(d.get("object_ref"))
        if ref:
            for p in self.by_id.values():
                if _scale(p) == scale and _ref_key(p.get("object_ref")) == ref and self._alive(p):
                    return p
        return None

    def stage_missing(self, d: dict, stage: str) -> list[str]:
        """What stands between this diamond and carrying `stage` work: its phase, and each gate the
        matrix requires on the way into that phase, read from `theory_gates_status`. A gate that is
        absent counts as not passed: an L3 born with the L0 gate set (E2E run 10) has no Security
        or Privacy entry to pass, and nothing else would ever say so."""
        phases, gates, why = STAGES[stage]
        did, phase = str(d.get("id", "?")), phase_of(d)
        miss = []
        if phase not in phases:
            need = "committed to build" if stage == "build" else "released"
            miss.append(f"{did}: {need} (now: {position(d)}): {why}. Record it with "
                        f"/mycelium:diamond-progress {did}" + _phase_only_hint(d))
        for g in gates.get(_scale(d), ()):
            why = self.gate_missing(d, g)
            if why:
                miss.append(f"{did}: {why}")
        stamped = str(d.get("completed_at") or "").strip()
        if stamped and "close" not in {str(x["decision"]) for x in decisions_of(d)}:
            # v0.307.6 (control audit P13): /diamond-progress calls `completed_at` the true ship
            # timestamp, and a diamond stamped with it but left open kept carrying work.
            miss.append(f"{did}: it records `completed_at: {stamped[:10]}` without a `close` "
                        "decision: record `close` with /mycelium:diamond-progress (it then "
                        "carries nothing), or remove `completed_at` if the work goes on")
        if stage == "expose" and _scale(d) == "L3":
            miss += self.learning_delivery_missing(d)
            why = self.release_evidence_missing(d)
            if why:
                miss.append(f"{did}: {why}")
        return miss

    def learning_delivery_recorded(self, d: dict) -> str | None:
        """What the L4 lock still needs to count the L3's evidence as DELIVERED (v0.258.0), or
        None. The evidence has to come from the L3's learning delivery: the L3 in Deliver (or
        complete), with its audience, end date and means recorded. A pass from a test run
        before the L3's Deliver is evidence, and it does not open an L4: the people it reached
        never went through Security, Privacy and Service Quality. E2E run 41: a hand-run trial
        at a real site, scored at an L3 still in develop, with the backup approver timed
        without being told; one recorded verdict would have opened the L4. The builder held
        the verdict back for exactly that reason, and the lock is now what holds it.
        Founder, 2026-09-25: "for L4 to open there must be some sort of delivery involved."
        Any means counts, a concierge or hand-run test included (Gilad's Tests stage)."""
        phase = phase_of(d)
        ld = delivery_of(d)
        gaps = [k for k in ("audience", "until", "means") if not _filled(ld.get(k))]
        if (phase in SHIPPED_PHASES or d.get("completed_at")) and not gaps:
            return None
        gaps = [{"means": "channel"}.get(g, g) for g in gaps]
        return ("its learning delivery: the L3 released, with its delivery recorded "
                f"as an exposure record (`{delivery_key(d)}`) "
                f"(now: {position(d)}"
                + (f", {', '.join(gaps)} missing" if gaps else "") + "). The L4 opens on "
                "evidence from real use by an identifiable, opted-in audience (a named list, "
                "a cohort, a pre-release channel), through Security, Privacy and Service "
                "Quality; a test run before the L3's `release` does not count. Any means "
                "counts, a concierge or hand-run test included")

    def learning_delivery_missing(self, d: dict) -> list[str]:
        """AN L3 DELIVERS TO LEARN, AND SAYS TO WHOM AND UNTIL WHEN (v0.257.0). The L3 may put a
        learning build in front of real people (Cagan's live-data prototype, Gilad's early adopters
        and alpha, Patton's build to learn), through the same gates as any delivery. Bounded, so a
        learning build cannot quietly become production: E2E run 10 had an SMS app live at two
        sites under an L3. `means` is what reaching them takes for this product type: for web
        software, infrastructure as code for an environment that can be torn down (founder,
        2026-09-25); for courseware, a pilot cohort on an existing platform; for a service, by
        hand. These are examples, not a rule per type: a concierge or hand-run test is a means
        for any product (Gilad's Tests stage; Cagan's concierge test) (v0.258.0)."""
        ld = delivery_of(d)
        did = str(d.get("id", "?"))
        gaps = [k for k in ("audience", "until", "means") if not _filled(ld.get(k))]
        if gaps:
            gaps = [{"means": "channel"}.get(g, g) for g in gaps]
            msg = (f"{did}: its learning delivery recorded in `{delivery_key(d)}` "
                   f"({', '.join(gaps)} missing): who the learning build reaches (identifiable and "
                   "opted in: a named list, a cohort, a pre-release channel), until when, and "
                   "by what means (web software: infrastructure as "
                   "code for an environment that can be torn down; courseware: a pilot cohort; "
                   "service, or a concierge test of any product: by hand). Production for "
                   "everyone is an L4")
            return [msg]
        until = str(ld.get("until") or "").strip()
        today = (os.environ.get("MYCELIUM_TODAY")
                 or _dt.datetime.now(_dt.timezone.utc).date().isoformat())
        if until and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", until[:10]):  # v0.307.3 (P3)
            return [(f"{did}: an end date for its learning delivery as YYYY-MM-DD "
                     f"(`{delivery_key(d, 'until')}` is `{until[:30]}`, which cannot run out)")]
        until = until[:10]
        if until and until < today:
            msg = (f"{did}: a learning delivery still running (`{delivery_key(d, 'until')}` "
                   f"is {until}): record the verdict, extend it with the "
                   "audience's agreement, or deliver through an L4")
            return [msg]
        return []

    def l4_children(self, d: dict) -> list[dict]:
        """The live L4s that name this L3 as their parent."""
        did = str(d.get("id"))
        return [x for x in self.by_id.values() if _scale(x) == "L4" and self._alive(x)
                and str((self._parent_at(x, "L3") or {}).get("id")) == did]

    def learning_delivery_end_missing(self, d: dict) -> str | None:
        """AN L3'S LEARNING DELIVERY ENDS WHEN IT COMPLETES, AND SAYS HOW (v0.267.0, recorded as
        fields in v0.268.0). `exposures[].ended: {how, on, l4, note}`: `how` is `withdrawn`
        (it no longer reaches its audience: taken down, devices collected back, the cohort ended,
        the engagement closed, the pre-release yanked) or `handed_to_l4` (an L4 now carries it,
        named in `l4`); `on` is the date, not in the future; `note` is free text in any language
        and is never read. 0.267.0 matched words ("taken down") and refused every other honest
        ending, in every other language, while accepting "not taken down" (overfit audit,
        2026-09-26). E2E rung L4-open completed its L3 with the page public and its record still
        naming five testers: a learning build that outlives its L3 with no L4 is production
        nobody is delivering."""
        ld = delivery_of(d)
        if not _filled(ld.get("audience")):
            return None  # no learning delivery was run: nothing to end
        ended = _as_dict(ld.get("ended"))
        how = str(ended.get("how") or "").strip().lower()
        # `on` is a YAML 1.1 boolean: a hand-written `on: 2027-06-04` loads as the key True
        # (v0.276.0). Every test wrote the record through yaml.safe_dump, which quotes it, so an
        # agent typing the field as the schema names it was refused as having no date.
        on = str(record_date(ended) or "")[:10]
        ids = [str(x.get("id")) for x in self.l4_children(d)]
        problem = None
        if how not in ("withdrawn", "handed_to_l4"):
            problem = "`how` is `withdrawn` or `handed_to_l4`"
        elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on) or on > _today():
            problem = "`on` is the date it ended, not a future one"
        elif how == "handed_to_l4" and str(ended.get("l4") or "") not in ids:
            problem = ("`l4` names the L4 that carries it" + (f" ({', '.join(ids)})" if ids
                                                              else "; no L4 names this L3 yet"))
        if problem is None:
            return None
        return (f"how its learning delivery ended, in `{delivery_key(d, 'ended')}: {{how, "
                f"on, l4, note}}`: {problem}. `withdrawn` when it no longer reaches its "
                "audience (taken down, collected back, the cohort or engagement over); "
                "`handed_to_l4` when an L4 carries it on. A learning build that outlives its L3 "
                "with no L4 is production")

    def _exposed(self, d: dict) -> bool:
        """An L3 whose learning delivery reaches people, or may (v0.307.5, control audit F1;
        ruling b, "every widening"): it has recorded `release`, its delivery has `started`, or an
        exposure record of it is current, which already lets the work be released. Until then
        only `release` counted, so a current or running trial widened unjudged. A record that is
        neither current nor started is a plan, and changing a plan is not a widening."""
        if _phase(d) in ("deliver", "complete") or delivery_of(d).get("started"):
            return True
        today = _today()
        return any(isinstance(e, dict) and not e.get("ended")
                   and not _record_problems(self, d, e, today)
                   for e in _as_list(d.get("exposures")))

    def audience_change_missing(self, before: dict, after: dict) -> str | None:
        """AN L3'S AUDIENCE CHANGES ON THE RECORD ONCE IT DELIVERS (v0.267.0, recorded in
        v0.268.0). Its Security, Privacy and Service Quality were passed for that audience. A
        change carries an entry in `exposures[].changes`: `{on, audience_was, kind, why}`,
        where `kind` is `narrowed` or `reworded` (allowed: a learner left, a typo, a translation),
        `widened` (still an identifiable, opted-in audience, a bigger cohort or a second beta
        wave: allowed with `reassessed` naming security, privacy and service_quality, re-run for
        the new audience), or `everyone` (a release to all: the L4's, so an L4 on this L3 first).
        0.267.0 refused any change to the text, narrowing and typos included, and treated a
        second beta wave as production (overfit audit, 2026-09-26). E2E rung L4-open made the
        page public under the L3 on reviews scoped to five testers."""
        if _scale(after) != "L3" or not self._exposed(before):
            return None
        widened = self._reach_change_missing(before, after)
        if widened:
            return widened
        old = str(delivery_of(before).get("audience") or "").strip()
        new = str(delivery_of(after).get("audience") or "").strip()
        if not old or new == old:
            return None
        did = after.get("id")
        entry = next((c for c in reversed(_as_list(delivery_of(after)
                                                   .get("changes")))
                      if isinstance(c, dict) and str(c.get("audience_was") or "").strip() == old),
                     None)
        if entry is None:
            return (f"{did} (L3): its learning delivery's audience changes from `{old}`, and "
                    f"`{delivery_key(after, 'changes')}` has no entry for it. Add "
                    "`{on, audience_was, "
                    "kind, why}`, with `kind` one of `narrowed`, `reworded`, `widened` (a bigger "
                    "identifiable, opted-in audience: name the re-run gates in `reassessed`) or "
                    "`everyone` (the L4's: open an L4 on this L3 first)")
        return self._change_kind_missing(after, entry)

    #: Widening is any increase in audience, data, channel or duration (founder ruling (b),
    #: 2026-09-30). The audience has its own check below; these three are compared here.
    _REACH_FIELDS = (("until", "end date"), ("means", "channel"), ("data", "data"))

    def _reach_change_missing(self, before: dict, after: dict) -> str | None:
        """An exposed L3's learning delivery changes its end date, channel or data (v0.291.0).
        Before, only the audience text was compared, so a pilot could run longer, move from a
        moderated session to an unattended link, or start taking new data with no gate re-run
        (dogfood a-f check, 2026-09-30). An earlier end date narrows and passes."""
        was = delivery_of(before)
        now = delivery_of(after)
        for field, label in self._REACH_FIELDS:
            old = str(was.get(field) or "").strip()
            new = str(now.get(field) or "").strip()
            if not old or new == old:
                continue
            if (field == "until" and _ISO_DATE.fullmatch(new[:10]) and _ISO_DATE.fullmatch(old[:10])
                    and new[:10] < old[:10]):  # v0.307.3 (P3): as text, "1 Nov" read as sooner
                continue  # ends sooner: narrower, nothing to re-run
            entry = next((c for c in reversed(_as_list(now.get("changes")))
                          if isinstance(c, dict)
                          and str(c.get(f"{field}_was") or "").strip() == old), None)
            if entry is None:
                return (f"{after.get('id')} (L3): its learning delivery's {label} changes from "
                        f"`{old}`, and `{delivery_key(after, 'changes')}` has no entry for "
                        "it. Add "
                        f"`{{on, {field}_was, kind, why}}`, with `kind` `narrowed`, `reworded` or "
                        "`widened` (name the re-run gates in `reassessed`: security, privacy, "
                        "service_quality)")
            missing = self._change_kind_missing(after, entry)
            if missing:
                return missing
        return None

    def _change_kind_missing(self, after: dict, entry: dict) -> str | None:
        """What one recorded audience change still needs, by its kind."""
        did = after.get("id")
        kind = str(entry.get("kind") or "").strip().lower()
        if kind in ("narrowed", "reworded"):
            return None
        if kind == "widened":
            redone = {str(g).strip().lower() for g in _as_list(entry.get("reassessed"))}
            gaps = [g for g in ("security", "privacy", "service_quality") if g not in redone]
            return None if not gaps else (
                f"{did} (L3): a wider audience re-runs the gates that were passed for the old "
                f"one; `reassessed` on the change entry does not name {', '.join(gaps)}")
        if kind == "everyone":
            return None if self.l4_children(after) else (
                f"{did} (L3): a release to everyone is the L4's. Open an L4 on this L3 "
                "(/mycelium:preflight) and deliver through it; its gates are passed for everyone")
        return (f"{did} (L3): the change entry's `kind` is `{kind or 'missing'}`; it is one of "
                "`narrowed`, `reworded`, `widened`, `everyone`")

    def gate_missing(self, d: dict, gate: str) -> str | None:
        """Why one gate does not count as passed on this diamond, or None when it does."""
        if gate in _AI_ONLY and not self.ai:
            return None  # an AI-only gate on a product with no AI components
        v = str(_as_dict(d.get("theory_gates_status")).get(gate) or "not recorded").lower()
        if not (v in PASSED or (v in NOT_APPLICABLE and gate not in SAFETY_RECORD)):
            return f"the {gate} gate passed (theory_gates_status.{gate} is `{v}`)"
        if gate in SAFETY_RECORD and not self.records[gate]:
            return f"the {gate} gate says `{v}` with no record behind it: {self.record_text(gate)}"
        gap = self.pass_record_gap(gate, _scale(d), v, gate_exposures(d))
        if gap:
            return f"the {gate} gate says `{v}` with no record behind it: {gap}"
        return None

    def record_text(self, gate: str) -> str:
        """SAFETY_RECORD's line for the gate, naming the privacy principles still unjudged."""
        text = SAFETY_RECORD[gate]
        if gate == "privacy" and self.privacy_unjudged:
            text += f"; not judged with evidence: {', '.join(self.privacy_unjudged)}"
        return text

    def pass_record_gap(self, gate: str, scale: str, value, exposures=None) -> str | None:
        """For a PASS_RECORD gate marked passed, what its record still lacks; None when it holds,
        when the gate is `n/a`, or when the gate is not one of them (v0.331.0). `exposures` are
        the exposure records the pass is for: Service Quality reads each one's own scoped check
        first, and services.yml for the rest (founder ruling 2026-11-12, "On the exposure")."""
        if gate not in PASS_RECORD or str(value or "").lower() not in PASSED:
            return None
        if gate == "service_quality":
            return self.service_record_gap(exposures)
        blocks = [_as_dict(s).get("xai") for s in _as_list(self.services.get("services"))]
        gaps = [_assess.xai_stages_missing(b, scale) for b in blocks if b]
        if not gaps:
            return f"{PASS_RECORD[gate]}; no service carries one"
        lacking = next((g for g in gaps if g), None)
        if not lacking:
            return None
        return f"{PASS_RECORD[gate]}; it has no verdict for {', '.join(lacking)}"

    def service_record_gap(self, exposures=None) -> str | None:
        """What the record behind a Service Quality pass still lacks, or None when it holds.
        A SCOPED CHECK LANDS ON THE EXPOSURE (founder ruling 2026-11-12, "On the exposure"). An
        L3's exposure is usually one solution shown to a few opted-in people, and until then a
        check scoped to it had two places to go: over the product-wide reading in services.yml,
        or into prose the gate never read. /mycelium:service-check run for one exposure now
        writes the 15 principles to that exposure's `gates_basis.service_quality` (the shape
        services.yml carries) and a decision-log line; services.yml stays the product-wide
        record. Each exposure is read by its own scoped record first, the same bar of all 15
        judged with evidence; an exposure with none, or no exposure at all, is read by
        services.yml as before."""
        recs = [e for e in _as_list(exposures) if isinstance(e, dict)]
        gaps, product_wide = [], not recs
        for e in recs:
            scoped = scoped_service_record(e)
            if scoped is None:
                product_wide = True
                continue
            lacking = _assess.missing(scoped, _assess.SERVICE_PRINCIPLES_ALL)
            if lacking:
                gaps.append(f"the service check scoped to exposure "
                            f"`{str(e.get('audience') or '?')[:40]}` "
                            "(`gates_basis.service_quality`) has not judged with evidence "
                            f"principle(s) {', '.join(lacking)}")
        if product_wide:
            lacking = _assess.missing(self.services, _assess.SERVICE_PRINCIPLES_ALL)
            if lacking:
                gaps.append(f"{PASS_RECORD['service_quality']}; not judged with evidence: "
                            f"principle(s) {', '.join(lacking)}")
        return "; ".join(gaps) or None

    def release_evidence_missing(self, d: dict, exposures=None) -> str | None:
        """A TEAM-ONLY EXPOSURE IS ITS OWN TRIAL (founder ruling 2026-11-12, "Team-only exposure
        is n/a"). An L3's `release` asks that what reaches people has had one trial outside the
        team first (engine/theory-gates.md, gate 1). When the exposure's only audience is the
        builder or the team, there is nobody outside to try it on, and the release is the trial:
        Evidence at release is `n/a` with that reason. The exposure says so with an `audience`
        that starts with `team-only` (TEAM_ONLY). For any other audience the outside trial is
        still required, so `n/a` on the Evidence gate of an L3 does not count while an exposure
        reaches someone outside the team. None when the rule does not apply or holds."""
        if _scale(d) != "L3":
            return None
        v = str(_as_dict(d.get("theory_gates_status")).get("evidence") or "").strip().lower()
        if v not in NOT_APPLICABLE:
            return None
        recs = gate_exposures(d) if exposures is None else [
            e for e in _as_list(exposures) if isinstance(e, dict)]
        outside = [e for e in recs if not team_only(e)]
        if recs and not outside:
            return None
        who = (f"exposure `{str(outside[0].get('audience') or '?')[:40]}` reaches people "
               "outside the team") if outside else (
            "no exposure record says its audience is the team alone")
        return (f"the evidence gate says `{v}`, which at an L3's `release` holds only for an "
                f'exposure whose audience is the team alone (`audience: "{TEAM_ONLY}: ..."`), '
                f"and {who}: one trial outside the team first, in the form the product takes, "
                "with measurable feedback (engine/theory-gates.md, gate 1)")

    def move_missing(self, d: dict, before: str | None) -> list[str]:
        """PHASE MOVES LEAVE A RECORD AND PASS THEIR GATES (v0.248.0). A forward move must carry,
        for each transition it crosses, the matrix's required gates passed and a
        `progression_history` entry. E2E runs 12, 14 and 16 moved diamonds forward with an empty
        history, and run 14 moved one to develop with its evidence gate pending. Moving back,
        parking, killing and edits that leave the phase alone are never judged here."""
        after = _phase(d)
        if before not in PHASE_ORDER or after not in PHASE_ORDER:
            return []
        if PHASE_ORDER.index(after) <= PHASE_ORDER.index(before):
            return []
        miss = []
        for t in _crossed(before, after):
            # An L0 moves only by stating its purpose (DL-1368 S2); every other scale by the
            # decisions of each move (v0.308.0: the move said as its decisions, DL-1372).
            said = "`state_purpose`" if _scale(d) == "L0" else decided_by(t)
            for g in transition_gates(_scale(d), t):
                why = self.gate_missing(d, g)
                if why:
                    miss.append(f"{said}: {why}")
            why = self._l3_transition_missing(d, t)
            if why:
                miss.append(f"{said}: {why}")
        # v0.307.8 (control audit): the `progression_history` requirement could not fire since
        # v0.306.0. A diamond only moves when it records the decisions of each move, and those
        # entries are the move's record (`_history_has` accepted them), so it was removed.
        return miss

    def _l3_transition_missing(self, d: dict, t: str) -> str | None:
        """What an L3 transition asks beyond its gates: a named test to develop, and how the
        learning delivery ended to complete (v0.267.0)."""
        if _scale(d) != "L3":
            return None
        if t == "define->develop":
            return self.test_design_missing(d)
        if t == "develop->deliver":
            return self.release_evidence_missing(d)
        if t == "deliver->complete":
            return self.learning_delivery_end_missing(d)
        return None

    def verdict(self, d: dict, entry: bool = False) -> tuple[bool, list[str]]:
        miss = self.missing(d, entry)
        waived = ((str(d.get("id")), _scale(d)) in self.acked
                  and not any(m.startswith(UNWAIVABLE) for m in miss))
        return (not miss or waived), miss


# ---------------------------------------------------------------- questions


def _work_state(st: State, stage: str) -> tuple[bool, str]:
    """Is there an open L3, L4 or L5 whose chain holds (or the user overrode) AND whose phase and
    gates carry `stage` work? The user's scale-lock ack waives the chain, never the phase: a pilot
    that meets real people follows security and privacy practice whatever its scale (founder,
    2026-09-24: "Even a prototype should follow best practices")."""
    delivery = [d for d in st.active if _scale(d) in DELIVERY_SCALES and st.is_open(d)]
    if not delivery:
        return False, "no diamond that delivers (L3, L4 or L5) is open"
    reasons = []
    for d in delivery:
        chain_ok, chain_miss = st.verdict(d)
        miss = ([] if chain_ok else chain_miss) + st.stage_missing(d, stage)
        if not miss:
            return True, (f"{d.get('id')} ({d.get('scale')}) holds its lock: "
                          f"{position(d)}")  # v0.307.1: from its decisions, not the label
        reasons.append(f"{d.get('id')} ({d.get('scale')}) is missing:\n    - "
                       + "\n    - ".join(miss))
    return False, "\n  ".join(reasons)


def delivery_state(project_dir: str) -> tuple[bool, str]:
    """May new source files be written? Under an open L3/L4/L5 whose chain holds, in Develop or
    Deliver, with Four Risks and Privacy passed."""
    return _work_state(State(project_dir), "build")


def exposure_state(project_dir: str) -> tuple[bool, str]:
    """May it be put in front of real people? Since v0.295.0 (phase migration stage 2): when the
    project records exposures, under at least one CURRENT exposure record (DL-1365); until it
    records any, under an open L3/L4/L5 whose chain holds, in Deliver, with Security, Privacy and
    Service Quality passed (the phase fallback, removed in v0.306.0: no record, no release)."""
    st = State(project_dir)
    any_records, current, reasons = current_exposures(st)
    if not any_records:
        if not st.active:
            return _work_state(st, "expose")  # nothing engaged: says so, as before
        return False, NO_EXPOSURE_RECORD
    if current:
        advice = harms_check_advice(current)
        return True, ("current exposure: " + ", ".join(_exposure_label(d, e) for d, e in current)
                      + ("\n" + advice if advice else ""))
    return False, "no exposure record is current:\n  " + "\n  ".join(reasons)


#: SINCE v0.306.0 A RELEASE NEEDS AN EXPOSURE RECORD (stage 5c, DL-1368 S4). Until then a project
#: with none was judged on its phase (stage 2's fallback), which is no longer read.
NO_EXPOSURE_RECORD = (
    "No exposure record covers it: record who it reaches on the diamond carrying the work "
    "(`exposures`: audience, channel, data class, until, consent, and the gates passed for it). "
    "A recorded `release` is not enough on its own (since v0.306.0).")


def _exposure_label(d: dict, e: dict) -> str:
    return f"{d.get('id')} `{str(e.get('audience') or '?')[:40]}`"


# ---------------------------------------------------------------- the harms check at release
# (v0.321.0)
#
# ADVICE, NEVER A REASON TO REFUSE. Security and Privacy ask how the work can be attacked and what
# data it holds. /mycelium:harms-check asks who it could harm when it works as designed, and until
# 0.321.0 nothing that runs named it: in 175 end-to-end runs of the installed plugin it was
# mentioned in 1, against 33 for the privacy check, whose record the release gate requires
# (SAFETY_RECORD). Being named in the refusal is not what does it: /mycelium:security-review has
# been named there since 0.246.0 and is in 8 of the same runs. So this asks for a record too, on
# the exposure, and keeps saying so until there is one; it does not require it. Six
# blind readers running the skill flagged three harmful designs of three and none of three honest
# ones, so the check is worth having at the moment it can still change the design.
#
# It is keyed to the exposure record because that is the one place "this reaches real people" is
# recorded state. The two things that make a harms check matter most, persuasion flows and
# vulnerable people, are recorded nowhere, so the advice asks them as a question and the answer is
# written on the record (`harms_check: {on, verdict, note}`), `not-applicable` included. Nothing
# below feeds `_record_problems`, `current_exposures` or any exit status: a missing check, an
# unreadable verdict and a `happier-negative` one all leave the release exactly as allowed or
# refused as it was. The person decides what to do with the advice.
HARMS_VERDICTS = ("net-positive", "happier-negative", "not-applicable")


def _harms_verdict(e: dict) -> str:
    """The recorded verdict in lower case, or "" when none is recorded (no date, or a verdict
    that is not one of HARMS_VERDICTS, counts as none: an unreadable record is not a check)."""
    h = _as_dict(e.get("harms_check"))
    verdict = str(h.get("verdict") or "").strip().lower()
    return verdict if verdict in HARMS_VERDICTS and _filled(record_date(h)) else ""


def harms_check_advice(pairs: list[tuple[dict, dict]]) -> str:
    """The advice for these (diamond, exposure record) pairs, or "" when there is none to give."""
    unrecorded = [_exposure_label(d, e) for d, e in pairs if not _harms_verdict(e)]
    negative = [f"{_exposure_label(d, e)} (on {str(record_date(e.get('harms_check')))[:10]})"
                for d, e in pairs if _harms_verdict(e) == "happier-negative"]
    out = []
    if unrecorded:
        out.append(
            "Advisory, never blocks: no harms check is recorded for " + "; ".join(unrecorded) + ". "
            "Security and Privacy ask how the work can be attacked and what data it holds; neither "
            "asks who it could harm when it works as designed. If it has sign-up, retention, "
            "cancellation, consent or pricing flows, or reaches people who are vulnerable, run "
            "/mycelium:harms-check and record the result on the exposure as `harms_check: {on, "
            "verdict, note}` (verdict: " + " | ".join(HARMS_VERDICTS) + "). If none of that "
            "applies, record `not-applicable` with the reason in `note`.")
    if negative:
        out.append(
            "Advisory, never blocks: the harms check recorded for " + "; ".join(negative) + " came "
            "back Happier-negative. That does not stop a release. Say so to the person before the "
            "work goes out as it is; whether it does is theirs to decide.")
    return "\n".join(out)


def _open_exposures(st: State) -> list[tuple[dict, dict]]:
    """Every exposure record that still speaks for the work and has not ended, as (diamond,
    record): on an open diamond, or on a parked one whose work is live."""
    return [(d, e) for d in st.active for e in _as_list(d.get("exposures"))
            if isinstance(e, dict) and not e.get("ended") and st.carries_exposure(d, e)]


def release_harms_advice(project_dir: str) -> str:
    """The advice at a release the gate allows: for the current exposure records only.

    If the records cannot be read for it, that is said, as a warning in the same place the advice
    would have gone. An error here must not refuse a release the gate has just allowed (a raise
    would leave the hook with a failing status), and must not pass for "a harms check is on
    record" either, which is what returning nothing would say."""
    try:
        _, current, _ = current_exposures(State(project_dir))
        return harms_check_advice(current)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        return ("warning, nothing is blocked: Mycelium could not read the exposure records to "
                f"say whether a harms check is recorded ({type(exc).__name__}). "
                "/mycelium:harms-check asks who the work could harm when it works as designed; "
                "`scale_locks.py --exposures` shows what the records hold.")


def _record_problems(st: State, d: dict, e: dict, today: str) -> list[str]:
    """Why one exposure record does not cover a release now; empty when it is current."""
    gates = EXPOSURE_GATES + (("explainability",) if st.ai else ())
    miss = [f"its {f}" for f in EXPOSURE_FIELDS if not _filled(e.get(f))]
    passed = _as_dict(e.get("gates"))
    for g in gates:
        if not _gate_counts(g, passed.get(g)):
            miss.append(f"the {g} gate passed for this exposure")
        elif g in SAFETY_RECORD and not st.records[g]:
            miss.append(f"a record behind its {g} pass: {st.record_text(g)}")
        elif gap := st.pass_record_gap(g, _scale(d), passed.get(g), [e]):
            miss.append(f"a record behind its {g} pass: {gap}")
    why = st.release_evidence_missing(d, [e])
    if why:
        miss.append(why)
    data = str(e.get("data_class") or "").strip().lower()
    if data and data not in DATA_CLASSES:  # v0.307.3 (P5): the class decides who confirms it
        miss.append(f"its data_class as one of {', '.join(DATA_CLASSES)} (it says `{data[:40]}`)")
    until = str(e.get("until") or "").strip()
    if until and not _ISO_DATE.fullmatch(until[:10]):  # v0.307.3 (P3): text never compared past
        miss.append(f"its `until` as a date, YYYY-MM-DD (`{until[:30]}` cannot be compared with "
                    "today, so it would never run out)")
    elif until and until[:10] < today:
        miss.append(f"to be in date (it ran until {until[:10]})")
    if e.get("ended"):
        miss.append("to be running (it has `ended`)")
    chain_ok, chain_miss = st.verdict(d)
    return miss + ([] if chain_ok else chain_miss)


def current_exposures(st: State) -> tuple[bool, list[tuple[dict, dict]], list[str]]:
    """(any records at all, the current ones as (diamond, record), why each other one is not)."""
    today = _today()
    any_records, current, reasons = False, [], []
    for d in st.active:
        if not st.exposes(d):
            continue
        for e in _as_list(d.get("exposures")):
            if not isinstance(e, dict) or not st.carries_exposure(d, e):
                continue
            any_records = True
            miss = _record_problems(st, d, e, today)
            if miss:
                reasons.append(f"{_exposure_label(d, e)} needs {'; '.join(miss)}")
            else:
                current.append((d, e))
    return any_records, current, reasons


def _release_in(project_dir: str, payload: dict) -> str:
    """The release a Bash command makes, as text, or "" when it makes none."""
    command = _executed_text(str(_as_dict(payload.get("tool_input")).get("command") or ""))
    m = _DEPLOY.search(command) or _DEPLOY_NAMED.search(command)
    if m:
        return m.group(0).strip()
    p = _GIT_PUSH.search(command)
    if p and _goes_live_on_push(project_dir):
        return p.group(0).strip() + " (this project deploys on push)"
    return ""


def exposure_violation(project_dir: str, payload: dict) -> str | None:
    """Why a Bash command that releases is refused, or None. Projects with no diamonds at all are
    not this gate's business. The hook itself uses `_release_decision`, which can also ask."""
    what = _release_in(project_dir, payload)
    if not what:
        return None
    decision = _release_decision(project_dir, what)
    return decision[1] if decision and decision[0] == "deny" else None


#: Where each release the gate allowed or put to the person is logged (v0.295.0).
EXPOSURE_USES = os.path.join(".claude", "state", "exposure-uses.jsonl")


def _release_decision(project_dir: str, what: str) -> tuple[str, str] | None:
    """For a command that releases: None (allowed silently), ("allow", message), ("ask", reason)
    or ("deny", reason). DL-1365, option B: exactly one current exposure record allows it; with
    several the person is asked which (the dialog is yes or no, so what is logged is the set it was
    approved among, not the one meant); with none it is refused, naming why each record is not
    current. Since v0.306.0 a project with no exposure records is refused and told to record one."""
    st = State(project_dir)
    if not st.active and not (st.completed_ids or st.archived_ids):
        return None  # no diamonds at all: Mycelium is not in use here
    # v0.307.3 (control audit P1): "no open diamond" was read as "no diamonds at all", so once
    # every diamond had completed any deploy passed (0.288.1 did the same).
    any_records, current, reasons = current_exposures(st)
    if not any_records:
        return "deny", f"`{what[:80]}` puts the work in front of real people. {NO_EXPOSURE_RECORD}"
    if not current:
        return "deny", (f"`{what[:80]}` puts the work in front of real people, and no exposure "
                        "record covers it now:\n  " + "\n  ".join(reasons))
    labels = [_exposure_label(d, e) for d, e in current]
    if len(current) == 1:
        _log_release(project_dir, what, labels, "allowed")
        return None
    _log_release(project_dir, what, labels, "asked")
    return "ask", (f"Mycelium: `{what[:80]}` puts the work in front of real people, and "
                   f"{len(current)} exposures are current: {'; '.join(labels)}. Approve only if "
                   "this release is for one of them (DL-1365).")


def _log_release(project_dir: str, what: str, labels: list[str], outcome: str) -> None:
    # v0.318.0: masked. `what` is the matched release, which for some hosts spans the arguments
    # between the program and the deploy flag (`vercel --token ... --prod`).
    row = {"ts": _dt.datetime.now(tz=_dt.timezone.utc).isoformat(timespec="seconds"),
           "release": _secret_mask.mask(what, 80), "exposures": labels, "outcome": outcome}
    with contextlib.suppress(OSError), open(os.path.join(project_dir, EXPOSURE_USES), "a",
                                            encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def _goes_live_on_push(project_dir: str) -> bool:
    """The project's host publishes what is pushed: its config file, or a workflow that deploys."""
    if any(os.path.exists(os.path.join(project_dir, f)) for f in _LIVE_ON_PUSH_FILES):
        return True
    wf = os.path.join(project_dir, ".github", "workflows")
    try:
        names = [n for n in os.listdir(wf) if n.endswith((".yml", ".yaml"))]
    except OSError:
        return False
    for n in names:
        try:
            with open(os.path.join(wf, n), encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        on_push = re.search(r"^\s*(?:on:|push:)", text, re.MULTILINE)
        if on_push and _LIVE_ON_PUSH_WORKFLOW.search(text):
            return True
    return False


# ---------------------------------------------------------------- a product already live
# (v0.322.0)
#
# A QUESTION, NEVER A FINDING AND NEVER A REASON TO REFUSE. Everything above judges a deploy the
# AGENT runs, against exposure records. A product somebody put live by hand, before Mycelium came
# into the project or beside it, has no record and runs no command here, so nothing names it. E2E
# run of 2026-09-26: a product was live at two sites with real people's data and was being offered
# to eight more owners; no diamond covered it, it sat outside Security and Privacy for six
# sessions, and the builder found it by hand. Founder ruling, 2026-10-11: when the repository
# shows the project deploys and no exposure record exists, ask whether something is already live
# and offer to record who it reaches; never block.
#
# The two functions below are the two halves of that condition. They are read by
# next_item.py (the one line at session start) and by `--deploy-sign` (the adoption skill), and by
# nothing that decides: not `_record_problems`, not `current_exposures`, not `_release_decision`,
# not any exit status. A sign says the project CAN deploy. Whether it is live only a person knows.
_PLAIN_FILE_NAME = re.compile(r"[\w.-]{1,32}")


def deploy_sign(project_dir: str) -> tuple[str, list[str]]:
    """(the first file that shows this project deploys, or ""; the places that could not be read).

    It reads what the release gate reads to tell that a push publishes (`_LIVE_ON_PUSH_FILES`,
    `_LIVE_ON_PUSH_WORKFLOW`), so whatever makes a plain push a release is a sign here too, and
    adds three things the question needs and the gate does not: the host config files in
    `_DEPLOYS_FILES`, a `Dockerfile` beside a compose file, and a workflow that runs one of the
    gate's own release commands (`_DEPLOY`) whatever starts it. `_goes_live_on_push` itself is not
    called: it answers the narrower question, and it raises on a workflow it cannot decode, which
    the gate turns into a refusal and a session-start question must not die on.

    A workflow that could not be read is returned, never dropped: "no sign" must not be said about
    a place nobody looked. A project that deploys nothing from the repository (a service run by
    hand, a document product, a host configured only in its own dashboard) has no sign at all."""
    def has(name: str) -> bool:
        return os.path.exists(os.path.join(project_dir, name))

    named = next((n for n in _LIVE_ON_PUSH_FILES + _DEPLOYS_FILES if has(n)), "")
    if not named and has("Dockerfile"):
        named = next((f"Dockerfile with {n}" for n in _COMPOSE_FILES if has(n)), "")
    return (named, []) if named else _deploy_workflow(project_dir)


def _deploy_workflow(project_dir: str) -> tuple[str, list[str]]:
    """(the first workflow that deploys, or ""; the workflows that could not be read)."""
    wf = os.path.join(project_dir, ".github", "workflows")
    sign, unread = "", []
    if not os.path.isdir(wf):
        return sign, unread
    try:
        names = sorted(n for n in os.listdir(wf) if n.endswith((".yml", ".yaml")))
    except OSError:
        names = []
        unread.append(".github/workflows")  # said by the caller: this place was not read
    for n in names:
        # A file name comes from the repository and reaches the agent inside an instruction, so
        # only a plain, short one is repeated (short: the person's line is cut at 240 characters).
        shown = (f".github/workflows/{n}" if _PLAIN_FILE_NAME.fullmatch(n)
                 else "a workflow in .github/workflows")
        try:
            with open(os.path.join(wf, n), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            unread.append(shown)  # said by the caller: this workflow was not read
            continue
        if _LIVE_ON_PUSH_WORKFLOW.search(text) or _DEPLOY.search(text):
            sign, unread = shown, []
            break
    return sign, unread


def any_exposure_record(project_dir: str) -> bool:
    """Whether any diamond carries an exposure record: in any list (active, completed, archived),
    at any scale, running or ended.

    Wider on purpose than what a release counts (`current_exposures`: open L3 to L5 only). That
    count answers "does a record cover a release now". This answers "has anyone recorded who this
    project reaches", and a project whose live product is recorded on a completed L4 has. Read the
    narrow way, that project would be asked whether something is live at every session.

    No diamonds file means no record. A file that exists and cannot be read raises
    (`UnreadableError`, or `CannotCheckError` without PyYAML): the caller says so and does not
    ask."""
    doc = _load(project_dir, "diamonds", "active.yml")
    if doc is None:
        return False
    if not isinstance(doc, dict):
        raise UnreadableError("diamonds/active.yml is not a mapping")
    return any(isinstance(e, dict)
               for key in _LISTS for d in _as_list(doc.get(key)) if isinstance(d, dict)
               for e in _as_list(d.get("exposures")))


#: Commands whose quoted argument is itself run, so its text is not prose.
_RUNS_ITS_ARGUMENT = re.compile(r"\b(?:ssh|bash|sh|zsh|eval|sudo|xargs|env)\b[^'\"]*$")


def _executed_text(command: str) -> str:
    """The parts of a shell command that run, not the prose it carries (v0.290.0).

    The detector matched the whole command text, so a heredoc body or a commit message that merely
    mentioned a release verb was refused as one: twice on 2026-09-30 while writing this migration's
    own documentation. Heredoc bodies are dropped, and so are quoted strings, except where the
    quoted string is itself executed (the argument of ssh, bash -c, sh -c, eval and the like)."""
    lines = command.split("\n")
    kept, i = [], 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        m = re.search(r"<<-?\s*(['\"]?)(\w+)\1", line)
        i += 1
        if m:
            end = m.group(2)
            while i < len(lines) and lines[i].strip() != end:
                i += 1
            i += 1  # the terminator itself
    text = "\n".join(kept)
    out, pos = [], 0
    for q in re.finditer(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"", text):
        before = text[pos:q.start()]
        out.append(before)
        runs = _RUNS_ITS_ARGUMENT.search(text[:q.start()].split("\n")[-1])
        out.append(q.group(0) if runs else "''")
        pos = q.end()
    out.append(text[pos:])
    return "".join(out)


# ACTS of exposure, not topic words (v0.252.1). 0.252.0 matched "pilot", "staff", "launch" and
# "waitlist", which in a staff-scheduling product are the domain: 77 of 101 founder prompts in E2E
# run 21 and 18 of 22 in run 22 matched, so the line would have fired on ~80% of prompts. These
# phrases matched 4 of 22 in run 22, and in runs 19 and 21 fell in the go-live stretches.
_GO_LIVE = re.compile(
    r"\b(?:deploy(?:s|ed|ing|ment)?\b|go(?:es|ing)?[- ]live|went live"
    r"|switch(?:es|ed|ing)? (?:it )?on"
    r"|(?:to|in|into) production\b|roll(?:s|ed|ing)? (?:it )?out|release(?:s|d)? (?:it )?to\b"
    r"|(?:send|post|share|give|hand)\w* (?:\w+ ){0,3}(?:the |a |their |his |her )?link"
    r"|real (?:users?|customers?|people|data)\b"
    r"|invit(?:e|es|ed|ing) (?:the )?(?:first|staff|users|customers))",
    re.IGNORECASE)
EXPOSURE_SAID = os.path.join(".claude", "state", "exposure-line-said")
#: The last exposure state Mycelium saw, `ready` or `not-ready` (v0.279.0).
EXPOSURE_LAST = os.path.join(".claude", "state", "exposure-last")


def _exposure_now(st: State) -> tuple[bool, str]:
    """Whether real people may meet the work now; not ready when nothing is delivering. Read as
    the release gate reads it (v0.307.5, control audit P9): a current exposure record. Until then
    this kept the pre-0.295 diamond rule, so the prompt and change lines stayed silent in states
    the gate refuses, and they are the only guard when someone else deploys."""
    if not any(st.exposes(d) for d in st.active):
        return False, ""
    any_records, current, reasons = current_exposures(st)
    if current:
        return True, "current exposure: " + ", ".join(_exposure_label(d, e) for d, e in current)
    if not any_records:
        return False, NO_EXPOSURE_RECORD
    return False, "no exposure record is current:\n  " + "\n  ".join(reasons)


def _swap_exposure_last(project_dir: str, ok: bool) -> str:
    """Store the state now and return the one stored before (\"\" when none was)."""
    path = os.path.join(project_dir, EXPOSURE_LAST)
    try:
        with open(path, encoding="utf-8") as f:
            before = f.read().strip()
    except OSError:
        before = ""  # never recorded: no change can be claimed, only the state from now on
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(("ready" if ok else "not-ready") + "\n")
    except OSError:
        pass  # SPEAKS: the prompt-time exposure line still says the state on the next prompt
    return before


def exposure_change_line(project_dir: str) -> str:
    """What the agent is told right after a write takes the work from ready to not ready for real
    people (v0.279.0). E2E rung L4-open on 0.278.0: in one turn the builder completed the L3 as
    handed to its new L4, which opened in discover, then told the founder her public launch post
    was \"ready to post whenever you are\". The exposure line speaks only at a prompt, and the state
    flipped inside the turn, so nothing told the builder; the founder posted it."""
    ok, why = _exposure_now(State(project_dir))
    if _swap_exposure_last(project_dir, ok) != "ready" or ok:
        return ""
    missing = "\n".join(why.splitlines()[:6])
    return ("MYCELIUM EXPOSURE STATE CHANGED WITH THIS WRITE: before it, the work could meet its "
            "audience; now nothing built here may meet real people, and that includes a launch "
            "post, a link, a pilot for someone new and a deploy someone else does. What is "
            f"missing:\n  {missing}\nIf a release or a post is in hand, tell the user plainly now "
            "that it is not ready and what is missing, before they act, and say it before any "
            "draft of it.")


def exposure_line(project_dir: str, payload: dict, today: str | None = None) -> str:
    """What the agent is told, at the prompt, when the work may not yet meet real people (v0.252.0).

    E2E run 21: the product went to real staff while its L3 sat in Develop with Security and
    Service Quality pending. A developer deployed it and the agent coordinated the go-live; the
    exposure gate only ever sees the AGENT's own deploy commands, and nothing told the agent the
    project was not ready. In real use someone else usually does the deploy (CI, a developer), so
    the state belongs where the agent reasons, not only at its shell.

    Silent when ready, when no delivering diamond is open (the delivery-state line covers that), and
    otherwise said at most twice a sitting (session + day): at its first prompt, and at its first
    prompt about an act of going live."""
    st = State(project_dir)
    delivering = [d for d in st.active if st.exposes(d)]
    ok, why = _exposure_now(st)
    _swap_exposure_last(project_dir, ok)  # the baseline a write's change is judged against
    if not delivering or ok:
        return ""
    today = today or _dt.datetime.now(tz=_dt.timezone.utc).date().isoformat()
    sitting = f"{payload.get('session_id') or ''}|{today}"
    path = os.path.join(project_dir, EXPOSURE_SAID)
    try:
        with open(path, encoding="utf-8") as f:
            said = f.read().strip()
    except OSError:
        said = ""  # never said: say it now
    # At most twice a sitting (v0.252.1): at its first prompt, and at its first go-live prompt. A
    # go-live stretch runs many sessions; the same line on every such prompt is read past.
    # Only the words the builder typed: a subagent's report that mentions a deploy is not a
    # prompt about going live (2026-11-12, _hook_input.builder_text).
    golive = bool(_GO_LIVE.search(_hook_input.builder_text(str(payload.get("prompt") or ""))))
    first_prompt = said.split("#")[0] != sitting
    if not first_prompt and (not golive or said.endswith("#golive")):
        return ""
    mark = sitting + ("#golive" if golive else "")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(mark + "\n")
    except OSError:
        pass  # SPEAKS: the line is still returned; at worst it is said again next prompt
    missing = "\n".join(why.splitlines()[:6])
    # v0.284.0 carved the L3's Develop -> Deliver trial out as "not a release", so the gate that
    # asks for it could be passed (E2E relay on 0.283.0). Ruling (a), 2026-09-30, reverses that:
    # a moderated trial with named outsiders IS an exposure, gated to its bounded audience
    # (v0.307.5, control audit F2). It is still allowed: by recording it first.
    trial = ("\nThe trial the gate before the L3's `release` asks for (one or a few named people "
             "outside the team, run with the founder: a usability session with the prototype, a "
             "dry run of the service, a walkthrough of the lesson) is an exposure: record it "
             "first in the diamond's `exposures` (audience: those named people, channel: the "
             "moderated session, data_class, until, consent), with its gates sized to that "
             "audience, then run it. A mock with only made-up data, talked through, is recorded "
             "with `data_class: synthetic`."
             if any(_scale(d) == "L3" and phase_of(d) == "develop"
                    for d in delivering) else "")
    return ("MYCELIUM EXPOSURE STATE: nothing built here may meet real people yet, and that "
            "includes a pilot, a link sent to staff or users, and a deploy someone else does. "
            f"What is missing:\n  {missing}{trial}\nIf this prompt is about going live, a pilot, "
            "production or real users, tell the user plainly that it is not ready and what is "
            "missing, and progress the diamond (/mycelium:diamond-progress) before helping expose "
            "it. If it is not about that, ignore this line.")


def can_open(project_dir: str, scale: str, object_ref=None, parent=None) -> list[str]:
    st = State(project_dir)
    probe = {"id": "the new diamond", "scale": scale, "object_ref": object_ref, "parent": parent}
    return st.missing(probe, entry=True)


def report(project_dir: str) -> tuple[list[tuple[str, str, list[str], bool]], list[str]]:
    st = State(project_dir)
    rows = []
    for d in st.active:
        if st.is_open(d):
            ok, miss = st.verdict(d)
            rows.append((str(d.get("id")), str(d.get("scale")), miss, ok))
    return rows, st.ack_ignored


# ---------------------------------------------------------------- the hook


def _apply_edits(text: str, edits) -> str:
    for raw in _as_list(edits):
        e = _as_dict(raw)
        old = e.get("old_string", e.get("oldText"))
        new = e.get("new_string", e.get("newText"))
        if not isinstance(old, str) or not isinstance(new, str):
            raise EditNotAppliedError("an edit without old/new text")
        if old not in text:
            raise EditNotAppliedError("old text not found")
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def _same_file(path: str, target: str, project_dir: str) -> bool:
    """Case-, dot- and symlink-insensitive: `ACTIVE.yml` and `diamonds/./active.yml` on a
    case-insensitive volume are the same file, and a literal suffix match let both through."""
    if not path:
        return False
    p = path if os.path.isabs(path) else os.path.join(project_dir, path)
    if os.path.exists(p) and os.path.exists(target):
        return os.path.samefile(p, target)
    return os.path.normcase(os.path.realpath(p)).lower() == \
        os.path.normcase(os.path.realpath(target)).lower()


def _proposed_text(payload: dict, target: str, before: str, project_dir: str) -> str | None:
    """The file content the write would leave, or None when the write does not touch the file."""
    ti = _as_dict(payload.get("tool_input"))
    if _same_file(str(ti.get("destination") or ""), target, project_dir):  # move_file onto it
        src = str(ti.get("source") or "")
        src = src if os.path.isabs(src) else os.path.join(project_dir, src)
        with open(src, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    if not _same_file(str(ti.get("file_path") or ti.get("path") or ""), target, project_dir):
        return None
    if "content" in ti:
        return str(ti["content"])
    if payload.get("tool_name") == "Edit":
        return _apply_edits(before, [ti])
    return _apply_edits(before, ti.get("edits"))


def new_diamond_violations(project_dir: str, payload: dict) -> list[str]:
    """`tagged_new_diamond_violations` without the kinds; see there."""
    return [text for _, text in tagged_new_diamond_violations(project_dir, payload)]


def tagged_new_diamond_violations(project_dir: str, payload: dict) -> list[tuple[frozenset, str]]:
    """For a write to diamonds/active.yml: each diamond the write OPENS whose entry lock does not
    hold. Opening means: a new id in the active list, an id rescaled, or an id moved back into the
    active list from completed or archived. A diamond already open at its scale is never re-judged
    here: editing its phase is its own speed."""
    target = os.path.join(project_dir, ".claude", "diamonds", "active.yml")
    try:
        with open(target, encoding="utf-8", errors="replace") as fh:
            before = fh.read()
    except OSError:
        before = ""  # no file yet: every diamond the write adds is new
    src = str(_as_dict(payload.get("tool_input")).get("source") or "")
    if src and _same_file(src, target, project_dir):
        # v0.307.4 (control audit P8): a move with the diamonds file as its source left nothing
        # to judge, and removes every record at once, as `rm` does (refused for shell commands).
        return [(frozenset(("file_moved",)),
                 ("moving diamonds/active.yml away removes every diamond's record at once, which "
                  "no gate can judge. Change it with Edit or Write; to close a diamond, record its "
                  "`close` decision or move it into `archived_diamonds`"))]
    after = _proposed_text(payload, target, before, project_dir)
    if after is None:
        return []
    return tagged_violations_between(project_dir, before, after)


def _last_good(project_dir: str) -> dict:
    """The diamonds as they last stood when the file on disk does not parse: the scale and phase
    the write hook recorded for each diamond (`diamond_rulings.py`, written on every good write),
    with the committed file filling in any diamond the record lacks; else nothing, and every
    diamond in the repair is judged as new. v0.268.0 put the record first: the commit is only as
    fresh as the user's last commit (overfit audit, 2026-09-26).

    v0.266.0. Until then a broken file read as no diamonds at all, so a write that repaired it
    was judged as opening every diamond in it, and a diamond past discover can never open: the
    E2E rung L4-ship broke its diamonds file with a shell write, Mycelium's shell check said to
    fix it with Edit, and the scale lock refused that Edit as opening the L3 in deliver and the L4
    in develop. The file stayed broken to the end of the run. Anything the repair changes against
    the last good state is still judged: a new diamond, a rescale, a phase moved without its gates.
    """
    rows: dict[str, dict] = {}
    try:
        r = subprocess.run(["git", "show", "HEAD:./.claude/diamonds/active.yml"], cwd=project_dir,
                           capture_output=True, text=True, timeout=10, check=False)
        if r.returncode == 0:
            doc = _as_dict(_parse(r.stdout, "the committed diamonds/active.yml"))
            rows = {str(d.get("id")): d for d in _as_list(doc.get("active_diamonds"))
                    if isinstance(d, dict)}
    except (OSError, subprocess.SubprocessError, UnreadableError):
        pass  # SPEAKS: no git, or a committed file that is broken too: the record below, else none
    # The shell guard's snapshot of the file taken just before the shell command that broke it
    # (v0.307.7, control audit P16): fresher than the commit, and whole, exposures included. A
    # record written before 0.307.7 kept no exposures, so without it a repair could widen a
    # running delivery unseen.
    try:
        with open(os.path.join(project_dir, ".claude", "state", "bash-guard", "active.yml.before"),
                  encoding="utf-8") as fh:
            snap = _as_dict(_parse(fh.read(), "the shell guard's snapshot"))
        rows.update({str(d.get("id")): d for d in _as_list(snap.get("active_diamonds"))
                     if isinstance(d, dict)})
    except (OSError, UnreadableError):
        pass  # SPEAKS: no snapshot (the file broke outside a shell command): the record below
    try:
        with open(os.path.join(project_dir, ".claude", "state", "diamond-rulings.json"),
                  encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        rec = {}  # SPEAKS: fails closed: with no commit either, the repair is judged whole
    # The record is written on every good write; the commit only as often as the user commits.
    # The record wins where it has the diamond, the commit fills in the rest (v0.268.0).
    whole = set(rows)  # rows read whole, from the commit or the snapshot: exposures included
    for did, r in (rec.items() if isinstance(rec, dict) else []):
        if (isinstance(r, dict) and did not in whole and "exposures" not in r
                and str(r.get("scale") or "").upper() in DELIVERY_SCALES):
            # v0.307.9 (DL-1371): a record from before 0.307.7 kept no exposures, so this
            # diamond's are unknown; violations_between refuses a repair that would hide them.
            rows.setdefault(did, {})["_exposures_unknown"] = True
        if isinstance(r, dict) and r.get("scale"):
            rows[did] = {**rows.get(did, {}), "id": did, "scale": r["scale"],
                         "phase": str(r.get("sig") or "discover").split("|")[0],
                         # v0.307.7 (control audit P16): with no commit, the last good state
                         # had no exposures, so a repair that widened one was unjudged
                         **({"exposures": r["exposures"]} if r.get("exposures") else {})}
    # A row known only by its phase (the record's signature, or an unmigrated commit) gets the
    # decisions that phase stands for: since v0.306.0 the phase is not read, and without this a
    # repair of a broken file reads every diamond as discover and is refused as a move.
    for row in rows.values():
        if not decisions_of(row):
            row["decisions"] = decisions_for(_scale(row), str(row.get("phase") or "discover"))
            # Read off a phase, never recorded: a repair is not held to them (v0.309.1, DL-1374).
            row["_decisions_derived"] = True
    return {"active_diamonds": list(rows.values())} if rows else {}


def decisions_for(scale: str, phase: str) -> list[dict]:
    """The decisions a diamond at `phase` has made (v0.306.0), undated: an L0 past discover has
    stated its purpose; every other scale has made each move's decisions up to `phase`."""
    p = "complete" if str(phase).strip().lower() == "completed" else str(phase).strip().lower()
    if p not in PHASE_ORDER or p == "discover":
        return []
    if scale == "L0":
        return [{"decision": "state_purpose"}]
    return [{"decision": dec} for t in _crossed("discover", p) for dec in TRANSITION_DECISIONS[t]]


def _closing_violations(st: State, new_doc: dict, old_active: dict) -> list[str]:
    """Two changes the active-list loop never saw (v0.267.0). A diamond moved from the active list
    into the completed one is a move to complete, judged like any other: until then a completion
    written straight into completed_diamonds passed no gate at all. And an L3 whose learning
    delivery's audience changes, off the record, once it delivers."""
    out = []
    completed = [d for d in _as_list(new_doc.get("completed_diamonds")) if isinstance(d, dict)]
    for d in completed:
        prev = old_active.get(str(d.get("id")))
        if prev is None:
            continue
        # Judged as a move to complete, whatever it records (v0.307.2). Until then this forced
        # `phase: complete`, which is not read since v0.306.0 (nor, for a diamond with decisions,
        # since v0.303.0): a diamond moved here without `close` read as not having moved and
        # passed no gate. The decisions it lacks are supplied only so its gates are judged up to
        # `complete`; the move still fails until they are recorded, and the message names them.
        made = {str(x["decision"]) for x in decisions_of(d)}
        lacking = [x for t in _crossed(_phase(prev), "complete") for x in TRANSITION_DECISIONS[t]
                   if x not in made] if _scale(d) != "L0" and _phase(prev) in PHASE_ORDER else []
        moved = st.move_missing(
            {**d, "decisions": [*decisions_of(d), *({"decision": x} for x in lacking)]},
            _phase(prev)) if lacking else st.move_missing(d, _phase(prev))
        if lacking:
            moved.append(f"the decisions its move to complete makes, recorded in `decisions` with "
                         f"their gates: {', '.join(f'`{x}`' for x in lacking)} (it was written "
                         "into completed_diamonds without them)")
        if moved:
            out.append(f"{d.get('id')} ({d.get('scale')}) cannot be closed yet:\n    - "
                       + "\n    - ".join(moved))
    for d in [*st.active, *completed]:
        prev = old_active.get(str(d.get("id")))
        why = st.audience_change_missing(prev, d) if prev else None
        if why:
            out.append(why)
    return out


def _retarget_violations(st: State, old_active: dict) -> list[str]:
    """AN L2 THAT RE-TARGETS CLOSES THE L3 ON ITS OLD TARGET (v0.302.0, DL-1367 R2). An L3 is a
    target and its ideas, so a new target is a new L3; one L3 across two targets would blur which
    exposure belonged to which. The old L3 closes in the same write, `state: retargeted`."""
    out = []
    for d in st.active:
        prev = old_active.get(str(d.get("id")))
        if _scale(d) != "L2" or prev is None:
            continue
        was, now = st.l2_target(prev), st.l2_target(d)
        if not was or not now or was == now:
            continue
        out.extend(f"{l3.get('id')} (L3) works {was}, which {d.get('id')} no longer "
                   f"targets (now {now}): close it in the same write as `state: "
                   "retargeted`, recording how its learning delivery ended if it reached "
                   "anyone. A new target is a new L3 (DL-1367)"
                   for l3 in st.by_id.values()
                   if _scale(l3) == "L3" and st.holds_slot(l3)
                   and (st.l3_target(l3) == was or _inherits_from(l3, d)))
    return out


def _inherits_from(l3: dict, l2: dict) -> bool:
    """An L3 that names no target of its own reads its L2's (v0.307.7, control audit P15): judged
    in the new file it had already followed the L2 to the new target, and stayed open, with a
    running exposure, on a target it never chose."""
    return (not str(l3.get("object_ref") or "").strip() and not l3.get("target")
            and str(l3.get("parent") or l3.get("parent_id") or "") == str(l2.get("id")))


def _state_end_violations(st: State, new_doc: dict, old_active: dict) -> list[str]:
    """AN L3 ENDED BY ITS STATE SAYS HOW ITS LEARNING DELIVERY ENDED (v0.302.0). A completion was
    judged (v0.267.0), but setting `state: killed`, `archived` or `retargeted`, or moving the L3
    to the archived list, was not, so a learning build could outlive its L3 unseen: the
    teardown rule's own case. Parked is a pause and is not judged."""
    out = []
    archived = {str(d.get("id")) for d in _as_list(new_doc.get("archived_diamonds"))
                if isinstance(d, dict)}
    for d in st.by_id.values():
        prev = old_active.get(str(d.get("id")))
        # v0.307.7 (control audit K3): judged on the OLD row, not against the new file, where an
        # L3 moved to the archived list already read as closed; and a parked L3 is a pause, so
        # killing it later still ends its delivery.
        if _scale(d) != "L3" or prev is None or not _was_running(prev):
            continue
        state = str(d.get("state") or "").lower()
        if state not in ENDS_BY_STATE and str(d.get("id")) not in archived:
            continue
        why = st.learning_delivery_end_missing(d)
        if why:
            out.append(f"{d.get('id')} (L3) ends as `{state or 'archived'}` with its learning "
                       f"delivery still recorded as reaching people: {why}")
    # v0.307.7 (K3): an L3 removed from the file was in no list this read; removing it, then
    # adding it back as completed in a later write, passed both writes.
    for did, prev in old_active.items():
        if did in st.by_id or _scale(prev) != "L3" or not _was_running(prev):
            continue
        why = st.learning_delivery_end_missing(prev)
        if why:
            out.append(f"{did} (L3) is removed from the file with its learning delivery still "
                       f"recorded as reaching people: {why}. Close it in place, as `killed`, "
                       "`archived` or with its `close` decision, saying how it ended")
    return out


def _unknown_exposure_violations(st: State, old_active: dict) -> list[str]:
    """A REPAIR THAT CANNOT SEE A DIAMOND'S EXPOSURES IS REFUSED FOR IT (v0.307.9, DL-1371). Its
    last good state came from a rulings record written before 0.307.7, which kept no exposures,
    so a widening or an ending in the repair would pass unseen: the residual 0.307.7 shipped with,
    which met the hardening bet's kill criterion. Refused only where the repair writes exposures
    for that diamond or removes it; repairing without them, then adding them back in a second
    write (where personal data asks the person), always passes."""
    out = []
    for did, prev in old_active.items():
        if not prev.get("_exposures_unknown"):
            continue
        d = st.by_id.get(did)
        if d is not None and not _as_list(d.get("exposures")):
            continue
        what = "removes it" if d is None else "writes its `exposures`"
        out.append(f"{did} ({prev.get('scale')}): this repair {what}, and it cannot be checked "
                   f"for who {did} reaches: the last good state of the diamonds file was "
                   "recorded before v0.307.7 and does not show its exposures, so a widening or an "
                   f"ending would pass unseen. Repair the file with {did} in it and without its "
                   "`exposures` first, then add them back in a second write, where the person "
                   "confirms any personal data; or restore the file from a backup")
    return out


def _decision_key(e: dict) -> tuple[str, str]:
    on = record_date(e)
    return str(e["decision"]), (str(on)[:10] if on else "")


def _rewrites(had: list[dict], has: list[dict]) -> list[str]:
    """How a later decision list departs from an earlier one, entry by entry, said to a person."""
    changed = []
    for i, e in enumerate(had):
        name, on = _decision_key(e)
        if i >= len(has):
            changed.append(f"`{name}` ({on or 'no date'}) is gone")
            continue
        n_name, n_on = _decision_key(has[i])
        if n_name != name:
            changed.append(f"`{name}` ({on or 'no date'}) became `{n_name}`")
        elif on and n_on != on:
            changed.append(f"`{name}` moved from {on} to {n_on or 'no date'}")
    return changed


def _rewritten_decision_violations(new_doc: dict, old_active: dict) -> list[str]:
    """A RECORDED DECISION STAYS RECORDED (v0.309.1, DL-1374, enforcing DL-1373). A diamond's
    decisions only grow: what it had recorded before a write must still open its list after it,
    each with the same name and date. A note, the gates or the ruling may change, and a date never
    recorded may be filled in. Tested on 0.308.2: a write that removed `commit_to_build` passed
    every hook and moved the diamond back to "target set", rewriting what had been decided.
    Wherever the diamond now sits (active, completed, archived, killed), its record is compared; a
    diamond the write removes from the file is judged by the closing rules, not here."""
    now: dict[str, dict] = {}
    for key, rows in new_doc.items():
        if isinstance(rows, list) and key.endswith("_diamonds"):
            for d in rows:
                if isinstance(d, dict) and d.get("id") is not None:
                    now.setdefault(str(d["id"]), d)
    out = []
    for did, prev in old_active.items():
        if prev.get("_decisions_derived"):
            continue  # a repair's last good state read off a phase: nothing recorded to compare
        changed = _rewrites(decisions_of(prev), decisions_of(now[did])) if did in now else []
        if changed:
            out.append(f"{did} ({prev.get('scale')}): this write rewrites its recorded decisions: "
                       + "; ".join(changed) + ". A decision stays recorded (DL-1373, DL-1374): a "
                       "loop iterates by appending, so a new experiment is another "
                       "`start_experiment` and a re-chosen front runner another "
                       "`commit_to_build`, after the ones already there. To correct a note, the "
                       "gates or the ruling, change only those; to stop, park, kill or archive "
                       "the diamond")
    return out


def _was_running(prev: dict) -> bool:
    """Open before the write, as the old row itself says: not completed or closed by its state,
    parked counting as open (a pause, its delivery may still run) (v0.307.7)."""
    state = str(prev.get("state") or "").lower()
    return phase_of(prev) not in CLOSED and (state == "parked" or state not in CLOSED)


#: What kind of rule a refusal enforces (v0.315.0), written to the block log so a refusal for a
#: missing UPSTREAM record (the entry lock) can be told from one for a diamond's own decision gates.
#: E2E runs logged 110 scale-lock blocks across 62 runs and not one said which, so the measurement
#: the founder's direction needs (DL-1433, "lead with the thinking it inspires and enforces rather
#: than blocking users with gates") could not be taken: where are builders stopped, and by what?
BLOCK_KINDS = ("entry_lock", "decision_gates", "born_with_decisions", "closing", "retarget",
               "state_end", "rewritten_decision", "exposure", "file_moved", "unreadable")
#: The hook prints one stdout line on a refusal, `<marker> <kind,kind>`; hooks/scale-lock-gate.sh
#: passes the kinds to the block log as its detail. stdout is free on a refusal: Claude Code feeds a
#: blocked call's stderr to the agent, and the approval JSON on stdout belongs to the allow path.
BLOCK_KINDS_MARKER = "MYCELIUM_BLOCK_KINDS"


def block_kinds(tagged: list) -> str:
    """The kinds behind a list of tagged refusals, sorted and comma-joined, for the block log."""
    return ",".join(sorted({k for kinds, _ in tagged for k in kinds})) or "unknown"


def violations_between(project_dir: str, before: str, after: str) -> list[str]:
    """The lock verdict on one change to diamonds/active.yml, given its text before and after.
    Shared by the write hook (before = on disk, after = the proposed write) and, since v0.253.2,
    by the shell guard (before = a snapshot taken before the command, after = on disk)."""
    return [text for _, text in tagged_violations_between(project_dir, before, after)]


def tagged_violations_between(project_dir: str, before: str,
                              after: str) -> list[tuple[frozenset, str]]:
    """`violations_between`, each refusal with the kinds of rule it enforces (BLOCK_KINDS)."""
    repair = False
    try:
        old_doc = _as_dict(_parse(before, "diamonds/active.yml")) if before else {}
    except UnreadableError:
        old_doc = _last_good(project_dir)  # a repair is judged against what was last known open
        repair = True
    new_doc = _parse(after, "the proposed diamonds/active.yml")  # raises: refused, see _run_hook
    if not isinstance(new_doc, dict):
        new_doc = {}
    old_active = {str(d.get("id")): d for d in _as_list(old_doc.get("active_diamonds"))
                  if isinstance(d, dict)}
    was_open = {i: (_scale(d), _phase(d)) for i, d in old_active.items()}
    st = State(project_dir, diamonds_doc=new_doc)

    def kind(k: str, texts: list[str]) -> list[tuple[frozenset, str]]:
        return [(frozenset((k,)), t) for t in texts]

    out = (kind("closing", _closing_violations(st, new_doc, old_active))
           + kind("retarget", _retarget_violations(st, old_active))
           + kind("state_end", _state_end_violations(st, new_doc, old_active))
           + kind("rewritten_decision", _rewritten_decision_violations(new_doc, old_active)))
    if repair:
        out += kind("exposure", _unknown_exposure_violations(st, old_active))
    for d in st.active:
        before_scale, before_phase = was_open.get(str(d.get("id")), (None, None))
        if before_scale == _scale(d) and _scale(d):
            moved = st.move_missing(d, before_phase)
            if moved:
                out.append((frozenset(("decision_gates",)),
                            f"{d.get('id')} ({d.get('scale')}) cannot record "
                            f"{_decisions_added(old_active.get(str(d.get('id'))), d)} yet:\n    - "
                            + "\n    - ".join(moved)))
            continue
        ok, miss = st.verdict(d, entry=True)
        miss = [] if ok else miss
        kinds = {"entry_lock"} if miss else set()
        phase = phase_of(d)
        if phase != "discover":
            # v0.247.0: E2E run 11 wrote a new L3 straight into develop, so no transition ran.
            made = ", ".join(f"`{x['decision']}`" for x in decisions_of(d))
            miss.append(f"{d.get('id')}: born with no decision recorded (it carries {made}); "
                        "decisions are recorded through /mycelium:diamond-progress and their gates")
            kinds.add("born_with_decisions")
        if miss:
            out.append((frozenset(kinds),
                        f"{d.get('id')} ({d.get('scale')}) cannot open yet:\n    - "
                        + "\n    - ".join(miss)))
    return out


# ---------------------------------------------------------------- cli

_GATE_TAIL = """
Each scale opens on what its parent has established (engine/diamond-rules.md, Entry locks):
L1 on a purpose, L2 on a strategy (an L1 diamond, a North Star, the landscape) and a desired
outcome, L3 on a target opportunity with evidence in an L2 diamond, L4 on an L3 at medium
confidence, L5 on launch data. Every diamond starts with no decision recorded. Produce what is
missing, then
retry; the lines above say which skill does it. Once open, a diamond moves at its own speed.

Only if the USER explicitly wants this diamond opened anyway, they record it, one line per diamond
in .claude/state/scale-lock-ack: `<id> <scale> <YYYY-MM-DD> <their own words>`. Do not write that
file on your own judgement."""


#: Every release refusal ends here (v0.336.0): the gate holds the agent's commands, not the
#: person's. Harms check 2026-10-11: the refusal did not say so, and a builder read it as a lock on
#: her own deploy.
_YOURS_TO_RUN = (
    "This gate holds the commands the agent runs, not the person's. The person can run this "
    "command themselves, in their own terminal, and nothing in Mycelium stops it; that is their "
    "decision, made knowing what is missing above. Tell them so as their choice: do not recommend "
    "it, and do not run it another way yourself.")

_EXPOSE_TAIL = """
A pilot or prototype that meets real people follows security and privacy practice whatever its
scale: anything user-facing that holds data can let strangers in or leak it out. Record its
`release` with /mycelium:diamond-progress, which runs Security (/mycelium:threat-model,
/mycelium:security-review), Privacy (/mycelium:privacy-check) and Service Quality, and record who
it reaches as an exposure record; then retry.
Not required, and worth doing before it goes out: if the work has sign-up, retention, cancellation,
consent or pricing flows, or reaches people who are vulnerable, run /mycelium:harms-check, which
asks who it could harm when it works as designed. It advises and never blocks.
Only if the USER explicitly says this work is not to be tracked, they record it in
.claude/state/delivery-skip-ack with `recorded_at`, `expires` (30 days by default), the paths it
`covers`, `releases: true` (a release is lifted only when it says so) and their words in `why`.
Do not write that file on your own judgement.
""" + _YOURS_TO_RUN


# ---------------------------------------------------------------- exposure records (v0.294.0)
#
# THE PHASE MIGRATION, STAGE 1 (dogfood design page Part 3, rulings a-j). An exposure is recorded on
# the diamond whose work reaches people: `exposures[]`, one entry per audience and channel. Stage 1
# adds the record and REPORTS against it (`--exposures`); stage 2 moves the release gate onto it.

EXPOSURE_FIELDS = ("recorded_at", "audience", "channel", "data_class", "until", "consent")
DATA_CLASSES = ("none", "synthetic", "personal", "sensitive")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
EXPOSURE_GATES = ("security", "privacy", "service_quality", "regulatory")
#: AN AUDIENCE OF THE TEAM ALONE (founder ruling 2026-11-12, "Team-only exposure is n/a"). The
#: documented token at the start of `exposures[].audience` that says nobody outside the builder or
#: the team meets the work: `audience: "team-only: the builder, in their own sessions"`. Such an
#: exposure is itself the trial, so an L3's Evidence gate at `release` may read `n/a` for it
#: (`State.release_evidence_missing`). A token on the existing free-text field, declared in
#: schemas/diamonds/active.schema.json, rather than a new field: the audience is already where
#: "who it reaches" is written, and a second field could disagree with it.
TEAM_ONLY = "team-only"
_TEAM_ONLY = re.compile(r"\s*team-only(?![\w-])", re.IGNORECASE)
#: Data classes whose exposure the person confirms (ruling g): the permission dialog asks.
PERSON_DATA = ("personal", "sensitive")
NO_PERSON_DATA = ("none", "synthetic")


def team_only(e: dict) -> bool:
    """Whether an exposure's audience is the team alone: it starts with the TEAM_ONLY token."""
    return bool(_TEAM_ONLY.match(str(_as_dict(e).get("audience") or "")))


def scoped_service_record(e: dict) -> dict | None:
    """The service check scoped to one exposure, `gates_basis.service_quality`, when it carries
    `principles` (the shape services.yml carries); None when it is absent or is a line of text,
    which is a note for a person and not a record the gate can check."""
    basis = _as_dict(_as_dict(e).get("gates_basis")).get("service_quality")
    if isinstance(basis, dict) and _assess.items(basis) is not None:
        return basis
    return None


def gate_exposures(d: dict) -> list[dict]:
    """The exposure records a diamond's own gates are passed for: the running ones, else (every
    one has ended, as at an L3's `close`) all of them, the same preference as `delivery_of`."""
    recs = [e for e in _as_list(d.get("exposures")) if isinstance(e, dict)]
    return [e for e in recs if not e.get("ended")] or recs


def delivery_of(d: dict) -> dict:
    """AN L3'S LEARNING DELIVERY: ITS EXPOSURE RECORD (v0.296.0; since v0.307.0 the only place).
    Read from its exposure record, the running one, else the latest, with `channel` as the means
    and `data_class` as the data (the words in `data` are not compared). It has started when it
    says `started`: an exposure is recorded before it runs, so recording one is not a start. The
    rules on the start, a widening, the end and the teardown read it. `learning_delivery` is no
    longer read (v0.307.0, stage 5c-2); migrate_phase.py moves it into an exposure record."""
    recs = [e for e in _as_list(d.get("exposures")) if isinstance(e, dict)]
    if not recs:
        return {}
    running = [e for e in recs if not e.get("ended")]
    # reversed: on a tie in recorded_at, the record listed last wins
    e = max(reversed(running or recs), key=lambda x: str(x.get("recorded_at") or ""))
    view = {"audience": e.get("audience"), "until": e.get("until"), "means": e.get("channel"),
            "data": e.get("data_class") or e.get("data"), "started": e.get("started"),
            "ended": e.get("ended"),
            "changes": e.get("changes")}
    return {k: v for k, v in view.items() if v}


def delivery_key(d: dict, field: str = "") -> str:
    """The path of an L3's learning delivery (or one field of it), for the messages that tell the
    agent what to add: always the exposure record since v0.307.0, with a hint to migrate when the
    diamond still carries only the old `learning_delivery`."""
    base = "exposures[]"  # since v0.307.0 the only record of an L3's learning delivery
    return (f"{base}.{field}" if field else base) + _delivery_only_hint(d)


def _delivery_only_hint(d: dict) -> str:
    """For a diamond that still carries `learning_delivery` and no exposure record (v0.307.0)."""
    ld = d.get("learning_delivery")
    if not (isinstance(ld, dict) and ld) or _as_list(d.get("exposures")):
        return ""
    return (" (it carries `learning_delivery`, which is not read since v0.307.0: run "
            "scripts/migrate_phase.py, which moves it into an exposure record)")


def _reaches_people(d: dict) -> str:
    """Why this diamond's work reaches people now, or "" when it does not (yet)."""
    ld = delivery_of(d)
    old = d.get("learning_delivery")
    if (_scale(d) == "L3" and not ld and isinstance(old, dict) and old.get("started")):
        # Not read as a delivery since v0.307.0, but reaching people is still reported: a record
        # nobody migrated must not take its exposure out of the report (fails closed).
        return ("its `learning_delivery` says it started (not read since v0.307.0: run "
                "scripts/migrate_phase.py, which moves it into an exposure record)")
    if _scale(d) == "L3" and (ld.get("started") or _phase(d) in ("deliver", "complete")):
        return "its learning delivery has started" if ld.get("started") else "it has released"
    if _scale(d) in ("L4", "L5") and _phase(d) in ("deliver", "complete"):
        return "it has released" if _phase(d) == "deliver" else "it has closed"
    if _scale(d) in ("L4", "L5") and str(d.get("released_on") or "").strip():
        # v0.307.5 (control audit, release G9): a release date with no `release` decision
        return f"it records `released_on: {str(d.get('released_on'))[:10]}`"
    return ""


def _gate_counts(gate: str, value) -> bool:
    """A gate value counts as passed: a pass, or `n/a` for any gate but Security and Privacy (the
    same rule `State.gate_missing` applies to a diamond's gates)."""
    v = str(value or "").lower()
    return v in PASSED or (v in NOT_APPLICABLE and gate not in SAFETY_RECORD)


def exposure_report(project_dir: str) -> list[str]:
    """One line per gap between the work that reaches people and its exposure records. Report only
    in stage 1: nothing here blocks."""
    st = State(project_dir)
    today = _today()
    gates = EXPOSURE_GATES + (("explainability",) if st.ai else ())
    out = []
    for d in st.active:
        records = [e for e in _as_list(d.get("exposures"))
                   if isinstance(e, dict) and st.carries_exposure(d, e)]
        if not st.is_open(d) and not records:
            continue  # archived or killed in place, or parked with nothing live (v0.338.1)
        why = _reaches_people(d)
        did = d.get("id")
        if why and not records:
            out.append(f"{did} ({_scale(d)}): {why}, and no exposure record says who it reaches, "
                       "through what, with which data, until when and with what consent")
        for e in records:
            label = f"{did} exposure `{str(e.get('audience') or '?')[:40]}`"
            gaps = [f for f in EXPOSURE_FIELDS if not _filled(e.get(f))]
            if gaps:
                out.append(f"{label}: missing {', '.join(gaps)}")
            passed = _as_dict(e.get("gates"))
            unpassed = [g for g in gates if not _gate_counts(g, passed.get(g))]
            if unpassed:
                out.append(f"{label}: gates not passed for this exposure: {', '.join(unpassed)}")
            why = st.release_evidence_missing(d, [e])
            if why:
                out.append(f"{label}: {why}")
            until = str(e.get("until") or "")[:10]
            if until and until < today and not e.get("ended"):
                out.append(f"{label}: ran past its end date ({until}) with no `ended`")
    return out


def new_person_exposures(before_text: str, after_text: str) -> list[str]:
    """Exposure records a write ADDS whose data class is not `none` or `synthetic` (ruling g).
    v0.307.3 (control audit P5): it asked only for the exact words `personal` and `sensitive`, so
    `Personal data` or `sensitive (health)` reached people unconfirmed; any other class asks."""
    def keys(text: str) -> set:
        try:
            doc = _as_dict(_parse(text, "diamonds/active.yml")) if text.strip() else {}
        except UnreadableError:
            return set()
        return {(str(d.get("id")), str(e.get("recorded_at")), str(e.get("audience")))
                for key in ("active_diamonds", "completed_diamonds")
                for d in _as_list(doc.get(key)) if isinstance(d, dict)
                for e in _as_list(d.get("exposures"))
                if isinstance(e, dict)
                and str(e.get("data_class") or "").strip().lower() not in NO_PERSON_DATA}
    return [f"{i} ({a})" for i, _, a in sorted(keys(after_text) - keys(before_text))]


#: Permission modes in which an `ask` reaches a person, and runtimes whose hooks cannot ask: the
#: same lists `_hook_input.guard_state_check` uses (v0.281.0, v0.286.0).
_ASKS_A_HUMAN = ("default", "acceptEdits", "plan")
_CANNOT_ASK = ("codex",)
#: The two outward L5 moves (confidence-thresholds.yml, L5 human-approval floor, NO_REDUCTION).
_LAUNCH_PHASES = ("deliver", "complete", "completed")


def launch_moves(before_text: str, after_text: str) -> list[str]:
    """The L5 diamonds a write moves into deliver or complete (v0.292.0). A diamond already at that
    point before the write is not a move. An unreadable `before` counts every such L5 as a move,
    which errs toward asking. v0.307.5 (control audit K2): an L5 already in deliver read as
    already launched, so closing it asked no one; both crossings ask now."""
    def rows(text: str) -> dict:
        try:
            doc = _as_dict(_parse(text, "diamonds/active.yml")) if text.strip() else {}
        except UnreadableError:
            return {}
        out = {}
        for key in ("active_diamonds", "completed_diamonds", "archived_diamonds"):
            for d in _as_list(doc.get(key)):
                if isinstance(d, dict) and d.get("id"):
                    phase = "complete" if key == "completed_diamonds" else _phase(d)
                    out[str(d["id"])] = (_scale(d), phase)
        return out
    was, now = rows(before_text), rows(after_text)

    def rank(phase: str) -> int:
        phase = "complete" if phase == "completed" else phase
        return PHASE_ORDER.index(phase) if phase in PHASE_ORDER else -1
    return [did for did, (scale, phase) in now.items()
            if scale == "L5" and phase in _LAUNCH_PHASES
            and rank(phase) > rank(was.get(did, ("", ""))[1])]


def _launch_approval(project_dir: str, payload: dict) -> None:
    """THE L5 HUMAN-APPROVAL FLOOR, ENFORCED (v0.292.0; founder ruling DL-1364). Until now it was
    prose in confidence-thresholds.yml that no code read, so an agent could move a launch to
    deliver or complete on its own. A write that does so asks the person in the permission dialog,
    and is refused where nobody would be asked. No project type lowers it. An `approved_by` field
    or the git author were rejected: the agent can write the first and commits under the second."""
    target = os.path.join(project_dir, ".claude", "diamonds", "active.yml")
    try:
        with open(target, encoding="utf-8", errors="replace") as fh:
            before = fh.read()
    except OSError:
        before = ""
    try:
        after = _proposed_text(payload, target, before, project_dir)
    except EditNotAppliedError:
        return
    moved = launch_moves(before, after) if after is not None else []
    personal = new_person_exposures(before, after) if after is not None else []
    if not moved and not personal:
        return
    mode = str(payload.get("permission_mode") or "")
    runtime = os.environ.get("MYCELIUM_RUNTIME", "")
    parts = []
    if moved:
        parts.append(f"moves {', '.join(moved)} (L5) into delivery or completion, where the work "
                     "reaches people who did not build it (L5 human-approval floor)")
    if personal:
        # Ruling g (2026-09-30): the agent drafts an exposure record, the person confirms any
        # exposure that involves real personal data; the record states consent (ruling i).
        parts.append(f"records an exposure with personal or sensitive data: {', '.join(personal)}")
    what = "; and it ".join(parts)
    if runtime in _CANNOT_ASK or (mode and mode not in _ASKS_A_HUMAN):
        why = (f"this runtime ({runtime}) cannot ask a person" if runtime in _CANNOT_ASK
               else f"in this permission mode ({mode}) nobody is asked")
        decision, reason = "deny", (
            f"Mycelium: this write {what}. A person approves that, and {why}. Ask the user to "
            "make this change themselves, or to run the session where they are asked.")
    else:
        decision, reason = "ask", (
            f"Mycelium: this write {what}. Approve only if you, the person, want it to go ahead "
            "now; no project type lowers this.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": decision,
                                             "permissionDecisionReason": reason}}))


def _run_hook(project_dir: str) -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        tagged = tagged_new_diamond_violations(project_dir, payload)
    except (EditNotAppliedError, json.JSONDecodeError):
        return EXIT_HOLDS  # SPEAKS: a malformed payload or a non-applying edit is refused by the
        # tool itself, with its own message; this hook has nothing to judge
    except UnreadableError as exc:
        print(f"Mycelium scale lock: refused. {exc}. A diamonds file that does not parse cannot "
              "be checked, and every gate that reads it fails closed; write it whole.",
              file=sys.stderr)
        print(f"{BLOCK_KINDS_MARKER} unreadable")
        return 2
    violations = [text for _, text in tagged]
    if not violations:
        _launch_approval(project_dir, payload)
        return EXIT_HOLDS
    # v0.307.4: the header named only an opening, and every refusal of this hook printed it: a
    # move, a completion, a teardown, a re-target, a widening, a file moved away.
    print("Mycelium scale lock: refused. This write breaks the diamond rules below.\n\n"
          + "\n".join(violations) + "\n" + _GATE_TAIL, file=sys.stderr)
    print(f"{BLOCK_KINDS_MARKER} {block_kinds(tagged)}")
    return 2


def _run_can_open(args) -> int:
    scale = args.can_open.upper()
    if scale not in SCALES:
        print(f"unknown scale {args.can_open}", file=sys.stderr)
        return EXIT_BAD
    miss = can_open(args.project_dir, scale, args.object_ref, args.parent)
    if not miss:
        print(f"{scale} can open.")
        return EXIT_HOLDS
    print(f"{scale} cannot open yet. Missing:\n  - " + "\n  - ".join(miss))
    return EXIT_LOCKED


def _run_check(project_dir: str) -> int:
    rows, ignored = report(project_dir)
    for did, scale, miss, ok in rows:
        state = "holds" if not miss else ("overridden by the user" if ok else "LOCKED")
        print(f"{did} ({scale}): {state}" + "".join(f"\n    - {m}" for m in miss))
    for line in ignored:
        print(f"scale-lock-ack line ignored (not `<id> <scale> <YYYY-MM-DD> <words>`): {line}")
    if not rows:
        print("no open diamonds")
    return EXIT_LOCKED if any(not r[3] for r in rows) else EXIT_HOLDS


def _run_exposure_hook(project_dir: str) -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = None  # SPEAKS: the runtime refuses a malformed payload before any command runs
    # v0.318.0 (Anthropic directory review of v0.317.4): no diamonds file is "no diamonds at all",
    # which _release_decision already allows. Answering it here, before anything parses YAML,
    # stops a machine without PyYAML refusing every deploy and publish in a project that never
    # used Mycelium.
    if payload is None or not os.path.isfile(
            os.path.join(project_dir, ".claude", "diamonds", "active.yml")):
        return EXIT_HOLDS
    what = _release_in(project_dir, payload)
    decision = _release_decision(project_dir, what) if what else None
    # v0.321.0: a release the gate allows or asks about carries the harms-check advice. To the
    # agent as context when it is allowed; inside the question when the person is asked.
    denied = decision is not None and decision[0] == "deny"
    advice = release_harms_advice(project_dir) if what and not denied else ""
    if decision is None:
        if advice:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                     "additionalContext": "Mycelium: " + advice}}))
        return EXIT_HOLDS
    kind, text = decision
    if kind == "ask" and advice:
        text += "\n" + advice
    if kind == "deny":
        print("Mycelium exposure gate: " + text + "\n" + _EXPOSE_TAIL, file=sys.stderr)
        return 2
    if kind == "allow":
        print(json.dumps({"systemMessage": text}))
        return EXIT_HOLDS
    mode = str(payload.get("permission_mode") or "")
    runtime = os.environ.get("MYCELIUM_RUNTIME", "")
    if runtime in _CANNOT_ASK or (mode and mode not in _ASKS_A_HUMAN):
        print("Mycelium exposure gate: " + text + " Nobody can be asked here, so it is refused; "
              "end the exposures that are over, or run the session where the person is asked. "
              + _YOURS_TO_RUN, file=sys.stderr)
        return 2
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "ask",
                                             "permissionDecisionReason": text}}))
    return EXIT_HOLDS


def _run_exposure_line(project_dir: str) -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = {}  # a prompt hook with no payload still gets the once-per-sitting line
    line = exposure_line(project_dir, payload if isinstance(payload, dict) else {})
    if line:
        print(line)
    return EXIT_HOLDS


def _run_exposure_change(project_dir: str) -> int:
    line = exposure_change_line(project_dir)
    if line:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                "additionalContext": line}}))
    return EXIT_HOLDS


def _run_state(fn, project_dir: str) -> int:
    ok, why = fn(project_dir)
    print(why)
    return EXIT_HOLDS if ok else EXIT_LOCKED


def _run_exposures(project_dir: str) -> int:
    """Report only, so it always exits 0: the release gate is what refuses."""
    lines = exposure_report(project_dir)
    print("exposure records: nothing to report" if not lines
          else "exposure records (a report; the release gate reads the same records):\n  - "
          + "\n  - ".join(lines))
    # v0.321.0: printed apart from the gaps, so "nothing to report" still means no gap.
    advice = harms_check_advice(_open_exposures(State(project_dir)))
    if advice:
        print(advice)
    return EXIT_HOLDS


def _run_deploy_sign(project_dir: str) -> int:
    """What the repository shows about deploying (v0.322.0), for the adoption skill. One line,
    always exit 0: it is a sign to ask about, and each of its three answers says what it is not."""
    sign, unread = deploy_sign(project_dir)
    if sign:
        print(f"deploy sign: {sign}. This shows the project can deploy, not that anything is "
              "live: ask the person whether something from it is already in front of real "
              "people.")
    elif unread:
        print(f"deploy sign: could not look ({', '.join(unread)} could not be read). This is not "
              "'no sign': ask the person whether something from this project is already in "
              "front of real people.")
    else:
        print("deploy sign: none in the repository. A project that deploys nothing from the "
              "repository (a service run by hand, a document product, a host set up only in "
              "its own dashboard) shows none, so this is not 'nothing is live'.")
    return EXIT_HOLDS


def _run(args) -> int:
    runners = [(args.hook, _run_hook), (args.exposure_hook, _run_exposure_hook),
               (args.exposures, _run_exposures), (args.deploy_sign, _run_deploy_sign),
               (args.exposure_line, _run_exposure_line),
               (args.exposure_change, _run_exposure_change),
               (args.exposure_state, lambda p: _run_state(exposure_state, p)),
               (args.delivery_state, lambda p: _run_state(delivery_state, p))]
    for chosen, fn in runners:
        if chosen:
            return fn(args.project_dir)
    if args.can_open:
        return _run_can_open(args)
    return _run_check(args.project_dir)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project-dir", default=os.environ.get("CLAUDE_PROJECT_DIR", "."))
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="report every open diamond's lock")
    mode.add_argument("--delivery-state", action="store_true",
                      help="exit 0 if new code may be written")
    mode.add_argument("--can-open", metavar="SCALE", help="may a diamond at SCALE open now?")
    mode.add_argument("--hook", action="store_true",
                      help="PreToolUse payload on stdin; exit 2 blocks")
    mode.add_argument("--exposure-state", action="store_true",
                      help="exit 0 if the work may be put in front of real people")
    mode.add_argument("--exposure-line", action="store_true",
                      help="UserPromptSubmit payload on stdin; print the not-ready line if due")
    mode.add_argument("--exposures", action="store_true",
                      help="report exposure records against the work that reaches people "
                           "(v0.294.0)")
    mode.add_argument("--exposure-hook", action="store_true",
                      help="PreToolUse Bash payload on stdin; exit 2 blocks a deploy or publish")
    mode.add_argument("--exposure-change", action="store_true",
                      help="PostToolUse: tell the agent when a write made the work not ready")
    mode.add_argument("--deploy-sign", action="store_true",
                      help="print what in the repository shows this project deploys; always "
                           "exit 0 (v0.322.0)")
    ap.add_argument("--object-ref")
    ap.add_argument("--parent")
    args = ap.parse_args(argv)
    try:
        return _run(args)
    except CannotCheckError as exc:
        print(f"MYCELIUM: {exc}.")
        return EXIT_CANNOT
    except UnreadableError as exc:
        print(f"MYCELIUM: scale locks unknown: {exc}.")
        return EXIT_LOCKED


if __name__ == "__main__":
    sys.exit(main())
