---
name: cctune
description: Audit this user's Claude Code sessions, config and instruction files over the last N days against the official docs, and produce an evidence-backed, ranked tuning plan (settings, hooks, skills, prompts, habits, unused features) as a plan.json, a report and a checklist page from which /cctune-apply applies chosen items.
argument-hint: '[days] [projects] [focus]'
arguments: [days, projects, focus]
disable-model-invocation: true
effort: high
allowed-tools: >-
  Bash(bash ${CLAUDE_SKILL_DIR}/scripts/*) Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/*) Bash(python3 ${CLAUDE_SKILL_DIR}/../cctune-apply/scripts/apply.py *) Bash(jq *) Bash(grep *) Bash(find *) Bash(ls *) Bash(wc *) Bash(head *) Bash(du *) Bash(claude --help) Bash(claude --version) Bash(gh pr list *) Bash(gh pr view *) Bash(gh run list *) Bash(git log *) Bash(git status *) Read Grep Glob Agent Edit(~/.claude/tune/**) Artifact WebFetch(domain:code.claude.com) WebFetch(domain:support.claude.com) WebFetch(domain:www.anthropic.com)
disallowed-tools: NotebookEdit
metadata:
  author: Mohamed Habbat (https://github.com/HT-Moh)
---

# Claude Code tuning audit

Window: `$days` days (empty = 30). Projects: `$projects` (empty = the busiest five
below). Focus: `$focus` (empty = all; one of cost, speed, quality, security, prompting,
automation). Session: `${CLAUDE_SESSION_ID}` (this session's id; the work dir is named after it).

## Rules that override everything else

1. **Read-only, with one exception.** Never change `~/.claude/*`, `~/.claude.json`, any
   `CLAUDE.md`, hook, skill, agent or project file. Never deploy, push, merge or run
   `claude mcp add`. Write only under `~/.claude/tune/`: the plan, its renders, the scan cache
   `~/.claude/tune/work/cache/` and the work dir
   `~/.claude/tune/work/${CLAUDE_SESSION_ID}` (shell variables do not survive between Bash calls, so use that literal path). The user applies changes later with `/cctune-apply`.
2. **No secret values** in any output or file. Key names and file paths only.
3. **Evidence first.** Every finding: count + path + method. Every recommended
   setting, flag or frontmatter key: verified in a docs page fetched in this run,
   with its URL. Otherwise mark `UNVERIFIED`.
4. **Populations apart.** Interactive, headless and subagent transcripts answer
   different questions. Never mix them in one number.
5. **Stream.** Session files reach 700 MB; use the bundled scripts, jq, grep, python
   iteration. Never read a whole transcript.
6. **One source of truth.** Every change you recommend is an item in `plan.json`
   (`reference/plan.md`). The report and the page are rendered from it, never written apart.
7. **Finish the run.** This skill runs in your own session. Launch every agent in one
   message, then wait for every report; never end the turn while an agent you launched is
   still running. Synthesis starts only when all reports are in.

## Inventory, computed before you read this

```!
bash ${CLAUDE_SKILL_DIR}/scripts/inventory.sh $days
```

```!
bash ${CLAUDE_SKILL_DIR}/scripts/config_audit.sh
```

Reference files. Read all seven with the Read tool before step 1; paste `schema.md`
into every agent brief:
- `${CLAUDE_SKILL_DIR}/reference/schema.md`: paths, event schema, signal strings, populations
- `${CLAUDE_SKILL_DIR}/reference/docs.md`: pages to fetch and the feature checklist to grade
- `${CLAUDE_SKILL_DIR}/reference/briefs.md`: the twelve agent briefs (A–M) and the adversarial pass
- `${CLAUDE_SKILL_DIR}/reference/prompts.md`: the prompt pipeline (corpus, labelling and merge agents) and the rewrite rubric
- `${CLAUDE_SKILL_DIR}/reference/traps.md`: mistakes earlier audits made; check each against the draft
- `${CLAUDE_SKILL_DIR}/reference/plan.md`: the `plan.json` schema, op kinds, preconditions, checks, patterns
- `${CLAUDE_SKILL_DIR}/reference/report.md`: the report structure

## Procedure

One simple command per Bash call, exactly as written below: no `&&`, `||`, `;`, `|`, `&`
or newline. The pre-approved rules match each subcommand; a compound command that does not
match aborts the skill.

1. **Docs.** `bash ${CLAUDE_SKILL_DIR}/scripts/docs_fetch.sh ~/.claude/tune/work/${CLAUDE_SESSION_ID}/docs`
   (the script creates the directory).
   Grep those files for every setting you later recommend. Run `claude --help` once;
   the installed version decides which flags exist.
2. **Scan.** First the inventory of what is installed:
   `python3 ${CLAUDE_SKILL_DIR}/scripts/skill_inventory.py --out ~/.claude/tune/work/${CLAUDE_SESSION_ID}/inventory.json --projects "$PWD"`
   (`--projects` takes absolute repo paths, comma-separated: add the checkouts of the other
   audited projects when you know them; it reads their `.claude/skills` and `.mcp.json`).
   Then `python3 ${CLAUDE_SKILL_DIR}/scripts/scan.py --days $days --projects "$projects" --inventory ~/.claude/tune/work/${CLAUDE_SESSION_ID}/inventory.json --out ~/.claude/tune/work/${CLAUDE_SESSION_ID}/scan.json`.
   The first run over a window reads every transcript; later runs read only new or grown files
   (`cache:` line on stderr; `--no-cache` forces a full read).
   It prints per-population totals, denials, hook blocks, waits, slow commands,
   prompt clusters (`repeated_prompts`, `patterns.near_duplicate_prompts`: hash, sessions,
   occurrences and up to 5 session files, never the text; brief F reads samples with
   `scripts/prompt_samples.py`), recurring 3-step tool sequences
   (`patterns.recurring_tool_sequences`), agents and skills used, and the structural patterns
   listed in `reference/schema.md` (loops, failed edits, test edits in fix sessions, turn shape, dangerous forms, churn, duplicate reads,
   unverified done claims) and the coverage keys (skills matched by a prompt but never
   invoked, MCP servers configured but never called). Treat its numbers as the baseline
   every agent must stay consistent with.
   Then the prompt pipeline in `reference/prompts.md` (steps 1–5), when the focus runs brief M:
   the corpus script, one labelling agent per batch in one message, the label list, the merge
   agent, the count. It groups prompts by meaning, so a task asked in different words is one
   intent; the hash clusters above only catch identical text. Its `intents.json` feeds brief M.
3. **Agents.** Launch the briefs in `reference/briefs.md` (A–M) with the Agent tool, all in
   one message, each with the header, `reference/schema.md`, the scan summary, the window
   and the project list; K also gets the inventory totals and the coverage keys. Choose
   `model: sonnet` for the counting angles (A, C, D, E, H, I, K)
   and the main model for B, F, G, L, M. If `$focus` is set, run only the briefs the Focus table in
   `reference/briefs.md` lists for it. Wait for every report (rule 7).
4. **Synthesis.** Turn the findings into plan items per `reference/plan.md`: id, phase,
   risk, why, evidence, docs URL, impact with a number, a `headline` (the effect in under 60
   characters), `confidence` (`checked` when you recounted the number from its source, else `estimate`), `depends_on`, `consumers` (who reads
   a value you delete or replace; grep the key name), `reversible`, `takes_effect`,
   `contains_secret`, structured `checks`, and ops that a script can execute (or a `manual` op
   whose `steps` give one action each with the exact command in `code`). Put `expect` (the value you saw) on every `json_set`/`json_delete`
   under `env`, `permissions`, `hooks`. Check every item in `reference/traps.md` against the draft.
   Then run `python3 ${CLAUDE_SKILL_DIR}/scripts/metrics_delta.py --scan ~/.claude/tune/work/${CLAUDE_SESSION_ID}/scan.json`:
   each row is an applied or done item's scan value then and now; the report's "Since the last
   audit" table is that output, and an item whose number did not move is a finding, not a repeat.
   Before drafting, run `python3 ${CLAUDE_SKILL_DIR}/../cctune-apply/scripts/apply.py --history`:
   the ledger lists every change earlier plans applied, did or dismissed. Do not re-propose an
   applied or done change unless the evidence says it was undone; never re-propose a dismissed
   one (quote its reason in the report instead). Items never carry a `status` field.
5. **Adversarial pass.** Launch brief J with the full draft. Fold its findings in.
   Remove any item that a used feature, a doc page or a trap contradicts.
6. **Plan file.** Write the plan with the Write tool to
   `~/.claude/tune/plans/<YYYY-MM-DD>-<first 4 chars of session id>.json` (the tool creates the directory). Then:
   `python3 ${CLAUDE_SKILL_DIR}/scripts/plan_render.py <plan> --md <plan>.md --html <plan>.html`.
   Fix every `INVALID:` line and rerun until it prints `valid:`. Each `LEDGER:` line names an
   item an earlier run already settled; drop it from the plan or keep it knowingly. The newest
   plan by `generated` is the current one; nothing points at it and nothing needs forcing.
7. **Preflight.** Run `python3 ${CLAUDE_SKILL_DIR}/../cctune-apply/scripts/apply.py --dry-run all --plan <plan>`
   (the apply skill lives next to this one).
   An `ERROR` line means an op will not apply on this machine (text not found, file exists,
   refused path, precondition failed): fix the op and rerun step 6. `blocked by` lines are
   expected for items behind manual work. If the apply skill is absent, say so in the report.
8. **Report.** Run `python3 ${CLAUDE_SKILL_DIR}/../cctune-apply/scripts/apply.py --page`. If it
   prints a `page:` URL, publish `<plan>.html` to that URL with the Artifact tool (`url` = the
   link): one page follows the user across runs. Always publish with
   `capabilities: {db: {rules: [{path: "plans", read: "view", write: "owner"}]}, comments: {composer_only: true}}`
   so the page saves its decisions and opens the comment composer. Only when it prints `no page recorded`,
   publish `<plan>.html` as a new artifact (icon `checklist`, description "Claude Code tuning
   plan: decide each item, copy one command") and record the link once:
   `python3 ${CLAUDE_SKILL_DIR}/../cctune-apply/scripts/apply.py --set-page <artifact url>`. In the
   terminal give only what `reference/report.md` asks for: the summary, the five biggest
   levers, the findings by angle, the unused-features list, the contradiction check, the
   not-verified list, the Artifact link and the line
   `Decide items on the page and paste its command, or run /cctune-apply --from-page`. Apply nothing.

## Scale guidance

Eleven agents plus the adversarial pass over 30 days of a heavy user cost roughly 650k–1M tokens in total.
Under a focus, run the subset the Focus table in `reference/briefs.md` names. If the inventory shows fewer than 20
interactive sessions, skip brief B's timing analysis and say so.
