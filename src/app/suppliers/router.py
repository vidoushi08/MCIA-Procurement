from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from src.app import audit
from src.app.database import get_db
from src.app.security import require_roles
from src.app.suppliers import models, schemas
from src.app.users.models import User

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


def _clean_departments(departments: List[str]) -> List[str]:
    cleaned = []
    seen = set()
    for value in departments:
        department = value.strip()
        key = department.casefold()
        if department and key not in seen:
            cleaned.append(department)
            seen.add(key)
    if not cleaned:
        raise HTTPException(status_code=422, detail="At least one department is required")
    return cleaned


def _response(supplier: models.Supplier) -> dict:
    return {
        "id": supplier.id,
        "name": supplier.name,
        "email": supplier.email,
        "phone": supplier.phone,
        "departments": [row.department for row in supplier.departments],
        "active": supplier.active,
    }


@router.get("/", response_model=List[schemas.SupplierResponse])
def list_suppliers(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
):
    suppliers = db.query(models.Supplier).order_by(models.Supplier.name).all()
    return [_response(supplier) for supplier in suppliers]


@router.post("/", response_model=schemas.SupplierResponse)
def create_supplier(
    supplier: schemas.SupplierCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    email = str(supplier.email).lower() if supplier.email else None
    if email and db.query(models.Supplier).filter(models.Supplier.email == email).first():
        raise HTTPException(status_code=400, detail="A supplier with this email already exists")
    record = models.Supplier(
        name=supplier.name.strip(),
        email=email,
        phone=supplier.phone.strip() if supplier.phone else None,
    )
    record.departments = [
        models.SupplierDepartment(department=department)
        for department in _clean_departments(supplier.departments)
    ]
    db.add(record)
    db.flush()
    audit.record(db, admin, "SUPPLIER_CREATED", "SUPPLIER", record.id, record.name)
    db.commit()
    db.refresh(record)
    return _response(record)


@router.put("/{supplier_id}", response_model=schemas.SupplierResponse)
def update_supplier(
    supplier_id: int,
    supplier: schemas.SupplierUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    record = db.query(models.Supplier).filter(models.Supplier.id == supplier_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Supplier not found")
    email = str(supplier.email).lower() if supplier.email else None
    duplicate = None
    if email:
        duplicate = db.query(models.Supplier).filter(
            models.Supplier.email == email,
            models.Supplier.id != record.id,
        ).first()
    if duplicate:
        raise HTTPException(status_code=400, detail="A supplier with this email already exists")
    record.name = supplier.name.strip()
    record.email = email
    record.phone = supplier.phone.strip() if supplier.phone else None
    record.active = supplier.active
    record.departments = [
        models.SupplierDepartment(department=department)
        for department in _clean_departments(supplier.departments)
    ]
    audit.record(db, admin, "SUPPLIER_UPDATED", "SUPPLIER", record.id, record.name)
    db.commit()
    db.refresh(record)
    return _response(record)


@router.delete("/{supplier_id}", response_model=schemas.SupplierResponse)
def deactivate_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    record = db.query(models.Supplier).filter(models.Supplier.id == supplier_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Supplier not found")
    record.active = False
    audit.record(db, admin, "SUPPLIER_DEACTIVATED", "SUPPLIER", record.id, record.name)
    db.commit()
    db.refresh(record)
    return _response(record)
