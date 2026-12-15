
from sqlalchemy import Column, Integer, String, Numeric, Boolean, Table, ForeignKey
from sqlalchemy.orm import relationship
from database import Base

package_dishes = Table(
    "package_dishes",
    Base.metadata,
    Column("package_id", Integer, ForeignKey("menu_packages.id"), primary_key=True),
    Column("dish_id", Integer, ForeignKey("dishes.id"), primary_key=True)
)

class MenuPackage(Base):
    __tablename__ = "menu_packages"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(150), nullable=False)
    description = Column(String(500), nullable=True)

    price_per_person = Column(Numeric(10, 2), nullable=False)

    is_active = Column(Boolean, default=True)

    dishes = relationship("Dish", secondary=package_dishes)

