
from sqlalchemy import Column, Integer, String, ForeignKey, Date, Time, Numeric, DateTime
from sqlalchemy.sql import func
from database import Base

class Enquiry(Base):
    __tablename__ = "enquiries"

    id = Column(Integer, primary_key=True, index=True)

    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)

    event_type = Column(String(100), nullable=False)
    event_date = Column(Date, nullable=False)
    event_time = Column(Time, nullable=True)
    event_location = Column(String(200), nullable=False)

    guest_count = Column(Integer, nullable=False)
    budget = Column(Numeric(12, 2), nullable=True)

    cuisine_preference = Column(String(100), nullable=True)
    food_preference = Column(String(50), nullable=True)
    dietary_restrictions = Column(String(300), nullable=True)
    special_requirements = Column(String(500), nullable=True)

    status = Column(String(50), default="new")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
