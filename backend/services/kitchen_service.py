import json
from typing import Optional
from fastapi import HTTPException
from sqlalchemy.orm import Session

from models.customer import Customer
from models.enquiry import Enquiry
from models.kitchen_handover import KitchenHandover
from services.crud_service import get_event_menu_dishes
from services.quantity_service import calculate_food_quantities


def generate_kitchen_handover(
    db: Session,
    event_id: int,
    save_record: bool = False,
    final_confirm: bool = False,
    notes: Optional[str] = None,
) -> dict:
    event, package, dishes = get_event_menu_dishes(db, event_id)
    enquiry = db.query(Enquiry).filter(Enquiry.id == event.enquiry_id).first()
    customer = db.query(Customer).filter(Customer.id == enquiry.customer_id).first() if enquiry else None

    missing_information: list[str] = []
    warnings: list[str] = []

    if event.status != "confirmed":
        missing_information.append(f"Event status is '{event.status}' (must be 'confirmed' for final handover).")
    if not event.menu_confirmed:
        missing_information.append("Event menu is not marked as confirmed (menu_confirmed=False).")
    if not dishes:
        missing_information.append("No menu package or dishes are assigned to this event.")
    if not event.event_time:
        warnings.append("Event service time is not specified.")

    quantities = calculate_food_quantities(db=db, event_id=event_id)
    if not event.quantities_confirmed:
        warnings.append("Food quantities are currently estimates (quantities_confirmed=False).")
    if quantities.get("missing_rules"):
        for missing in quantities["missing_rules"]:
            missing_information.append(
                f"Missing serving rule for '{missing['dish_name']}' ({missing.get('reason')})."
            )

    if final_confirm and missing_information:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Cannot finalize kitchen handover until required confirmations and information are complete.",
                "missing_information": missing_information,
            },
        )

    dish_types = {d.food_type for d in dishes if d.food_type}
    if len(dish_types) == 1:
        food_classification = next(iter(dish_types))
    elif len(dish_types) > 1:
        food_classification = "Mixed"
    else:
        food_classification = event.food_preference or (enquiry.food_preference if enquiry else None) or "Not specified"

    dietary_restrictions = (
        event.dietary_restrictions
        or (enquiry.dietary_restrictions if enquiry else None)
        or "None specified"
    )
    special_requests = (
        event.special_requirements
        or (enquiry.special_requirements if enquiry else None)
        or "None specified"
    )

    prep_instructions = []
    for d in dishes:
        prep_instructions.append(
            {
                "dish_id": d.id,
                "dish_name": d.name,
                "category": d.category,
                "food_type": d.food_type,
                "dietary_info": d.dietary_info,
                "serving_size": d.serving_size,
                "instruction": d.description or f"Prepare {d.name} according to {d.category} standard recipe.",
            }
        )

    handover_status = "confirmed" if final_confirm else "draft"
    payload = {
        "event_id": event.id,
        "event_name": event.event_name,
        "event_type": event.event_type,
        "event_date": str(event.event_date),
        "event_time": str(event.event_time) if event.event_time else None,
        "event_location": event.event_location,
        "guest_count": event.guest_count,
        "customer_name": customer.name if customer else None,
        "event_status": event.status,
        "menu_confirmed": bool(event.menu_confirmed),
        "quantities_confirmed": bool(event.quantities_confirmed),
        "handover_status": handover_status,
        "menu_package_name": package.name if package else None,
        "confirmed_menu": [
            {
                "dish_id": d.id,
                "dish_name": d.name,
                "category": d.category,
                "food_type": d.food_type,
            }
            for d in dishes
        ]
        if event.menu_confirmed
        else [],
        "suggested_or_pending_menu": []
        if event.menu_confirmed
        else [
            {
                "dish_id": d.id,
                "dish_name": d.name,
                "category": d.category,
                "food_type": d.food_type,
            }
            for d in dishes
        ],
        "dish_quantities": quantities.get("items", []),
        "quantity_status": quantities.get("quantity_status", "estimated"),
        "food_classification": food_classification,
        "dietary_restrictions": dietary_restrictions,
        "preparation_instructions": prep_instructions,
        "special_requests": special_requests,
        "missing_information": missing_information,
        "warnings": warnings,
        "notes": notes,
    }

    if save_record:
        record = KitchenHandover(
            event_id=event.id,
            status=handover_status,
            handover_json=json.dumps(payload),
            notes=notes,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        payload["handover_id"] = record.id

    return payload
