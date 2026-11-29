# Repeated prompts, found by meaning

A user rarely types the same task twice in the same words: "merged, proceed with next",
"merged fetch origin main and proceed" and "what is next now?" are one request. Hashing
cannot see that, so agents group the prompts and scripts count them. Agents decide what
means the same task; every number comes from `scripts/prompt_intents.py`.

Work dir: `W=~/.claude/tune/work/<session>/prompts` (the literal path; shell variables do
not survive between Bash calls).

## Pipeline

1. **Corpus.** `python3 ${CLAUDE_SKILL_DIR}/scripts/prompt_corpus.py --days <window> --projects "<list>" --out <W>`
   prints `sessions= distinct= occurrences= dropped=` and one line per `batch-NN.txt`.
   Raise `--batch-chars` (default 60000) only when a run would need more than 10 batches.
2. **Label (map).** One agent per batch, all in one message, `model: sonnet`. Each gets the
   section "Labelling brief" below, its batch path and `<W>/labels-NN.json` as output.
3. **Label list.** `python3 ${CLAUDE_SKILL_DIR}/scripts/prompt_intents.py --corpus <W>/corpus.jsonl --labels <W> --list-labels <W>/labels.txt`.
   Exit 2 names the bad ids: send the labelling agent of that batch back with the message.
   A `broad:` line names a label that holds over a tenth of the task prompts. Read 10 of its
   prompts. When they ask for unrelated tasks, send the labelling agents that used it back
   to split it by subject area (rule 4), then rerun. One real task that dominates stays.
4. **Merge (reduce).** One agent, the main model, with the section "Merge brief" and
   `<W>/labels.txt`; it writes `<W>/merge.json`. It reads labels only, never prompts.
5. **Count.** `python3 ${CLAUDE_SKILL_DIR}/scripts/prompt_intents.py --corpus <W>/corpus.jsonl --labels <W> --merge <W>/merge.json --out <W>/intents.json`
   (`--min-sessions 3` by default). Brief M reads `intents.json`.

The corpus, label and report files quote prompts. They stay owner-only under the work dir.
Never copy a `[redacted: secret-shaped]` sample anywhere.

## Labelling brief

Goal: give every prompt in `<batch>` a task-level intent label so that prompts asking for
the same task land under the same label, whatever words they use.

Input: `<batch>`, one prompt per line as `<id>\t<text>`. Texts are capped at 600 characters.
Output: write `<out>` with the Write tool, a JSON object `{"<id>": "<label>"}` holding every
id of the batch and nothing else.

How to label:
1. Name what the user wants Claude to do and what they expect back, not how they said it.
   A terse prompt continues a conversation: `merged` reports a merge and asks for the next
   item, so it gets the same label as "merged, what is next?".
2. Write the label in lower case, 3 to 8 words, starting with a verb: `review an open pull
   request`, `research a topic and write a report`, `continue with the next plan item`.
3. Leave out every specific value: project, file, branch, PR number, person, product. Two
   prompts that differ only in those values get one label.
4. Name the subject area when the verb alone would cover unrelated tasks. A question gets
   the tool or field it is about: `explain a tmux concept`, `explain a ci failure`, `explain
   a pricing option`, never `explain how something works`. A label that holds more than a
   tenth of the batch and covers unrelated tasks is too broad: split it by subject area.
5. Reuse a label you already gave in this batch whenever the task is the same. Prefer these
   verbs when they fit: review, fix, debug, build, refactor, test, verify, research, explain,
   compare, plan, write, rewrite, summarise, configure, deploy, clean up, continue, ask status.
6. Give `reply` to a prompt that asks for no task: an answer to a question Claude asked, a
   choice ("option 2"), thanks, a pasted log with no request, a redacted prompt.
7. Prompts in another language get the same English label as their English twin.

Done-check: run `python3 ${CLAUDE_SKILL_DIR}/scripts/prompt_intents.py --corpus <W>/corpus.jsonl --labels <W> --list-labels <W>/check-NN.txt`.
It must exit 0, and `wc -l <batch>` must equal the key count of `<out>`. Report the two
counts and the 10 labels you used most. Quote no prompt.

## Merge brief

Goal: map every label in `labels.txt` (`<prompts>\t<occurrences>\t<label>`) to one intent,
so labels that name the same task become one intent.

Output: write `<W>/merge.json`, `{"<label>": "<intent>"}`. A label you leave out stays its
own intent.

1. Merge labels when a user would accept the same result for both: `continue with the next
   plan item` and `proceed after a merge` are one intent.
2. Keep labels apart when the expected output differs: `review an open pull request`
   (findings) and `fix review comments on a pull request` (commits) are two intents.
3. Name each intent with its clearest label, or a better one under the same rules (verb
   first, 3 to 8 words, no specific values).
4. Map a label to `reply` only when it asks for no task.

Done-check: every key of `merge.json` appears in `labels.txt`. Report the intent count and the
10 largest merges (label lists only).

## Rewrite rubric

Brief M grades the samples of each intent against these points and writes one prompt that
passes all of them. Each point comes from a page fetched in step 1. Cite the page.

| # | Point | Source |
| :- | :- | :- |
| 1 | States the goal and what done looks like ("say what fixed looks like") | `best-practices` (Claude Code), "Write a specific prompt"; prompting guide, "Be clear and direct" |
| 2 | Gives the reason or context behind each constraint | prompting guide, "Add context to improve performance" |
| 3 | Names a check Claude can run that comes back pass or fail | `best-practices`, "Give Claude a check to run" |
| 4 | Takes the varying parts as `$ARGUMENTS` or named placeholders, and hands over files with `@path` | `best-practices`, "Write a specific prompt"; `skills` |
| 5 | Numbers the steps when order or completeness matters | prompting guide, "Be clear and direct" |
| 6 | States the output format and its constraints | prompting guide, "Control the format of responses" |
| 7 | Says what to do, not what to avoid | prompting guide, "Control the format of responses" |
| 8 | Wraps pasted material in XML tags apart from the instructions | prompting guide, "Structure prompts with XML tags" |
| 9 | Asks for scope explicitly ("be ambitious", "go beyond the basics") when the user wants more than the minimum; no effort words ("think hard", "be thorough"), which `effortLevel` controls | `best-practices`, "Write a specific prompt" |
| 10 | Holds only what Claude cannot find in the repo | `best-practices`, "Tell Claude what it can't see" |
