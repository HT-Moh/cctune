# Contributing

Issues and pull requests are welcome.

## Before you open a pull request

```bash
python3 -m pytest -q
ruff check skills tests
```

Both must pass. CI runs them on Python 3.10 and 3.12.

## Rules

- Python standard library only.
- Files under 300 lines, functions under 30 lines, one concern per commit.
- A bug fix comes with the test that failed before it.
- Nothing prints or stores a secret value. Key names and paths only.
- Tests never touch the real home directory, ledger or cache.

## Good first contributions

- A new structural pattern in `scan_patterns.py`, `scan_quality.py` or `scan_turns.py`, with its
  test.
- A new operation kind in `skills/cctune-apply/scripts/ops_*.py`.
- A mistake you hit, added to `skills/cctune/reference/traps.md` so the next audit checks for it.
- A run on your own setup, with the findings that were wrong.
