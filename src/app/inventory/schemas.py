from pydantic import BaseModel, Field
from typing import Optional

class ItemCreate(BaseModel):
    item_name: str
    department_category: str
    sub_category: Optional[str] = None
    quantity_in_stock: int = Field(ge=0)


class ItemUpdate(ItemCreate):
    active: bool = True


class ItemResponse(ItemCreate):
    id: int
    active: bool = True

    class Config:
        from_attributes = True
