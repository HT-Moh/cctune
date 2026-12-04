"""Turn a plan item into what the page shows a reader: who acts, what each op changes, the checks.

item_view(item, risk) returns {"you_do": str, "changes": [{"summary", "blocks", "steps"?}], "checks": [str]}.
A block is {"label", "lang", "code"}; `lang` is a highlight.js language name. Every code body
passes through redact(), so a page never carries a credential the plan text might hold.
"""
import difflib
import json
import os
import re
import textwrap

from redact import redact

LONG_STRING = 100
WRAP = 100
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
LANG_BY_EXT = {".md": "markdown", ".json": "json", ".sh": "bash", ".py": "python", ".toml": "ini",
               ".yml": "yaml", ".yaml": "yaml"}
YOU_DO = {
    "manual": "You do this yourself: follow the steps below, then choose Done and paste the page's command "
              "(or run /cctune-apply --done {id}).",
    "review": "You run nothing in a shell. Choose Apply and paste the page's command into Claude Code. Claude shows "
              "the preview of the diff and asks you before it writes the change.",
    "safe": "You run nothing in a shell. Choose Apply and paste the page's command into Claude Code. "
            "Claude writes the change.",
}
CHECK_PHASE = {
    "pre": "Before writing, Claude checks that {c}, and skips the item if not.",
    "post": "After writing, Claude checks that {c}, and undoes the change if not.",
    "deferred": "Later, check that {c}.",
}


def item_view(item, risk):
    """The reader-facing view of one item; `risk` is the effective risk."""
    return {"you_do": YOU_DO[risk].format(id=item["id"]),
            "changes": [op_change(op) for op in item.get("ops") or []],
            "checks": [check_sentence(c) for c in item.get("checks") or []]}


def op_change(op):
    kind = op["kind"]
    if kind == "manual":
        return {"summary": op.get("text", ""), "blocks": [], "steps": op.get("steps") or []}
    if kind.startswith("json_"):
        return {"summary": json_summary(op), "blocks": json_blocks(op)}
    return {"summary": file_summary(op), "blocks": file_blocks(op)}


def json_summary(op):
    path, file, kind = dotted(op["path"]), op["file"], op["kind"]
    if kind == "json_set":
        return f"Sets `{path}` in {file}"
    if kind == "json_delete":
        return f"Removes `{path}` from {file}"
    if kind == "json_append":
        return f"Adds {len(op['values'])} entries to the list `{path}` in {file}"
    match = op.get("match") or {}
    if any(len(json.dumps(v)) > LONG_STRING for v in match.values()):
        return f"Replaces the current `{path}` entry in {file}, or adds it"
    where = " and ".join(f"{k} is {json.dumps(v)}" for k, v in match.items())
    return f"Replaces the `{path}` entry" + (f" whose {where}" if where else "") + f" in {file}, or adds it"


def json_blocks(op):
    if op["kind"] == "json_delete":
        return []
    if op["kind"] == "json_append":
        return [block("New entries", "plaintext", "\n".join(str(v) for v in op["values"]))]
    texts, old_texts = [], []
    short = pull_long_strings(op["value"], texts, key="value")
    pull_long_strings(op.get("match") or {}, old_texts, key="match")
    old_by_key = dict(old_texts)
    blocks = [block("New value", "json", json.dumps(short, indent=2, ensure_ascii=False))]
    for n, (key, text) in enumerate(texts, 1):
        if key in old_by_key:
            blocks.append(block(f"Change to {key}", "diff", sentence_diff(old_by_key[key], text)))
        else:
            blocks.append(block(f"Text {n}: {key}", "plaintext", wrapped(text)))
    return blocks


def pull_long_strings(value, texts, key):
    """Copy of `value` with each long string replaced by a pointer; the strings go to `texts`."""
    if isinstance(value, dict):
        return {k: pull_long_strings(v, texts, k) for k, v in value.items()}
    if isinstance(value, list):
        return [pull_long_strings(v, texts, key) for v in value]
    if isinstance(value, str) and len(value) > LONG_STRING:
        texts.append((key, value))
        return f"<text {len(texts)} below>"
    return value


def file_summary(op):
    kind = op["kind"]
    if kind == "symlink":
        tail = " so Claude Code loads the skill" if "/.claude/skills/" in op["link"] else ""
        return f"Links {op['link']} to {op['target']}{tail}"
    file = op["file"]
    if kind == "file_remove":
        return f"Deletes {file}; the backup keeps a copy"
    if kind == "file_replace":
        return f"Changes one passage in {file}"
    lines = len(op["content"].splitlines())
    if kind == "file_append":
        return f"Adds {lines} lines to the end of {file}"
    summary = f"Creates {file} ({lines} lines)"
    if os.path.basename(file) == "SKILL.md":
        summary += f": the new /{os.path.basename(os.path.dirname(file))} command"
    return summary


def file_blocks(op):
    kind = op["kind"]
    if kind == "file_replace":
        return [block("Before and after", "diff", sentence_diff(op["old"], op["new"]))]
    if kind in ("file_create", "file_append"):
        label = "File content" if kind == "file_create" else "Added text"
        return [block(label, lang_of(op["file"]), op["content"])]
    return []


def sentence_diff(old, new):
    """Unified diff body, one sentence per line, so a change inside a long line stands out."""
    diff = difflib.unified_diff(sentences(old), sentences(new), lineterm="", n=10**6)
    return "\n".join(line for line in diff if not line.startswith(("---", "+++", "@@")))


def sentences(text):
    return [part for line in text.splitlines() for part in (SENTENCE_END.split(line) if line else [""])]


def wrapped(text):
    return "\n".join(textwrap.fill(s, WRAP) for s in SENTENCE_END.split(text))


def check_sentence(check):
    kind, file = check["kind"], check.get("file", "")
    conditions = {
        "file_contains": lambda: f"{file} contains “{check.get('text', '')}”",
        "json_equals": lambda: f"`{dotted(check['path'])}` in {file} is {json.dumps(check.get('value'))}",
        "json_absent": lambda: f"`{dotted(check['path'])}` is not in {file}",
        "file_absent": lambda: f"{file} does not exist",
        "file_sha256": lambda: f"{file} has not changed since the plan was written",
        "file_mode": lambda: f"{file} has mode {check.get('mode')}",
        "note": lambda: check.get("text", ""),
        "cmd_exit": lambda: f"`{' '.join(check.get('argv') or [])}` exits 0",
    }
    condition = conditions.get(kind, lambda: kind)()
    return CHECK_PHASE.get(check["phase"], "{c}").format(c=redact(condition))


def lang_of(path):
    return LANG_BY_EXT.get(os.path.splitext(path)[1], "plaintext")


def dotted(path):
    return ".".join(str(p) for p in path)


def block(label, lang, code):
    return {"label": label, "lang": lang, "code": redact(code)}
