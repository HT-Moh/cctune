"""The optional plan field `levers`: up to five item ids, biggest effect first."""
from test_plan_schema import item, plan

import plan_schema


def with_levers(levers):
    p = plan(item(id="P1-01"), item(id="P1-02"))
    p["levers"] = levers
    return p


def test_plan_without_levers_is_valid():
    assert plan_schema.validate(plan(item())) == []


def test_levers_naming_items_are_valid():
    assert plan_schema.validate(with_levers(["P1-02", "P1-01"])) == []


def test_lever_that_is_not_an_item_is_rejected():
    assert plan_schema.validate(with_levers(["P9-09"])) == ["levers: P9-09 is not an item"]


def test_more_than_five_levers_are_rejected():
    errs = plan_schema.validate(with_levers(["P1-01"] * 6))
    assert "levers: at most 5 ids" in errs


def test_levers_must_be_a_list_of_ids():
    assert plan_schema.validate(with_levers("P1-01")) == ["levers: must be a list of item ids"]
