from sqlalchemy import Column, Integer, String, ForeignKey, Numeric, Boolean, DateTime
from sqlalchemy.sql import func
from database import Base


class ServingRule(Base):
    __tablename__ = "serving_rules"

    id = Column(Integer, primary_key=True, index=True)
    dish_id = Column(Integer, ForeignKey("dishes.id"), nullable=True)
    category = Column(String(100), nullable=True)
    meal_type = Column(String(50), nullable=True)
    event_type = Column(String(100), nullable=True)

    quantity_per_guest = Column(Numeric(10, 4), nullable=False)
    unit = Column(String(30), nullable=False)
    display_unit = Column(String(30), nullable=True)
    conversion_factor = Column(Numeric(10, 4), default=1)

    notes = Column(String(300), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
