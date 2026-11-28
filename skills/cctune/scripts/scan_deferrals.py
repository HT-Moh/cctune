"""Turn-end deferrals and Agent brief quality, counted while streaming.

The last assistant text of each human turn is read for work it defers: a check not run, a
subagent's result relayed without a rerun, an item left open, a wait handed to "when CI
finishes", a step handed back to the user, or a closing line that announces the next step and
stops. The next prompt that pushes back on a deferral is counted apart. Each Agent brief is
checked for a done-check, a named web tool and a named skill. Counts and session names only;
the brief reads the flagged sessions to tell a real blocker from doable work.
"""
import collections
import re

TOP_SESSIONS = 5
FIRST_PERSON = r"\b(?:I|we)(?: still)? "
KIND_RES = {
    "unverified": re.compile(
        FIRST_PERSON + r"(?:did ?n[o']t|did not|have ?n[o']t|have not|had not|could ?n[o']t|could not|never) (?:yet )?"
        r"(?:re-?run|run|verif|check|test|confirm|validat|measure|read|open|look at)"
        r"|\b(?:is|are|was|were|remains?|still) not (?:yet )?(?:re-?run|verified|tested|checked|confirmed|measured)\b"
        r"|\b(?:not|never) (?:yet )?re-?run\b|\buntested\b", re.I),
    "relayed": re.compile(r"\breported by the (?:\w+ )?agent\b|\bper the (?:\w+ )?agent'?s report\b", re.I),
    "left_open": re.compile(
        r"\bstill open\b|\bleft open\b|\bremains? open\b|\bleft for later\b|"
        + FIRST_PERSON + r"(?:have |had )?(?:skipped|deferred)\b"
        r"|\b(?:is|are|still) not (?:yet )?(?:fixed|addressed|implemented|handled|resolved)\b", re.I),
    "awaiting_background": re.compile(
        r"\b(?:when|once|after) (?:the )?(?:ci|checks?|run|build|job|pipeline|tests?) (?:finish|pass|complete|report)"
        r"|\bha(?:s|ve) not reported(?: yet)?\b|\bhad not reported\b", re.I),
    "handoff": re.compile(
        r"\byou (?:can|could|may want to|should|need to|will need to) (?:re-?run|run|check|verify|test|try|confirm)\b"
        r"|\brun (?:it|this|these) yourself\b", re.I),
}
ANNOUNCED_NEXT_RE = re.compile(r"^\W*(?:next|now|then|i will|i'll|let me)\b(?!.*\?\s*$)", re.I)
PUSH_RE = re.compile(
    r"you did ?n[o']t|why (?:did ?n[o']t|didn't|did you not|not)|you (?:missed|forgot|skipped)|"
    r"still (?:not|open|failing|broken|missing)|not (?:done|fixed|finished|complete)|one by one|lazy|extra mile", re.I)
BRIEF_RES = {
    "done_check": re.compile(r"\bdone[- ](?:check|when)\b|\bdefinition of done\b|\bsuccess criteri|\bacceptance\b|"
                             r"\bfinished when\b|\bmust pass\b", re.I),
    "web_tool": re.compile(r"\bWebSearch\b|\bWebFetch\b|\bfirecrawl\b|\bweb search\b|\bsearch the web\b", re.I),
    "skill": re.compile(r"\bskills?\b", re.I),
}


class Deferrals:
    """Population counters."""

    def __init__(self):
        self.turns_ended = 0
        self.deferral_turns = 0
        self.by_kind = collections.Counter()
        self.pushed = 0
        self.sessions = collections.Counter()
        self.briefs = collections.Counter({"total": 0, **{k: 0 for k in BRIEF_RES}})


class SessionDeferrals:
    """Per-session memory: the last assistant text of the open turn, and whether the last turn deferred."""

    def __init__(self):
        self.last_text = ""
        self.last_deferred = False


def kinds_of(text):
    """Deferral kinds in a turn's last text; the closing-line check reads its last non-empty line.

    A text that opens with `{` or `[` is structured output for a pipeline, not a turn report.
    """
    if text.lstrip()[:1] in ("{", "["):
        return set()
    kinds = {kind for kind, rx in KIND_RES.items() if rx.search(text)}
    lines = [line for line in text.strip().splitlines() if line.strip()]
    if len(lines) > 1 and ANNOUNCED_NEXT_RE.search(lines[-1]):
        kinds.add("announced_next")
    return kinds


def on_assistant_text(text, sd):
    sd.last_text = text


def on_interrupt(sd):
    """An interrupted turn did not end by choice; its last text is not read."""
    sd.last_text = ""


def on_prompt(text, sd, d, session):
    """A new prompt ends the previous turn, then may push back on what that turn deferred."""
    _close_turn(sd, d, session)
    if sd.last_deferred and PUSH_RE.search(text):
        d.pushed += 1


def finish_session(sd, d, session):
    _close_turn(sd, d, session)


def _close_turn(sd, d, session):
    sd.last_deferred = False
    if not sd.last_text:
        return
    d.turns_ended += 1
    kinds = kinds_of(sd.last_text)
    sd.last_text = ""
    if kinds:
        sd.last_deferred = True
        d.deferral_turns += 1
        d.by_kind.update(kinds)
        d.sessions[session] += 1


def on_agent_brief(brief, d):
    d.briefs["total"] += 1
    for key, rx in BRIEF_RES.items():
        d.briefs[key] += int(bool(rx.search(brief)))


def summary(d):
    share = round(d.deferral_turns / d.turns_ended, 3) if d.turns_ended else 0
    return {"turn_end_deferrals": {"turns_ended": d.turns_ended, "deferral_turns": d.deferral_turns, "share": share,
                                   "by_kind": dict(d.by_kind.most_common()), "pushed_back": d.pushed,
                                   "top_sessions": [list(row) for row in d.sessions.most_common(TOP_SESSIONS)]},
            "agent_briefs": {"total": d.briefs["total"], **{k: d.briefs[k] for k in BRIEF_RES}}}
