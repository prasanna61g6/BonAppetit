from pydantic import BaseModel, Field
from decimal import Decimal
from typing import Optional
from schemas.dish import DishResponse


class MenuPackageCreate(BaseModel):
    name: str
    description: Optional[str] = None
    price_per_person: Decimal = Field(gt=0)
    dish_ids: list[int] = Field(default_factory=list)


class MenuPackageResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    price_per_person: Decimal
    is_active: bool
    dishes: list[DishResponse]

    model_config = {"from_attributes": True}


class MenuPackageUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    price_per_person: Optional[Decimal] = Field(default=None, gt=0)
    is_active: Optional[bool] = None
    dish_ids: Optional[list[int]] = None