from datetime import date, timedelta
from sqlalchemy.orm import Session

from models.customer import Customer
from models.enquiry import Enquiry
from models.event import Event
from models.quotation import Quotation


def get_upcoming_events(db: Session, days: int = 30, this_month: bool = False) -> list[dict]:
    today = date.today()
    query = db.query(Event).filter(Event.event_date >= today)
    if this_month:
        if today.month == 12:
            next_month = date(today.year + 1, 1, 1)
        else:
            next_month = date(today.year, today.month + 1, 1)
        query = query.filter(Event.event_date < next_month)
    elif days > 0:
        query = query.filter(Event.event_date <= today + timedelta(days=days))

    events = query.order_by(Event.event_date.asc(), Event.id.asc()).all()
    results = []
    for ev in events:
        enquiry = db.query(Enquiry).filter(Enquiry.id == ev.enquiry_id).first()
        customer = db.query(Customer).filter(Customer.id == enquiry.customer_id).first() if enquiry else None
        results.append(
            {
                "event_id": ev.id,
                "event_name": ev.event_name,
                "event_type": ev.event_type,
                "event_date": str(ev.event_date),
                "event_time": str(ev.event_time) if ev.event_time else None,
                "event_location": ev.event_location,
                "guest_count": ev.guest_count,
                "budget": float(ev.budget) if ev.budget is not None else None,
                "status": ev.status,
                "menu_confirmed": bool(ev.menu_confirmed),
                "quantities_confirmed": bool(ev.quantities_confirmed),
                "customer_name": customer.name if customer else None,
            }
        )
    return results


def get_pending_enquiries(db: Session, incomplete_only: bool = False) -> list[dict]:
    enquiries = (
        db.query(Enquiry)
        .filter(Enquiry.status.in_(["new", "pending", "in_progress", "follow_up"]))
        .order_by(Enquiry.event_date.asc(), Enquiry.id.desc())
        .all()
    )
    results = []
    for enq in enquiries:
        customer = db.query(Customer).filter(Customer.id == enq.customer_id).first()
        missing_fields = []
        if enq.budget is None:
            missing_fields.append("budget")
        if not enq.food_preference:
            missing_fields.append("food_preference")
        if not enq.event_time:
            missing_fields.append("event_time")
        if not enq.cuisine_preference:
            missing_fields.append("cuisine_preference")

        if incomplete_only and not missing_fields:
            continue

        results.append(
            {
                "enquiry_id": enq.id,
                "customer_id": enq.customer_id,
                "customer_name": customer.name if customer else None,
                "customer_phone": customer.phone if customer else None,
                "event_type": enq.event_type,
                "event_date": str(enq.event_date),
                "event_location": enq.event_location,
                "guest_count": enq.guest_count,
                "budget": float(enq.budget) if enq.budget is not None else None,
                "food_preference": enq.food_preference,
                "status": enq.status,
                "missing_fields": missing_fields,
            }
        )
    return results


def get_quotations_awaiting_approval(db: Session) -> list[dict]:
    quotations = (
        db.query(Quotation)
        .filter(Quotation.status == "draft")
        .order_by(Quotation.created_at.desc(), Quotation.id.desc())
        .all()
    )
    results = []
    for q in quotations:
        ev = db.query(Event).filter(Event.id == q.event_id).first()
        results.append(
            {
                "quotation_id": q.id,
                "event_id": q.event_id,
                "event_name": ev.event_name if ev else None,
                "version": q.version,
                "total_amount": float(q.total_amount),
                "per_person_cost": float(q.per_person_cost) if q.per_person_cost is not None else None,
                "status": q.status,
                "valid_until": str(q.valid_until) if q.valid_until else None,
                "created_at": q.created_at.isoformat() if q.created_at else None,
            }
        )
    return results


def get_recent_quotation_revisions(db: Session, limit: int = 10) -> list[dict]:
    quotations = (
        db.query(Quotation)
        .order_by(Quotation.created_at.desc(), Quotation.id.desc())
        .limit(limit)
        .all()
    )
    results = []
    for q in quotations:
        ev = db.query(Event).filter(Event.id == q.event_id).first()
        results.append(
            {
                "quotation_id": q.id,
                "event_id": q.event_id,
                "event_name": ev.event_name if ev else None,
                "version": q.version,
                "total_amount": float(q.total_amount),
                "status": q.status,
                "created_at": q.created_at.isoformat() if q.created_at else None,
            }
        )
    return results


def get_business_summary(db: Session) -> dict:
    today = date.today()
    total_customers = db.query(Customer).count()
    total_enquiries = db.query(Enquiry).count()
    pending_enquiries = get_pending_enquiries(db)
    incomplete_enquiries = [e for e in pending_enquiries if e["missing_fields"]]
    upcoming_events = get_upcoming_events(db, days=30)
    todays_events = [e for e in upcoming_events if e["event_date"] == str(today)]
    awaiting_quotations = get_quotations_awaiting_approval(db)
    recent_revisions = get_recent_quotation_revisions(db, limit=5)

    return {
        "as_of_date": str(today),
        "counts": {
            "total_customers": total_customers,
            "total_enquiries": total_enquiries,
            "pending_enquiries": len(pending_enquiries),
            "incomplete_enquiries": len(incomplete_enquiries),
            "upcoming_events_30d": len(upcoming_events),
            "todays_events": len(todays_events),
            "quotations_awaiting_approval": len(awaiting_quotations),
        },
        "todays_events": todays_events,
        "upcoming_events": upcoming_events[:5],
        "pending_enquiries": pending_enquiries[:5],
        "quotations_awaiting_approval": awaiting_quotations[:5],
        "recent_quotation_revisions": recent_revisions,
    }
