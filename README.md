# cctune

[![tests](https://github.com/HT-Moh/cctune/actions/workflows/tests.yml/badge.svg)](https://github.com/HT-Moh/cctune/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Tune your Claude Code setup from your own transcripts.**

`/cctune` reads your last 30 days of sessions and your config, checks every finding against the
official docs, and writes a ranked plan. `/cctune-apply` applies the items you tick, with a diff
first and a rollback after. The audit itself changes nothing, and neither skill prints a secret.

![The plan page: items grouped by phase, one item open with its evidence and diff, the apply commands at the bottom](docs/plan-page.png)

<sub>The plan page, rendered from the made-up [`docs/sample-plan.json`](docs/sample-plan.json).</sub>

## Quick start

1. Install the plugin in Claude Code:
   ```text
   /plugin marketplace add HT-Moh/cctune
   /plugin install cctune@cctune
   ```
2. Run the audit: `/cctune`. You get a plan and a link to its checklist page.
3. Tick items on the page, paste the preview command, read the diff, then paste the apply command.

Needs Python 3.10+, `jq` and `curl`; `gh` for the quality checks. To install without the plugin,
clone the repo and symlink both skills (see [`skills/cctune/README.md`](skills/cctune/README.md)).

## Commands

| Command | What it does |
| :- | :- |
| `/cctune` | Audit the last 30 days of your five busiest projects |
| `/cctune 14` | Audit the last 14 days |
| `/cctune 30 project_a,project_b cost` | Two projects, one focus: `cost`, `speed`, `quality`, `security`, `prompting` or `automation` |
| `/cctune-apply` | Show the plan as a table, with what to do next |
| `/cctune-apply --dry-run safe` | Show the diff of every low-risk item; writes nothing |
| `/cctune-apply P1-01 P1-03` | Preview two items, then apply them with the digest the preview printed |
| `/cctune-apply --explain P0-02` | Why an item exists, its evidence, and who reads the value it changes |
| `/cctune-apply --done P0-02` | Record a step you did by hand |
| `/cctune-apply --rollback P1-03` | Restore the backup taken before P1-03 |
| `/cctune-apply --dismiss P2-04 --reason "…"` | Never propose this change again |
| `/cctune-apply --history` | Everything earlier plans applied, did or dismissed |

## What it finds

Every finding carries a count, the file it came from, and how it was counted. Interactive,
headless and subagent sessions are counted apart.

| Area | Examples |
| :- | :- |
| **Secrets** | Tokens stored as plain text in `settings.json`, `~/.claude.json` or shell files; key files other users can read |
| **Cost** | Tokens per session, compaction, skills loaded in every session that never run, unused plugins, subagents on a larger model than they need |
| **Speed** | Slow commands, wait loops, permission prompts a rule could answer, blocking hooks |
| **Quality** | Reverts, repeated edits to one file, "done" with no check run, risky command forms |
| **Prompts you repeat** | The same request in different words across sessions, rewritten once as a skill or a rule |
| **Coverage** | Skills a prompt matched that never ran; MCP servers configured but never called |
| **Drift** | Broken skill links, status-line scripts that no longer exist, config entries for deleted folders |

## How it works

```mermaid
flowchart LR
  T["Transcripts<br/>~/.claude/projects"] --> S["scan.py<br/>streams line by line"]
  C["settings, plugins,<br/>skills, CLAUDE.md"] --> S
  S --> A["Read-only agents<br/>one area each"]
  D["Official docs<br/>fetched each run"] --> A
  A --> R["Adversarial review"]
  R --> P["plan.json"]
  P --> H["Checklist page<br/>and Markdown report"]
  P --> X["/cctune-apply<br/>preview, apply, rollback"]
```

- **Scan.** Scripts read transcripts line by line, so a 700 MB session file is fine. Every signal
  is documented in [`reference/schema.md`](skills/cctune/reference/schema.md).
- **Agents.** Each agent checks one area and must cite counts and docs. A final review tries to
  disprove the draft plan. The briefs are in [`reference/briefs.md`](skills/cctune/reference/briefs.md).
- **Plan.** `plan.json` is the single source of truth: each item has a risk (`safe`, `review`,
  `manual`), evidence, a docs link, checks, and operations a script can run
  ([`reference/plan.md`](skills/cctune/reference/plan.md)).
- **Apply.** `apply.py` is the only part that writes. It refuses items whose dependencies are
  open, refuses paths outside the allowed folders, binds each apply to the diff you previewed,
  backs up each item, and records the result in `~/.claude/tune/ledger.jsonl`. The next audit
  reads that ledger, so it does not propose a settled change twice.

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
