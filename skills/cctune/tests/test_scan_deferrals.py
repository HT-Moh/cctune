"""Turn-end deferrals and Agent brief quality."""
import json

import pytest

import scan as scan_main
import scan_cache
import scan_lib
from test_scan_patterns import assistant_text, scan, tool_use, user_text


def _deferrals(pop):
    return pop.patterns.deferrals


def _turn(final, prompt="fix the parser", next_prompt=None):
    events = [user_text(prompt, 0), assistant_text(final, 1)]
    if next_prompt is not None:
        events.append(user_text(next_prompt, 2))
    return events


@pytest.mark.parametrize("final, kind", [
    ("Fixed the parser. I did not rerun the full suite.", "unverified"),
    ("Parser fixed; the edge case is not verified.", "unverified"),
    ("Tests: 40 passed (reported by the agent).", "relayed"),
    ("Done with the parser. Two items are still open.", "left_open"),
    ("I skipped the second file.", "left_open"),
    ("PR opened. I will report when CI finishes.", "awaiting_background"),
    ("PR opened. Checks have not reported yet.", "awaiting_background"),
    ("Fixed. You can run python3 -m pytest to check it.", "handoff"),
    ("Suite green.\n\nNow the live check on the real input.", "announced_next"),
])
def test_a_turn_ending_in_a_deferral_counts_its_kind(tmp_path, final, kind):
    deferrals = _deferrals(scan(tmp_path, _turn(final)))
    assert deferrals.by_kind == {kind: 1}
    assert (deferrals.turns_ended, deferrals.deferral_turns) == (1, 1)


def test_a_clean_turn_counts_as_ended_without_deferral(tmp_path):
    deferrals = _deferrals(scan(tmp_path, _turn("Fixed the parser. pytest -q: 40 passed.")))
    assert (deferrals.turns_ended, deferrals.deferral_turns) == (1, 0)


def test_only_the_last_text_of_a_turn_is_read(tmp_path):
    events = [user_text("fix it", 0), assistant_text("I have not checked the log yet.", 1, msg_id="a"),
              assistant_text("Fixed and checked: 40 passed.", 2, msg_id="b")]
    assert _deferrals(scan(tmp_path, events)).deferral_turns == 0


def test_a_push_back_after_a_deferral_is_counted(tmp_path):
    pushed = _deferrals(scan(tmp_path, _turn("I did not check them one by one.", next_prompt="check them one by one")))
    calm = _deferrals(scan(tmp_path, _turn("I did not check them one by one.", next_prompt="thanks, next topic"), "c.jsonl"))
    assert (pushed.pushed, calm.pushed) == (1, 0)


def test_an_interrupted_turn_is_not_a_turn_end(tmp_path):
    events = [user_text("fix it", 0), assistant_text("Still open: the second file.", 1),
              user_text("[Request interrupted by user]", 2), user_text("go on", 3)]
    assert _deferrals(scan(tmp_path, events)).deferral_turns == 0


def test_sessions_with_deferral_turns_are_named_for_sampling(tmp_path):
    deferrals = _deferrals(scan(tmp_path, _turn("Two items are still open."), "sess-a.jsonl"))
    assert dict(deferrals.sessions) == {"sess-a.jsonl": 1}


def test_agent_briefs_are_checked_for_done_check_web_tool_and_skill(tmp_path):
    full = ("Goal: refresh the limits table. Done when: pytest -q passes. Use WebSearch for the "
            "vendor docs. Invoke the stop-slop skill on the summary.")
    events = [user_text("go", 0), tool_use("a", "Agent", {"prompt": full}, 1),
              tool_use("b", "Agent", {"prompt": "Look at the parser."}, 2)]
    briefs = _deferrals(scan(tmp_path, events)).briefs
    assert briefs == {"total": 2, "done_check": 1, "web_tool": 1, "skill": 1}


def test_summary_reports_the_deferral_keys(tmp_path):
    pop = scan(tmp_path, _turn("I did not rerun the tests.", next_prompt="why didn't you rerun them"))
    patterns = scan_main.population_summary(pop)["patterns"]
    assert patterns["turn_end_deferrals"] == {"turns_ended": 1, "deferral_turns": 1, "share": 1.0,
                                              "by_kind": {"unverified": 1}, "pushed_back": 1,
                                              "top_sessions": [["s.jsonl", 1]]}
    assert patterns["agent_briefs"] == {"total": 0, "done_check": 0, "web_tool": 0, "skill": 0}


def test_deferrals_survive_the_cache_round_trip(tmp_path):
    files = []
    for name in ("one", "two"):
        f = tmp_path / f"{name}.jsonl"
        f.write_text("\n".join(json.dumps(e) for e in _turn("Still open: the docs.", next_prompt="ok")) + "\n")
        files.append(str(f))
    direct, merged = scan_lib.Pop(), scan_lib.Pop()
    for f in files:
        scan_lib.scan_file(f, lambda e, p: direct, 10 ** 9, cutoff=0)
        _, _, pop = scan_cache.scan_one(f, None, 10 ** 9, cutoff=0)
        scan_cache.merge_into(merged, json.loads(json.dumps(scan_cache.encode(pop))))
    assert scan_main.population_summary(merged) == scan_main.population_summary(direct)
    assert merged.patterns.deferrals.deferral_turns == 2


@pytest.mark.parametrize("final", [
    "Full pytest suite: 9,699 passed, 1 skipped.",
    "It skipped the proposals and the live network, the author writes.",
    "The author treats the AI's reports as unverified claims.",
    '{"interpretation": "The AI did not check its sources.", "why": "A3"}',
])
def test_test_output_quoted_prose_and_json_are_not_deferrals(tmp_path, final):
    assert _deferrals(scan(tmp_path, _turn(final))).deferral_turns == 0
