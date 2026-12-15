"""Reviewed course plans sent between staff, inside the portal (no e-mail leaves the system).

A lecturer sends one together with their decision (`POST /api/proposals/{id}/send-review`). Only the sender
and the chosen recipients can open it. It is a read-only copy: receiving a plan gives no approval rights.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, or_, select

from app.api.dependencies import AnyStaff
from app.core.database import get_session
from app.core.time_utils import now_iso
from app.models import SharedPlan, SharedPlanRecipient, StaffUser

router = APIRouter(prefix="/api/shared-plans", tags=["shared plans"])


def _json(plan: SharedPlan, recipients: list[SharedPlanRecipient], user: StaffUser) -> dict:
    mine = next((r for r in recipients if r.email == user.email), None)
    return {
        "id": plan.id, "courseCode": plan.document.get("courseCode", ""), "courseName": plan.document.get("courseName", ""),
        "intake": plan.document.get("intake", ""), "revision": plan.revision, "decision": plan.decision,
        "comment": plan.comment, "senderName": plan.sender_name, "senderEmail": plan.sender_email,
        "recipients": [{"email": r.email, "name": r.name} for r in recipients],
        "sentByMe": plan.sender_email == user.email, "unread": mine is not None and mine.opened_at is None,
        "createdAt": plan.created_at,
    }


def _recipients(session: Session, plan_id: str) -> list[SharedPlanRecipient]:
    return list(session.exec(select(SharedPlanRecipient).where(SharedPlanRecipient.shared_plan_id == plan_id)
                             .order_by(SharedPlanRecipient.id)))


@router.get("")
def list_shared_plans(session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    """Plans this user received or sent, newest first."""
    received = select(SharedPlanRecipient.shared_plan_id).where(SharedPlanRecipient.email == user.email)
    plans = session.exec(select(SharedPlan).where(or_(SharedPlan.sender_email == user.email, SharedPlan.id.in_(received)))
                         .order_by(SharedPlan.created_at.desc())).all()
    return [_json(p, _recipients(session, p.id), user) for p in plans]


@router.get("/{plan_id}")
def open_shared_plan(plan_id: str, session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    plan = session.get(SharedPlan, plan_id)
    recipients = _recipients(session, plan_id) if plan else []
    mine = next((r for r in recipients if r.email == user.email), None)
    if not plan or (plan.sender_email != user.email and mine is None):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shared plan not found.")
    if mine and mine.opened_at is None:
        mine.opened_at = now_iso()
        session.add(mine)
        session.commit()
        session.refresh(plan)
        recipients = _recipients(session, plan_id)
    return _json(plan, recipients, user) | {"document": plan.document}
