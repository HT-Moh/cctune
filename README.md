# cctune

[![tests](https://github.com/HT-Moh/cctune/actions/workflows/tests.yml/badge.svg)](https://github.com/HT-Moh/cctune/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Tune your Claude Code setup from your own transcripts.**

`/cctune` reads your last 30 days of sessions and your config, checks every finding against the
official docs, and writes a ranked plan. `/cctune-apply` applies the items you choose, with a
diff first and a rollback after. The audit itself changes nothing, and neither skill prints a
secret.

![The plan page: a Start here list, items grouped by phase, one item open with its evidence and coloured diff](docs/plan-page.png)

<sub>The plan page, rendered from the made-up [`docs/sample-plan.json`](docs/sample-plan.json).</sub>

## Quick start

1. Install the plugin in Claude Code, then restart it:
   ```text
   /plugin marketplace add HT-Moh/cctune
   /plugin install cctune@cctune
   ```
2. Run the audit: `/cctune`. You get a ranked plan and a link to its page.
3. On the page, choose **Apply**, **Done**, **Later** or **Dismiss** for each item, then paste
   the command it builds into Claude Code. Claude previews every change and asks before writing.

Needs Python 3.10+, `jq` and `curl`, plus `gh` for the quality checks.

To install from a clone instead, so `git pull` updates it, link both skills side by side
(they import from each other):

```bash
git clone https://github.com/HT-Moh/cctune.git ~/src/cctune
ln -s ~/src/cctune/skills/cctune ~/.claude/skills/cctune
ln -s ~/src/cctune/skills/cctune-apply ~/.claude/skills/cctune-apply
```

## Commands

| Command | What it does |
| :- | :- |
| `/cctune` | Audit the last 30 days of your five busiest projects |
| `/cctune 30 project_a,project_b cost` | Audit two projects with one focus |
| `/cctune-apply --decide …` | Apply the decisions you made on the page, after one confirmation |
| `/cctune-apply --from-page` | The same, read from the decisions the page saved |
| `/cctune-apply P1-01 P1-03` | Preview two items, then apply them |
| `/cctune-apply --rollback P1-03` | Undo one applied item |

Every argument, focus and command is in the skill references:

- [**cctune: the audit**](skills/cctune/README.md): arguments, focus areas, what it reads and writes, reference files.
- [**cctune-apply: apply the plan**](skills/cctune-apply/README.md): every command, selection, and how changes stay safe.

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
  P --> M["Markdown report"]
  P --> H["Plan page<br/>decide each item"]
  H --> X["/cctune-apply<br/>preview, confirm, apply, rollback"]
```

- **Scan.** Scripts read transcripts line by line, so a 700 MB session file is fine. Every signal
  is documented in [`reference/schema.md`](skills/cctune/reference/schema.md).
- **Agents.** Each agent checks one area and must cite counts and docs. A final review tries to
  disprove the draft plan. The briefs are in [`reference/briefs.md`](skills/cctune/reference/briefs.md).
- **Plan.** `plan.json` is the single source of truth: each item has a risk (`safe`, `review`,
  `manual`), evidence, a docs link, checks, and operations a script can run
  ([`reference/plan.md`](skills/cctune/reference/plan.md)).
- **Apply.** `apply.py` is the only part that writes: preview first, your confirmation for
  anything risky, a backup per item, and a record the next audit reads. Details in
  [cctune-apply](skills/cctune-apply/README.md#how-it-keeps-changes-safe).

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
