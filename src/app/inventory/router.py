from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from src.app import audit
from src.app.database import get_db
from src.app.security import get_current_user, require_roles
from src.app.inventory import models, schemas
from src.app.users import models as user_models

router = APIRouter(prefix="/inventory", tags=["Stationery Inventory"])

@router.post("/", response_model=schemas.ItemResponse)
def add_stationery_item(
    item: schemas.ItemCreate,
    db: Session = Depends(get_db),
    admin: user_models.User = Depends(require_roles("ADMIN")),
):
    existing = db.query(models.InventoryItem).filter(models.InventoryItem.item_name == item.item_name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Stationery item already exists in catalog")
    
    new_item = models.InventoryItem(**item.model_dump())
    db.add(new_item)
    db.flush()
    audit.record(db, admin, "INVENTORY_ITEM_CREATED", "INVENTORY_ITEM", new_item.id, new_item.item_name)
    db.commit()
    db.refresh(new_item)
    return new_item

@router.get("/", response_model=List[schemas.ItemResponse])
def get_stationery_catalog(
    department: Optional[str] = None,
    db: Session = Depends(get_db),
    current: user_models.User = Depends(get_current_user),
):
    query = db.query(models.InventoryItem)
    if current.role.upper() != "ADMIN":
        query = query.filter(models.InventoryItem.active.is_(True))
    if department:
        query = query.filter(models.InventoryItem.department_category.ilike(f"%{department}%"))
    return query.all()


@router.put("/{item_id}", response_model=schemas.ItemResponse)
def update_stationery_item(
    item_id: int,
    item: schemas.ItemUpdate,
    db: Session = Depends(get_db),
    admin: user_models.User = Depends(require_roles("ADMIN")),
):
    record = db.query(models.InventoryItem).filter(models.InventoryItem.id == item_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Stationery item not found")
    duplicate = db.query(models.InventoryItem).filter(
        models.InventoryItem.item_name == item.item_name,
        models.InventoryItem.id != record.id,
    ).first()
    if duplicate:
        raise HTTPException(status_code=400, detail="Stationery item already exists in catalog")
    for key, value in item.model_dump().items():
        setattr(record, key, value)
    audit.record(db, admin, "INVENTORY_ITEM_UPDATED", "INVENTORY_ITEM", record.id, record.item_name)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/{item_id}", response_model=schemas.ItemResponse)
def deactivate_stationery_item(
    item_id: int,
    db: Session = Depends(get_db),
    admin: user_models.User = Depends(require_roles("ADMIN")),
):
    record = db.query(models.InventoryItem).filter(models.InventoryItem.id == item_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Stationery item not found")
    record.active = False
    audit.record(db, admin, "INVENTORY_ITEM_DEACTIVATED", "INVENTORY_ITEM", record.id, record.item_name)
    db.commit()
    db.refresh(record)
    return record
