from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class SupplierCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=50)
    departments: List[str] = Field(min_length=1)


class SupplierUpdate(SupplierCreate):
    active: bool = True


class SupplierResponse(BaseModel):
    id: int
    name: str
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    departments: List[str]
    active: bool
