# cctune-apply: apply the plan

[← Project overview](../../README.md) · [← cctune: the audit](../cctune/README.md)

`/cctune-apply` applies the items you choose from the latest [`/cctune`](../cctune/README.md) plan.
It is the only part of the project that writes.

## Commands

| Command | What it does |
| :- | :- |
| `/cctune-apply` | The plan as a table, with the next steps in order |
| `/cctune-apply --decide P1-01=apply P0-01=done "P2-04=dismiss:REASON" P3-01=later` | Take the decisions made on the plan page; previews them and asks once before writing |
| `/cctune-apply --from-page` | The same, read from the page's saved decisions |
| `/cctune-apply --dry-run P1-01 P1-03` | Show each item's diff and a digest; writes nothing |
| `/cctune-apply P1-01 P1-03` | Preview, then apply with the digest the preview printed |
| `/cctune-apply --explain P1-02` | Why the item exists, its evidence, and who reads the value it changes |
| `/cctune-apply --done P0-01` | Record a step you did by hand; its checks run first |
| `/cctune-apply --dismiss P2-04 --reason "…"` | Never propose this change again; the next audit quotes the reason |
| `/cctune-apply --undone P2-04` | Reopen an item you marked done or dismissed |
| `/cctune-apply --rollback P1-03` | Restore the files from the backup taken before P1-03 |
| `/cctune-apply --history` | Every change earlier plans applied, did or dismissed |
| `/cctune-apply --purge-backup P1-03` | Delete an item's backup, for example one that holds a credential; rollback is then impossible |
| `/cctune-apply --page` | Open the plan page |

Select items by id (`P1-02`), by phase (`phase1` or `p1`), by risk (`safe`), or `all`. Add
`--plan FILE` to work on an older plan under `~/.claude/tune/plans/`.

## How it keeps changes safe

- **Preview first.** Every write is previewed as a diff. The preview prints a digest, and the
  apply must carry it, so a file that changed in between is never overwritten blind.
- **You confirm review items.** Items whose risk is `review` (deletes, permissions, hooks,
  instruction files) are written only after you tick them. Decisions taken from the page are
  shown and confirmed in chat first.
- **Manual items stay yours.** They are printed as steps and count only after `--done`.
- **Allowed paths only.** Writes go under `~/.claude`, `~/.agents`, `~/.config/claude` or a git
  work tree; shell startup files and system paths are refused.
- **One backup per item** under `~/.claude/tune/backups/<time>_<id>/`, restored by `--rollback`.
- **One record.** Applied, done and dismissed items are kept in `~/.claude/tune/ledger.jsonl`,
  keyed by the change itself, so the next audit does not propose them again.
- **No secrets in output.** Anything that looks like a credential is redacted.

## Install

Both skills install together as one plugin; see [Quick start](../../README.md#quick-start).

## Tests

`python3 -m pytest -q skills/cctune-apply` from the repository root.
