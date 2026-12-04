"""Optional display fields of a plan item: `headline` and `confidence`."""
from test_plan_schema import item, plan

import plan_schema


def errs(**over):
    return plan_schema.validate(plan(item(**over)))


def test_item_without_display_fields_is_valid():
    assert errs() == []


def test_short_headline_and_known_confidence_are_valid():
    assert errs(headline="96 prompts a month", confidence="checked") == []
    assert errs(confidence="estimate") == []


def test_long_headline_is_rejected():
    assert errs(headline="x" * 61) == ["item P1-01: headline must be a string of at most 60 characters"]


def test_unknown_confidence_is_rejected():
    assert errs(confidence="sure") == ["item P1-01: confidence must be one of ('checked', 'estimate')"]


def test_source_string_is_valid_and_other_types_are_rejected():
    assert errs(source="scan.json interactive.patterns.nudge_prompts") == []
    assert errs(source=["x"]) == ["item P1-01: source must be a string"]
