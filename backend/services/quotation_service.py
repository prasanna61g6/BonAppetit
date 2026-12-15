import json
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from models.customer import Customer
from models.enquiry import Enquiry
from models.event import Event
from models.quotation import Quotation
from schemas.quotation import QuotationCreate, QuotationUpdate
from services.cost_service import calculate_event_cost
from services.crud_service import get_event


def _money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _next_version_for_event(db: Session, event_id: int) -> int:
    max_ver = (
        db.query(func.max(Quotation.version))
        .filter(Quotation.event_id == event_id)
        .scalar()
    )
    return int(max_ver or 0) + 1


def create_quotation(db: Session, quotation_data: QuotationCreate) -> Quotation:
    event = get_event(db, quotation_data.event_id)
    guest_count = quotation_data.guest_count or event.guest_count

    subtotal = (
        quotation_data.food_cost
        + quotation_data.labour_cost
        + quotation_data.transport_cost
        + quotation_data.additional_cost
    )
    discount = quotation_data.discount_amount or Decimal("0.00")
    if discount > subtotal:
        raise HTTPException(status_code=400, detail="discount_amount cannot exceed subtotal")

    total_amount = _money(subtotal - discount + quotation_data.tax_amount)
    per_person = _money(total_amount / Decimal(guest_count)) if guest_count and guest_count > 0 else None

    version = _next_version_for_event(db, quotation_data.event_id)

    new_quotation = Quotation(
        event_id=quotation_data.event_id,
        version=version,
        food_cost=_money(quotation_data.food_cost),
        labour_cost=_money(quotation_data.labour_cost),
        transport_cost=_money(quotation_data.transport_cost),
        additional_cost=_money(quotation_data.additional_cost),
        discount_amount=_money(discount),
        tax_amount=_money(quotation_data.tax_amount),
        total_amount=total_amount,
        per_person_cost=per_person,
        guest_count=guest_count,
        breakdown_json=quotation_data.breakdown_json,
        valid_until=quotation_data.valid_until,
        notes=quotation_data.notes,
        status="draft",
    )
    db.add(new_quotation)
    db.commit()
    db.refresh(new_quotation)
    return new_quotation


def get_quotation(db: Session, quotation_id: int) -> Quotation:
    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    return quotation


def list_quotations(db: Session, event_id: Optional[int] = None, status: Optional[str] = None) -> list[Quotation]:
    query = db.query(Quotation)
    if event_id is not None:
        query = query.filter(Quotation.event_id == event_id)
    if status:
        query = query.filter(Quotation.status.ilike(status))
    return query.order_by(Quotation.id.desc()).all()


def get_quotation_versions(db: Session, event_id: int) -> list[Quotation]:
    get_event(db, event_id)
    return (
        db.query(Quotation)
        .filter(Quotation.event_id == event_id)
        .order_by(Quotation.version.desc(), Quotation.id.desc())
        .all()
    )


def serialize_quotation_detail(db: Session, quotation: Quotation) -> dict:
    event = db.query(Event).filter(Event.id == quotation.event_id).first()
    enquiry = db.query(Enquiry).filter(Enquiry.id == event.enquiry_id).first() if event else None
    customer = db.query(Customer).filter(Customer.id == enquiry.customer_id).first() if enquiry else None
    breakdown = None
    if quotation.breakdown_json:
        try:
            breakdown = json.loads(quotation.breakdown_json)
        except json.JSONDecodeError:
            breakdown = quotation.breakdown_json

    return {
        "quotation_id": quotation.id,
        "event_id": quotation.event_id,
        "event_name": event.event_name if event else None,
        "event_date": str(event.event_date) if event else None,
        "event_location": event.event_location if event else None,
        "customer_name": customer.name if customer else None,
        "customer_phone": customer.phone if customer else None,
        "guest_count": quotation.guest_count or (event.guest_count if event else None),
        "version": quotation.version,
        "status": quotation.status,
        "food_cost": float(quotation.food_cost),
        "labour_cost": float(quotation.labour_cost),
        "transport_cost": float(quotation.transport_cost),
        "additional_cost": float(quotation.additional_cost),
        "discount_amount": float(quotation.discount_amount or 0),
        "tax_amount": float(quotation.tax_amount),
        "total_amount": float(quotation.total_amount),
        "per_person_cost": float(quotation.per_person_cost) if quotation.per_person_cost is not None else None,
        "valid_until": str(quotation.valid_until) if quotation.valid_until else None,
        "notes": quotation.notes,
        "breakdown": breakdown,
        "created_at": quotation.created_at.isoformat() if quotation.created_at else None,
    }


def generate_quotation_for_event(
    db: Session,
    event_id: int,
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
    valid_until: Optional[date] = None,
    notes: Optional[str] = None,
    save_draft: bool = True,
) -> dict:
    event = get_event(db, event_id)
    cost_summary = calculate_event_cost(
        db=db,
        event_id=event_id,
        menu_package_id=menu_package_id,
        dish_ids=dish_ids,
        preparation_cost=preparation_cost,
        labour_cost=labour_cost,
        transport_cost=transport_cost,
        additional_cost=additional_cost,
        discount_amount=discount_amount,
        discount_percent=discount_percent,
        tax_rate_percent=tax_rate_percent,
        tax_amount=tax_amount,
        is_confirmed=bool(event.menu_confirmed),
    )

    breakdown_payload = {
        "itemized_breakdown": cost_summary["itemized_breakdown"],
        "preparation_cost": cost_summary["preparation_cost"],
        "assumptions": cost_summary["assumptions"],
    }

    if not save_draft:
        enquiry = db.query(Enquiry).filter(Enquiry.id == event.enquiry_id).first()
        customer = db.query(Customer).filter(Customer.id == enquiry.customer_id).first() if enquiry else None
        return {
            "quotation_id": None,
            "event_id": event.id,
            "event_name": event.event_name,
            "event_date": str(event.event_date),
            "event_location": event.event_location,
            "customer_name": customer.name if customer else None,
            "customer_phone": customer.phone if customer else None,
            "guest_count": cost_summary["guest_count"],
            "version": _next_version_for_event(db, event_id),
            "status": "preview_draft",
            "food_cost": cost_summary["food_cost"],
            "labour_cost": cost_summary["labour_cost"],
            "transport_cost": cost_summary["transport_cost"],
            "additional_cost": float(
                Decimal(str(cost_summary["additional_cost"])) + Decimal(str(cost_summary["preparation_cost"]))
            ),
            "discount_amount": cost_summary["discount_amount"],
            "tax_amount": cost_summary["tax_amount"],
            "total_amount": cost_summary["total_amount"],
            "per_person_cost": cost_summary["cost_per_person"],
            "valid_until": str(valid_until) if valid_until else None,
            "notes": notes,
            "breakdown": breakdown_payload,
        }

    combined_additional = Decimal(str(cost_summary["additional_cost"])) + Decimal(str(cost_summary["preparation_cost"]))
    created = create_quotation(
        db,
        QuotationCreate(
            event_id=event_id,
            food_cost=Decimal(str(cost_summary["food_cost"])),
            labour_cost=Decimal(str(cost_summary["labour_cost"])),
            transport_cost=Decimal(str(cost_summary["transport_cost"])),
            additional_cost=combined_additional,
            discount_amount=Decimal(str(cost_summary["discount_amount"])),
            tax_amount=Decimal(str(cost_summary["tax_amount"])),
            guest_count=cost_summary["guest_count"],
            valid_until=valid_until,
            notes=notes,
            breakdown_json=json.dumps(breakdown_payload),
        ),
    )
    return serialize_quotation_detail(db, created)


def revise_quotation(db: Session, quotation_id: int, updates: QuotationUpdate) -> dict:
    """Create a new versioned quotation row instead of mutating historical versions."""
    prior = get_quotation(db, quotation_id)
    patch = updates.model_dump(exclude_unset=True)

    # Preserve history: mark previous active draft/approved version as superseded
    if prior.status in {"draft", "approved"}:
        prior.status = "superseded"

    food_cost = Decimal(str(patch.get("food_cost") if patch.get("food_cost") is not None else prior.food_cost))
    labour_cost = Decimal(str(patch.get("labour_cost") if patch.get("labour_cost") is not None else prior.labour_cost))
    transport_cost = Decimal(str(patch.get("transport_cost") if patch.get("transport_cost") is not None else prior.transport_cost))
    additional_cost = Decimal(str(patch.get("additional_cost") if patch.get("additional_cost") is not None else prior.additional_cost))
    discount_amount = Decimal(str(patch.get("discount_amount") if patch.get("discount_amount") is not None else (prior.discount_amount or 0)))
    tax_amount = Decimal(str(patch.get("tax_amount") if patch.get("tax_amount") is not None else prior.tax_amount))
    guest_count = patch.get("guest_count") if patch.get("guest_count") is not None else prior.guest_count

    event = get_event(db, prior.event_id)
    effective_guests = guest_count or event.guest_count

    subtotal = food_cost + labour_cost + transport_cost + additional_cost
    if discount_amount > subtotal:
        raise HTTPException(status_code=400, detail="discount_amount cannot exceed subtotal")

    total_amount = _money(subtotal - discount_amount + tax_amount)
    per_person = _money(total_amount / Decimal(effective_guests)) if effective_guests else None

    next_ver = _next_version_for_event(db, prior.event_id)
    revised = Quotation(
        event_id=prior.event_id,
        version=next_ver,
        food_cost=_money(food_cost),
        labour_cost=_money(labour_cost),
        transport_cost=_money(transport_cost),
        additional_cost=_money(additional_cost),
        discount_amount=_money(discount_amount),
        tax_amount=_money(tax_amount),
        total_amount=total_amount,
        per_person_cost=per_person,
        guest_count=effective_guests,
        breakdown_json=patch.get("breakdown_json") if "breakdown_json" in patch else prior.breakdown_json,
        valid_until=patch.get("valid_until") if "valid_until" in patch else prior.valid_until,
        notes=patch.get("notes") if "notes" in patch else prior.notes,
        status="draft",
    )
    db.add(revised)
    db.commit()
    db.refresh(revised)
    return serialize_quotation_detail(db, revised)


def update_quotation_status(db: Session, quotation_id: int, status: str) -> dict:
    allowed = {"draft", "approved", "sent", "rejected", "superseded"}
    if status not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid quotation status '{status}'.")
    quotation = get_quotation(db, quotation_id)
    quotation.status = status
    db.commit()
    db.refresh(quotation)
    return serialize_quotation_detail(db, quotation)
