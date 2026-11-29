"""`prompt_corpus.py` turns interactive transcripts into deduplicated prompts and batch files."""
import json
import subprocess
import sys
from pathlib import Path

import prompt_corpus
from test_scan_patterns import assistant_text, user_text

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "prompt_corpus.py"


def _write(path, events):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e, separators=(",", ":")) + "\n" for e in events))  # Claude Code's compact form
    return str(path)


def _corpus(tmp_path, sessions, cutoff=0):
    """`sessions` maps `<project>/<file>` to event lists; returns the built corpus."""
    corpus = prompt_corpus.Corpus()
    for rel, events in sessions.items():
        prompt_corpus.collect_session(_write(tmp_path / rel, events), corpus, cutoff)
    return corpus


def _texts(corpus):
    return sorted(entry.text for entry in corpus.entries.values())


def test_injected_and_echoed_records_are_dropped_and_counted(tmp_path):
    meta = dict(user_text("Base text of a skill the harness injected"), isMeta=True)
    summary = dict(user_text("Summary of the earlier conversation"), isCompactSummary=True)
    events = [meta, summary, user_text("<bash-stdout>ok</bash-stdout>"), user_text("ok proceed"),
              user_text("<system-reminder>x</system-reminder>"), user_text("review the open pull request"),
              user_text("<command-message>cctune</command-message> <command-name>/cctune</command-name>")]
    corpus = _corpus(tmp_path, {"proj/s.jsonl": events})
    assert _texts(corpus) == ["review the open pull request"]
    assert corpus.dropped == {"injected": 1, "compact_summary": 1, "echo": 1, "nudge": 1, "boilerplate": 1,
                              "slash_command": 1}


def test_identical_prompts_merge_across_sessions_and_projects(tmp_path):
    corpus = _corpus(tmp_path, {"a/one.jsonl": [user_text("Check the CI run")],
                                "b/two.jsonl": [user_text("check   the ci run"), user_text("check the CI run", 5)]})
    (entry,) = corpus.entries.values()
    assert (entry.occurrences, sorted(entry.sessions), sorted(entry.projects)) == (3, ["one.jsonl", "two.jsonl"], ["a", "b"])


def test_a_push_back_in_the_next_prompt_counts_against_the_previous_prompt(tmp_path):
    events = [user_text("fix the parser"), assistant_text("Fixed.", 1), user_text("you didn't run the tests", 2),
              assistant_text("Ran them.", 3), user_text("thanks, now the docs", 4)]
    corpus = _corpus(tmp_path, {"p/s.jsonl": events})
    by_text = {e.text: e for e in corpus.entries.values()}
    assert by_text["fix the parser"].push_backs == 1
    assert by_text["you didn't run the tests"].push_backs == 0


def test_an_interrupt_right_after_a_prompt_counts_against_it(tmp_path):
    events = [user_text("rewrite the scanner"), user_text("[Request interrupted by user]", 1), user_text("smaller steps", 2)]
    corpus = _corpus(tmp_path, {"p/s.jsonl": events})
    by_text = {e.text: e for e in corpus.entries.values()}
    assert (by_text["rewrite the scanner"].interrupts, by_text["smaller steps"].interrupts) == (1, 0)


def test_secret_shaped_prompts_are_redacted_and_long_ones_capped(tmp_path):
    long_prompt = "explain " + "word " * 300
    corpus = _corpus(tmp_path, {"p/s.jsonl": [user_text("use sk_live_4242424242424242abcd to deploy"), user_text(long_prompt, 1)]})
    texts = _texts(corpus)
    assert prompt_corpus.REDACTED in texts
    assert all("sk_live_" not in t for t in texts)
    assert max(len(t) for t in texts) == prompt_corpus.MAX_CHARS + len(prompt_corpus.TRUNCATED)


def test_events_before_the_cutoff_are_skipped(tmp_path):
    old = dict(user_text("old task"), timestamp="2000-01-01T00:00:00Z")
    corpus = _corpus(tmp_path, {"p/s.jsonl": [old, user_text("new task")]}, cutoff=1_000_000_000)
    assert _texts(corpus) == ["new task"]


def test_batches_hold_every_prompt_once_within_the_size_limit(tmp_path):
    events = [user_text(f"task number {'x' * 40} {n}\nsecond line", n) for n in range(10)]
    corpus = _corpus(tmp_path, {"p/s.jsonl": events})
    batches = prompt_corpus.batches(corpus, max_chars=200)
    lines = [line for batch in batches for line in batch]
    assert len(batches) > 1
    assert sorted(line.split("\t")[0] for line in lines) == sorted(corpus.entries)
    assert all("\n" not in line for line in lines)
    assert all(sum(len(line) for line in batch) <= 200 for batch in batches if len(batch) > 1)


def test_cli_reads_only_interactive_sessions_and_writes_corpus_and_batches(tmp_path):
    root = tmp_path / "projects"
    _write(root / "p" / "cli.jsonl", [user_text("summarise the release notes")])
    _write(root / "p" / "sdk.jsonl", [dict(user_text("headless job prompt"), entrypoint="sdk-cli")])
    _write(root / "p" / "cli" / "subagents" / "agent-a.jsonl", [user_text("subagent brief")])
    out = tmp_path / "work"
    argv = [sys.executable, str(SCRIPT), "--root", str(root), "--days", "100000", "--out", str(out)]
    run = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    rows = [json.loads(line) for line in (out / "corpus.jsonl").read_text().splitlines()]
    assert [r["text"] for r in rows] == ["summarise the release notes"]
    assert (out / "batch-01.txt").read_text().startswith(rows[0]["id"] + "\t")
    assert "distinct=1" in run.stdout
