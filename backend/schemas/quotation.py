
from pydantic import BaseModel, Field
from decimal import Decimal
from datetime import date, datetime
from typing import Optional


class QuotationCreate(BaseModel):
    event_id: int = Field(gt=0)
    food_cost: Decimal = Field(ge=0)
    labour_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    transport_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    additional_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    guest_count: Optional[int] = Field(default=None, gt=0)
    valid_until: Optional[date] = None
    notes: Optional[str] = None
    breakdown_json: Optional[str] = None


class QuotationUpdate(BaseModel):
    food_cost: Optional[Decimal] = Field(default=None, ge=0)
    labour_cost: Optional[Decimal] = Field(default=None, ge=0)
    transport_cost: Optional[Decimal] = Field(default=None, ge=0)
    additional_cost: Optional[Decimal] = Field(default=None, ge=0)
    discount_amount: Optional[Decimal] = Field(default=None, ge=0)
    tax_amount: Optional[Decimal] = Field(default=None, ge=0)
    guest_count: Optional[int] = Field(default=None, gt=0)
    status: Optional[str] = None
    valid_until: Optional[date] = None
    notes: Optional[str] = None
    breakdown_json: Optional[str] = None


class QuotationResponse(BaseModel):
    id: int
    event_id: int
    version: int
    food_cost: Decimal
    labour_cost: Decimal
    transport_cost: Decimal
    additional_cost: Decimal
    discount_amount: Decimal = Decimal("0.00")
    tax_amount: Decimal
    total_amount: Decimal
    per_person_cost: Optional[Decimal] = None
    guest_count: Optional[int] = None
    breakdown_json: Optional[str] = None
    status: str
    valid_until: Optional[date] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}
