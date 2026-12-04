from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from src.app import audit
from src.app.database import get_db
from src.app.security import get_current_user, hash_password, require_roles, verify_password
from src.app.users import models, schemas

router = APIRouter(prefix="/users", tags=["Users & Roles"])


@router.put("/me", response_model=schemas.UserResponse)
def update_my_profile(
    updates: schemas.UserSelfUpdate,
    db: Session = Depends(get_db),
    current: models.User = Depends(get_current_user),
):
    fields = updates.model_fields_set
    if "full_name" in fields:
        current.full_name = updates.full_name
    if "email" in fields:
        if current.role.upper() != "ADMIN":
            raise HTTPException(
                status_code=403,
                detail="Only administrators can change the email assigned to their own account",
            )
        email = str(updates.email)
        duplicate = db.query(models.User).filter(
            models.User.email == email,
            models.User.id != current.id,
        ).first()
        if duplicate:
            raise HTTPException(status_code=400, detail="Email already registered")
        current.email = email
    if "department" in fields:
        current.department = updates.department
    for field in ("phone_number", "extension", "job_title", "office"):
        if field in fields:
            setattr(current, field, getattr(updates, field))
    if updates.new_password:
        if not verify_password(updates.current_password or "", current.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        current.password_hash = hash_password(updates.new_password)

    changed_fields = sorted(fields - {"current_password", "new_password"})
    if updates.new_password:
        changed_fields.append("password")
    audit.record(
        db,
        current,
        "USER_PROFILE_UPDATED",
        "USER",
        current.id,
        f"Updated: {', '.join(changed_fields)}",
    )
    db.commit()
    db.refresh(current)
    return current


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
        phone_number=user.phone_number,
        extension=user.extension,
        job_title=user.job_title,
        office=user.office,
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
    if (
        record.role.upper() == "ADMIN"
        and record.id != admin.id
        and str(user.email) != record.email
    ):
        raise HTTPException(
            status_code=403,
            detail="An administrator can change only their own account email",
        )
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
    for field in ("phone_number", "extension", "job_title", "office"):
        if field in user.model_fields_set:
            value = getattr(user, field)
            setattr(record, field, value.strip() or None if value else None)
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

