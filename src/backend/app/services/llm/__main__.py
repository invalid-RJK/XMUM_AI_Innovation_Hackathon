"""Live check once an API key is configured (makes ONE small, billed Claude request):

    ANTHROPIC_API_KEY=... python -m app.services.llm

Drafts survey questions for a catalog course and prints them, or explains why Claude is off.
"""

import json
from pathlib import Path

from app.models import Course, RespondentGroup
from app.services.llm.claude_agent import LLMFailed
from app.services.llm.llm_provider import get_agent_llm, llm_status
from app.services.survey.question_set_builder import DESIGN_SYSTEM, DesignedQuestionSet, _course_outline

CATALOG = Path(__file__).resolve().parents[2] / "seed" / "course_catalog.json"


def main() -> None:
    status = llm_status()
    print("Claude:", json.dumps(status))
    agent = get_agent_llm()
    if agent is None:
        print("Claude is off; every step uses its rule-based version. Set ANTHROPIC_API_KEY (or LA_LLM=on).")
        return
    data = next(c for c in json.loads(CATALOG.read_text()) if c["code"] == "SOF106")
    course = Course(**data, created_at="")
    try:
        answer = agent.structured("survey_design", system=DESIGN_SYSTEM, output=DesignedQuestionSet, effort="low",
                                  prompt=f"Respondent group: {RespondentGroup.STUDENT.value}s\n\n<course>\n{_course_outline(course)}\n</course>")
    except LLMFailed as e:
        print("Claude request failed:", e)
        raise SystemExit(1) from e
    print(f"OK, {agent.model} drafted {len(answer.questions)} questions:")
    for q in answer.questions:
        print(f"  [{q.part}/{q.kind}] {q.key}: {q.prompt}")


if __name__ == "__main__":
    main()
