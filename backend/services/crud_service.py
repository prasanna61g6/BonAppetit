from typing import Optional
from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from models.customer import Customer
from models.dish import Dish
from models.enquiry import Enquiry
from models.event import Event
from models.menu_package import MenuPackage
from models.serving_rule import ServingRule
from schemas.customer import CustomerCreate, CustomerUpdate
from schemas.dish import DishCreate, DishUpdate
from schemas.enquiry import EnquiryCreate, EnquiryUpdate
from schemas.event import EventCreate, EventUpdate
from schemas.menu_package import MenuPackageCreate, MenuPackageUpdate
from schemas.serving_rule import ServingRuleCreate, ServingRuleUpdate


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

def create_customer(db: Session, data: CustomerCreate) -> Customer:
    existing = db.query(Customer).filter(Customer.phone == data.phone).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Customer with phone '{data.phone}' already exists (customer_id={existing.id}).",
        )
    customer = Customer(**data.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


def get_customer(db: Session, customer_id: int) -> Customer:
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


def list_customers(db: Session) -> list[Customer]:
    return db.query(Customer).order_by(Customer.id.desc()).all()


def search_customers(db: Session, query: str) -> list[Customer]:
    pattern = f"%{query.strip()}%"
    return (
        db.query(Customer)
        .filter(
            or_(
                Customer.name.ilike(pattern),
                Customer.phone.ilike(pattern),
                Customer.email.ilike(pattern),
            )
        )
        .order_by(Customer.id.desc())
        .all()
    )


def update_customer(db: Session, customer_id: int, data: CustomerUpdate) -> Customer:
    customer = get_customer(db, customer_id)
    update_data = data.model_dump(exclude_unset=True)
    if "phone" in update_data and update_data["phone"] != customer.phone:
        conflict = db.query(Customer).filter(Customer.phone == update_data["phone"]).first()
        if conflict:
            raise HTTPException(
                status_code=400,
                detail=f"Another customer already uses phone '{update_data['phone']}'.",
            )
    for field, value in update_data.items():
        setattr(customer, field, value)
    db.commit()
    db.refresh(customer)
    return customer


# ---------------------------------------------------------------------------
# Enquiries
# ---------------------------------------------------------------------------

def create_enquiry(db: Session, data: EnquiryCreate) -> Enquiry:
    get_customer(db, data.customer_id)
    new_enquiry = Enquiry(**data.model_dump())
    db.add(new_enquiry)
    db.commit()
    db.refresh(new_enquiry)
    return new_enquiry


def get_enquiry(db: Session, enquiry_id: int) -> Enquiry:
    enquiry = db.query(Enquiry).filter(Enquiry.id == enquiry_id).first()
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return enquiry


def list_enquiries(
    db: Session,
    status: Optional[str] = None,
    customer_id: Optional[int] = None,
) -> list[Enquiry]:
    query = db.query(Enquiry)
    if status:
        query = query.filter(Enquiry.status.ilike(status))
    if customer_id is not None:
        query = query.filter(Enquiry.customer_id == customer_id)
    return query.order_by(Enquiry.id.desc()).all()


def update_enquiry(db: Session, enquiry_id: int, data: EnquiryUpdate) -> Enquiry:
    enquiry = get_enquiry(db, enquiry_id)
    update_data = data.model_dump(exclude_unset=True)
    if "customer_id" in update_data:
        get_customer(db, update_data["customer_id"])
    for field, value in update_data.items():
        setattr(enquiry, field, value)
    db.commit()
    db.refresh(enquiry)
    return enquiry


def convert_enquiry_to_event(
    db: Session,
    enquiry_id: int,
    event_name: Optional[str] = None,
    status: str = "draft",
    menu_package_id: Optional[int] = None,
    custom_dish_ids: Optional[list[int]] = None,
) -> Event:
    enquiry = get_enquiry(db, enquiry_id)
    existing_event = db.query(Event).filter(Event.enquiry_id == enquiry_id).first()
    if existing_event:
        raise HTTPException(
            status_code=400,
            detail=f"Enquiry #{enquiry_id} is already linked to Event #{existing_event.id}.",
        )

    customer = get_customer(db, enquiry.customer_id)
    resolved_name = event_name or f"{customer.name} - {enquiry.event_type}"

    custom_dishes: list[Dish] = []
    if custom_dish_ids:
        custom_dishes = db.query(Dish).filter(Dish.id.in_(custom_dish_ids)).all()
        if len(custom_dishes) != len(set(custom_dish_ids)):
            raise HTTPException(status_code=404, detail="One or more dishes not found")

    if menu_package_id is not None:
        get_menu_package(db, menu_package_id)

    event = Event(
        enquiry_id=enquiry.id,
        event_name=resolved_name,
        event_type=enquiry.event_type,
        event_date=enquiry.event_date,
        event_time=enquiry.event_time,
        event_location=enquiry.event_location,
        guest_count=enquiry.guest_count,
        budget=enquiry.budget,
        status=status,
        special_requirements=enquiry.special_requirements,
        menu_package_id=menu_package_id,
        food_preference=enquiry.food_preference,
        dietary_restrictions=enquiry.dietary_restrictions,
        custom_dishes=custom_dishes,
    )
    enquiry.status = "converted"
    db.add(event)
    db.commit()
    db.refresh(event)
    db.refresh(event, ["custom_dishes"])
    return event


# ---------------------------------------------------------------------------
# Dishes
# ---------------------------------------------------------------------------

def create_dish(db: Session, data: DishCreate) -> Dish:
    existing = db.query(Dish).filter(Dish.name.ilike(data.name.strip())).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Dish '{data.name}' already exists (dish_id={existing.id}).",
        )
    new_dish = Dish(**data.model_dump())
    db.add(new_dish)
    db.commit()
    db.refresh(new_dish)
    return new_dish


def get_dishes(db: Session, available_only: bool = False) -> list[Dish]:
    query = db.query(Dish)
    if available_only:
        query = query.filter(Dish.is_available == True)
    return query.order_by(Dish.id.asc()).all()


def get_dish(db: Session, dish_id: int) -> Dish:
    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if not dish:
        raise HTTPException(status_code=404, detail="Dish not found")
    return dish


def search_dishes(db: Session, query_text: str, available_only: bool = True) -> list[Dish]:
    pattern = f"%{query_text.strip()}%"
    query = db.query(Dish).filter(
        or_(
            Dish.name.ilike(pattern),
            Dish.description.ilike(pattern),
            Dish.category.ilike(pattern),
            Dish.cuisine.ilike(pattern),
        )
    )
    if available_only:
        query = query.filter(Dish.is_available == True)
    return query.order_by(Dish.id.asc()).all()


def update_dish(db: Session, dish_id: int, data: DishUpdate) -> Dish:
    dish = get_dish(db, dish_id)
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(dish, field, value)
    db.commit()
    db.refresh(dish)
    return dish


def delete_dish(db: Session, dish_id: int) -> dict:
    dish = get_dish(db, dish_id)
    used_in_package = db.query(MenuPackage).filter(MenuPackage.dishes.any(id=dish_id)).first()
    if used_in_package:
        raise HTTPException(status_code=400, detail="Cannot delete a dish used in a menu package")
    used_in_event = db.query(Event).filter(Event.custom_dishes.any(id=dish_id)).first()
    if used_in_event:
        raise HTTPException(status_code=400, detail="Cannot delete a dish assigned to an event")
    db.delete(dish)
    db.commit()
    return {"message": "Dish deleted successfully"}


# ---------------------------------------------------------------------------
# Menu Packages
# ---------------------------------------------------------------------------

def create_menu_package(db: Session, data: MenuPackageCreate) -> MenuPackage:
    dishes = db.query(Dish).filter(Dish.id.in_(data.dish_ids)).all()
    if len(dishes) != len(set(data.dish_ids)):
        raise HTTPException(status_code=404, detail="One or more dishes not found")

    new_package = MenuPackage(
        name=data.name,
        description=data.description,
        price_per_person=data.price_per_person,
        dishes=dishes,
    )
    db.add(new_package)
    db.commit()
    db.refresh(new_package)
    db.refresh(new_package, ["dishes"])
    return new_package


def get_menu_packages(db: Session, active_only: bool = False) -> list[MenuPackage]:
    query = db.query(MenuPackage).options(selectinload(MenuPackage.dishes))
    if active_only:
        query = query.filter(MenuPackage.is_active == True)
    return query.order_by(MenuPackage.id.asc()).all()


def get_menu_package(db: Session, package_id: int) -> MenuPackage:
    package = (
        db.query(MenuPackage)
        .options(selectinload(MenuPackage.dishes))
        .filter(MenuPackage.id == package_id)
        .first()
    )
    if not package:
        raise HTTPException(status_code=404, detail="Menu package not found")
    return package


def update_menu_package(db: Session, package_id: int, data: MenuPackageUpdate) -> MenuPackage:
    package = get_menu_package(db, package_id)
    update_data = data.model_dump(exclude_unset=True)

    if "dish_ids" in update_data:
        dish_ids = update_data.pop("dish_ids") or []
        dishes = db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
        if len(dishes) != len(set(dish_ids)):
            raise HTTPException(status_code=404, detail="One or more dishes not found")
        package.dishes = dishes

    for field, value in update_data.items():
        setattr(package, field, value)

    db.commit()
    db.refresh(package)
    db.refresh(package, ["dishes"])
    return package


def delete_menu_package(db: Session, package_id: int) -> dict:
    package = get_menu_package(db, package_id)
    used_in_event = db.query(Event).filter(Event.menu_package_id == package_id).first()
    if used_in_event:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete menu package assigned to Event #{used_in_event.id}",
        )
    db.delete(package)
    db.commit()
    return {"message": "Menu package deleted successfully"}


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def create_event(db: Session, data: EventCreate, initial_status: str = "confirmed") -> Event:
    get_enquiry(db, data.enquiry_id)
    payload = data.model_dump()
    custom_dish_ids = payload.pop("custom_dish_ids", None)

    if payload.get("menu_package_id") is not None:
        get_menu_package(db, payload["menu_package_id"])

    custom_dishes: list[Dish] = []
    if custom_dish_ids:
        custom_dishes = db.query(Dish).filter(Dish.id.in_(custom_dish_ids)).all()
        if len(custom_dishes) != len(set(custom_dish_ids)):
            raise HTTPException(status_code=404, detail="One or more dishes not found")

    new_event = Event(**payload, status=initial_status, custom_dishes=custom_dishes)
    db.add(new_event)
    db.commit()
    db.refresh(new_event)
    db.refresh(new_event, ["custom_dishes"])
    return new_event


def list_events(db: Session, status: Optional[str] = None) -> list[Event]:
    query = db.query(Event).options(
        selectinload(Event.custom_dishes),
        selectinload(Event.menu_package).selectinload(MenuPackage.dishes),
    )
    if status:
        query = query.filter(Event.status.ilike(status))
    return query.order_by(Event.event_date.asc(), Event.id.desc()).all()


def get_event(db: Session, event_id: int) -> Event:
    event = (
        db.query(Event)
        .options(
            selectinload(Event.custom_dishes),
            selectinload(Event.menu_package).selectinload(MenuPackage.dishes),
            selectinload(Event.enquiry),
        )
        .filter(Event.id == event_id)
        .first()
    )
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


def update_event(db: Session, event_id: int, data: EventUpdate) -> Event:
    event = get_event(db, event_id)
    update_data = data.model_dump(exclude_unset=True)

    if "enquiry_id" in update_data and update_data["enquiry_id"] is not None:
        get_enquiry(db, update_data["enquiry_id"])

    if "menu_package_id" in update_data and update_data["menu_package_id"] is not None:
        get_menu_package(db, update_data["menu_package_id"])

    if "custom_dish_ids" in update_data:
        dish_ids = update_data.pop("custom_dish_ids") or []
        dishes = db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
        if len(dishes) != len(set(dish_ids)):
            raise HTTPException(status_code=404, detail="One or more dishes not found")
        event.custom_dishes = dishes

    for field, value in update_data.items():
        setattr(event, field, value)

    db.commit()
    db.refresh(event)
    db.refresh(event, ["custom_dishes"])
    return event


def get_event_menu_dishes(db: Session, event_id: int) -> tuple[Event, Optional[MenuPackage], list[Dish]]:
    event = get_event(db, event_id)
    package = event.menu_package
    dish_map: dict[int, Dish] = {}
    if package:
        for d in package.dishes:
            dish_map[d.id] = d
    for d in event.custom_dishes:
        dish_map[d.id] = d
    return event, package, list(dish_map.values())


# ---------------------------------------------------------------------------
# Serving Rules
# ---------------------------------------------------------------------------

def create_serving_rule(db: Session, data: ServingRuleCreate) -> ServingRule:
    if data.dish_id is not None:
        get_dish(db, data.dish_id)
    rule = ServingRule(**data.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def list_serving_rules(db: Session, active_only: bool = True) -> list[ServingRule]:
    query = db.query(ServingRule)
    if active_only:
        query = query.filter(ServingRule.is_active == True)
    return query.order_by(ServingRule.id.asc()).all()


def update_serving_rule(db: Session, rule_id: int, data: ServingRuleUpdate) -> ServingRule:
    rule = db.query(ServingRule).filter(ServingRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Serving rule not found")
    update_data = data.model_dump(exclude_unset=True)
    if "dish_id" in update_data and update_data["dish_id"] is not None:
        get_dish(db, update_data["dish_id"])
    for field, value in update_data.items():
        setattr(rule, field, value)
    db.commit()
    db.refresh(rule)
    return rule


def delete_serving_rule(db: Session, rule_id: int) -> dict:
    rule = db.query(ServingRule).filter(ServingRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Serving rule not found")
    db.delete(rule)
    db.commit()
    return {"message": "Serving rule deleted successfully"}
