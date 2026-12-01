import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.rate_limit import client_ip
from app.models import AuditLog


def audit(db: Session, action: str, user_id: uuid.UUID | None = None, request: Request | None = None,
          entity_type: str | None = None, entity_id: str | None = None, **details) -> None:
    db.add(AuditLog(user_id=user_id, action=action, entity_type=entity_type, entity_id=entity_id,
                    ip_address=client_ip(request) if request else None, details=details))
