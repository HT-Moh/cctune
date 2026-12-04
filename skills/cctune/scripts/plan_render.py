#!/usr/bin/env python3
"""Validate a cctune plan.json and render it as Markdown and as an HTML page.

Usage: plan_render.py PLAN.json [--md OUT.md] [--html OUT.html]
The ledger's state is overlaid before rendering: an item an earlier plan applied, did or
dismissed renders with that status and is listed as `LEDGER: <id> <status> in <run>`, so the
audit can drop or keep it knowingly. Exit 1 when the plan is invalid; the errors name the item
and field.
Validation lives in cctune-apply/scripts/plan_schema.py (shared). Prints no file contents.
"""
import argparse
import datetime as dt
import html
import json
import os
import sys

APPLY_SCRIPTS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "cctune-apply", "scripts")
sys.path.insert(0, os.path.realpath(APPLY_SCRIPTS))
import ledger  # noqa: E402
from plan_fingerprint import fingerprint  # noqa: E402
from plan_lint import warnings  # noqa: E402
from plan_migrate import migrate_v1  # noqa: E402
from plan_risk import effective_risk  # noqa: E402
from plan_schema import PHASES, RISKS, validate  # noqa: E402
from plan_view import item_view  # noqa: E402
from redact import redact  # noqa: E402

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates")
TEMPLATE = os.path.join(TEMPLATE_DIR, "plan.html")
TIME_FMT = "%Y-%m-%d %H:%M"
CARRIED = ("applied", "done", "dismissed", "applied-purged")


def blockers_of(item, plan):
    """Dependencies not yet satisfied, each with the reason it blocks."""
    by_id = {it["id"]: it for it in plan["items"]}
    out = []
    for dep in item.get("depends_on") or []:
        d = by_id.get(dep, {})
        status = d.get("status", "proposed")
        if status in ("applied", "done"):
            continue
        out.append(f"{dep} (manual, not done)" if d.get("risk") == "manual" else f"{dep} ({status})")
    return out


def _risk_label(item):
    declared, effective = item.get("risk"), effective_risk(item)
    return f"`{effective}`" + (f" (declared {declared})" if declared != effective else "")


def _item_md(item, plan):
    status = item.get("status", "proposed")
    out = [f"\n### {item['id']} {item['title']}  {_risk_label(item)}" + (f"  status: {status}" if status != "proposed" else ""),
           f"- Why: {item['why']}", f"- Evidence: {item['evidence']}", *([f"- Source: {item['source']}"] if item.get("source") else []), f"- Impact: {item['impact']}" + (f" ({item['confidence']})" if item.get("confidence") else ""),
           f"- Reversible: {item.get('reversible', 'full')}; takes effect: {item.get('takes_effect', 'next-session')}",
           f"- Docs: {item['docs'] or 'UNVERIFIED'}"]
    if item.get("consumers"):
        out.append(f"- Consumers: {', '.join(item['consumers'])}")
    blockers = blockers_of(item, plan)
    if blockers:
        out.append(f"- Blocked by: {', '.join(blockers)}")
    elif item.get("depends_on"):
        out.append(f"- Depends on: {', '.join(item['depends_on'])}")
    for c in item.get("checks") or []:
        out.append(f"- Checks: {c.get('phase')} {c.get('kind')} {c.get('text') or c.get('file') or ' '.join(c.get('argv') or [])}")
    for op in item["ops"]:
        out += op_md(op)
    return out


def render_md(plan):
    out = [f"# Claude Code tuning plan ({plan.get('window_days', '?')} days, generated {plan.get('generated', '')[:16]})", "",
           plan.get("summary", ""), "",
           *_levers_md(plan),
           "Risk: `safe` = reversible, no judgement needed; `review` = read the diff (deletes, env, permissions, "
           "hooks, instruction files); `manual` = only you can do it, then record it with `--done`.", ""]
    for ph in sorted({it["phase"] for it in plan["items"]}):
        out.append(f"## Phase {ph}: {PHASES.get(ph, '')}")
        for it in (i for i in plan["items"] if i["phase"] == ph):
            out += _item_md(it, plan)
        out.append("")
    safe = [it["id"] for it in plan["items"] if effective_risk(it) == "safe"][:3]
    manual = [it["id"] for it in plan["items"] if it["risk"] == "manual"][:2]
    out += ["## Apply", "", "1. Preview: `/cctune-apply --dry-run " + " ".join(safe) + "`",
            "2. Apply what you read: `/cctune-apply " + " ".join(safe) + " --expect <digest from the dry run>`",
            "3. Manual items, once done: `/cctune-apply --done " + " ".join(manual) + "`",
            "", "`/cctune-apply --rollback P1-02` undoes one item; `--explain P1-02` shows why, consumers and checks.", ""]
    return redact("\n".join(out))


def _levers_md(plan):
    """`## Start here`: the plan's levers in order, each with its impact; nothing without levers."""
    by_id = {it["id"]: it for it in plan["items"]}
    rows = [f"{n}. **{i}** {by_id[i]['title']}: {by_id[i].get('headline') or by_id[i].get('impact', '')}"
            for n, i in enumerate(plan.get("levers") or [], 1) if i in by_id]
    return ["## Start here", "", *rows, ""] if rows else []


def op_md(op):
    """One `- Op:` line; a manual op's steps follow as a numbered list with fenced code."""
    lines = [f"- Op: {op_line(op)}"]
    for n, step in enumerate(op.get("steps") or [], 1):
        lines.append(f"  {n}. {step['text']}")
        if step.get("code"):
            lines += [f"     ```{step.get('lang', 'bash')}", *("     " + line for line in step["code"].splitlines()), "     ```"]
    return lines


def op_line(op):
    k = op["kind"]
    if k == "manual":
        return "manual: " + op["text"].replace("\n", " ")
    if k == "symlink":
        return f"symlink {op['link']} -> {op['target']}"
    path = ".".join(op["path"]) if isinstance(op.get("path"), list) else ""
    extra = f" = {json.dumps(op['value'])}" if "value" in op else (f" += {json.dumps(op['values'])}" if "values" in op else "")
    return f"{k} {op['file']} {path}{extra}".rstrip()


def template_source():
    """The page template with its stylesheet and script inlined: an Artifact is one file."""
    parts = {}
    for name in ("plan.html", "plan.css", "plan-decisions.js", "plan.js"):
        with open(os.path.join(TEMPLATE_DIR, name), encoding="utf-8") as fh:
            parts[name] = fh.read()
    script = parts["plan-decisions.js"] + parts["plan.js"]
    return parts["plan.html"].replace("{{PLAN_CSS}}", parts["plan.css"]).replace("{{PLAN_JS}}", script)


def render_html(plan, rendered_at, plan_mtime):
    tpl = template_source()
    shown = dict(plan, items=[_shown(it) for it in plan["items"]])
    safe_json = json.dumps(shown, ensure_ascii=False).replace("<", "\\u003c")
    return (tpl.replace("{{PLAN_JSON}}", safe_json)
            .replace("{{RENDERED_AT}}", html.escape(rendered_at, quote=True))
            .replace("{{PLAN_MTIME}}", html.escape(plan_mtime, quote=True)))


def _shown(item):
    risk = effective_risk(item)
    return dict(item, risk_effective=risk, view=item_view(item, risk))


def render_files(plan, plan_path, md_path, html_path):
    """Write both renders beside the plan with owner-only modes."""
    mtime = dt.datetime.fromtimestamp(os.path.getmtime(plan_path)).strftime(TIME_FMT)
    now = dt.datetime.now().strftime(TIME_FMT)
    for path, text in ((md_path, render_md(plan)), (html_path, render_html(plan, now, mtime))):
        if path:
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
                fh.write(text)


def carried_lines(plan):
    """One line per item whose state an earlier run settled, after `ledger.overlay`."""
    runs = {r["fp"]: r["run"] for r in ledger.history()}
    out = []
    for it in plan["items"]:
        run = runs.get(fingerprint(it))
        if run and it.get("status", "proposed") in CARRIED:
            out.append(f"LEDGER: {it['id']} {it['status']} in {run}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--md")
    ap.add_argument("--html")
    a = ap.parse_args()
    with open(a.plan, encoding="utf-8") as fh:
        plan = migrate_v1(json.load(fh))
    errors = validate(plan)
    if errors:
        print("\n".join("INVALID: " + e for e in errors))
        sys.exit(1)
    for warning in warnings(plan):
        print("WARNING: " + warning)
    ledger.overlay(plan)
    carried = carried_lines(plan)
    print("\n".join(carried + [f"WARNING: {w}" for w in ledger.warnings()]))
    render_files(plan, a.plan, a.md, a.html)
    n = len(plan["items"])
    by = {r: sum(1 for i in plan["items"] if effective_risk(i) == r) for r in RISKS}
    print(f"valid: {n} items (safe={by['safe']} review={by['review']} manual={by['manual']}) carried={len(carried)}"
          + (f"; md={a.md}" if a.md else "") + (f"; html={a.html}" if a.html else ""))


if __name__ == "__main__":
    main()
