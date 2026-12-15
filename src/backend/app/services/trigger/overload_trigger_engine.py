"""Step 4: deterministic overload trigger (pure code, never LLM-decided).

For each surveyed group: if at least `required` people responded and, for some
week, the share of respondents rating that week >= baseline is >= fraction,
the trigger fires for that group and those weeks are flagged.
"""

from dataclasses import dataclass, field
from typing import Any

from app.services.survey.question_set_builder import OVERALL_KEY, WEEK_GRID_KEY


# The only surveyed group. Older databases also hold answers of a student survey; no step reads them.
EVALUATED_GROUP = "lecturer"


@dataclass
class TriggerConfig:
    baseline: int = 4
    fraction: float = 0.3
    min_responses: int = 10


@dataclass
class GroupAggregate:
    group: str
    responses: int
    required_responses: int
    invited: int
    week_shares: dict[int, float] = field(default_factory=dict)
    overall_share: float = 0.0
    mean_overall: float = 0.0

    @property
    def enough_responses(self) -> bool:
        return self.responses >= self.required_responses

    @property
    def peak_share(self) -> float:
        return max(self.week_shares.values(), default=0.0)


@dataclass
class TriggerDecision:
    group: str
    fired: bool
    flagged_weeks: list[int]
    reason: str
    aggregate: GroupAggregate


def required_responses(config: TriggerConfig, invited: int) -> int:
    """Small groups (e.g. 4 lecturers) need everyone; otherwise min_responses."""
    return max(1, min(config.min_responses, invited)) if invited else config.min_responses


def aggregate_group(
    group: str, answers: list[dict[str, Any]], weeks: list[int], invited: int, config: TriggerConfig
) -> GroupAggregate:
    n = len(answers)
    agg = GroupAggregate(group=group, responses=n, required_responses=required_responses(config, invited), invited=invited)
    if not n:
        agg.week_shares = {w: 0.0 for w in weeks}
        return agg
    for w in weeks:
        heavy = sum(1 for a in answers if int(a.get(WEEK_GRID_KEY, {}).get(str(w), 0)) >= config.baseline)
        agg.week_shares[w] = heavy / n
    overall = [int(a[OVERALL_KEY]) for a in answers if OVERALL_KEY in a]
    agg.overall_share = sum(1 for s in overall if s >= config.baseline) / n
    agg.mean_overall = sum(overall) / len(overall) if overall else 0.0
    return agg


def evaluate_trigger(agg: GroupAggregate, config: TriggerConfig) -> TriggerDecision:
    if not agg.enough_responses:
        return TriggerDecision(
            agg.group,
            False,
            [],
            f"Not enough responses ({agg.responses}/{agg.required_responses}); results suppressed.",
            agg,
        )
    flagged = sorted(w for w, share in agg.week_shares.items() if share >= config.fraction)
    if flagged:
        return TriggerDecision(
            agg.group,
            True,
            flagged,
            f"{len(flagged)} week(s) where at least {round(config.fraction * 100)}% rated workload "
            f">= {config.baseline}/5.",
            agg,
        )
    return TriggerDecision(agg.group, False, [], "No week crossed the overload threshold.", agg)
