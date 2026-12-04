import json

import plan_view

SETTINGS = "~/.claude/settings.json"
LONG = "You check whether Claude ended its turn early. " * 4


def view_of(ops, risk="review", **over):
    item = {"id": "P1-02", "risk": risk, "ops": ops, "checks": []}
    item.update(over)
    return plan_view.item_view(item, risk)


def test_manual_item_says_the_user_does_it_and_names_the_done_command():
    v = view_of([{"kind": "manual", "text": "rotate"}], risk="manual")
    assert v["you_do"].startswith("You do this yourself")
    assert "/cctune-apply --done P1-02" in v["you_do"]


def test_review_item_says_claude_writes_it_after_the_preview():
    v = view_of([{"kind": "json_set", "file": SETTINGS, "path": ["a"], "value": 1}])
    assert "You run nothing in a shell" in v["you_do"] and "preview" in v["you_do"]


def test_safe_item_says_claude_writes_it():
    v = view_of([{"kind": "json_set", "file": SETTINGS, "path": ["a"], "value": 1}], risk="safe")
    assert "You run nothing in a shell" in v["you_do"] and "preview" not in v["you_do"]


def test_json_set_summary_names_path_and_file_and_shows_pretty_json():
    change = view_of([{"kind": "json_set", "file": SETTINGS, "path": ["env", "X"], "value": {"a": 1}}])["changes"][0]
    assert change["summary"] == f"Sets `env.X` in {SETTINGS}"
    assert change["blocks"] == [{"label": "New value", "lang": "json", "code": json.dumps({"a": 1}, indent=2)}]


def test_long_strings_move_out_of_the_json_into_wrapped_text_blocks():
    value = {"hooks": [{"type": "prompt", "prompt": LONG}]}
    op = {"kind": "json_upsert", "file": SETTINGS, "path": ["hooks", "Stop"], "match": {"matcher": "Bash"}, "value": value}
    change = view_of([op])["changes"][0]
    assert change["summary"] == f"Replaces the `hooks.Stop` entry whose matcher is \"Bash\" in {SETTINGS}, or adds it"
    json_block, text_block = change["blocks"]
    assert LONG not in json_block["code"] and "text 1 below" in json_block["code"]
    assert text_block["label"] == "Text 1: prompt" and text_block["lang"] == "plaintext"
    assert all(len(line) <= 100 for line in text_block["code"].splitlines())


def test_upsert_with_empty_match_says_it_replaces_the_entry():
    op = {"kind": "json_upsert", "file": SETTINGS, "path": ["hooks", "Stop"], "match": {}, "value": {"a": 1}}
    assert view_of([op])["changes"][0]["summary"] == f"Replaces the `hooks.Stop` entry in {SETTINGS}, or adds it"


def test_json_append_counts_entries_and_lists_them():
    op = {"kind": "json_append", "file": SETTINGS, "path": ["permissions", "ask"], "values": ["Bash(a)", "Bash(b)"]}
    change = view_of([op])["changes"][0]
    assert change["summary"] == f"Adds 2 entries to the list `permissions.ask` in {SETTINGS}"
    assert change["blocks"][0]["code"] == "Bash(a)\nBash(b)"


def test_json_delete_summary():
    op = {"kind": "json_delete", "file": SETTINGS, "path": ["env", "X"]}
    change = view_of([op])["changes"][0]
    assert change == {"summary": f"Removes `env.X` from {SETTINGS}", "blocks": []}


def test_skill_file_create_says_it_adds_a_slash_command_and_highlights_markdown():
    op = {"kind": "file_create", "file": "~/.agents/skills/fix-open-items/SKILL.md", "content": "# a\nb\n"}
    change = view_of([op])["changes"][0]
    assert change["summary"] == "Creates ~/.agents/skills/fix-open-items/SKILL.md (2 lines): the new /fix-open-items command"
    assert change["blocks"] == [{"label": "File content", "lang": "markdown", "code": "# a\nb\n"}]


def test_file_append_counts_lines():
    op = {"kind": "file_append", "file": "~/.claude/rules/workflow.md", "content": "- one\n- two\n"}
    change = view_of([op])["changes"][0]
    assert change["summary"] == "Adds 2 lines to the end of ~/.claude/rules/workflow.md"
    assert change["blocks"][0]["label"] == "Added text"


def test_file_replace_shows_a_sentence_level_diff():
    old = "Start the next item. Wait for the merge."
    new = "Start the next item. End the turn naming the PRs."
    change = view_of([{"kind": "file_replace", "file": "~/x.md", "old": old, "new": new}])["changes"][0]
    assert change["summary"] == "Changes one passage in ~/x.md"
    block = change["blocks"][0]
    assert block["lang"] == "diff" and block["label"] == "Before and after"
    assert "-Wait for the merge." in block["code"] and "+End the turn naming the PRs." in block["code"]
    assert " Start the next item." in block["code"]


def test_symlink_into_skills_says_claude_code_loads_it():
    op = {"kind": "symlink", "link": "~/.claude/skills/x", "target": "../../.agents/skills/x"}
    summary = view_of([op])["changes"][0]["summary"]
    assert summary == "Links ~/.claude/skills/x to ../../.agents/skills/x so Claude Code loads the skill"


def test_file_remove_mentions_the_backup():
    summary = view_of([{"kind": "file_remove", "file": "~/a"}])["changes"][0]["summary"]
    assert summary == "Deletes ~/a; the backup keeps a copy"


def test_manual_op_keeps_its_steps():
    steps = [{"text": "do", "code": "ls"}]
    change = view_of([{"kind": "manual", "text": "rotate", "steps": steps}], risk="manual")["changes"][0]
    assert change == {"summary": "rotate", "blocks": [], "steps": steps}


def test_block_code_is_redacted():
    op = {"kind": "file_create", "file": "~/a.env", "content": "API_TOKEN=abcdef1234567890abcdef\n"}
    assert "abcdef1234567890abcdef" not in view_of([op])["changes"][0]["blocks"][0]["code"]


def test_checks_read_as_sentences_per_phase():
    checks = [{"phase": "pre", "kind": "file_contains", "file": SETTINGS, "text": "a merge"},
              {"phase": "post", "kind": "json_equals", "file": SETTINGS, "path": ["a"], "value": 1},
              {"phase": "deferred", "kind": "note", "text": "next session's /cost drops"},
              {"phase": "deferred", "kind": "cmd_exit", "argv": ["test", "-f", "x"]}]
    assert view_of([], checks=checks)["checks"] == [
        f"Before writing, Claude checks that {SETTINGS} contains “a merge”, and skips the item if not.",
        f"After writing, Claude checks that `a` in {SETTINGS} is 1, and undoes the change if not.",
        "Later, check that next session's /cost drops.",
        "Later, check that `test -f x` exits 0."]


def test_upsert_whose_match_holds_the_old_text_diffs_old_against_new():
    old_prompt = LONG + "Return ok for a merge."
    new_prompt = LONG + "Return ok for a merge you were not asked to do."
    op = {"kind": "json_upsert", "file": SETTINGS, "path": ["hooks", "Stop"],
          "match": {"hooks": [{"type": "prompt", "prompt": old_prompt}]},
          "value": {"hooks": [{"type": "prompt", "prompt": new_prompt}]}}
    change = view_of([op])["changes"][0]
    assert change["summary"] == f"Replaces the current `hooks.Stop` entry in {SETTINGS}, or adds it"
    diff = change["blocks"][1]
    assert diff["label"] == "Change to prompt" and diff["lang"] == "diff"
    assert "-Return ok for a merge." in diff["code"] and "+Return ok for a merge you were not asked to do." in diff["code"]


def test_you_do_text_points_to_the_page_buttons_not_ticking():
    for risk in ("safe", "review", "manual"):
        text = view_of([], risk=risk)["you_do"]
        assert "Tick" not in text and "bottom bar" not in text
    assert "Apply" in view_of([], risk="review")["you_do"] and "Done" in view_of([], risk="manual")["you_do"]
