import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from sqlalchemy.orm import Session

from models.dish import Dish
from models.serving_rule import ServingRule
from services.crud_service import get_event_menu_dishes, get_menu_package
from services.dish_recommendation_service import normalize_category


_UNIT_CONVERSIONS: dict[str, tuple[str, Decimal]] = {
    "g": ("kg", Decimal("1000")),
    "gram": ("kg", Decimal("1000")),
    "grams": ("kg", Decimal("1000")),
    "kg": ("kg", Decimal("1")),
    "ml": ("liters", Decimal("1000")),
    "l": ("liters", Decimal("1")),
    "liter": ("liters", Decimal("1")),
    "liters": ("liters", Decimal("1")),
    "litre": ("liters", Decimal("1")),
    "litres": ("liters", Decimal("1")),
    "piece": ("pieces", Decimal("1")),
    "pieces": ("pieces", Decimal("1")),
    "pcs": ("pieces", Decimal("1")),
    "plate": ("plates", Decimal("1")),
    "plates": ("plates", Decimal("1")),
    "cup": ("cups", Decimal("1")),
    "cups": ("cups", Decimal("1")),
    "serving": ("servings", Decimal("1")),
    "servings": ("servings", Decimal("1")),
}


def parse_serving_size(serving_size: Optional[str]) -> Optional[dict]:
    if not serving_size:
        return None
    match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([a-zA-Z]+)\s*$", serving_size.strip())
    if not match:
        return None
    qty = Decimal(match.group(1))
    unit = match.group(2).lower()
    if qty <= 0:
        return None
    display_unit, factor = _UNIT_CONVERSIONS.get(unit, (unit, Decimal("1")))
    return {
        "quantity_per_guest": qty,
        "unit": unit,
        "display_unit": display_unit,
        "conversion_factor": factor,
        "source": "dish_serving_size",
        "notes": f"Derived from dish serving_size '{serving_size}'",
    }


def _find_configured_rule(
    db: Session,
    dish: Optional[Dish] = None,
    category: Optional[str] = None,
    event_type: Optional[str] = None,
    meal_type: Optional[str] = None,
) -> Optional[ServingRule]:
    rules = db.query(ServingRule).filter(ServingRule.is_active == True).all()
    if not rules:
        return None

    target_cat = normalize_category(category or (dish.category if dish else None))
    target_event = event_type.strip().lower() if event_type else None
    target_meal = meal_type.strip().lower() if meal_type else None

    scored: list[tuple[int, ServingRule]] = []
    for rule in rules:
        score = 0
        if dish and rule.dish_id == dish.id:
            score += 100
        elif rule.dish_id is not None:
            continue

        if rule.category:
            if target_cat and normalize_category(rule.category) == target_cat:
                score += 40
            else:
                continue

        if rule.event_type:
            if target_event and rule.event_type.strip().lower() == target_event:
                score += 20
            else:
                continue

        if rule.meal_type:
            if target_meal and rule.meal_type.strip().lower() == target_meal:
                score += 10
            else:
                continue

        if score > 0:
            scored.append((score, rule))

    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1]


def _round_qty(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calculate_food_quantities(
    db: Session,
    guest_count: Optional[int] = None,
    event_id: Optional[int] = None,
    menu_package_id: Optional[int] = None,
    dish_ids: Optional[list[int]] = None,
    dish_queries: Optional[list[str]] = None,
    event_type: Optional[str] = None,
    meal_type: Optional[str] = None,
    rule_overrides: Optional[dict[str, dict]] = None,
) -> dict:
    event = None
    is_confirmed = False
    resolved_dishes: list[Dish] = []

    if event_id is not None:
        event, _, event_menu_dishes = get_event_menu_dishes(db, event_id)
        guest_count = guest_count or event.guest_count
        event_type = event_type or event.event_type
        is_confirmed = bool(event.quantities_confirmed and event.menu_confirmed and event.status == "confirmed")
        resolved_dishes.extend(event_menu_dishes)

    if menu_package_id is not None:
        pkg = get_menu_package(db, menu_package_id)
        existing_ids = {d.id for d in resolved_dishes}
        for d in pkg.dishes:
            if d.id not in existing_ids:
                resolved_dishes.append(d)
                existing_ids.add(d.id)

    if dish_ids:
        existing_ids = {d.id for d in resolved_dishes}
        dishes = db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
        for d in dishes:
            if d.id not in existing_ids:
                resolved_dishes.append(d)
                existing_ids.add(d.id)

    unmatched_queries: list[str] = []
    if dish_queries:
        existing_ids = {d.id for d in resolved_dishes}
        for q in dish_queries:
            q_clean = q.strip()
            if not q_clean:
                continue
            matches = (
                db.query(Dish)
                .filter(Dish.name.ilike(f"%{q_clean}%"))
                .all()
            )
            if not matches:
                matches = (
                    db.query(Dish)
                    .filter(Dish.category.ilike(f"%{q_clean}%"))
                    .all()
                )
            if matches:
                for d in matches:
                    if d.id not in existing_ids:
                        resolved_dishes.append(d)
                        existing_ids.add(d.id)
            else:
                unmatched_queries.append(q_clean)

    if guest_count is None or guest_count <= 0:
        return {
            "status": "missing_information",
            "message": "A valid positive guest_count is required to calculate food quantities.",
            "items": [],
            "missing_rules": [],
            "is_confirmed": False,
            "quantity_status": "estimated",
        }

    if not resolved_dishes and not unmatched_queries:
        return {
            "status": "missing_information",
            "message": "Please specify the event, menu package, or dishes to calculate quantities for.",
            "guest_count": guest_count,
            "items": [],
            "missing_rules": [],
            "is_confirmed": False,
            "quantity_status": "estimated",
        }

    overrides = {str(k).lower(): v for k, v in (rule_overrides or {}).items()}
    items: list[dict] = []
    missing_rules: list[dict] = []
    assumptions: list[str] = [
        f"Calculated for {guest_count} guests.",
        "Quantities are estimates unless explicitly confirmed for kitchen preparation."
        if not is_confirmed
        else "Quantities are marked confirmed for kitchen handover.",
    ]

    for dish in resolved_dishes:
        override = (
            overrides.get(str(dish.id))
            or overrides.get(dish.name.lower())
            or overrides.get(dish.category.lower())
        )
        if override:
            qty_per_guest = Decimal(str(override["quantity_per_guest"]))
            unit = str(override["unit"])
            display_unit = str(override.get("display_unit") or unit)
            factor = Decimal(str(override.get("conversion_factor") or 1))
            source = "user_override"
            note = f"Using provided serving rule: {qty_per_guest} {unit}/guest"
        else:
            rule = _find_configured_rule(
                db,
                dish=dish,
                category=dish.category,
                event_type=event_type,
                meal_type=meal_type,
            )
            if rule:
                qty_per_guest = Decimal(str(rule.quantity_per_guest))
                unit = rule.unit
                display_unit = rule.display_unit or rule.unit
                factor = Decimal(str(rule.conversion_factor or 1))
                source = "serving_rules_table"
                note = rule.notes or f"Configured business rule #{rule.id}: {qty_per_guest} {unit}/guest"
            else:
                parsed = parse_serving_size(dish.serving_size)
                if parsed:
                    qty_per_guest = parsed["quantity_per_guest"]
                    unit = parsed["unit"]
                    display_unit = parsed["display_unit"]
                    factor = parsed["conversion_factor"]
                    source = parsed["source"]
                    note = parsed["notes"]
                else:
                    missing_rules.append(
                        {
                            "dish_id": dish.id,
                            "dish_name": dish.name,
                            "category": dish.category,
                            "serving_size": dish.serving_size,
                            "reason": "No configured ServingRule and no parseable numeric serving_size on dish.",
                        }
                    )
                    continue

        raw_total = qty_per_guest * Decimal(guest_count)
        display_total = raw_total / factor
        items.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "category": dish.category,
                "food_type": dish.food_type,
                "guest_count": guest_count,
                "quantity_per_guest": _round_qty(qty_per_guest),
                "unit": unit,
                "raw_total": _round_qty(raw_total),
                "estimated_quantity": _round_qty(display_total),
                "display_unit": display_unit,
                "rule_source": source,
                "assumption": note,
            }
        )

    for q in unmatched_queries:
        override = overrides.get(q.lower())
        if override:
            qty_per_guest = Decimal(str(override["quantity_per_guest"]))
            unit = str(override["unit"])
            display_unit = str(override.get("display_unit") or unit)
            factor = Decimal(str(override.get("conversion_factor") or 1))
            raw_total = qty_per_guest * Decimal(guest_count)
            display_total = raw_total / factor
            items.append(
                {
                    "dish_id": None,
                    "dish_name": q,
                    "category": None,
                    "food_type": None,
                    "guest_count": guest_count,
                    "quantity_per_guest": _round_qty(qty_per_guest),
                    "unit": unit,
                    "raw_total": _round_qty(raw_total),
                    "estimated_quantity": _round_qty(display_total),
                    "display_unit": display_unit,
                    "rule_source": "user_override",
                    "assumption": f"Using provided serving rule: {qty_per_guest} {unit}/guest",
                }
            )
        else:
            missing_rules.append(
                {
                    "dish_id": None,
                    "dish_name": q,
                    "category": None,
                    "serving_size": None,
                    "reason": f"Dish '{q}' not found in Menu Studio and no serving rule was provided.",
                }
            )

    status = "ok"
    if missing_rules and items:
        status = "partial_missing_rules"
    elif missing_rules and not items:
        status = "missing_serving_rule"

    return {
        "status": status,
        "event_id": event.id if event else None,
        "event_name": event.event_name if event else None,
        "guest_count": guest_count,
        "is_confirmed": is_confirmed,
        "quantity_status": "confirmed" if is_confirmed else "estimated",
        "items": items,
        "missing_rules": missing_rules,
        "assumptions": assumptions,
    }
