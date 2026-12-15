import json
import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from models.agent_session import AgentSession


DEFAULT_CONVERSATION_STATE: dict[str, Any] = {
    "conversation_id": None,
    "current_intent": None,
    "customer_info": {},
    "enquiry_info": {},
    "event_requirements": {},
    "guest_count": None,
    "food_preference": None,
    "budget": None,
    "budget_per_person": None,
    "selected_menu": {},
    "pending_operations": [],
    "approval_status": "none",
}


def load_or_create_session(db: Session, conversation_id: str) -> tuple[AgentSession, list[dict[str, Any]], dict[str, Any]]:
    session = db.query(AgentSession).filter(AgentSession.conversation_id == conversation_id).first()
    if not session:
        initial_state = dict(DEFAULT_CONVERSATION_STATE)
        initial_state["conversation_id"] = conversation_id
        session = AgentSession(
            conversation_id=conversation_id,
            title="New Bon Apetite Conversation",
            messages_json="[]",
            state_json=json.dumps(initial_state),
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        return session, [], initial_state

    try:
        messages = json.loads(session.messages_json or "[]")
    except json.JSONDecodeError:
        messages = []
    try:
        state = json.loads(session.state_json or "{}")
    except json.JSONDecodeError:
        state = {}

    merged_state = dict(DEFAULT_CONVERSATION_STATE)
    merged_state.update(state)
    merged_state["conversation_id"] = conversation_id
    return session, messages, merged_state


def save_session(
    db: Session,
    session: AgentSession,
    messages: list[dict[str, Any]],
    state: dict[str, Any],
    title: Optional[str] = None,
) -> None:
    session.messages_json = json.dumps(messages, default=str)
    session.state_json = json.dumps(state, default=str)
    if title:
        session.title = title[:200]
    db.add(session)
    db.commit()
    db.refresh(session)


def extract_context_from_user_message(text: str, state: dict[str, Any]) -> dict[str, Any]:
    """Extract explicit catering facts from user message without overwriting unrelated keys."""
    updated = dict(state)
    event_req = dict(updated.get("event_requirements") or {})
    lower = text.lower()

    # Guest count (e.g. "100 people", "300 guests", "for 200", standalone "300.")
    guest_match = re.search(r"\b(\d{1,5})\s*(?:guests?|people|pax|persons|members)\b", lower)
    if not guest_match and re.fullmatch(r"\s*\d{1,5}\s*\.?\s*", lower):
        guest_match = re.search(r"(\d{1,5})", lower)
    elif not guest_match:
        guest_match = re.search(r"\bfor\s+(\d{1,5})\b(?!\s*(?:hours?|hrs?|days?|minutes?|mins?|weeks?|months?|years?))", lower)
    if guest_match:
        count = int(guest_match.group(1))
        if 1 <= count <= 50000:
            updated["guest_count"] = count
            event_req["guest_count"] = count

    # Food preference (check non-veg before veg!)
    if re.search(r"\b(?:mixed|both\s+veg\s+and\s+non[- ]?veg|veg\s+and\s+non[- ]?veg)\b", lower):
        updated["food_preference"] = "mixed"
        event_req["food_preference"] = "mixed"
    elif re.search(r"\bnon[- ]?veg(?:etarian)?\b", lower):
        updated["food_preference"] = "non-vegetarian"
        event_req["food_preference"] = "non-vegetarian"
    elif re.search(r"\b(?:veg|vegetarian|pure\s+veg)\b", lower):
        updated["food_preference"] = "vegetarian"
        event_req["food_preference"] = "vegetarian"

    # Budget per person or total
    per_person_match = re.search(
        r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:per\s*(?:person|plate|head|guest)|/\s*(?:person|plate|guest))",
        lower,
    )
    if per_person_match:
        per_person = float(per_person_match.group(1))
        updated["budget_per_person"] = per_person
        event_req["budget_per_person"] = per_person
        if updated.get("guest_count"):
            updated["budget"] = round(per_person * int(updated["guest_count"]), 2)
    else:
        total_budget_match = re.search(r"(?:\bbudget\s*(?:of|is)?\s*(?:₹|rs\.?|inr)?|\b(?:within|under)\s*(?:₹|rs\.?|inr))\s*(\d+(?:\.\d+)?)", lower)
        if total_budget_match:
            val = float(total_budget_match.group(1))
            if updated.get("guest_count") and val < 2000:
                updated["budget_per_person"] = val
                updated["budget"] = round(val * int(updated["guest_count"]), 2)
            else:
                updated["budget"] = val

    # Event type keywords
    for ev_type in ("wedding", "birthday party", "birthday", "corporate event", "corporate", "reception", "engagement", "anniversary"):
        if ev_type in lower:
            canonical = "Birthday Party" if "birthday" in ev_type else (
                "Corporate Event" if "corporate" in ev_type else ev_type.title()
            )
            event_req["event_type"] = canonical
            break

    updated["event_requirements"] = event_req
    return updated
