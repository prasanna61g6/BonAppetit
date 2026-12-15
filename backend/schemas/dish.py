from pydantic import BaseModel, Field
from decimal import Decimal
from typing import Optional


class DishCreate(BaseModel):
    name: str
    category: str
    cuisine: Optional[str] = None

    food_type: str
    dietary_info: Optional[str] = None

    serving_size: Optional[str] = None
    price_per_serving: Decimal = Field(gt=0)

    description: Optional[str] = None
    image_url: Optional[str] = None


class DishResponse(DishCreate):
    id: int
    is_available: bool

    model_config = {"from_attributes": True}


class DishUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    cuisine: Optional[str] = None

    food_type: Optional[str] = None
    dietary_info: Optional[str] = None

    serving_size: Optional[str] = None
    price_per_serving: Optional[Decimal] = Field(default=None, gt=0)

    description: Optional[str] = None
    image_url: Optional[str] = None
    is_available: Optional[bool] = None