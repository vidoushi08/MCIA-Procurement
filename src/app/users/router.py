from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from src.app import audit
from src.app.database import get_db
from src.app.security import hash_password, require_roles
from src.app.users import models, schemas

router = APIRouter(prefix="/users", tags=["Users & Roles"])

@router.post("/", response_model=schemas.UserResponse)
def create_user(
    user: schemas.UserCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("ADMIN")),
):
    role = user.role.upper()
    if role not in schemas.ROLES:
        raise HTTPException(status_code=400, detail="Role must be STAFF, DEPT_HEAD or ADMIN")
    existing_user = db.query(models.User).filter(models.User.email == user.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    new_user = models.User(
        full_name=user.full_name,
        email=user.email,
        department=user.department,
        role=role,
        password_hash=hash_password(user.password) if user.password else None,
    )
    db.add(new_user)
    db.flush()
    audit.record(db, admin, "USER_CREATED", "USER", new_user.id, f"{role}: {new_user.email}")
    db.commit()
    db.refresh(new_user)
    return new_user

@router.get("/", response_model=List[schemas.UserResponse])
def get_all_users(
    db: Session = Depends(get_db),
    _admin: models.User = Depends(require_roles("ADMIN")),
):
    return db.query(models.User).all()


@router.put("/{user_id}", response_model=schemas.UserResponse)
def update_user(
    user_id: int,
    user: schemas.UserUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("ADMIN")),
):
    record = db.query(models.User).filter(models.User.id == user_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="User not found")
    role = user.role.upper()
    if role not in schemas.ROLES:
        raise HTTPException(status_code=400, detail="Role must be STAFF, DEPT_HEAD or ADMIN")
    duplicate = db.query(models.User).filter(
        models.User.email == user.email,
        models.User.id != record.id,
    ).first()
    if duplicate:
        raise HTTPException(status_code=400, detail="Email already registered")
    if record.id == admin.id and (not user.active or role != "ADMIN"):
        raise HTTPException(status_code=400, detail="You cannot deactivate or demote your own Admin account")
    if record.active and record.role.upper() == "ADMIN" and (
        not user.active or role != "ADMIN"
    ):
        active_admins = db.query(models.User).filter(
            models.User.role == "ADMIN",
            models.User.active.is_(True),
        ).count()
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="At least one active Admin account is required")

    record.full_name = user.full_name.strip()
    record.email = str(user.email)
    record.department = user.department.strip()
    record.role = role
    record.active = user.active
    if user.password:
        record.password_hash = hash_password(user.password)
    audit.record(db, admin, "USER_UPDATED", "USER", record.id, f"{role}: {record.email}")
    db.commit()
    db.refresh(record)
    return record


@router.delete("/{user_id}", response_model=schemas.UserResponse)
def deactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("ADMIN")),
):
    record = db.query(models.User).filter(models.User.id == user_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="User not found")
    if record.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own Admin account")
    if record.active and record.role.upper() == "ADMIN":
        active_admins = db.query(models.User).filter(
            models.User.role == "ADMIN",
            models.User.active.is_(True),
        ).count()
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="At least one active Admin account is required")
    record.active = False
    audit.record(db, admin, "USER_DEACTIVATED", "USER", record.id, record.email)
    db.commit()
    db.refresh(record)
    return record

