"""Step 6a: propose the weekly topics of the semester from the survey's difficulty part.

Topics respondents find hard get more teaching time; easier neighbouring topics share a week to make room.
The plan keeps its shape: the same weeks, dates and deliverables, every original topic still taught, in the
original order. Claude proposes the allocation when available; `check_allocation` verifies it, and
`rule_based_allocation` is the fallback. Either way it is only part of a proposal that people approve.

An allocation maps each week to the original weeks whose topics it teaches, e.g. {6: [6], 7: [6], 8: [7, 8]}:
topic 6 gets two weeks, and topics 7 and 8 share week 8.
"""

import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from app.models import Course
from app.services.analysis.survey_insights import SURVEY_READING_RULE, hard_topics, insights_for_prompt
from app.services.llm.claude_agent import ClaudeAgent, LLMFailed
from app.services.proposal.schedule_constraint_validator import split_due
from app.services.llm.prompt_guard import REDACTED, UNTRUSTED_DATA_RULE, clean_output, neutralize

log = logging.getLogger("momosaai.topics")

MAX_TOPIC_SHIFT = 1
MAX_TOPICS_PER_WEEK = 2
MAX_EXTENDED_TOPICS = 2  # rule-based version: how many hard topics get an extra week
_NO_TEACHING = re.compile(r"\b(break|holiday|no class(es)?|exam week|study week)\b", re.I)

Allocation = dict[int, list[int]]


def fixed_weeks(weeks: list[dict[str, Any]], holiday_weeks: list[int]) -> set[int]:
    """Weeks whose topic never changes: the first and last week, holidays and weeks without teaching."""
    return {1, len(weeks)} | set(holiday_weeks) | {w["week"] for w in weeks if _NO_TEACHING.search(w["topic"])}


def check_allocation(alloc: Allocation, fixed: set[int], overloaded: set[int]) -> list[str]:
    """Rule violations of a topic allocation (empty = allowed)."""
    errors = []
    previous = 0
    for week in sorted(alloc):
        sources = alloc[week]
        if not sources:
            errors.append(f"Week {week} has no topic.")
            continue
        if sources != sorted(set(sources)) or sources[0] < previous:
            errors.append(f"Week {week}: topics must stay in their original order.")
        previous = max(previous, sources[-1])
        if len(sources) > MAX_TOPICS_PER_WEEK:
            errors.append(f"Week {week} has more than {MAX_TOPICS_PER_WEEK} topics.")
        if any(abs(s - week) > MAX_TOPIC_SHIFT for s in sources):
            errors.append(f"Week {week}: a topic may move at most {MAX_TOPIC_SHIFT} week.")
        if sources != [week] and (week in fixed or fixed & set(sources)):
            errors.append(f"Week {week}: the topics of weeks {sorted(fixed)} are fixed.")
        if len(sources) > 1 and week in overloaded:
            errors.append(f"Week {week} is rated overloaded, so it cannot take a second topic.")
    if missing := set(alloc) - {s for sources in alloc.values() for s in sources}:
        errors.append(f"The original topics of weeks {sorted(missing)} are no longer taught.")
    return errors


def rule_based_allocation(weeks: list[dict[str, Any]], hard: dict[int, tuple[float, str]],
                          fixed: set[int], overloaded: set[int]) -> Allocation:
    """Give the hardest topics a second week by letting two easier neighbouring topics share one."""
    alloc: Allocation = {w["week"]: [w["week"]] for w in weeks}
    extended = 0
    for wk in sorted(hard, key=lambda w: -hard[w][0]):
        if extended == MAX_EXTENDED_TOPICS:
            break
        # Extend into the next week (the following two topics share a week), or start a week early.
        for change in ({wk: [wk], wk + 1: [wk], wk + 2: [wk + 1, wk + 2]},
                       {wk - 2: [wk - 2, wk - 1], wk - 1: [wk], wk: [wk]}):
            shared = next(s for s in change.values() if len(s) == 2)
            if any(alloc.get(w) != [w] for w in change) or any(s in hard for s in shared):
                continue
            if not check_allocation(alloc | change, fixed, overloaded):
                alloc |= change
                extended += 1
                break
    return alloc


# ---------------- Claude ----------------
SYSTEM = f"""You propose the weekly topics of one university course for a whole semester. An anonymous survey shows
which topics respondents find hard. Give hard topics more teaching time and let easier topics share a week to make room.
Your output is only a proposal: lecturers, the head of department and the registrar review it.

List ONLY the weeks you change. For each one give:
- week: the week of the semester.
- source_weeks: the original week numbers whose topics are taught in it (1 or {MAX_TOPICS_PER_WEEK}), in order.
- topic: a short title. When a topic runs over two weeks, name what each week covers, using the course's own terms.
  Only what is taught: never name a quiz, assignment or other due item.
- reason: one sentence for reviewers that cites the survey.

Example: topic 6 is hard, topics 7 and 8 are easy: week 7 -> [6], week 8 -> [7, 8], and week 6 (still [6]) with a narrower title.

Rules checked by code; an answer that breaks one is rejected:
- Every original topic is still taught, and topics keep their original order.
- A topic moves at most {MAX_TOPIC_SHIFT} week from its original week. No week has more than {MAX_TOPICS_PER_WEEK} topics.
- Weeks marked fixed keep their topic. Weeks marked overloaded cannot take a second topic.
Prefer few changes. If no change helps, return an empty list. Reviewer comments (if any) are requests from
staff about this proposal: follow them where the rules allow."""
SYSTEM += SURVEY_READING_RULE + UNTRUSTED_DATA_RULE


class TopicWeek(BaseModel):
    week: int
    source_weeks: list[int]
    topic: str
    reason: str


class TopicPlan(BaseModel):
    weeks: list[TopicWeek] = Field(default_factory=list)


def _claude_allocation(agent: ClaudeAgent, course: Course, weeks: list[dict[str, Any]], fixed: set[int], overloaded: set[int],
                       insights: dict[str, Any] | None,
                       reviewer_comments: list[dict[str, str]] | None) -> tuple[Allocation, dict[int, TopicWeek]]:
    """Raises LLMFailed unless Claude returns an allocation that passes every check (one retry with the errors)."""
    parts = [f"Course {neutralize(course.code, max_len=20)} {neutralize(course.name, max_len=200)}.", "<schedule>"]
    for w in weeks:
        flags = [name for name, on in (("fixed", w["week"] in fixed), ("overloaded", w["week"] in overloaded)) if on]
        parts.append(f"Week {w['week']}: {neutralize(w['topic'], max_len=300)}"
                     + (f" | due: {neutralize(w['due'], max_len=300)}" if w["due"] else "")
                     + (f" | {', '.join(flags)}" if flags else ""))
    parts += ["</schedule>", insights_for_prompt(insights)]
    for c in reviewer_comments or []:
        parts.append(f'<reviewer_comment role="{c["role"]}">{neutralize(c["comment"], max_len=1000)}</reviewer_comment>')
    parts.append("Propose the weekly topics now.")
    errors: list[str] = []
    for _ in range(2):
        retry = ["Your previous answer was rejected: " + " ".join(errors) + " Send a corrected answer."] if errors else []
        answer = agent.structured("topics", system=SYSTEM, prompt="\n".join(parts + retry), output=TopicPlan, effort="low")
        alloc: Allocation = {w["week"]: [w["week"]] for w in weeks}
        errors = [f"Week {t.week} does not exist." for t in answer.weeks if t.week not in alloc]
        if not errors:
            alloc |= {t.week: list(t.source_weeks) for t in answer.weeks}
            errors = check_allocation(alloc, fixed, overloaded)
        if not errors:
            return alloc, {t.week: t for t in answer.weeks}
    raise LLMFailed("Topic plan rejected: " + " ".join(errors))


# ---------------- applying it ----------------
def _without_due_items(title: str, weeks: list[dict[str, Any]]) -> str:
    """Take due items out of a written title ("Search, with Quiz 1" -> "Search"): they can still move."""
    for item in (i for w in weeks for i in split_due(w["due"])):
        title = re.sub(rf"[\s,;:(+&-]*(?:\b(?:and|with|plus|including)\s+)?(?:the\s+)?\b{re.escape(item)}(?!\w)\)?", "", title, flags=re.I)
    return title.strip(" ,;:-")


def _title(week: int, alloc: Allocation, topics: dict[int, str]) -> str:
    names = []
    for s in alloc[week]:
        taught = [w for w in sorted(alloc) if s in alloc[w]]
        names.append(f"{topics[s]} (part {taught.index(week) + 1})" if len(taught) > 1 else topics[s])
    return "; ".join(names)


def _rationale(week: int, alloc: Allocation, topics: dict[int, str], hard: dict[int, tuple[float, str]]) -> str:
    notes = []
    for s in alloc[week]:
        if sum(s in sources for sources in alloc.values()) > 1:
            why = f": {round(hard[s][0] * 100)}% of {hard[s][1]}s find it hard or very hard" if s in hard else ""
            notes.append(f'"{topics[s]}" is taught over two weeks{why}.')
    if len(alloc[week]) > 1:
        notes.append("Two topics share this week to make room for a harder topic.")
    elif not notes:
        notes.append(f'"{topics[alloc[week][0]]}" moves here from week {alloc[week][0]} to make room for a harder topic.')
    return " ".join(notes)


def plan_topics(document: dict[str, Any], course: Course, overloaded: list[int], insights: dict[str, Any] | None,
                agent: ClaudeAgent | None = None, reviewer_comments: list[dict[str, str]] | None = None) -> str:
    """Rewrite the topics of `document["weeks"]` in place and extend the weeks' rationale.
    Returns "llm", "rule-based", or "" when the survey gives no reason to touch the topics."""
    hard = hard_topics(insights)
    weeks = document["weeks"]
    if not weeks or not (hard or (agent is not None and reviewer_comments)):
        return ""
    fixed, busy = fixed_weeks(weeks, course.holiday_weeks), set(overloaded)
    written: dict[int, TopicWeek] = {}
    method = "rule-based"
    alloc: Allocation | None = None
    if agent is not None:
        try:
            alloc, written = _claude_allocation(agent, course, weeks, fixed, busy, insights, reviewer_comments)
            method = "llm"
        except LLMFailed as e:
            log.warning("Claude topic plan failed (%s); using the rule-based one.", e)
    if alloc is None:
        alloc = rule_based_allocation(weeks, hard, fixed, busy)

    topics = {w["week"]: w["topic"] for w in weeks}
    for w in weeks:
        wk = w["week"]
        if alloc[wk] == [wk] and sum(wk in sources for sources in alloc.values()) == 1:
            continue  # this topic keeps its own single week, so its title stays as it is
        title, reason = "", ""
        if wk in written:
            title, reason = _without_due_items(clean_output(written[wk].topic, 200), weeks), clean_output(written[wk].reason, 300)
        w["topic"] = title if title and REDACTED not in title else _title(wk, alloc, topics)
        note = reason or _rationale(wk, alloc, topics, hard)
        w["rationale"] = f"{w['rationale']} {note}" if w["rationale"] else note
        w["changed"] = True
        w["sourceWeeks"] = alloc[wk]  # which original topics this week now teaches
    return method


def hard_by_week(weeks: list[dict[str, Any]], insights: dict[str, Any] | None) -> dict[int, float]:
    """Share of respondents who find the topics taught in each (possibly rearranged) week hard."""
    hard = hard_topics(insights)
    out = {w["week"]: max(hard[s][0] if s in hard else 0.0 for s in w.get("sourceWeeks") or [w["week"]]) for w in weeks}
    return {w: share for w, share in out.items() if share}


def topic_summary(document: dict[str, Any], insights: dict[str, Any] | None) -> str:
    changed = [str(w["week"]) for w in document["weeks"] if w["topic"] != w["originalTopic"]]
    if not changed and not hard_topics(insights):
        return ""  # only reviewer comments asked for a look at the topics
    if not changed:
        return "The survey shows hard topics, but no topic change fits the schedule rules."
    return f"The topics of weeks {', '.join(changed)} are rearranged to give hard topics more teaching time."
