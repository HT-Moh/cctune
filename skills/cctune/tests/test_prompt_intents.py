"""`prompt_intents.py` checks agent labels against the corpus and counts each intent in code."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import prompt_intents

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "prompt_intents.py"


def _row(pid, sessions, occurrences=1, push_backs=0, interrupts=0, projects=("p",)):
    return {"id": pid, "text": f"text {pid}", "occurrences": occurrences, "sessions": list(sessions),
            "projects": list(projects), "push_backs": push_backs, "interrupts": interrupts}


CORPUS = [_row("a", ["s1", "s2"], 2, push_backs=1), _row("b", ["s3"], 2, interrupts=1, projects=("q",)),
          _row("c", ["s4"]), _row("d", ["s5"])]


def _files(tmp_path, labels, corpus=CORPUS):
    corpus_path = tmp_path / "corpus.jsonl"
    corpus_path.write_text("".join(json.dumps(r) + "\n" for r in corpus))
    for n, mapping in enumerate(labels, 1):
        (tmp_path / f"labels-{n:02d}.json").write_text(json.dumps(mapping))
    return corpus_path


def _run(tmp_path, *extra):
    argv = [sys.executable, str(SCRIPT), "--corpus", str(tmp_path / "corpus.jsonl"), "--labels", str(tmp_path), *extra]
    return subprocess.run(argv, capture_output=True, text=True, timeout=60)


def test_labels_merged_into_one_intent_are_counted_together(tmp_path):
    _files(tmp_path, [{"a": "ask what is next", "b": "ask for the next step"}, {"c": "review a pr", "d": "reply"}])
    merge = {"ask what is next": "next step after a merge", "ask for the next step": "next step after a merge"}
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    labels = prompt_intents.load_labels(tmp_path, corpus)
    (row,) = prompt_intents.intent_rows(corpus, labels.mapping, merge, min_sessions=3)
    assert row["intent"] == "next step after a merge"
    assert (row["prompts"], row["occurrences"], row["sessions"], row["projects"]) == (2, 4, 3, 2)
    assert (row["push_back_rate"], row["interrupt_rate"]) == (0.25, 0.25)
    assert row["labels"] == ["ask for the next step", "ask what is next"]
    assert row["sample_ids"] == ["a", "b"]
    assert row["samples"] == ["text a", "text b"]


def test_the_reply_label_and_small_intents_are_left_out(tmp_path):
    _files(tmp_path, [{"a": "reply", "b": "reply", "c": "reply", "d": "review a pr"}])
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    labels = prompt_intents.load_labels(tmp_path, corpus)
    assert prompt_intents.intent_rows(corpus, labels.mapping, {}, min_sessions=1) == [
        prompt_intents.intent_rows(corpus, {"d": "review a pr"}, {}, min_sessions=1)[0]]
    assert prompt_intents.intent_rows(corpus, labels.mapping, {}, min_sessions=2) == []


def test_an_id_the_corpus_does_not_hold_is_refused(tmp_path):
    _files(tmp_path, [{"a": "x", "zz": "y"}])
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    with pytest.raises(prompt_intents.LabelError, match="not in the corpus: zz"):
        prompt_intents.load_labels(tmp_path, corpus)


def test_an_id_labelled_twice_with_different_labels_is_refused(tmp_path):
    _files(tmp_path, [{"a": "x"}, {"a": "y"}])
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    with pytest.raises(prompt_intents.LabelError, match="labelled twice: a"):
        prompt_intents.load_labels(tmp_path, corpus)


def test_an_empty_label_is_refused(tmp_path):
    _files(tmp_path, [{"a": "  "}])
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    with pytest.raises(prompt_intents.LabelError, match="empty label: a"):
        prompt_intents.load_labels(tmp_path, corpus)


def test_unlabelled_ids_are_counted_not_refused(tmp_path):
    _files(tmp_path, [{"a": "x"}])
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    assert prompt_intents.load_labels(tmp_path, corpus).unlabelled == ["b", "c", "d"]


def test_cli_lists_the_labels_for_the_merge_agent(tmp_path):
    _files(tmp_path, [{"a": "ask what is next", "b": "ask what is next", "c": "review a pr"}])
    out = tmp_path / "labels.txt"
    run = _run(tmp_path, "--list-labels", str(out))
    assert run.returncode == 0, run.stderr
    assert out.read_text().splitlines() == ["2\t4\task what is next", "1\t1\treview a pr"]
    assert "labels=2 unlabelled=1" in run.stdout


def test_cli_writes_the_intent_report_and_exits_2_on_bad_labels(tmp_path):
    _files(tmp_path, [{"a": "next step", "b": "next step", "c": "next step", "d": "reply"}])
    (tmp_path / "merge.json").write_text("{}")
    out = tmp_path / "intents.json"
    run = _run(tmp_path, "--merge", str(tmp_path / "merge.json"), "--out", str(out))
    assert run.returncode == 0, run.stderr
    assert [r["intent"] for r in json.loads(out.read_text())["intents"]] == ["next step"]
    assert "next step" in run.stdout
    (tmp_path / "labels-02.json").write_text(json.dumps({"nope": "x"}))
    assert _run(tmp_path).returncode == 2


def test_a_label_file_that_is_not_an_object_is_refused(tmp_path):
    _files(tmp_path, [["a", "x"]])
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    with pytest.raises(prompt_intents.LabelError, match="not a JSON object: labels-01.json"):
        prompt_intents.load_labels(tmp_path, corpus)


def test_the_report_file_is_owner_only(tmp_path):
    _files(tmp_path, [{"a": "next step"}])
    out = tmp_path / "intents.json"
    assert _run(tmp_path, "--min-sessions", "1", "--out", str(out)).returncode == 0
    assert out.stat().st_mode & 0o777 == 0o600


def test_a_label_file_that_is_not_valid_json_is_refused(tmp_path):
    _files(tmp_path, [])
    (tmp_path / "labels-01.json").write_text('{"a": "x"')
    corpus = prompt_intents.load_corpus(tmp_path / "corpus.jsonl")
    with pytest.raises(prompt_intents.LabelError, match="not valid JSON: labels-01.json"):
        prompt_intents.load_labels(tmp_path, corpus)


def test_a_label_holding_over_a_tenth_of_the_prompts_is_named_as_broad():
    counts = [(30, 40, "explain something"), (5, 5, "review a pr"), (40, 40, "reply")] + [(1, 1, f"t{n}") for n in range(25)]
    assert prompt_intents.broad_labels(counts) == [(30, "explain something")]


def test_cli_prints_broad_labels_for_relabelling(tmp_path):
    _files(tmp_path, [{"a": "explain", "b": "explain", "c": "review a pr", "d": "reply"}])
    run = _run(tmp_path, "--list-labels", str(tmp_path / "labels.txt"))
    assert "broad: explain holds 2 of 3 task prompts" in run.stdout
