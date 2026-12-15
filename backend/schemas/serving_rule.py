from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field


class ServingRuleCreate(BaseModel):
    dish_id: Optional[int] = None
    category: Optional[str] = None
    meal_type: Optional[str] = None
    event_type: Optional[str] = None
    quantity_per_guest: Decimal = Field(gt=0)
    unit: str = Field(min_length=1, max_length=30)
    display_unit: Optional[str] = Field(default=None, max_length=30)
    conversion_factor: Decimal = Field(default=Decimal("1"), gt=0)
    notes: Optional[str] = Field(default=None, max_length=300)
    is_active: bool = True


class ServingRuleUpdate(BaseModel):
    dish_id: Optional[int] = None
    category: Optional[str] = None
    meal_type: Optional[str] = None
    event_type: Optional[str] = None
    quantity_per_guest: Optional[Decimal] = Field(default=None, gt=0)
    unit: Optional[str] = Field(default=None, min_length=1, max_length=30)
    display_unit: Optional[str] = Field(default=None, max_length=30)
    conversion_factor: Optional[Decimal] = Field(default=None, gt=0)
    notes: Optional[str] = Field(default=None, max_length=300)
    is_active: Optional[bool] = None


class ServingRuleResponse(ServingRuleCreate):
    id: int
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
