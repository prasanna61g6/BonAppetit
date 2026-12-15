import json
import os
from datetime import date, timedelta
from decimal import Decimal
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_BOOTSTRAP_DB = Path(tempfile.gettempdir()) / "bon_apetite_pytest_bootstrap.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_BOOTSTRAP_DB.as_posix()}"

import models  # noqa: F401
from agent.orchestrator import BonApetiteAgent
from database import Base
from main import app, get_db
from models.customer import Customer
from models.dish import Dish
from models.enquiry import Enquiry
from models.event import Event
from models.menu_package import MenuPackage
from models.quotation import Quotation
from models.serving_rule import ServingRule
from schemas.dish import DishCreate
from schemas.quotation import QuotationUpdate
from services import (
    business_service,
    cost_service,
    crud_service,
    dish_recommendation_service,
    kitchen_service,
    quantity_service,
    quotation_service,
    recommendation_service,
)


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test_bon_apetite.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    # Seed isolated test catalog (only in temporary SQLite test DB)
    veg_starter = Dish(
        name="Paneer Tikka",
        category="Starter",
        cuisine="North Indian",
        food_type="Vegetarian",
        serving_size="150 grams",
        price_per_serving=Decimal("180.00"),
        description="Char-grilled cottage cheese skewers",
        image_url="https://example.com/paneer-tikka.jpg",
        is_available=True,
    )
    veg_main = Dish(
        name="Paneer Butter Masala",
        category="Main Course",
        cuisine="North Indian",
        food_type="Vegetarian",
        serving_size="200 grams",
        price_per_serving=Decimal("200.00"),
        description="Rich tomato-cashew paneer gravy",
        image_url="https://example.com/pbm.jpg",
        is_available=True,
    )
    nonveg_biryani = Dish(
        name="Chicken Biryani",
        category="Rice",
        cuisine="Hyderabadi",
        food_type="Non-Vegetarian",
        serving_size="300 grams",
        price_per_serving=Decimal("250.00"),
        description="Aromatic basmati biryani with spiced chicken",
        image_url="https://example.com/biryani.jpg",
        is_available=True,
    )
    veg_dessert = Dish(
        name="Gulab Jamun",
        category="Dessert",
        cuisine="Indian",
        food_type="Vegetarian",
        serving_size="2 pieces",
        price_per_serving=Decimal("80.00"),
        description="Warm cardamom milk dumplings",
        image_url="https://example.com/gulab-jamun.jpg",
        is_available=True,
    )
    db.add_all([veg_starter, veg_main, nonveg_biryani, veg_dessert])
    db.commit()

    veg_pkg = MenuPackage(
        name="Classic Veg Feast",
        description="Complete pure vegetarian catering menu",
        price_per_person=Decimal("320.00"),
        is_active=True,
        dishes=[veg_starter, veg_main, veg_dessert],
    )
    nonveg_pkg = MenuPackage(
        name="Royal Non-Veg Biryani",
        description="Pure non-vegetarian specialty",
        price_per_person=Decimal("380.00"),
        is_active=True,
        dishes=[nonveg_biryani],
    )
    mixed_pkg = MenuPackage(
        name="Grand Mixed Celebration",
        description="Veg & Non-Veg combined menu",
        price_per_person=Decimal("450.00"),
        is_active=True,
        dishes=[veg_starter, nonveg_biryani, veg_dessert],
    )
    db.add_all([veg_pkg, nonveg_pkg, mixed_pkg])
    db.commit()

    customer = Customer(name="Ananya Sharma", phone="9988776655", email="ananya@example.com")
    db.add(customer)
    db.commit()

    tomorrow = date.today() + timedelta(days=1)
    enquiry = Enquiry(
        customer_id=customer.id,
        event_type="Wedding",
        event_date=tomorrow,
        event_location="Bengaluru Palace",
        guest_count=300,
        budget=Decimal("150000.00"),
        food_preference="Vegetarian",
        status="new",
    )
    db.add(enquiry)
    db.commit()

    event = Event(
        enquiry_id=enquiry.id,
        event_name="Sharma Wedding Reception",
        event_type="Wedding",
        event_date=tomorrow,
        event_location="Bengaluru Palace",
        guest_count=300,
        budget=Decimal("150000.00"),
        status="confirmed",
        menu_package_id=veg_pkg.id,
        food_preference="Vegetarian",
        dietary_restrictions="No peanuts",
        menu_confirmed=True,
        quantities_confirmed=True,
    )
    db.add(event)
    db.commit()

    biryani_rule = ServingRule(
        dish_id=nonveg_biryani.id,
        category="Rice",
        quantity_per_guest=Decimal("300"),
        unit="grams",
        display_unit="kg",
        conversion_factor=Decimal("1000"),
        notes="Standard 300g biryani portion per guest",
    )
    db.add(biryani_rule)
    db.commit()

    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---- Tests 1-5: Dish & Menu Filtering / Recommendations ----

def test_1_vegetarian_dish_retrieval(db_session):
    dishes = dish_recommendation_service.recommend_dishes(db_session, food_type="Vegetarian")
    assert len(dishes) == 3
    assert all(d["food_type"] == "Vegetarian" for d in dishes)


def test_2_vegetarian_starter_recommendation(db_session):
    starters = dish_recommendation_service.recommend_dishes(
        db_session, category="Starter", food_type="Vegetarian", event_type="Wedding"
    )
    assert len(starters) == 1
    assert starters[0]["dish_name"] == "Paneer Tikka"
    assert starters[0]["image_url"] == "https://example.com/paneer-tikka.jpg"


def test_3_non_vegetarian_menu_recommendation(db_session):
    res = recommendation_service.recommend_menu_with_fallback(
        db_session, guest_count=100, food_preference="non-vegetarian", budget=50000
    )
    assert len(res["packages"]) == 1
    assert res["packages"][0]["package_name"] == "Royal Non-Veg Biryani"


def test_4_mixed_menu_recommendation(db_session):
    res = recommendation_service.recommend_menu_with_fallback(
        db_session, guest_count=100, food_preference="mixed", budget=60000
    )
    assert len(res["packages"]) == 1
    assert res["packages"][0]["package_name"] == "Grand Mixed Celebration"


def test_5_category_filtering_desserts_only(db_session):
    desserts = dish_recommendation_service.recommend_dishes(db_session, categories=["Desserts"])
    assert len(desserts) == 1
    assert desserts[0]["dish_name"] == "Gulab Jamun"
    assert desserts[0]["category"] == "Dessert"


# ---- Test 6: Dish Creation ----

def test_6_create_dish_validation_and_persistence(client):
    resp = client.post(
        "/dishes",
        json={
            "name": "Chocolate Brownie",
            "category": "Dessert",
            "food_type": "Vegetarian",
            "cuisine": "Continental",
            "serving_size": "1 piece",
            "price_per_serving": 120.0,
            "description": "Warm walnut chocolate brownie",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Chocolate Brownie"
    assert data["is_available"] is True


# ---- Test 7: Food Quantity Estimation ----

def test_7_food_quantity_calculation(db_session):
    res = quantity_service.calculate_food_quantities(
        db_session, guest_count=200, dish_queries=["biryani"]
    )
    assert res["status"] == "ok"
    assert res["is_confirmed"] is False
    assert len(res["items"]) == 1
    item = res["items"][0]
    assert item["dish_name"] == "Chicken Biryani"
    # 300g * 200 = 60,000g = 60.0 kg
    assert item["estimated_quantity"] == 60.0
    assert item["display_unit"] == "kg"


def test_quantity_missing_rule_never_invents(db_session):
    mystery = Dish(
        name="Chef Mystery Platter",
        category="Special",
        food_type="Vegetarian",
        serving_size=None,
        price_per_serving=Decimal("150.00"),
        is_available=True,
    )
    db_session.add(mystery)
    db_session.commit()
    res = quantity_service.calculate_food_quantities(
        db_session, guest_count=50, dish_ids=[mystery.id]
    )
    assert res["status"] == "missing_serving_rule"
    assert len(res["items"]) == 0
    assert len(res["missing_rules"]) == 1


# ---- Test 8 & 9: Cost Estimation & Quotation Generation ----

def test_8_and_9_cost_and_quotation_generation(db_session):
    event = db_session.query(Event).first()
    cost = cost_service.calculate_event_cost(
        db_session,
        event_id=event.id,
        labour_cost=Decimal("5000.00"),
        transport_cost=Decimal("2500.00"),
        discount_amount=Decimal("1500.00"),
        tax_rate_percent=Decimal("5"),
    )
    # 320 * 300 = 96,000 food; + 7,500 = 103,500 subtotal; - 1,500 = 102,000 taxable; + 5% (5,100) = 107,100
    assert cost["food_cost"] == 96000.0
    assert cost["tax_amount"] == 5100.0
    assert cost["total_amount"] == 107100.0

    quote = quotation_service.generate_quotation_for_event(
        db_session,
        event_id=event.id,
        labour_cost=Decimal("5000.00"),
        transport_cost=Decimal("2500.00"),
        discount_amount=Decimal("1500.00"),
        tax_rate_percent=Decimal("5"),
    )
    assert quote["version"] == 1
    assert quote["status"] == "draft"
    assert quote["total_amount"] == 107100.0


# ---- Test 10: Upcoming Events ----

def test_10_upcoming_events(db_session):
    events = business_service.get_upcoming_events(db_session, days=7)
    assert len(events) == 1
    assert events[0]["event_name"] == "Sharma Wedding Reception"


# ---- Test 11: Kitchen Handover ----

def test_11_kitchen_handover_confirmed_event(db_session):
    event = db_session.query(Event).first()
    handover = kitchen_service.generate_kitchen_handover(
        db_session, event_id=event.id, save_record=True, final_confirm=True
    )
    assert handover["handover_status"] == "confirmed"
    assert handover["guest_count"] == 300
    assert handover["food_classification"] == "Vegetarian"
    assert handover["dietary_restrictions"] == "No peanuts"
    assert len(handover["confirmed_menu"]) == 3
    assert len(handover["dish_quantities"]) == 3


# ---- Test 12: Multi-Turn Conversation Context ----

def test_12_conversation_context_retention(db_session):
    agent = BonApetiteAgent()  # deterministic fallback mode without API key
    r1 = agent.chat(db_session, "I have a birthday party.")
    cid = r1["conversation_id"]
    assert r1["state"]["event_requirements"]["event_type"] == "Birthday Party"

    r2 = agent.chat(db_session, "For 100 guests.", conversation_id=cid)
    assert r2["state"]["guest_count"] == 100

    r3 = agent.chat(db_session, "Vegetarian.", conversation_id=cid)
    assert r3["state"]["guest_count"] == 100
    assert r3["state"]["food_preference"] == "vegetarian"
    assert "budget" in r3["reply"].lower()


# ---- Test 13: Quotation Revision History ----

def test_13_quotation_revision_preserves_history(db_session):
    event = db_session.query(Event).first()
    v1 = quotation_service.generate_quotation_for_event(db_session, event_id=event.id)
    v2 = quotation_service.revise_quotation(
        db_session,
        v1["quotation_id"],
        QuotationUpdate(labour_cost=Decimal("4000.00"), notes="Revised labour charge"),
    )
    assert v2["version"] == 2
    assert v2["status"] == "draft"
    versions = quotation_service.get_quotation_versions(db_session, event.id)
    assert len(versions) == 2
    assert [v.version for v in versions] == [2, 1]
    assert versions[1].status == "superseded"


# ---- LangGraph Tool-Calling + Human Approval Checkpoint End-to-End ----

class _FakeToolCallingLLM:
    """Deterministic fake chat model implementing bind_tools/invoke for LangGraph testing."""

    def __init__(self, tool_name: str, tool_args: dict, final_text: str):
        self.tool_name = tool_name
        self.tool_args = tool_args
        self.final_text = final_text
        self._tools = []

    def bind_tools(self, tools):
        self._tools = tools
        return self

    def invoke(self, messages):
        if any(isinstance(m, ToolMessage) for m in messages):
            return AIMessage(content=self.final_text)
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": self.tool_name,
                    "args": self.tool_args,
                    "id": "call_test_1",
                    "type": "tool_call",
                }
            ],
        )


def test_langgraph_tool_call_and_approval_gate(db_session):
    dish = crud_service.create_dish(
        db_session,
        DishCreate(
            name="Temporary Test Tart",
            category="Dessert",
            food_type="Vegetarian",
            price_per_serving=Decimal("95.00"),
        ),
    )

    fake_llm = _FakeToolCallingLLM(
        tool_name="delete_dish",
        tool_args={"dish_id": dish.id},
        final_text="Please confirm whether you want to delete Temporary Test Tart.",
    )
    agent = BonApetiteAgent(llm_override=fake_llm)
    res = agent.chat(db_session, f"Delete dish {dish.id}")

    # Dish must NOT be deleted before human approval
    assert db_session.query(Dish).filter(Dish.id == dish.id).first() is not None
    assert res["pending_approval"] is not None
    assert res["pending_approval"]["action_type"] == "delete_dish"
    assert "delete_dish" in res["tools_used"]

    # Approve via handle_approval
    approved_res = agent.handle_approval(
        db_session,
        conversation_id=res["conversation_id"],
        approval_id=res["pending_approval"]["approval_id"],
        approved=True,
    )
    assert approved_res["state"]["approval_status"] == "approved"
    assert db_session.query(Dish).filter(Dish.id == dish.id).first() is None


def test_fastapi_agent_endpoints(client):
    res = client.post("/agent/chat", json={"message": "Show me all available vegetarian dishes."})
    assert res.status_code == 200
    body = res.json()
    assert body["conversation_id"]
    assert "recommend_dishes" in body["tools_used"]
    assert len(body["structured_blocks"]) == 1
    assert body["structured_blocks"][0]["type"] == "dish_recommendations"
    assert len(body["structured_blocks"][0]["data"]) == 3

    convs = client.get("/agent/conversations")
    assert convs.status_code == 200
    assert any(c["conversation_id"] == body["conversation_id"] for c in convs.json())
