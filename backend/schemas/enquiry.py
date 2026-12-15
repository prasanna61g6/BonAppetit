from pydantic import BaseModel, Field
from datetime import date, time
from decimal import Decimal
from typing import Optional


class EnquiryCreate(BaseModel):

    customer_id: int
    event_type: str
    event_date: date
    event_time: Optional[time] = None
    event_location: str

    guest_count: int = Field(gt=0)
    budget: Optional[Decimal] = Field(default=None, gt=0)

    cuisine_preference: Optional[str] = None
    food_preference: Optional[str] = None
    dietary_restrictions: Optional[str] = None
    special_requirements: Optional[str] = None


class EnquiryResponse(EnquiryCreate):

    id: int
    status: str

    model_config = {"from_attributes": True}
    
class EnquiryUpdate(BaseModel):
    customer_id: Optional[int] = None
    event_type: Optional[str] = None
    event_date: Optional[date] = None
    event_time: Optional[time] = None
    event_location: Optional[str] = None
    guest_count: Optional[int] = Field(default=None, gt=0)
    budget: Optional[Decimal] = Field(default=None, gt=0)
    cuisine_preference: Optional[str] = None
    food_preference: Optional[str] = None
    dietary_restrictions: Optional[str] = None
    special_requirements: Optional[str] = None
    status: Optional[str] = None