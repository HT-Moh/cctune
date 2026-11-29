#!/usr/bin/env python3
"""Check the intent labels agents gave the prompt corpus, and count each intent in code.

Agents read `batch-NN.txt` from `prompt_corpus.py` and write `labels-NN.json`
(`{"<prompt id>": "<intent>"}`) into the same directory. `--list-labels FILE` writes the
distinct labels with their counts for the merge agent, which returns `merge.json`
(`{"<label>": "<intent>"}`; a label it leaves out stays its own intent). The report then
gives, per intent, the prompts, occurrences, sessions and projects behind it, the push-back
and interrupt rates, and the ids and text of its most-typed prompts (owner-only files). Agents decide what means the
same; every number here comes from the corpus. Exit 2 when a label file is malformed.
Usage: prompt_intents.py --corpus corpus.jsonl --labels DIR [--list-labels FILE]
                         [--merge merge.json] [--min-sessions 3] [--out intents.json]
"""
import argparse
import collections
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from prompt_corpus import write_private  # noqa: E402  (owner-only: these files quote prompts)

NON_TASK = "reply"  # the label agents give answers, thanks and other prompts that ask for no task
LABEL_GLOB = "labels-*.json"
DEFAULT_MIN_SESSIONS = 3
SAMPLES = 5
SHOWN_IDS = 5
BAD_LABELS_EXIT = 2
BROAD_SHARE = 0.1  # a label over this share may hide unrelated tasks; a reader decides whether to split it


class LabelError(ValueError):
    pass


class Labels:
    def __init__(self, mapping, unlabelled):
        self.mapping = mapping
        self.unlabelled = unlabelled


def load_corpus(path):
    with open(path, encoding="utf-8") as fh:
        return {row["id"]: row for row in map(json.loads, fh) if row}


def load_labels(directory, corpus):
    """Every `labels-*.json` in `directory`, merged into one id-to-label map; raises LabelError on a bad entry."""
    mapping, problems = {}, collections.defaultdict(list)
    for path in sorted(glob.glob(os.path.join(directory, LABEL_GLOB))):
        labelled = _read_label_file(path)
        if not isinstance(labelled, dict):
            raise LabelError(f"not a JSON object: {os.path.basename(path)}")
        for pid, label in labelled.items():
            _check(pid, label, corpus, mapping, problems)
    for kind, ids in problems.items():
        raise LabelError(f"{kind}: {', '.join(ids[:SHOWN_IDS])}" + (f" (+{len(ids) - SHOWN_IDS})" if len(ids) > SHOWN_IDS else ""))
    return Labels(mapping, sorted(set(corpus) - set(mapping)))


def _read_label_file(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except ValueError as err:
        raise LabelError(f"not valid JSON: {os.path.basename(path)}") from err


def _check(pid, label, corpus, mapping, problems):
    label = label.strip() if isinstance(label, str) else ""
    if pid not in corpus:
        problems["not in the corpus"].append(pid)
    elif not label:
        problems["empty label"].append(pid)
    elif mapping.get(pid, label) != label:
        problems["labelled twice"].append(pid)
    else:
        mapping[pid] = label


def label_counts(corpus, mapping):
    """`(prompts, occurrences, label)` per distinct label, most prompts first."""
    prompts, occurrences = collections.Counter(), collections.Counter()
    for pid, label in mapping.items():
        prompts[label] += 1
        occurrences[label] += corpus[pid]["occurrences"]
    return sorted(((prompts[k], occurrences[k], k) for k in prompts), key=lambda t: (-t[0], -t[1], t[2]))


def task_total(counts):
    return sum(prompts for prompts, _, label in counts if label != NON_TASK)


def broad_labels(counts):
    """`(prompts, label)` for every label other than `reply` that holds over BROAD_SHARE of the task prompts."""
    tasks = task_total(counts)
    return [(prompts, label) for prompts, _, label in counts
            if label != NON_TASK and prompts > BROAD_SHARE * tasks]


def intent_rows(corpus, mapping, merge, min_sessions):
    """One row per intent seen in at least `min_sessions` sessions, the `reply` label excluded."""
    members = collections.defaultdict(list)
    for pid, label in mapping.items():
        intent = merge.get(label, label)
        if intent != NON_TASK:
            members[intent].append((pid, label))
    rows = [_row(intent, pairs, corpus) for intent, pairs in members.items()]
    rows = [r for r in rows if r["sessions"] >= min_sessions]
    return sorted(rows, key=lambda r: (-r["sessions"], -r["occurrences"], r["intent"]))


def _row(intent, pairs, corpus):
    entries = [corpus[pid] for pid, _ in pairs]
    occurrences = sum(e["occurrences"] for e in entries)
    ranked = sorted(entries, key=lambda e: (-e["occurrences"], e["id"]))
    return {"intent": intent, "labels": sorted({label for _, label in pairs}), "prompts": len(entries),
            "occurrences": occurrences, "sessions": len({s for e in entries for s in e["sessions"]}),
            "projects": len({p for e in entries for p in e["projects"]}),
            "push_back_rate": round(sum(e["push_backs"] for e in entries) / occurrences, 2),
            "interrupt_rate": round(sum(e["interrupts"] for e in entries) / occurrences, 2),
            "sample_ids": [e["id"] for e in ranked[:SAMPLES]], "samples": [e["text"] for e in ranked[:SAMPLES]]}


def write_label_list(path, counts):
    write_private(path, "".join(f"{p}\t{o}\t{label}\n" for p, o, label in counts))



def print_report(rows):
    print("sessions\toccurrences\tprompts\tprojects\tpush_back\tinterrupt\tintent")
    for r in rows:
        print(f"{r['sessions']}\t{r['occurrences']}\t{r['prompts']}\t{r['projects']}\t"
              f"{r['push_back_rate']}\t{r['interrupt_rate']}\t{r['intent']}")


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--corpus", required=True, help="corpus.jsonl from prompt_corpus.py")
    ap.add_argument("--labels", required=True, help="directory holding the agents' labels-NN.json files")
    ap.add_argument("--list-labels", default="", help="write the distinct labels with counts to this file and stop")
    ap.add_argument("--merge", default="", help="merge.json from the merge agent")
    ap.add_argument("--min-sessions", type=int, default=DEFAULT_MIN_SESSIONS)
    ap.add_argument("--out", default="", help="write the intent rows as JSON here")
    return ap.parse_args()


def main():
    a = parse_args()
    corpus = load_corpus(a.corpus)
    try:
        labels = load_labels(a.labels, corpus)
    except LabelError as err:
        print(f"bad labels in {a.labels}: {err}", file=sys.stderr)
        sys.exit(BAD_LABELS_EXIT)
    if a.list_labels:
        counts = label_counts(corpus, labels.mapping)
        write_label_list(a.list_labels, counts)
        print(f"labels={len(counts)} unlabelled={len(labels.unlabelled)} written to {a.list_labels}")
        for prompts, label in broad_labels(counts):
            print(f"broad: {label} holds {prompts} of {task_total(counts)} task prompts; split it if it covers unrelated tasks")
        return
    merge = {}
    if a.merge:
        with open(a.merge, encoding="utf-8") as fh:
            merge = json.load(fh)
    rows = intent_rows(corpus, labels.mapping, merge, a.min_sessions)
    if a.out:
        write_private(a.out, json.dumps({"intents": rows, "unlabelled": len(labels.unlabelled)}, indent=1))
    print(f"intents={len(rows)} (min sessions {a.min_sessions}) unlabelled={len(labels.unlabelled)}")
    print_report(rows)


if __name__ == "__main__":
    main()
