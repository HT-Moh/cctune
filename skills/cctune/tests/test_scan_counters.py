"""Signal counters count real events, not lines that quote the signal text."""
import json

import prompt_corpus
import prompt_samples
import scan_lib
import scan_patterns
from test_scan_patterns import bash, scan, tool_result, user_text

MARK = "[Request interrupted by user]"


def test_interrupt_counted_once_from_user_text_not_from_quoting_lines(tmp_path):
    pop = scan(tmp_path, [user_text(MARK, 0), bash("a", f"grep '{MARK}' x", 1),
                          tool_result("a", f"x:1: {MARK}", 2), user_text(f"why did you print {MARK}?", 3)])
    assert pop.sig["interrupts"] == 1
    assert sum(pop.patterns.interrupt_before.values()) == 1


def test_edit_before_read_counted_only_from_error_results(tmp_path):
    needle = "File has not been read yet"
    pop = scan(tmp_path, [bash("a", f"grep '{needle}' x", 0), tool_result("a", f"x:1: {needle}", 1),
                          bash("b", "edit", 2), tool_result("b", f"<tool_use_error>{needle}. Read it first.", 3, is_error=True)])
    assert pop.sig["edit_before_read"] == 1


def test_raw_signals_before_the_cutoff_are_not_counted(tmp_path):
    old = dict(tool_result("a", "denied by the Claude Code auto mode classifier", 1), timestamp="2020-01-01T00:00:00Z")
    f = tmp_path / "s.jsonl"
    f.write_text(json.dumps(old) + "\n")
    pop = scan_lib.Pop()
    scan_lib.scan_file(str(f), lambda e, p: pop, 10 ** 9, cutoff=2 * 10 ** 9)
    assert pop.sig["classifier_denials"] == 0


def test_bash_echoes_are_boilerplate():
    assert scan_lib.is_boilerplate("<bash-input>ls</bash-input>")
    assert scan_lib.is_boilerplate("<bash-stdout>a</bash-stdout><bash-stderr></bash-stderr>")


def test_sessions_without_human_turns_stay_out_of_the_turn_median(tmp_path):
    pop = scan(tmp_path, [user_text("do a", 0), user_text("do b", 1), user_text("do c", 2)], "a.jsonl")
    for name in ("b.jsonl", "c.jsonl"):
        f = tmp_path / name
        f.write_text(json.dumps(bash("x", "ls", 0)) + "\n")
        scan_lib.scan_file(str(f), lambda e, p: pop, 10 ** 9, cutoff=0)
    assert scan_patterns.summary(pop.patterns, 3)["human_turns_per_session_median"] == 3


def test_prompt_corpus_flags_only_interrupt_texts(tmp_path):
    f = tmp_path / "s.jsonl"
    f.write_text("\n".join(json.dumps(e) for e in [user_text(MARK, 0), tool_result("a", f"x {MARK}", 1)]) + "\n")
    assert [flag for _, flag in prompt_corpus.user_events(str(f), 0)] == [True, False]


def test_prompt_samples_counts_only_interrupt_texts(tmp_path):
    f = tmp_path / "s.jsonl"
    f.write_text("\n".join(json.dumps(e) for e in [user_text(MARK, 0), tool_result("a", f"x {MARK}", 1),
                                                   user_text("next prompt", 2)]) + "\n")
    stats = None
    for _, _, stats in prompt_samples.stream_session(str(f), "s"):
        pass
    assert stats.interrupts == 1
