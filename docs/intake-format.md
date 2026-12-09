# The intake format: handing work to Mycelium from another tool

**Audience**: people building a tool that comes before Mycelium, and their coding agents.
**Time to read**: 8 min.
**Last updated**: 2026-12-09.

Mycelium starts when someone can say what they want to change and for whom. Some people get there
in another tool first, or on paper. `mycelium.intake/v1` is the one file format Mycelium reads so
that this earlier work comes in as content it can work with, and is not retyped into an interview.

The format belongs to Mycelium. Any tool may write it. Mycelium reads no other tool's own format.

- The schema: [`plugins/mycelium/schemas/intake/intake.schema.json`](../plugins/mycelium/schemas/intake/intake.schema.json)
- The skill that reads a file: `/mycelium:import`
- The query that says what became of it: `/mycelium:intake-status`

## What your tool does

1. Write one JSON file per piece of work, in the shape below.
2. Give the piece of work an id your tool owns and never reuses: `<your tool>:<your id>`.
3. Tell the person to run `/mycelium:import` in their Mycelium project and give it the file.
4. Later, ask what became of it (see *Asking what became of it*).

Your tool can check a file before handing it over:

```bash
python3 <mycelium plugin folder>/scripts/intake_status.py --check path/to/file.json
```

It prints `VALID` and exits 0, or `NOT VALID` with one line per problem and exits 1. It needs
Python 3 only.

## The file

```json
{
  "schema": "mycelium.intake/v1",
  "external_ref": {"id": "yourtool:t-0007"},
  "source_tool": {"name": "yourtool", "version": "0.3.1"},
  "source_file": "briefs/t-0007.json",
  "created": "2026-12-09",
  "drafts": {
    "change_and_for_whom": "Solo consultants stop losing a day a month to chasing invoices.",
    "last_time_it_happened": "In November one of them sent the same reminder three times.",
    "most_likely_wrong": "That they would let a tool write to their clients."
  },
  "scope_suggestion": "solo_product",
  "stories": [
    {
      "when": "2026-11-28",
      "who_role": "solo consultant",
      "what_happened": "Sent the same reminder three times before the client paid.",
      "how_learned": "structured_interview",
      "is_the_builder": false
    }
  ],
  "assumptions": [
    {
      "id": "a1",
      "belief": "They will let a tool write to their clients.",
      "signal": "They send a reminder the tool drafted.",
      "type": "desirability",
      "importance": "high"
    }
  ],
  "finished_probes": [
    {
      "id": "p1",
      "targets": ["a1"],
      "method": "Showed three consultants a drafted reminder and asked them to send or not.",
      "participants": ["solo consultant", "solo consultant", "studio owner"],
      "observed": "Two sent it unchanged. One rewrote it first.",
      "started": "2026-12-02",
      "completed": "2026-12-03"
    }
  ],
  "planned_probes": [
    {
      "id": "p2",
      "targets": ["a1"],
      "prediction": "Three of five send the drafted reminder within a week.",
      "kill_criterion": "Fewer than two send it.",
      "by": "2026-12-20"
    }
  ]
}
```

| Key | Holds | Required |
|---|---|---|
| `schema` | Exactly `mycelium.intake/v1` | yes |
| `external_ref.id` | `<tool>:<id>`. Tool: lowercase letters, digits, `.`, `_`, `-`. Id: letters, digits, `.`, `_`, `-` | yes |
| `source_tool` | `name`, and `version` if you have one | `name` |
| `source_file` | Where your tool keeps its own copy | no |
| `created` | `YYYY-MM-DD` | yes |
| `drafts` | Up to three drafts: `change_and_for_whom`, `last_time_it_happened`, `most_likely_wrong` | no |
| `scope_suggestion` | `solo_hobby`, `solo_product`, `team_startup` or `team_enterprise` | no |
| `stories[]` | `when`, `who_role`, `what_happened`, `how_learned`, `is_the_builder` | all five, per story |
| `assumptions[]` | `id`, `belief`, `signal`, `type`, `importance` | `id`, `belief` |
| `finished_probes[]` | `id`, `targets`, `method`, `participants`, `observed`, `started`, `completed` | `id`, `method`, `observed`, `completed` |
| `planned_probes[]` | `id`, `targets`, `prediction`, `kill_criterion`, `by` | `id`, `prediction`, `kill_criterion`, `by` |

Values with a fixed set:

- `how_learned`: `informal_chat`, `structured_interview`, `observation`, `payment`
- `type`: `desirability`, `usability`, `feasibility`, `viability`, `ethical`
- `importance`: `high`, `medium`, `low`
- dates (`created`, `started`, `completed`, `by`): `YYYY-MM-DD`. A story's `when` may be a date or a
  plain phrase.

Limits: the file is under 1 MB; each list holds at most 100 entries; a text field holds at most
4000 characters (2000 for a belief, a signal, a prediction and a kill criterion).

## Rules that will get a file refused

- **Any key the format does not have, at any level.** There is no key for an evidence level, a
  confidence, a source class or a verdict. Mycelium assigns those itself; a file that carries one
  is refused whole.
- **Any other value of `schema`.** A file for a later version is not read in part.
- **An assumption id used twice,** or a probe whose `targets` names an id that is not in
  `assumptions`.

## Rules the person will meet at the import

- **Roles, not names.** `who_role` and `participants` hold roles ("solo consultant"). The import
  reads every text field for names, handles and addresses, shows the person what it found, and
  stores a role or leaves the item out.
- **Everything is confirmed.** Each draft is shown as a draft from your tool, and the person
  confirms or rewrites it. Each story, assumption and probe is kept or left out by the person.
  Nothing is written before they have gone through the list.
- **Mycelium sets the evidence level.** The builder's own story and an informal chat stay at the
  lowest level however many there are. One outside person reached by an interview, by watching them
  or by their paying counts as one anecdote. Three or more outside people saying the same thing
  count as data. Watching and paying are recorded as observed behaviour, which Mycelium counts as a
  second method beside what people said.
- **A finished probe is evidence, not a test Mycelium ran.** What was observed is taken; a
  conclusion is not.
- **A planned probe becomes a test design only on the person's yes.**
- **Your path stays off the shared record.** `source_file` is stored with the project only when it
  points inside the project. Any other path is kept on the person's machine and not committed.

## Where it lands

- In a project with **no purpose yet**, the import states the purpose: the drafts become the brief.
- In a project that **already has a purpose**, the import lands as one opportunity under that
  purpose. A project has one purpose. If the work is a different product, it belongs in its own
  folder.
- **One id is imported once.** A second import of the same id stops and says where the first one
  is. Updating an imported item from a newer file is not done in this version: after the import the
  person works on the item inside Mycelium, and there is no rule yet for merging their changes with
  yours. If the hunch has changed, give it a new id.

## Asking what became of it

In the project, `/mycelium:intake-status` runs this, and your tool can run it directly:

```bash
python3 <mycelium plugin folder>/scripts/intake_status.py --project-dir <project> --id yourtool:t-0007
python3 <mycelium plugin folder>/scripts/intake_status.py --project-dir <project> --list
```

It needs Python 3 and PyYAML, reads the project, and writes nothing. It prints one JSON object:

```json
{
  "schema": "mycelium.intake-status/v1",
  "as_of": "2026-12-20",
  "external_ref": "yourtool:t-0007",
  "imported_on": "2026-12-09",
  "source_tool": {"name": "yourtool", "version": "0.3.1"},
  "state": "in_work",
  "since": null,
  "attached_to": "opp-014",
  "descendants": [
    {"id": "l3-opp-014", "scale": "L3", "state": "active", "last_decision": "start_experiment"}
  ]
}
```

| `state` | Means |
|---|---|
| `not_found` | The project was read; nothing carries that id |
| `purpose_not_yet_stated` | It landed as the project's purpose, and nothing is decided on it yet |
| `purpose_stated` | It landed as the purpose, and the purpose has been stated |
| `placed` | It landed as an opportunity; it is not the one being worked now |
| `chosen` | It is the opportunity chosen to work on; no work is open on it |
| `in_work` | Work is open below it |
| `released` | Something built for it has been released |
| `closed` | Work was opened below it, none is open now, and at least one piece was closed |
| `parked`, `killed`, `archived` | The purpose itself was paused or ended; `since` holds the date when recorded |
| `discarded`, `closed`, `resolved`, `addressed` | The opportunity itself was ended, in Mycelium's word for how |

One state is returned. The record's own ending or pause comes first; otherwise the most advanced
thing below it, in the order `released`, `in_work`, `closed`, `chosen`, `placed`. `descendants`
always lists everything below the record, so your tool can make its own reading.

**Exit codes.** 0: answered, and `not_found` is an answer. 2: could not answer (not a Mycelium
project, a file that does not parse, two records with one id); the JSON then holds `error.message`
and no `state`. Do not read exit 2 as "not imported".

Not reported: confidence numbers, gate states, or why something was decided.

## What is not shown yet

The format, the check and the status query are covered by tests on files written by hand. No real
brief from another tool had been imported when this page was written. The format will be kept or
dropped on what the first real imports show.
