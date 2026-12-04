# cctune: the audit

[← Project overview](../../README.md) · [cctune-apply: apply the plan →](../cctune-apply/README.md)

`/cctune` reads your Claude Code transcripts and config, checks every finding against the official
docs, and writes a ranked plan. It changes nothing in your setup; [`/cctune-apply`](../cctune-apply/README.md)
applies the items you choose.

## Arguments

`/cctune [days] [projects] [focus]`, all optional:

| Argument | Default | Example |
| :- | :- | :- |
| `days` | 30 | `/cctune 14` |
| `projects` | your five busiest projects | `/cctune 30 project_a,project_b` |
| `focus` | every angle | `/cctune 30 "" prompting` |

A focus runs a subset of the analysis agents (briefs in [`reference/briefs.md`](reference/briefs.md)).
F (config and instructions), H (security) and the adversarial review J run under every focus.

| Focus | Agents |
| :- | :- |
| `cost` | E subagents, I context, K skill and tool coverage, F, H |
| `speed` | C waits, D permissions and hooks, F, H |
| `quality` | B interactive workflow, G quality, F, H |
| `security` | D, H, F |
| `prompting` | B, L instruction layer, M prompt rewrites, F, H |
| `automation` | A headless runs, K, M, F, H |
| none | all twelve (A–I, K–M) |

A full run over 30 days of a heavy user costs roughly 650,000 to 1,000,000 tokens.

## What it reads and writes

| Reads | Writes |
| :- | :- |
| `~/.claude/projects/**/*.jsonl` (streamed line by line) | `~/.claude/tune/plans/<date>-<id>.json`: the plan |
| `~/.claude/settings.json`, `~/.claude.json`, plugins, skills, hooks | `<plan>.md` and `<plan>.html`: the report and the page |
| `CLAUDE.md`, `AGENTS.md` and rule files | `~/.claude/tune/work/<session>/`: scan output for this run |
| The official Claude Code docs, fetched each run | `~/.claude/tune/work/cache/`: scan cache, so later runs read only new files |

Secret values are never printed or stored: key names and paths only.

## Reference files

| File | Holds |
| :- | :- |
| [`reference/schema.md`](reference/schema.md) | Every signal the scan counts, and how |
| [`reference/briefs.md`](reference/briefs.md) | The agent briefs and the focus table |
| [`reference/prompts.md`](reference/prompts.md) | How repeated prompts are grouped by meaning and rewritten |
| [`reference/plan.md`](reference/plan.md) | The `plan.json` format: fields, risks, operations, checks |
| [`reference/report.md`](reference/report.md) | What the terminal report contains |
| [`reference/docs.md`](reference/docs.md) | Which docs pages are fetched and graded |
| [`reference/traps.md`](reference/traps.md) | Mistakes earlier audits made, checked on every run |

## Install

Both skills install together as one plugin; see [Quick start](../../README.md#quick-start).

## Tests

`python3 -m pytest -q skills/cctune` from the repository root.
