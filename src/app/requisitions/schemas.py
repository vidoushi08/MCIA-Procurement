from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional
from datetime import datetime


class RequisitionItemCreate(BaseModel):
    item_id: Optional[int] = None
    item_name: Optional[str] = Field(default=None, max_length=255)
    quantity_requested: int = Field(gt=0)

    @field_validator("item_name")
    @classmethod
    def strip_item_name(cls, value):
        if value is None:
            return value
        return value.strip() or None

    @model_validator(mode="after")
    def require_catalog_or_custom_item(self):
        if (self.item_id is None) == (not self.item_name):
            raise ValueError("Provide either an inventory item or a custom item name")
        return self


class RequisitionCreate(BaseModel):
    staff_id: int
    items: List[RequisitionItemCreate] = Field(default_factory=list)
    item_id: Optional[int] = None
    quantity_requested: Optional[int] = Field(default=None, gt=0)
    required_for: Optional[str] = Field(default=None, max_length=255)
    request_reason: Optional[str] = Field(default=None, max_length=1000)


class RequisitionItemResponse(BaseModel):
    id: int
    item_id: Optional[int] = None
    quantity_requested: int
    status: str
    head_accepted: Optional[bool] = None
    item_name: Optional[str] = None
    department_category: Optional[str] = None
    quotation_count: int = 0
    head_decision_reason: Optional[str] = None

    class Config:
        from_attributes = True

class DeclineRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class HeadItemDecision(BaseModel):
    requisition_item_id: int
    accepted: bool
    reason: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def require_decline_reason(self):
        if not self.accepted and not (self.reason and self.reason.strip()):
            raise ValueError("A reason is required for each declined item")
        return self


class HeadDecisionRequest(BaseModel):
    items: List[HeadItemDecision] = Field(min_length=1)


class RequisitionResponse(BaseModel):
    id: int
    staff_id: int
    item_id: Optional[int] = None
    quantity_requested: int
    staff_signed: bool
    staff_signed_at: Optional[datetime] = None
    head_signed: bool
    head_signed_at: Optional[datetime] = None
    admin_signed: bool
    admin_signed_at: Optional[datetime] = None
    declined_at: Optional[datetime] = None
    decline_reason: Optional[str] = None
    declined_by_role: Optional[str] = None
    comparison_generated_at: Optional[datetime] = None
    status: str
    created_at: datetime
    staff_name: Optional[str] = None
    department: Optional[str] = None
    item_name: Optional[str] = None
    required_for: Optional[str] = None
    request_reason: Optional[str] = None
    procurement_ref: Optional[str] = None
    supplier_notification_status: Optional[str] = None
    items: List[RequisitionItemResponse] = Field(default_factory=list)
    head_approval_status: str = "Pending"
    admin_approval_status: str = "Pending"

    class Config:
        from_attributes = True
