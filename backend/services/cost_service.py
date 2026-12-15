from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from sqlalchemy.orm import Session

from models.dish import Dish
from services.crud_service import get_dish, get_event_menu_dishes, get_menu_package


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_dish_cost(
    db: Session,
    dish_id: int,
    servings: int,
    ingredient_cost: Optional[Decimal] = None,
    preparation_cost: Optional[Decimal] = None,
) -> dict:
    if servings <= 0:
        raise ValueError("servings must be greater than 0")

    dish = get_dish(db, dish_id)
    if dish.price_per_serving is None:
        raise ValueError(f"Dish '{dish.name}' (id={dish.id}) is missing price_per_serving.")

    unit_price = Decimal(str(dish.price_per_serving))
    base_food_cost = _money(unit_price * Decimal(servings))
    prep = _money(Decimal(str(preparation_cost or 0)))
    ing = _money(Decimal(str(ingredient_cost))) if ingredient_cost is not None else None
    total = _money(base_food_cost + prep)

    return {
        "dish_id": dish.id,
        "dish_name": dish.name,
        "category": dish.category,
        "food_type": dish.food_type,
        "servings": servings,
        "price_per_serving": float(_money(unit_price)),
        "food_cost": float(base_food_cost),
        "ingredient_cost": float(ing) if ing is not None else None,
        "preparation_cost": float(prep),
        "total_cost": float(total),
        "pricing_status": "estimated",
    }


def calculate_event_cost(
    db: Session,
    guest_count: Optional[int] = None,
    event_id: Optional[int] = None,
    menu_package_id: Optional[int] = None,
    dish_ids: Optional[list[int]] = None,
    preparation_cost: Decimal = Decimal("0.00"),
    labour_cost: Decimal = Decimal("0.00"),
    transport_cost: Decimal = Decimal("0.00"),
    additional_cost: Decimal = Decimal("0.00"),
    discount_amount: Decimal = Decimal("0.00"),
    discount_percent: Optional[Decimal] = None,
    tax_rate_percent: Optional[Decimal] = None,
    tax_amount: Optional[Decimal] = None,
    is_confirmed: bool = False,
) -> dict:
    event = None
    package = None
    custom_dishes: list[Dish] = []

    if event_id is not None:
        event, event_package, _ = get_event_menu_dishes(db, event_id)
        guest_count = guest_count or event.guest_count
        if menu_package_id is None and event_package is not None:
            package = event_package
        if not dish_ids and event.custom_dishes:
            custom_dishes = list(event.custom_dishes)

    if menu_package_id is not None:
        package = get_menu_package(db, menu_package_id)

    if dish_ids:
        custom_dishes = db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
        if len(custom_dishes) != len(set(dish_ids)):
            found_ids = {d.id for d in custom_dishes}
            missing = [did for did in dish_ids if did not in found_ids]
            raise ValueError(f"Missing dish record(s): {missing}")

    if guest_count is None or guest_count <= 0:
        raise ValueError("A positive guest_count is required to calculate catering costs.")

    if package is None and not custom_dishes:
        raise ValueError(
            "No menu package or dishes selected to price. Please select a menu package or individual dishes."
        )

    itemized_breakdown: list[dict] = []
    food_cost = Decimal("0.00")

    if package is not None:
        if package.price_per_person is None:
            raise ValueError(f"MenuPackage '{package.name}' is missing price_per_person.")
        pkg_rate = Decimal(str(package.price_per_person))
        pkg_total = _money(pkg_rate * Decimal(guest_count))
        food_cost += pkg_total
        itemized_breakdown.append(
            {
                "type": "menu_package",
                "id": package.id,
                "name": package.name,
                "rate_per_guest": float(_money(pkg_rate)),
                "guest_count": guest_count,
                "line_total": float(pkg_total),
                "dishes": [d.name for d in package.dishes],
            }
        )

    for dish in custom_dishes:
        if dish.price_per_serving is None:
            raise ValueError(f"Dish '{dish.name}' (id={dish.id}) is missing price_per_serving.")
        rate = Decimal(str(dish.price_per_serving))
        line_total = _money(rate * Decimal(guest_count))
        food_cost += line_total
        itemized_breakdown.append(
            {
                "type": "dish",
                "id": dish.id,
                "name": dish.name,
                "category": dish.category,
                "food_type": dish.food_type,
                "rate_per_guest": float(_money(rate)),
                "guest_count": guest_count,
                "line_total": float(line_total),
            }
        )

    food_cost = _money(food_cost)
    prep = _money(Decimal(str(preparation_cost or 0)))
    labour = _money(Decimal(str(labour_cost or 0)))
    transport = _money(Decimal(str(transport_cost or 0)))
    additional = _money(Decimal(str(additional_cost or 0)))

    for name, amt in (
        ("preparation_cost", prep),
        ("labour_cost", labour),
        ("transport_cost", transport),
        ("additional_cost", additional),
    ):
        if amt < 0:
            raise ValueError(f"{name} cannot be negative.")

    subtotal = _money(food_cost + prep + labour + transport + additional)

    computed_discount = _money(Decimal(str(discount_amount or 0)))
    if discount_percent is not None:
        pct = Decimal(str(discount_percent))
        if pct < 0 or pct > 100:
            raise ValueError("discount_percent must be between 0 and 100.")
        computed_discount = _money(subtotal * pct / Decimal("100"))

    if computed_discount < 0:
        raise ValueError("discount_amount cannot be negative.")
    if computed_discount > subtotal:
        raise ValueError("discount_amount cannot exceed subtotal.")

    taxable_amount = _money(subtotal - computed_discount)

    if tax_amount is not None:
        computed_tax = _money(Decimal(str(tax_amount)))
        if computed_tax < 0:
            raise ValueError("tax_amount cannot be negative.")
        tax_note = "Explicit tax amount applied."
    elif tax_rate_percent is not None:
        rate = Decimal(str(tax_rate_percent))
        if rate < 0:
            raise ValueError("tax_rate_percent cannot be negative.")
        computed_tax = _money(taxable_amount * rate / Decimal("100"))
        tax_note = f"Tax calculated at {rate}% on taxable amount."
    else:
        computed_tax = Decimal("0.00")
        tax_note = "No tax applied (tax rate/amount not specified)."

    total_amount = _money(taxable_amount + computed_tax)
    per_person_food = _money(food_cost / Decimal(guest_count))
    per_person_total = _money(total_amount / Decimal(guest_count))

    return {
        "event_id": event.id if event else None,
        "event_name": event.event_name if event else None,
        "guest_count": guest_count,
        "pricing_status": "confirmed" if is_confirmed else "estimated",
        "food_cost": float(food_cost),
        "per_person_food_cost": float(per_person_food),
        "preparation_cost": float(prep),
        "labour_cost": float(labour),
        "transport_cost": float(transport),
        "additional_cost": float(additional),
        "subtotal": float(subtotal),
        "discount_amount": float(computed_discount),
        "taxable_amount": float(taxable_amount),
        "tax_amount": float(computed_tax),
        "total_amount": float(total_amount),
        "cost_per_person": float(per_person_total),
        "itemized_breakdown": itemized_breakdown,
        "assumptions": [
            f"Food cost calculated deterministically for {guest_count} guests.",
            tax_note,
        ],
    }
