
from pydantic import BaseModel, Field
from datetime import date, time
from decimal import Decimal
from typing import Optional
from schemas.dish import DishResponse


class EventCreate(BaseModel):

    enquiry_id: int
    event_name: str
    event_type: str

    event_date: date
    event_time: Optional[time] = None
    event_location: str

    guest_count: int = Field(gt=0)
    budget: Optional[Decimal] = Field(default=None, gt=0)

    special_requirements: Optional[str] = None
    menu_package_id: Optional[int] = None
    food_preference: Optional[str] = None
    dietary_restrictions: Optional[str] = None
    menu_confirmed: Optional[bool] = False
    quantities_confirmed: Optional[bool] = False
    custom_dish_ids: Optional[list[int]] = None


class EventResponse(BaseModel):

    id: int
    enquiry_id: int
    event_name: str
    event_type: str
    event_date: date
    event_time: Optional[time] = None
    event_location: str
    guest_count: int
    budget: Optional[Decimal] = None
    special_requirements: Optional[str] = None
    menu_package_id: Optional[int] = None
    food_preference: Optional[str] = None
    dietary_restrictions: Optional[str] = None
    menu_confirmed: bool = False
    quantities_confirmed: bool = False
    custom_dishes: list[DishResponse] = Field(default_factory=list)
    status: str

    model_config = {"from_attributes": True}


class EventUpdate(BaseModel):

    enquiry_id: Optional[int] = None
    event_name: Optional[str] = None
    event_type: Optional[str] = None

    event_date: Optional[date] = None
    event_time: Optional[time] = None
    event_location: Optional[str] = None

    guest_count: Optional[int] = Field(default=None, gt=0)
    budget: Optional[Decimal] = Field(default=None, gt=0)

    status: Optional[str] = None
    special_requirements: Optional[str] = None
    menu_package_id: Optional[int] = None
    food_preference: Optional[str] = None
    dietary_restrictions: Optional[str] = None
    menu_confirmed: Optional[bool] = None
    quantities_confirmed: Optional[bool] = None
    custom_dish_ids: Optional[list[int]] = None
