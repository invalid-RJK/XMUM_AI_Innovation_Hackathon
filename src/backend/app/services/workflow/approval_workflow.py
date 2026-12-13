"""Step 7: multi-step human approval.

PROPOSED --submit--> LECTURER_REVIEW --approve--> DEPT_REVIEW --approve--> REGISTRAR_REVIEW --approve--> APPROVED
Any review stage --request_revision--> REVISION_REQUESTED --(admin edits) submit--> LECTURER_REVIEW
Any review stage --reject--> REJECTED

The agent never calls this; every transition needs an authenticated staff user
with the right role, and is logged.
"""

from dataclasses import dataclass

from app.models import ProposalStatus as S
from app.models import StaffRole as R

REVIEW_STAGE_ROLE: dict[S, R] = {
    S.LECTURER_REVIEW: R.LECTURER,
    S.DEPT_REVIEW: R.DEPT_HEAD,
    S.REGISTRAR_REVIEW: R.REGISTRAR,
}
NEXT_STAGE: dict[S, S] = {
    S.LECTURER_REVIEW: S.DEPT_REVIEW,
    S.DEPT_REVIEW: S.REGISTRAR_REVIEW,
    S.REGISTRAR_REVIEW: S.APPROVED,
}
# Only admins edit and (re)submit; lecturers review at their stage only.
SUBMITTERS = {R.ADMIN}
EDITABLE_STATUSES = {S.PROPOSED, S.REVISION_REQUESTED}
ACTIONS = ("submit", "approve", "request_revision", "reject")


@dataclass
class Transition:
    action: str
    to_status: S
    comment_required: bool


class WorkflowError(Exception):
    pass


def allowed_transitions(status: S, role: R) -> list[Transition]:
    if status in EDITABLE_STATUSES and role in SUBMITTERS:
        return [Transition("submit", S.LECTURER_REVIEW, False)]
    if status in REVIEW_STAGE_ROLE and REVIEW_STAGE_ROLE[status] == role:
        return [
            Transition("approve", NEXT_STAGE[status], False),
            Transition("request_revision", S.REVISION_REQUESTED, True),
            Transition("reject", S.REJECTED, True),
        ]
    return []


def apply_transition(status: S, role: R, action: str, comment: str) -> S:
    for t in allowed_transitions(status, role):
        if t.action == action:
            if t.comment_required and not comment.strip():
                raise WorkflowError(f"A comment is required to {action.replace('_', ' ')}.")
            return t.to_status
    raise WorkflowError(f"Role '{role}' cannot '{action}' a proposal in status {status}.")


def can_edit(status: S, role: R) -> bool:
    return status in EDITABLE_STATUSES and role in SUBMITTERS


def can_view(status: S, role: R) -> bool:
    """Lecturers see a proposal only while it waits for their review; other staff see all."""
    return role != R.LECTURER or status == S.LECTURER_REVIEW


def stage_owner(status: S) -> str | None:
    if status in EDITABLE_STATUSES:
        return "admin"
    role = REVIEW_STAGE_ROLE.get(status)
    return role.value if role else None
