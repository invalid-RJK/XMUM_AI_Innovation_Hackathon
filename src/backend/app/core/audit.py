from typing import Any

from sqlmodel import Session

from app.core.time_utils import now_iso
from app.models import AuditLog


def record_audit(
    session: Session, *, entity: str, entity_id: str, action: str, actor: str, detail: dict[str, Any] | None = None
) -> None:
    """Append an audit entry. Caller commits."""
    session.add(
        AuditLog(entity=entity, entity_id=entity_id, action=action, actor=actor, detail=detail or {}, created_at=now_iso())
    )
