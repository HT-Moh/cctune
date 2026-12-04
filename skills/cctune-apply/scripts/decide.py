"""Decisions made on the plan page, as `ID=apply`, `ID=done`, `ID=later` or `ID=dismiss:REASON` tokens.

The page builds one `/cctune-apply --decide ...` command from its buttons. `--decide` only
previews: it dry-runs the apply set and prints the done and dismiss commands (`done` is for
manual items the user did by hand). A decision read from a page
is a proposal; the user confirms it in chat before anything is written.
"""
import shlex

from plan_schema import PlanError

VERBS = ("apply", "done", "later", "dismiss")
USAGE = "expected ID=apply, ID=done, ID=later or ID=dismiss:REASON"


def parse_decisions(tokens: list[str], item_ids: set[str]) -> dict:
    """{"apply"|"done"|"later": [ids], "dismiss": [(id, reason)]}; raises PlanError on a bad token."""
    out: dict = {"apply": [], "done": [], "later": [], "dismiss": []}
    seen: set[str] = set()
    for token in tokens:
        item_id, verb, reason = _split(token)
        if item_id not in item_ids:
            raise PlanError(f"{item_id}: no such item")
        if item_id in seen:
            raise PlanError(f"{item_id}: decided twice")
        seen.add(item_id)
        out[verb].append((item_id, reason) if verb == "dismiss" else item_id)
    return out


def _split(token: str) -> tuple[str, str, str]:
    item_id, _, rest = token.partition("=")
    verb, _, reason = rest.partition(":")
    if verb not in VERBS:
        raise PlanError(f"{item_id}: {USAGE}")
    if verb == "dismiss" and not reason.strip():
        raise PlanError(f"{item_id}: a dismiss needs a reason, as {item_id}=dismiss:REASON")
    return item_id, verb, reason.strip()


def summary_lines(decisions: dict) -> list[str]:
    """What the page decided, then the done and dismiss commands to run once the user confirms."""
    lines = [f"apply: {' '.join(decisions['apply']) or '-'}", f"later: {' '.join(decisions['later']) or '-'}"]
    if decisions["done"]:
        lines.append(f"done: /cctune-apply --done {' '.join(decisions['done'])}")
    for item_id, reason in decisions["dismiss"]:
        lines.append(f"dismiss: /cctune-apply --dismiss {item_id} --reason {shlex.quote(reason)}")
    return lines
