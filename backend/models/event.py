
from sqlalchemy import Column, Integer, String, ForeignKey, Date, Time, Numeric, DateTime, Boolean, Table
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base

event_dishes = Table(
    "event_dishes",
    Base.metadata,
    Column("event_id", Integer, ForeignKey("events.id"), primary_key=True),
    Column("dish_id", Integer, ForeignKey("dishes.id"), primary_key=True),
)


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)

    enquiry_id = Column(Integer, ForeignKey("enquiries.id"), nullable=False)

    event_name = Column(String(150), nullable=False)
    event_type = Column(String(100), nullable=False)

    event_date = Column(Date, nullable=False)
    event_time = Column(Time, nullable=True)
    event_location = Column(String(200), nullable=False)

    guest_count = Column(Integer, nullable=False)
    budget = Column(Numeric(12, 2), nullable=True)

    status = Column(String(50), default="confirmed")

    special_requirements = Column(String(500), nullable=True)

    menu_package_id = Column(Integer, ForeignKey("menu_packages.id"), nullable=True)
    food_preference = Column(String(50), nullable=True)
    dietary_restrictions = Column(String(300), nullable=True)
    menu_confirmed = Column(Boolean, default=False)
    quantities_confirmed = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    enquiry = relationship("Enquiry")
    menu_package = relationship("MenuPackage")
    custom_dishes = relationship("Dish", secondary=event_dishes)
