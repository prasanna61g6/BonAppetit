
from sqlalchemy import Column, Integer, String, ForeignKey, Numeric, Date, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base

class Quotation(Base):
    __tablename__ = "quotations"

    id = Column(Integer, primary_key=True, index=True)

    event_id = Column(Integer, ForeignKey("events.id"), nullable=False)

    version = Column(Integer, default=1)

    food_cost = Column(Numeric(12, 2), nullable=False)
    labour_cost = Column(Numeric(12, 2), default=0)
    transport_cost = Column(Numeric(12, 2), default=0)
    additional_cost = Column(Numeric(12, 2), default=0)
    discount_amount = Column(Numeric(12, 2), default=0)

    tax_amount = Column(Numeric(12, 2), default=0)
    total_amount = Column(Numeric(12, 2), nullable=False)
    per_person_cost = Column(Numeric(12, 2), nullable=True)
    guest_count = Column(Integer, nullable=True)
    breakdown_json = Column(Text, nullable=True)

    status = Column(String(50), default="draft")

    valid_until = Column(Date, nullable=True)

    notes = Column(String(500), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    event = relationship("Event")
