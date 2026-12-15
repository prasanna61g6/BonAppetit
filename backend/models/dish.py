from sqlalchemy import Column, Integer, String, Numeric, Boolean, Text
from database import Base

class Dish(Base):
    __tablename__ = "dishes"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(150), nullable=False)
    category = Column(String(100), nullable=False)
    cuisine = Column(String(100), nullable=True)

    food_type = Column(String(50), nullable=False)
    dietary_info = Column(String(300), nullable=True)

    serving_size = Column(String(100), nullable=True)
    price_per_serving = Column(Numeric(10, 2), nullable=False)

    description = Column(String(500), nullable=True)
    image_url = Column(Text, nullable=True)

    is_available = Column(Boolean, default=True)