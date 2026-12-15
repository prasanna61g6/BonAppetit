
import logging
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

import models  # noqa: F401 - ensures all SQLAlchemy models are registered
from agent import (
    BonApetiteAgent,
    delete_agent_session,
    get_agent_session,
    list_agent_sessions,
)
from database import SessionLocal, engine, ensure_schema_extensions
from schemas.agent import (
    AgentApprovalRequest,
    AgentChatRequest,
    AgentChatResponse,
    ConversationDetail,
    ConversationSummary,
)
from schemas.customer import CustomerCreate, CustomerResponse, CustomerUpdate
from schemas.dish import DishCreate, DishResponse, DishUpdate
from schemas.enquiry import EnquiryCreate, EnquiryResponse, EnquiryUpdate
from schemas.event import EventCreate, EventResponse, EventUpdate
from schemas.menu_package import (
    MenuPackageCreate,
    MenuPackageResponse,
    MenuPackageUpdate,
)
from schemas.quotation import QuotationCreate, QuotationResponse, QuotationUpdate
from schemas.serving_rule import (
    ServingRuleCreate,
    ServingRuleResponse,
    ServingRuleUpdate,
)
from services import (
    business_service,
    cost_service,
    crud_service,
    kitchen_service,
    quantity_service,
    quotation_service,
)
from services.dish_recommendation_service import recommend_dishes
from services.recommendation_service import recommend_menu
from auth_routes import require_role, router as auth_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_schema_extensions(engine)
    yield


app = FastAPI(title="Bon Apetite API", lifespan=lifespan)
app.include_router(auth_router)

_agent_singleton = BonApetiteAgent()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Health & System
# ---------------------------------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to Bon Apetite!",
        "tagline": "For the Hands That Create, and the Hearts They Serve.",
        "status": "Backend is running",
    }


@app.get("/health")
def health_check():
    return {"status": "health"}


@app.get("/db-test")
def test_database():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"message": "PostgreSQL connected successfully!"}
    except Exception:
        logging.getLogger(__name__).exception("Database connection test failed")
        return {
            "error": "Database connection failed. Check the DB settings in backend/.env."
        }


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

@app.post(
    "/customers",
    response_model=CustomerResponse,
    summary="Create Customer",
    dependencies=[Depends(require_role("owner"))],
)
def create_customer(
    customer_data: CustomerCreate,
    db: Session = Depends(get_db),
):
    return crud_service.create_customer(db, customer_data)


@app.get(
    "/customers",
    response_model=list[CustomerResponse],
    summary="Get Customers",
    dependencies=[Depends(require_role("owner"))],
)
def get_customers(
    q: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if q:
        return crud_service.search_customers(db, q)

    return crud_service.list_customers(db)


@app.get(
    "/customers/{customer_id}",
    response_model=CustomerResponse,
    summary="Get Customer",
    dependencies=[Depends(require_role("owner"))],
)
def get_customer(
    customer_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.get_customer(db, customer_id)


@app.put(
    "/customers/{customer_id}",
    response_model=CustomerResponse,
    summary="Update Customer",
    dependencies=[Depends(require_role("owner"))],
)
def update_customer(
    customer_id: int,
    customer_data: CustomerUpdate,
    db: Session = Depends(get_db),
):
    return crud_service.update_customer(db, customer_id, customer_data)


# ---------------------------------------------------------------------------
# Dishes (Menu Studio)
# ---------------------------------------------------------------------------

@app.post(
    "/dishes",
    response_model=DishResponse,
    dependencies=[Depends(require_role("owner"))],
)
def create_dish(
    dish_data: DishCreate,
    db: Session = Depends(get_db),
):
    return crud_service.create_dish(db, dish_data)


@app.get("/dishes", response_model=list[DishResponse])
def get_dishes(
    available_only: bool = False,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if q:
        return crud_service.search_dishes(
            db,
            q,
            available_only=available_only,
        )

    return crud_service.get_dishes(
        db,
        available_only=available_only,
    )


@app.get("/dishes/{dish_id}", response_model=DishResponse)
def get_dish(
    dish_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.get_dish(db, dish_id)


@app.put(
    "/dishes/{dish_id}",
    response_model=DishResponse,
    dependencies=[Depends(require_role("owner"))],
)
def update_dish(
    dish_id: int,
    dish_data: DishUpdate,
    db: Session = Depends(get_db),
):
    return crud_service.update_dish(db, dish_id, dish_data)


@app.delete(
    "/dishes/{dish_id}",
    dependencies=[Depends(require_role("owner"))],
)
def delete_dish(
    dish_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.delete_dish(db, dish_id)


# ---------------------------------------------------------------------------
# Menu Packages
# ---------------------------------------------------------------------------

@app.post("/menu-packages", response_model=MenuPackageResponse)
def create_menu_package(
    package_data: MenuPackageCreate,
    db: Session = Depends(get_db),
):
    return crud_service.create_menu_package(db, package_data)


@app.get("/menu-packages", response_model=list[MenuPackageResponse])
def get_menu_packages(
    active_only: bool = False,
    db: Session = Depends(get_db),
):
    return crud_service.get_menu_packages(
        db,
        active_only=active_only,
    )


@app.get("/menu-packages/{package_id}", response_model=MenuPackageResponse)
def get_menu_package(
    package_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.get_menu_package(db, package_id)


@app.put("/menu-packages/{package_id}", response_model=MenuPackageResponse)
def update_menu_package(
    package_id: int,
    package_data: MenuPackageUpdate,
    db: Session = Depends(get_db),
):
    return crud_service.update_menu_package(db, package_id, package_data)


@app.delete("/menu-packages/{package_id}")
def delete_menu_package(
    package_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.delete_menu_package(db, package_id)


# ---------------------------------------------------------------------------
# Enquiries
# ---------------------------------------------------------------------------

@app.post("/enquiries", response_model=EnquiryResponse)
def create_enquiry(
    enquiry_data: EnquiryCreate,
    db: Session = Depends(get_db),
):
    return crud_service.create_enquiry(db, enquiry_data)


@app.put("/enquiries/{enquiry_id}", response_model=EnquiryResponse)
def update_enquiry(
    enquiry_id: int,
    enquiry_data: EnquiryUpdate,
    db: Session = Depends(get_db),
):
    return crud_service.update_enquiry(db, enquiry_id, enquiry_data)


@app.get("/enquiries/{enquiry_id}", response_model=EnquiryResponse)
def get_enquiry(
    enquiry_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.get_enquiry(db, enquiry_id)


@app.get("/enquiries", response_model=list[EnquiryResponse])
def get_enquiries(
    status: Optional[str] = None,
    customer_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    return crud_service.list_enquiries(
        db,
        status=status,
        customer_id=customer_id,
    )


class ConvertEnquiryRequest(BaseModel):
    event_name: Optional[str] = None
    status: str = "draft"
    menu_package_id: Optional[int] = None
    custom_dish_ids: Optional[list[int]] = None


@app.post("/enquiries/{enquiry_id}/convert", response_model=EventResponse)
def convert_enquiry(
    enquiry_id: int,
    body: Optional[ConvertEnquiryRequest] = None,
    db: Session = Depends(get_db),
):
    req = body or ConvertEnquiryRequest()

    return crud_service.convert_enquiry_to_event(
        db=db,
        enquiry_id=enquiry_id,
        event_name=req.event_name,
        status=req.status,
        menu_package_id=req.menu_package_id,
        custom_dish_ids=req.custom_dish_ids,
    )


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

@app.post("/events", response_model=EventResponse)
def create_event(
    event_data: EventCreate,
    db: Session = Depends(get_db),
):
    return crud_service.create_event(db, event_data)


@app.get("/events", response_model=list[EventResponse])
def get_events(
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return crud_service.list_events(db, status=status)


@app.get("/events/{event_id}", response_model=EventResponse)
def get_event(
    event_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.get_event(db, event_id)


@app.put("/events/{event_id}", response_model=EventResponse)
def update_event(
    event_id: int,
    event_data: EventUpdate,
    db: Session = Depends(get_db),
):
    return crud_service.update_event(db, event_id, event_data)


# ---------------------------------------------------------------------------
# Quotations & Revisions
# ---------------------------------------------------------------------------

@app.post("/quotations", response_model=QuotationResponse)
def create_quotation(
    quotation_data: QuotationCreate,
    db: Session = Depends(get_db),
):
    return quotation_service.create_quotation(db, quotation_data)


@app.get("/quotations", response_model=list[QuotationResponse])
def get_quotations(
    event_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return quotation_service.list_quotations(
        db,
        event_id=event_id,
        status=status,
    )


@app.get("/quotations/{quotation_id}")
def get_quotation_detail(
    quotation_id: int,
    db: Session = Depends(get_db),
):
    quotation = quotation_service.get_quotation(db, quotation_id)

    return quotation_service.serialize_quotation_detail(
        db,
        quotation,
    )


@app.put("/quotations/{quotation_id}")
def revise_quotation(
    quotation_id: int,
    updates: QuotationUpdate,
    db: Session = Depends(get_db),
):
    return quotation_service.revise_quotation(
        db,
        quotation_id,
        updates,
    )


@app.get("/events/{event_id}/quotations")
def get_event_quotation_versions(
    event_id: int,
    db: Session = Depends(get_db),
):
    versions = quotation_service.get_quotation_versions(
        db,
        event_id,
    )

    return [
        quotation_service.serialize_quotation_detail(db, quotation)
        for quotation in versions
    ]


class GenerateQuotationRequest(BaseModel):
    menu_package_id: Optional[int] = None
    dish_ids: Optional[list[int]] = None
    preparation_cost: Decimal = Decimal("0.00")
    labour_cost: Decimal = Decimal("0.00")
    transport_cost: Decimal = Decimal("0.00")
    additional_cost: Decimal = Decimal("0.00")
    discount_amount: Decimal = Decimal("0.00")
    discount_percent: Optional[Decimal] = None
    tax_rate_percent: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    valid_until: Optional[date] = None
    notes: Optional[str] = None
    save_draft: bool = True


@app.post("/events/{event_id}/quotations/generate")
def generate_event_quotation(
    event_id: int,
    req: GenerateQuotationRequest,
    db: Session = Depends(get_db),
):
    return quotation_service.generate_quotation_for_event(
        db=db,
        event_id=event_id,
        **req.model_dump(),
    )


class QuotationStatusUpdate(BaseModel):
    status: str


@app.post("/quotations/{quotation_id}/status")
def set_quotation_status(
    quotation_id: int,
    req: QuotationStatusUpdate,
    db: Session = Depends(get_db),
):
    return quotation_service.update_quotation_status(
        db,
        quotation_id,
        req.status,
    )


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------

@app.get("/recommendations")
def get_recommendations(
    guest_count: int,
    budget: float,
    food_preference: str,
    categories: Optional[list[str]] = Query(default=None),
    event_type: Optional[str] = None,
    cuisine: Optional[str] = None,
    dietary_restrictions: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return recommend_menu(
        db=db,
        guest_count=guest_count,
        budget=budget,
        food_preference=food_preference,
        categories=categories,
        event_type=event_type,
        cuisine=cuisine,
        dietary_restrictions=dietary_restrictions,
    )


@app.get("/dish-recommendations")
def get_dish_recommendations(
    category: Optional[str] = None,
    food_type: Optional[str] = None,
    cuisine: Optional[str] = None,
    max_price: Optional[float] = None,
    dietary_restrictions: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return recommend_dishes(
        db=db,
        category=category,
        food_type=food_type,
        cuisine=cuisine,
        max_price=max_price,
        dietary_restrictions=dietary_restrictions,
    )


# ---------------------------------------------------------------------------
# Serving Rules, Calculations & Kitchen Handover
# ---------------------------------------------------------------------------

@app.post("/serving-rules", response_model=ServingRuleResponse)
def create_serving_rule(
    rule_data: ServingRuleCreate,
    db: Session = Depends(get_db),
):
    return crud_service.create_serving_rule(db, rule_data)


@app.get("/serving-rules", response_model=list[ServingRuleResponse])
def get_serving_rules(
    active_only: bool = True,
    db: Session = Depends(get_db),
):
    return crud_service.list_serving_rules(
        db,
        active_only=active_only,
    )


@app.put("/serving-rules/{rule_id}", response_model=ServingRuleResponse)
def update_serving_rule(
    rule_id: int,
    rule_data: ServingRuleUpdate,
    db: Session = Depends(get_db),
):
    return crud_service.update_serving_rule(db, rule_id, rule_data)


@app.delete("/serving-rules/{rule_id}")
def delete_serving_rule(
    rule_id: int,
    db: Session = Depends(get_db),
):
    return crud_service.delete_serving_rule(db, rule_id)


class QuantityCalcRequest(BaseModel):
    guest_count: Optional[int] = Field(default=None, gt=0)
    event_id: Optional[int] = None
    menu_package_id: Optional[int] = None
    dish_ids: Optional[list[int]] = None
    dish_queries: Optional[list[str]] = None
    event_type: Optional[str] = None
    meal_type: Optional[str] = None


@app.post("/calculations/quantities")
def calculate_quantities_endpoint(
    req: QuantityCalcRequest,
    db: Session = Depends(get_db),
):
    return quantity_service.calculate_food_quantities(
        db=db,
        **req.model_dump(),
    )


class EventCostCalcRequest(BaseModel):
    guest_count: Optional[int] = Field(default=None, gt=0)
    event_id: Optional[int] = None
    menu_package_id: Optional[int] = None
    dish_ids: Optional[list[int]] = None
    preparation_cost: Decimal = Decimal("0.00")
    labour_cost: Decimal = Decimal("0.00")
    transport_cost: Decimal = Decimal("0.00")
    additional_cost: Decimal = Decimal("0.00")
    discount_amount: Decimal = Decimal("0.00")
    discount_percent: Optional[Decimal] = None
    tax_rate_percent: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None


@app.post("/calculations/event-cost")
def calculate_event_cost_endpoint(
    req: EventCostCalcRequest,
    db: Session = Depends(get_db),
):
    return cost_service.calculate_event_cost(
        db=db,
        **req.model_dump(),
    )


class KitchenHandoverRequest(BaseModel):
    save_record: bool = False
    final_confirm: bool = False
    notes: Optional[str] = None


@app.post("/events/{event_id}/kitchen-handover")
def generate_kitchen_handover_endpoint(
    event_id: int,
    req: Optional[KitchenHandoverRequest] = None,
    db: Session = Depends(get_db),
):
    payload = req or KitchenHandoverRequest()

    return kitchen_service.generate_kitchen_handover(
        db=db,
        event_id=event_id,
        **payload.model_dump(),
    )


# ---------------------------------------------------------------------------
# Business Insights
# ---------------------------------------------------------------------------

@app.get(
    "/business/summary",
    dependencies=[Depends(require_role("owner"))],
)
def get_business_summary(db: Session = Depends(get_db)):
    return business_service.get_business_summary(db)


@app.get(
    "/business/upcoming-events",
    dependencies=[Depends(require_role("owner"))],
)
def get_upcoming_events(
    days: int = 30,
    this_month: bool = False,
    db: Session = Depends(get_db),
):
    return business_service.get_upcoming_events(
        db,
        days=days,
        this_month=this_month,
    )


@app.get(
    "/business/pending-enquiries",
    dependencies=[Depends(require_role("owner"))],
)
def get_pending_enquiries(
    incomplete_only: bool = False,
    db: Session = Depends(get_db),
):
    return business_service.get_pending_enquiries(
        db,
        incomplete_only=incomplete_only,
    )


# ---------------------------------------------------------------------------
# Bon Apetite Agent API
# ---------------------------------------------------------------------------

@app.post("/agent/chat", response_model=AgentChatResponse)
def agent_chat(
    request: AgentChatRequest,
    db: Session = Depends(get_db),
):
    return _agent_singleton.chat(
        db=db,
        message=request.message,
        conversation_id=request.conversation_id,
    )


@app.post("/agent/approve", response_model=AgentChatResponse)
def agent_approve(
    request: AgentApprovalRequest,
    db: Session = Depends(get_db),
):
    return _agent_singleton.handle_approval(
        db=db,
        conversation_id=request.conversation_id,
        approval_id=request.approval_id,
        approved=request.approved,
        notes=request.notes,
    )


@app.get(
    "/agent/conversations",
    response_model=list[ConversationSummary],
)
def agent_list_conversations(db: Session = Depends(get_db)):
    return list_agent_sessions(db)


@app.get(
    "/agent/conversations/{conversation_id}",
    response_model=ConversationDetail,
)
def agent_get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
):
    return get_agent_session(db, conversation_id)


@app.delete("/agent/conversations/{conversation_id}")
def agent_delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
):
    return delete_agent_session(db, conversation_id)
