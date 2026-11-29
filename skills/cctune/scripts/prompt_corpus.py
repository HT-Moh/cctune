#!/usr/bin/env python3
"""Collect the prompts a user typed in interactive sessions, for agents to group by meaning.

Hashing finds a prompt repeated word for word; a user who asks for the same task in other
words is only found by reading. This script does the part that needs no reading: it streams
the interactive transcripts, drops what the user did not type (injected skill text,
compaction summaries, command echoes, boilerplate) and bare nudges, merges identical texts,
redacts secret-shaped prompts, caps each at MAX_CHARS, and counts per prompt how often the
next prompt pushed back and how often the user interrupted right after. It writes
`corpus.jsonl` (owner-only) and `batch-NN.txt` files of `<id>\t<text>` lines sized for one
agent each. Agents label the batches; `prompt_intents.py` counts the labels.
Usage: prompt_corpus.py --out DIR [--days 30] [--projects a,b] [--batch-chars 60000] [--root DIR]
"""
import argparse
import collections
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import scan_cache  # noqa: E402
import scan_deferrals  # noqa: E402
import scan_lib  # noqa: E402
import scan_prompts  # noqa: E402
from redact import has_secret  # noqa: E402  (on sys.path through scan_lib)

MAX_CHARS = 600
TRUNCATED = " [truncated]"
REDACTED = "[redacted: secret-shaped]"
DEFAULT_BATCH_CHARS = 60000
ECHO_PREFIXES = ("<bash-", "<local-command-stdout", "<user-prompt-submit-hook")
SLASH_PREFIXES = ("<command-message>", "<command-name>")  # already a skill or command: nothing to rewrite
BATCH_GLOB = "batch-*.txt"


class Entry:
    """One distinct prompt and what followed each time it was typed."""

    def __init__(self, prompt_id, text):
        self.id = prompt_id
        self.text = text
        self.occurrences = 0
        self.sessions = set()
        self.projects = set()
        self.push_backs = 0
        self.interrupts = 0

    def row(self):
        return {"id": self.id, "text": self.text, "occurrences": self.occurrences,
                "sessions": sorted(self.sessions), "projects": sorted(self.projects),
                "push_backs": self.push_backs, "interrupts": self.interrupts}


class Corpus:
    def __init__(self):
        self.entries = {}
        self.dropped = collections.Counter()
        self.session_count = 0

    def add(self, text, session, project):
        prompt_id = scan_lib.prompt_key(text).split(":")[0]
        entry = self.entries.setdefault(prompt_id, Entry(prompt_id, render(text.strip())))
        entry.occurrences += 1
        entry.sessions.add(session)
        entry.projects.add(project)
        return entry


def render(text):
    if has_secret(text):
        return REDACTED
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + TRUNCATED


def event_noise(event):
    """Why a whole user record is not typed input, or None."""
    if event.get("isMeta"):
        return "injected"
    if event.get("isCompactSummary"):
        return "compact_summary"
    return None


def text_noise(text):
    """Why one text block is not a prompt worth grouping, or None."""
    lowered = text.strip().lower()
    if lowered.startswith(ECHO_PREFIXES):
        return "echo"
    if lowered.startswith(SLASH_PREFIXES):
        return "slash_command"
    if scan_lib.is_boilerplate(text):
        return "boilerplate"
    if " ".join(lowered.split()) in scan_prompts.NUDGES:
        return "nudge"
    return None


def text_blocks(event):
    content = (event.get("message") or {}).get("content")
    blocks = [content] if isinstance(content, str) else (content if isinstance(content, list) else [])
    for block in blocks:
        text = block if isinstance(block, str) else (block.get("text") if isinstance(block, dict) and block.get("type") == "text" else None)
        if text and text.strip():
            yield text


def user_events(path, cutoff):
    """Parsed user records at or after `cutoff`, each with a flag for an interrupt marker."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            if '"user"' not in raw:
                continue
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(event, dict) or event.get("type") != "user":
                continue
            when = scan_lib.ts(event.get("timestamp", "")) if event.get("timestamp") else None
            if when is None or when >= cutoff:
                yield event, any(scan_lib.is_interrupt(t) for t in scan_lib.user_texts(event))


def collect_session(path, corpus, cutoff):
    """Add one transcript's typed prompts to `corpus`, charging push-backs and interrupts to the prompt before."""
    session, project = scan_lib.session_name(path), os.path.basename(os.path.dirname(path))
    corpus.session_count += 1
    previous = None
    for event, interrupted in user_events(path, cutoff):
        if interrupted:
            if previous is not None:
                previous.interrupts += 1
            previous = None
            continue
        if kind := event_noise(event):
            corpus.dropped[kind] += 1
            continue
        for text in text_blocks(event):
            if kind := text_noise(text):
                corpus.dropped[kind] += 1
                continue
            if previous is not None and scan_deferrals.PUSH_RE.search(text):
                previous.push_backs += 1
            previous = corpus.add(text, session, project)


def batch_line(entry):
    return f"{entry.id}\t{' '.join(entry.text.split())}"


def batches(corpus, max_chars=DEFAULT_BATCH_CHARS):
    """Lines of `<id>\\t<text>`, most-typed first, cut into lists of at most `max_chars` characters each."""
    ordered = sorted(corpus.entries.values(), key=lambda e: (-e.occurrences, e.id))
    out, current, size = [], [], 0
    for line in map(batch_line, ordered):
        if current and size + len(line) > max_chars:
            out.append(current)
            current, size = [], 0
        current.append(line)
        size += len(line)
    return out + [current] if current else out


def interactive_files(root, projects, cutoff):
    """Main-thread transcripts (no subagents) whose entrypoint marks them interactive."""
    found = []
    for path in sorted(glob.glob(os.path.join(root, "*", "*.jsonl"))):
        if projects and not any(p in path for p in projects):
            continue
        if os.path.getmtime(path) < cutoff:
            continue
        if scan_cache.population_of(scan_lib._entrypoint(path), path) == "interactive":
            found.append(path)
    return found


def write_private(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)


def write_outputs(corpus, out_dir, batch_chars):
    """Write corpus.jsonl and fresh batch files; returns `(file name, prompts, chars)` per batch."""
    os.makedirs(out_dir, mode=0o700, exist_ok=True)
    for stale in glob.glob(os.path.join(out_dir, BATCH_GLOB)):
        os.remove(stale)
    rows = sorted(corpus.entries.values(), key=lambda e: (-e.occurrences, e.id))
    write_private(os.path.join(out_dir, "corpus.jsonl"), "".join(json.dumps(e.row()) + "\n" for e in rows))
    written = []
    for number, lines in enumerate(batches(corpus, batch_chars), 1):
        name = f"batch-{number:02d}.txt"
        write_private(os.path.join(out_dir, name), "\n".join(lines) + "\n")
        written.append((name, len(lines), sum(len(line) for line in lines)))
    return written


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="work directory for corpus.jsonl and the batch files")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--projects", default="", help="comma-separated substrings of project dirs; empty = all")
    ap.add_argument("--batch-chars", type=int, default=DEFAULT_BATCH_CHARS, help="characters per agent batch")
    ap.add_argument("--root", default=scan_lib.PROJECTS_ROOT, help="projects directory")
    return ap.parse_args()


def main():
    a = parse_args()
    cutoff = time.time() - a.days * 86400
    corpus = Corpus()
    for path in interactive_files(a.root, [p for p in a.projects.split(",") if p], cutoff):
        collect_session(path, corpus, cutoff)
    written = write_outputs(corpus, a.out, a.batch_chars)
    occurrences = sum(e.occurrences for e in corpus.entries.values())
    dropped = " ".join(f"{k}:{v}" for k, v in sorted(corpus.dropped.items())) or "none"
    print(f"sessions={corpus.session_count} distinct={len(corpus.entries)} occurrences={occurrences} dropped={dropped}")
    for name, prompts, chars in written:
        print(f"  {os.path.join(a.out, name)} prompts={prompts} chars={chars}")


if __name__ == "__main__":
    main()
