"""Releases and the people they reach: whether an exposure record covers a deploy, the harms
check at release, the signs of a product already live, and the exposure lines a session is shown.

Part of scale_locks.py, which imports every name here; callers go through scale_locks.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hook_input
import _secret_mask
from scale_locks_rules import (
    _LISTS,
    DELIVERY_SCALES,
    UnreadableError,
    _as_dict,
    _as_list,
    _filled,
    _load,
    _parse,
    _phase,
    _scale,
    _today,
    phase_of,
    position,
    record_date,
)
from scale_locks_state import (
    EXPOSURE_FIELDS,
    EXPOSURE_GATES,
    NO_PERSON_DATA,
    State,
    _gate_counts,
    _record_problems,
    delivery_of,
)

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
