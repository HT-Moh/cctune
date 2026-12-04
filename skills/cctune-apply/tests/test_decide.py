"""--decide: decisions made on the plan page, previewed in one run without writing anything."""
import pytest

import decide
from plan_schema import PlanError
from test_cli import items_of, run, two_item_plan  # noqa: F401  (fixture)

IDS = {"P0-01", "P6-01", "P0-03"}


def test_parse_groups_decisions_by_verb():
    d = decide.parse_decisions(["P6-01=apply", "P0-03=dismiss:cron prunes these", "P0-01=later"], IDS)
    assert d == {"apply": ["P6-01"], "done": [], "later": ["P0-01"], "dismiss": [("P0-03", "cron prunes these")]}


def test_done_prints_the_done_command_for_manual_items():
    d = decide.parse_decisions(["P0-01=done"], IDS)
    assert "done: /cctune-apply --done P0-01" in decide.summary_lines(d)


@pytest.mark.parametrize("token, message", [
    ("P6-01", "P6-01: expected ID=apply, ID=done, ID=later or ID=dismiss:REASON"),
    ("P9-09=apply", "P9-09: no such item"),
    ("P6-01=maybe", "P6-01: expected ID=apply, ID=done, ID=later or ID=dismiss:REASON"),
    ("P6-01=dismiss", "P6-01: a dismiss needs a reason, as P6-01=dismiss:REASON"),
])
def test_parse_rejects_bad_tokens(token, message):
    with pytest.raises(PlanError, match=message):
        decide.parse_decisions([token], IDS)


def test_parse_rejects_two_decisions_for_one_item():
    with pytest.raises(PlanError, match="P6-01: decided twice"):
        decide.parse_decisions(["P6-01=apply", "P6-01=later"], IDS)


def test_cli_decide_previews_applies_and_prints_dismissals_without_writing(two_item_plan):  # noqa: F811
    pf, _ = two_item_plan
    r = run("--decide", "P6-01=apply", "P0-03=dismiss:not needed here", "P0-01=later")
    assert r.returncode == 0, r.stdout
    assert "dry run: nothing written." in r.stdout and "digest:" in r.stdout
    assert "/cctune-apply --dismiss P0-03 --reason 'not needed here'" in r.stdout
    assert "later: P0-01" in r.stdout
    assert {it["status"] for it in items_of(pf).values()} == {"proposed"}
