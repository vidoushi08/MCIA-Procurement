from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.app import audit
from src.app.database import get_db
from src.app.finance.schemas import AuditLogResponse
from src.app.security import require_roles
from src.app.users.models import User

router = APIRouter(prefix="/audit-logs", tags=["Audit log"])


@router.get("/", response_model=List[AuditLogResponse])
def list_audit_logs(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
):
    return db.query(audit.AuditLog).order_by(audit.AuditLog.id.desc()).all()
