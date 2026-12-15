import json
import uuid
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from typing import Any, Optional

from fastapi import HTTPException
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from schemas.customer import CustomerCreate, CustomerUpdate
from schemas.dish import DishCreate, DishUpdate
from schemas.enquiry import EnquiryCreate, EnquiryUpdate
from schemas.event import EventCreate, EventUpdate
from schemas.menu_package import MenuPackageCreate, MenuPackageUpdate
from schemas.quotation import QuotationUpdate
from schemas.serving_rule import ServingRuleCreate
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


@dataclass
class TurnToolContext:
    structured_blocks: list[dict[str, Any]] = field(default_factory=list)
    pending_approval: Optional[dict[str, Any]] = None
    tools_used: list[str] = field(default_factory=list)
    state_updates: dict[str, Any] = field(default_factory=dict)

    def record_tool(self, name: str) -> None:
        if name not in self.tools_used:
            self.tools_used.append(name)

    def add_block(self, block_type: str, title: str, data: Any) -> None:
        self.structured_blocks.append({"type": block_type, "title": title, "data": data})

    def request_approval(self, action_type: str, summary: str, payload: dict[str, Any]) -> dict[str, Any]:
        approval = {
            "approval_id": str(uuid.uuid4())[:8],
            "action_type": action_type,
            "summary": summary,
            "payload": payload,
        }
        self.pending_approval = approval
        return {
            "status": "approval_required",
            "approval_id": approval["approval_id"],
            "action_type": action_type,
            "summary": summary,
            "message": "Authorization required. Present this confirmation to the user and wait for approval.",
        }


def _to_json(data: Any) -> str:
    return json.dumps(data, default=str)


def _err(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        detail = exc.detail
        if isinstance(detail, dict):
            return _to_json({"error": detail.get("message", str(detail)), "details": detail})
        return _to_json({"error": str(detail), "status_code": exc.status_code})
    return _to_json({"error": str(exc)})


def _serialize_customer(c) -> dict[str, Any]:
    return {"id": c.id, "name": c.name, "phone": c.phone, "email": c.email}


def _serialize_enquiry(e) -> dict[str, Any]:
    return {
        "id": e.id,
        "customer_id": e.customer_id,
        "event_type": e.event_type,
        "event_date": str(e.event_date),
        "event_time": str(e.event_time) if e.event_time else None,
        "event_location": e.event_location,
        "guest_count": e.guest_count,
        "budget": float(e.budget) if e.budget is not None else None,
        "cuisine_preference": e.cuisine_preference,
        "food_preference": e.food_preference,
        "dietary_restrictions": e.dietary_restrictions,
        "special_requirements": e.special_requirements,
        "status": e.status,
    }


def _serialize_dish(d) -> dict[str, Any]:
    return {
        "dish_id": d.id,
        "dish_name": d.name,
        "category": d.category,
        "cuisine": d.cuisine,
        "food_type": d.food_type,
        "dietary_info": d.dietary_info,
        "serving_size": d.serving_size,
        "price_per_serving": float(d.price_per_serving),
        "description": d.description,
        "image_url": d.image_url,
        "is_available": bool(d.is_available),
    }


def _serialize_package(p) -> dict[str, Any]:
    return {
        "package_id": p.id,
        "package_name": p.name,
        "description": p.description,
        "price_per_person": float(p.price_per_person),
        "is_active": bool(p.is_active),
        "dishes": [d.name for d in p.dishes],
        "dish_details": [_serialize_dish(d) for d in p.dishes],
    }


def _serialize_event(ev) -> dict[str, Any]:
    return {
        "event_id": ev.id,
        "enquiry_id": ev.enquiry_id,
        "event_name": ev.event_name,
        "event_type": ev.event_type,
        "event_date": str(ev.event_date),
        "event_time": str(ev.event_time) if ev.event_time else None,
        "event_location": ev.event_location,
        "guest_count": ev.guest_count,
        "budget": float(ev.budget) if ev.budget is not None else None,
        "status": ev.status,
        "menu_package_id": ev.menu_package_id,
        "food_preference": ev.food_preference,
        "dietary_restrictions": ev.dietary_restrictions,
        "menu_confirmed": bool(ev.menu_confirmed),
        "quantities_confirmed": bool(ev.quantities_confirmed),
        "special_requirements": ev.special_requirements,
        "custom_dishes": [_serialize_dish(d) for d in getattr(ev, "custom_dishes", [])],
    }


def execute_approved_action(db: Session, approval: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Execute a previously staged approval payload once the user confirms."""
    action_type = approval["action_type"]
    payload = approval.get("payload", {})
    blocks: list[dict[str, Any]] = []

    if action_type == "delete_dish":
        res = crud_service.delete_dish(db, int(payload["dish_id"]))
        return res["message"], blocks

    if action_type == "delete_menu_package":
        res = crud_service.delete_menu_package(db, int(payload["package_id"]))
        return res["message"], blocks

    if action_type == "finalize_quotation":
        status = payload.get("target_status", "approved")
        detail = quotation_service.update_quotation_status(db, int(payload["quotation_id"]), status)
        blocks.append({"type": "quotation_preview", "title": f"Quotation v{detail['version']} ({status})", "data": detail})
        return f"Quotation #{detail['quotation_id']} (v{detail['version']}) is now '{status}'.", blocks

    if action_type == "confirm_event":
        ev = crud_service.update_event(
            db,
            int(payload["event_id"]),
            EventUpdate(
                status="confirmed",
                menu_confirmed=payload.get("menu_confirmed", True),
                quantities_confirmed=payload.get("quantities_confirmed"),
            ),
        )
        serialized = _serialize_event(ev)
        blocks.append({"type": "event_summary", "title": f"Confirmed Event: {ev.event_name}", "data": serialized})
        return f"Event #{ev.id} ({ev.event_name}) has been confirmed.", blocks

    if action_type == "finalize_kitchen_handover":
        handover = kitchen_service.generate_kitchen_handover(
            db=db,
            event_id=int(payload["event_id"]),
            save_record=True,
            final_confirm=True,
            notes=payload.get("notes"),
        )
        blocks.append({"type": "kitchen_handover", "title": f"Confirmed Kitchen Handover: {handover['event_name']}", "data": handover})
        return f"Confirmed kitchen handover generated for Event #{payload['event_id']} ({handover['event_name']}).", blocks

    raise HTTPException(status_code=400, detail=f"Unknown approval action_type '{action_type}'.")


def build_tools(db: Session, ctx: TurnToolContext) -> list:
    """Build LangChain structured tools bound to the active request DB session and turn collector."""

    # ---- Customer Tools ----

    class CreateCustomerInput(BaseModel):
        name: str = Field(description="Full name of the customer")
        phone: str = Field(description="Contact phone number")
        email: Optional[str] = Field(default=None, description="Email address if provided")

    @tool("create_customer", args_schema=CreateCustomerInput)
    def create_customer_tool(name: str, phone: str, email: Optional[str] = None) -> str:
        """Create a new customer record in PostgreSQL."""
        ctx.record_tool("create_customer")
        try:
            c = crud_service.create_customer(db, CustomerCreate(name=name, phone=phone, email=email))
            data = _serialize_customer(c)
            ctx.state_updates["customer_info"] = data
            return _to_json({"status": "created", "customer": data})
        except Exception as exc:
            return _err(exc)

    class GetCustomerInput(BaseModel):
        customer_id: int = Field(description="ID of the customer")

    @tool("get_customer", args_schema=GetCustomerInput)
    def get_customer_tool(customer_id: int) -> str:
        """Retrieve a customer by ID."""
        ctx.record_tool("get_customer")
        try:
            c = crud_service.get_customer(db, customer_id)
            data = _serialize_customer(c)
            ctx.state_updates["customer_info"] = data
            return _to_json(data)
        except Exception as exc:
            return _err(exc)

    class SearchCustomersInput(BaseModel):
        query: str = Field(description="Search text matching customer name, phone, or email")

    @tool("search_customers", args_schema=SearchCustomersInput)
    def search_customers_tool(query: str) -> str:
        """Search existing customers by name, phone, or email."""
        ctx.record_tool("search_customers")
        try:
            customers = crud_service.search_customers(db, query)
            return _to_json([_serialize_customer(c) for c in customers])
        except Exception as exc:
            return _err(exc)

    class UpdateCustomerInput(BaseModel):
        customer_id: int
        name: Optional[str] = None
        phone: Optional[str] = None
        email: Optional[str] = None

    @tool("update_customer", args_schema=UpdateCustomerInput)
    def update_customer_tool(customer_id: int, name: Optional[str] = None, phone: Optional[str] = None, email: Optional[str] = None) -> str:
        """Update an existing customer's details."""
        ctx.record_tool("update_customer")
        try:
            c = crud_service.update_customer(db, customer_id, CustomerUpdate(name=name, phone=phone, email=email))
            data = _serialize_customer(c)
            ctx.state_updates["customer_info"] = data
            return _to_json({"status": "updated", "customer": data})
        except Exception as exc:
            return _err(exc)

    # ---- Enquiry Tools ----

    class CreateEnquiryInput(BaseModel):
        customer_id: int
        event_type: str
        event_date: str = Field(description="Event date in YYYY-MM-DD format")
        event_location: str
        guest_count: int = Field(gt=0)
        event_time: Optional[str] = Field(default=None, description="Optional time in HH:MM format")
        budget: Optional[float] = Field(default=None, gt=0)
        cuisine_preference: Optional[str] = None
        food_preference: Optional[str] = None
        dietary_restrictions: Optional[str] = None
        special_requirements: Optional[str] = None

    @tool("create_enquiry", args_schema=CreateEnquiryInput)
    def create_enquiry_tool(
        customer_id: int,
        event_type: str,
        event_date: str,
        event_location: str,
        guest_count: int,
        event_time: Optional[str] = None,
        budget: Optional[float] = None,
        cuisine_preference: Optional[str] = None,
        food_preference: Optional[str] = None,
        dietary_restrictions: Optional[str] = None,
        special_requirements: Optional[str] = None,
    ) -> str:
        """Create a new customer catering enquiry."""
        ctx.record_tool("create_enquiry")
        try:
            parsed_date = date.fromisoformat(event_date)
            parsed_time = time.fromisoformat(event_time) if event_time else None
            enq = crud_service.create_enquiry(
                db,
                EnquiryCreate(
                    customer_id=customer_id,
                    event_type=event_type,
                    event_date=parsed_date,
                    event_time=parsed_time,
                    event_location=event_location,
                    guest_count=guest_count,
                    budget=Decimal(str(budget)) if budget is not None else None,
                    cuisine_preference=cuisine_preference,
                    food_preference=food_preference,
                    dietary_restrictions=dietary_restrictions,
                    special_requirements=special_requirements,
                ),
            )
            data = _serialize_enquiry(enq)
            ctx.state_updates["enquiry_info"] = data
            return _to_json({"status": "created", "enquiry": data})
        except Exception as exc:
            return _err(exc)

    class GetEnquiryInput(BaseModel):
        enquiry_id: int

    @tool("get_enquiry", args_schema=GetEnquiryInput)
    def get_enquiry_tool(enquiry_id: int) -> str:
        """Retrieve a specific enquiry by ID."""
        ctx.record_tool("get_enquiry")
        try:
            enq = crud_service.get_enquiry(db, enquiry_id)
            data = _serialize_enquiry(enq)
            ctx.state_updates["enquiry_info"] = data
            return _to_json(data)
        except Exception as exc:
            return _err(exc)

    class ListEnquiriesInput(BaseModel):
        status: Optional[str] = None
        customer_id: Optional[int] = None

    @tool("list_enquiries", args_schema=ListEnquiriesInput)
    def list_enquiries_tool(status: Optional[str] = None, customer_id: Optional[int] = None) -> str:
        """List customer enquiries, optionally filtered by status or customer_id."""
        ctx.record_tool("list_enquiries")
        try:
            items = [_serialize_enquiry(e) for e in crud_service.list_enquiries(db, status=status, customer_id=customer_id)]
            return _to_json(items)
        except Exception as exc:
            return _err(exc)

    class UpdateEnquiryInput(BaseModel):
        enquiry_id: int
        event_type: Optional[str] = None
        event_date: Optional[str] = None
        event_location: Optional[str] = None
        guest_count: Optional[int] = None
        budget: Optional[float] = None
        cuisine_preference: Optional[str] = None
        food_preference: Optional[str] = None
        dietary_restrictions: Optional[str] = None
        special_requirements: Optional[str] = None
        status: Optional[str] = None

    @tool("update_enquiry", args_schema=UpdateEnquiryInput)
    def update_enquiry_tool(**kwargs) -> str:
        """Update an existing enquiry's fields."""
        ctx.record_tool("update_enquiry")
        try:
            enquiry_id = kwargs.pop("enquiry_id")
            if kwargs.get("event_date"):
                kwargs["event_date"] = date.fromisoformat(kwargs["event_date"])
            if kwargs.get("budget") is not None:
                kwargs["budget"] = Decimal(str(kwargs["budget"]))
            enq = crud_service.update_enquiry(db, enquiry_id, EnquiryUpdate(**kwargs))
            data = _serialize_enquiry(enq)
            ctx.state_updates["enquiry_info"] = data
            return _to_json({"status": "updated", "enquiry": data})
        except Exception as exc:
            return _err(exc)

    class ConvertEnquiryInput(BaseModel):
        enquiry_id: int
        event_name: Optional[str] = None
        menu_package_id: Optional[int] = None
        custom_dish_ids: Optional[list[int]] = None

    @tool("convert_enquiry_to_event", args_schema=ConvertEnquiryInput)
    def convert_enquiry_to_event_tool(
        enquiry_id: int,
        event_name: Optional[str] = None,
        menu_package_id: Optional[int] = None,
        custom_dish_ids: Optional[list[int]] = None,
    ) -> str:
        """Convert an enquiry into a draft event reusing customer and enquiry details."""
        ctx.record_tool("convert_enquiry_to_event")
        try:
            ev = crud_service.convert_enquiry_to_event(
                db=db,
                enquiry_id=enquiry_id,
                event_name=event_name,
                status="draft",
                menu_package_id=menu_package_id,
                custom_dish_ids=custom_dish_ids,
            )
            data = _serialize_event(ev)
            ctx.add_block("event_summary", f"Draft Event Created: {ev.event_name}", data)
            return _to_json({"status": "converted", "event": data})
        except Exception as exc:
            return _err(exc)

    # ---- Dish Tools ----

    class CreateDishInput(BaseModel):
        name: str
        category: str
        food_type: str = Field(description="Vegetarian or Non-Vegetarian")
        price_per_serving: float = Field(gt=0)
        cuisine: Optional[str] = None
        dietary_info: Optional[str] = None
        serving_size: Optional[str] = None
        description: Optional[str] = None
        image_url: Optional[str] = None

    @tool("create_dish", args_schema=CreateDishInput)
    def create_dish_tool(**kwargs) -> str:
        """Add a new dish to Menu Studio after validating required details."""
        ctx.record_tool("create_dish")
        try:
            kwargs["price_per_serving"] = Decimal(str(kwargs["price_per_serving"]))
            dish = crud_service.create_dish(db, DishCreate(**kwargs))
            data = _serialize_dish(dish)
            ctx.add_block("dish_recommendations", f"Added Dish: {dish.name}", [data])
            return _to_json({"status": "created", "dish": data})
        except Exception as exc:
            return _err(exc)

    class GetDishesInput(BaseModel):
        available_only: bool = True

    @tool("get_dishes", args_schema=GetDishesInput)
    def get_dishes_tool(available_only: bool = True) -> str:
        """Retrieve dishes from Menu Studio."""
        ctx.record_tool("get_dishes")
        try:
            dishes = [_serialize_dish(d) for d in crud_service.get_dishes(db, available_only=available_only)]
            if dishes:
                ctx.add_block("dish_recommendations", "Menu Studio Dishes", dishes)
            return _to_json(dishes)
        except Exception as exc:
            return _err(exc)

    class GetDishDetailsInput(BaseModel):
        dish_id: int

    @tool("get_dish_details", args_schema=GetDishDetailsInput)
    def get_dish_details_tool(dish_id: int) -> str:
        """Get full details for a dish by ID."""
        ctx.record_tool("get_dish_details")
        try:
            dish = crud_service.get_dish(db, dish_id)
            data = _serialize_dish(dish)
            ctx.add_block("dish_recommendations", dish.name, [data])
            return _to_json(data)
        except Exception as exc:
            return _err(exc)

    class SearchDishesInput(BaseModel):
        query: str
        available_only: bool = True

    @tool("search_dishes", args_schema=SearchDishesInput)
    def search_dishes_tool(query: str, available_only: bool = True) -> str:
        """Search dishes by name, category, cuisine, or description."""
        ctx.record_tool("search_dishes")
        try:
            dishes = [_serialize_dish(d) for d in crud_service.search_dishes(db, query, available_only=available_only)]
            if dishes:
                ctx.add_block("dish_recommendations", f"Search Results: {query}", dishes)
            return _to_json(dishes)
        except Exception as exc:
            return _err(exc)

    class FilterDishesInput(BaseModel):
        category: Optional[str] = None
        categories: Optional[list[str]] = None
        food_type: Optional[str] = None
        cuisine: Optional[str] = None
        max_price: Optional[float] = None
        dietary_restrictions: Optional[str] = None

    @tool("filter_dishes", args_schema=FilterDishesInput)
    def filter_dishes_tool(
        category: Optional[str] = None,
        categories: Optional[list[str]] = None,
        food_type: Optional[str] = None,
        cuisine: Optional[str] = None,
        max_price: Optional[float] = None,
        dietary_restrictions: Optional[str] = None,
    ) -> str:
        """Filter available dishes by category, food_type, cuisine, max_price, or dietary restrictions."""
        ctx.record_tool("filter_dishes")
        try:
            dishes = dish_recommendation_service.recommend_dishes(
                db=db,
                category=category,
                categories=categories,
                food_type=food_type,
                cuisine=cuisine,
                max_price=max_price,
                dietary_restrictions=dietary_restrictions,
            )
            if dishes:
                ctx.add_block("dish_recommendations", "Filtered Dishes", dishes)
            return _to_json(dishes)
        except Exception as exc:
            return _err(exc)

    class UpdateDishInput(BaseModel):
        dish_id: int
        name: Optional[str] = None
        category: Optional[str] = None
        cuisine: Optional[str] = None
        food_type: Optional[str] = None
        dietary_info: Optional[str] = None
        serving_size: Optional[str] = None
        price_per_serving: Optional[float] = None
        description: Optional[str] = None
        image_url: Optional[str] = None
        is_available: Optional[bool] = None

    @tool("update_dish", args_schema=UpdateDishInput)
    def update_dish_tool(**kwargs) -> str:
        """Update an existing dish's details."""
        ctx.record_tool("update_dish")
        try:
            dish_id = kwargs.pop("dish_id")
            if kwargs.get("price_per_serving") is not None:
                kwargs["price_per_serving"] = Decimal(str(kwargs["price_per_serving"]))
            dish = crud_service.update_dish(db, dish_id, DishUpdate(**kwargs))
            data = _serialize_dish(dish)
            ctx.add_block("dish_recommendations", f"Updated Dish: {dish.name}", [data])
            return _to_json({"status": "updated", "dish": data})
        except Exception as exc:
            return _err(exc)

    class DeleteDishInput(BaseModel):
        dish_id: int

    @tool("delete_dish", args_schema=DeleteDishInput)
    def delete_dish_tool(dish_id: int) -> str:
        """Request authorization to delete a dish from Menu Studio."""
        ctx.record_tool("delete_dish")
        try:
            dish = crud_service.get_dish(db, dish_id)
            return _to_json(
                ctx.request_approval(
                    action_type="delete_dish",
                    summary=f"Delete dish #{dish.id} '{dish.name}' ({dish.category}, {dish.food_type})?",
                    payload={"dish_id": dish.id, "dish_name": dish.name},
                )
            )
        except Exception as exc:
            return _err(exc)

    # ---- Menu Package Tools ----

    class GetMenuPackagesInput(BaseModel):
        active_only: bool = True

    @tool("get_menu_packages", args_schema=GetMenuPackagesInput)
    def get_menu_packages_tool(active_only: bool = True) -> str:
        """List menu packages with their included dishes."""
        ctx.record_tool("get_menu_packages")
        try:
            pkgs = [_serialize_package(p) for p in crud_service.get_menu_packages(db, active_only=active_only)]
            if pkgs:
                ctx.add_block("menu_recommendations", "Available Menu Packages", pkgs)
            return _to_json(pkgs)
        except Exception as exc:
            return _err(exc)

    class GetMenuPackageDetailsInput(BaseModel):
        package_id: int

    @tool("get_menu_package_details", args_schema=GetMenuPackageDetailsInput)
    def get_menu_package_details_tool(package_id: int) -> str:
        """Retrieve details and dishes for a specific menu package."""
        ctx.record_tool("get_menu_package_details")
        try:
            pkg = crud_service.get_menu_package(db, package_id)
            data = _serialize_package(pkg)
            ctx.add_block("menu_recommendations", f"Menu Package: {pkg.name}", [data])
            return _to_json(data)
        except Exception as exc:
            return _err(exc)

    class CreateMenuPackageInput(BaseModel):
        name: str
        price_per_person: float = Field(gt=0)
        dish_ids: list[int] = Field(default_factory=list)
        description: Optional[str] = None

    @tool("create_menu_package", args_schema=CreateMenuPackageInput)
    def create_menu_package_tool(
        name: str,
        price_per_person: float,
        dish_ids: Optional[list[int]] = None,
        description: Optional[str] = None,
    ) -> str:
        """Create a new menu package with selected dish IDs."""
        ctx.record_tool("create_menu_package")
        try:
            pkg = crud_service.create_menu_package(
                db,
                MenuPackageCreate(
                    name=name,
                    description=description,
                    price_per_person=Decimal(str(price_per_person)),
                    dish_ids=dish_ids or [],
                ),
            )
            data = _serialize_package(pkg)
            ctx.add_block("menu_recommendations", f"Created Package: {pkg.name}", [data])
            return _to_json({"status": "created", "package": data})
        except Exception as exc:
            return _err(exc)

    class UpdateMenuPackageInput(BaseModel):
        package_id: int
        name: Optional[str] = None
        description: Optional[str] = None
        price_per_person: Optional[float] = None
        is_active: Optional[bool] = None
        dish_ids: Optional[list[int]] = None

    @tool("update_menu_package", args_schema=UpdateMenuPackageInput)
    def update_menu_package_tool(**kwargs) -> str:
        """Update a menu package and optionally replace its associated dishes."""
        ctx.record_tool("update_menu_package")
        try:
            package_id = kwargs.pop("package_id")
            if kwargs.get("price_per_person") is not None:
                kwargs["price_per_person"] = Decimal(str(kwargs["price_per_person"]))
            pkg = crud_service.update_menu_package(db, package_id, MenuPackageUpdate(**kwargs))
            data = _serialize_package(pkg)
            ctx.add_block("menu_recommendations", f"Updated Package: {pkg.name}", [data])
            return _to_json({"status": "updated", "package": data})
        except Exception as exc:
            return _err(exc)

    class DeleteMenuPackageInput(BaseModel):
        package_id: int

    @tool("delete_menu_package", args_schema=DeleteMenuPackageInput)
    def delete_menu_package_tool(package_id: int) -> str:
        """Request authorization to delete a menu package."""
        ctx.record_tool("delete_menu_package")
        try:
            pkg = crud_service.get_menu_package(db, package_id)
            return _to_json(
                ctx.request_approval(
                    action_type="delete_menu_package",
                    summary=f"Delete menu package #{pkg.id} '{pkg.name}'?",
                    payload={"package_id": pkg.id, "package_name": pkg.name},
                )
            )
        except Exception as exc:
            return _err(exc)

    # ---- Recommendation Tools ----

    class RecommendMenuInput(BaseModel):
        guest_count: int = Field(gt=0)
        food_preference: str = Field(description="Vegetarian, Non-Vegetarian, or Mixed")
        budget: Optional[float] = Field(default=None, description="Total event budget in INR")
        budget_per_person: Optional[float] = Field(default=None, description="Budget per person in INR")
        categories: Optional[list[str]] = Field(default=None, description="Optional specific categories requested")
        event_type: Optional[str] = None
        cuisine: Optional[str] = None
        dietary_restrictions: Optional[str] = None

    @tool("recommend_menu", args_schema=RecommendMenuInput)
    def recommend_menu_tool(**kwargs) -> str:
        """Recommend suitable menu packages from PostgreSQL, falling back to individual dishes if no package matches."""
        ctx.record_tool("recommend_menu")
        try:
            res = recommendation_service.recommend_menu_with_fallback(db=db, **kwargs)
            if res.get("packages"):
                ctx.add_block("menu_recommendations", "Recommended Menu Packages", res["packages"])
            if res.get("custom_dish_suggestions") and (not res.get("packages") or kwargs.get("categories")):
                ctx.add_block("dish_recommendations", "Individual Dish Options", res["custom_dish_suggestions"])
            ctx.state_updates["guest_count"] = res.get("guest_count")
            ctx.state_updates["food_preference"] = res.get("food_preference")
            if res.get("budget") is not None:
                ctx.state_updates["budget"] = res.get("budget")
            return _to_json(res)
        except Exception as exc:
            return _err(exc)

    class RecommendDishesInput(BaseModel):
        category: Optional[str] = None
        categories: Optional[list[str]] = None
        food_type: Optional[str] = None
        cuisine: Optional[str] = None
        max_price: Optional[float] = None
        dietary_restrictions: Optional[str] = None
        search_query: Optional[str] = None
        event_type: Optional[str] = None
        limit: Optional[int] = None

    @tool("recommend_dishes", args_schema=RecommendDishesInput)
    def recommend_dishes_tool(**kwargs) -> str:
        """Recommend individual dishes matching category, food_type, cuisine, price, or dietary rules."""
        ctx.record_tool("recommend_dishes")
        try:
            dishes = dish_recommendation_service.recommend_dishes(db=db, **kwargs)
            if dishes:
                ctx.add_block("dish_recommendations", "Recommended Dishes", dishes)
            return _to_json(dishes)
        except Exception as exc:
            return _err(exc)

    # ---- Calculation Tools ----

    class CalculateQuantitiesInput(BaseModel):
        guest_count: Optional[int] = Field(default=None, gt=0)
        event_id: Optional[int] = None
        menu_package_id: Optional[int] = None
        dish_ids: Optional[list[int]] = None
        dish_queries: Optional[list[str]] = Field(default=None, description="Dish names or categories like ['biryani']")
        event_type: Optional[str] = None
        meal_type: Optional[str] = None

    @tool("calculate_food_quantities", args_schema=CalculateQuantitiesInput)
    def calculate_food_quantities_tool(**kwargs) -> str:
        """Deterministically estimate food preparation quantities using configured serving rules or dish serving sizes."""
        ctx.record_tool("calculate_food_quantities")
        try:
            res = quantity_service.calculate_food_quantities(db=db, **kwargs)
            ctx.add_block("quantity_summary", "Food Quantity Estimate", res)
            return _to_json(res)
        except Exception as exc:
            return _err(exc)

    class CalculateDishCostInput(BaseModel):
        dish_id: int
        servings: int = Field(gt=0)
        ingredient_cost: Optional[float] = None
        preparation_cost: Optional[float] = None

    @tool("calculate_dish_cost", args_schema=CalculateDishCostInput)
    def calculate_dish_cost_tool(
        dish_id: int,
        servings: int,
        ingredient_cost: Optional[float] = None,
        preparation_cost: Optional[float] = None,
    ) -> str:
        """Deterministically calculate cost for an individual dish and serving count."""
        ctx.record_tool("calculate_dish_cost")
        try:
            res = cost_service.calculate_dish_cost(
                db=db,
                dish_id=dish_id,
                servings=servings,
                ingredient_cost=Decimal(str(ingredient_cost)) if ingredient_cost is not None else None,
                preparation_cost=Decimal(str(preparation_cost)) if preparation_cost is not None else None,
            )
            ctx.add_block("cost_breakdown", f"Dish Cost: {res['dish_name']}", res)
            return _to_json(res)
        except Exception as exc:
            return _err(exc)

    class CalculateEventCostInput(BaseModel):
        guest_count: Optional[int] = Field(default=None, gt=0)
        event_id: Optional[int] = None
        menu_package_id: Optional[int] = None
        dish_ids: Optional[list[int]] = None
        preparation_cost: float = 0.0
        labour_cost: float = 0.0
        transport_cost: float = 0.0
        additional_cost: float = 0.0
        discount_amount: float = 0.0
        discount_percent: Optional[float] = None
        tax_rate_percent: Optional[float] = None
        tax_amount: Optional[float] = None

    @tool("calculate_event_cost", args_schema=CalculateEventCostInput)
    def calculate_event_cost_tool(**kwargs) -> str:
        """Deterministically calculate total catering cost, per-person cost, discounts, and taxes."""
        ctx.record_tool("calculate_event_cost")
        try:
            for dec_key in (
                "preparation_cost",
                "labour_cost",
                "transport_cost",
                "additional_cost",
                "discount_amount",
                "discount_percent",
                "tax_rate_percent",
                "tax_amount",
            ):
                if kwargs.get(dec_key) is not None:
                    kwargs[dec_key] = Decimal(str(kwargs[dec_key]))
            res = cost_service.calculate_event_cost(db=db, **kwargs)
            ctx.add_block("cost_breakdown", "Catering Cost Breakdown", res)
            return _to_json(res)
        except Exception as exc:
            return _err(exc)

    class CreateServingRuleInput(BaseModel):
        quantity_per_guest: float = Field(gt=0)
        unit: str
        dish_id: Optional[int] = None
        category: Optional[str] = None
        event_type: Optional[str] = None
        meal_type: Optional[str] = None
        display_unit: Optional[str] = None
        conversion_factor: float = 1.0
        notes: Optional[str] = None

    @tool("create_serving_rule", args_schema=CreateServingRuleInput)
    def create_serving_rule_tool(**kwargs) -> str:
        """Configure a reusable serving quantity rule for a dish or category."""
        ctx.record_tool("create_serving_rule")
        try:
            kwargs["quantity_per_guest"] = Decimal(str(kwargs["quantity_per_guest"]))
            kwargs["conversion_factor"] = Decimal(str(kwargs["conversion_factor"]))
            rule = crud_service.create_serving_rule(db, ServingRuleCreate(**kwargs))
            return _to_json({"status": "created", "rule_id": rule.id, "unit": rule.unit})
        except Exception as exc:
            return _err(exc)

    # ---- Quotation Tools ----

    class CreateQuotationInput(BaseModel):
        event_id: int
        menu_package_id: Optional[int] = None
        dish_ids: Optional[list[int]] = None
        preparation_cost: float = 0.0
        labour_cost: float = 0.0
        transport_cost: float = 0.0
        additional_cost: float = 0.0
        discount_amount: float = 0.0
        discount_percent: Optional[float] = None
        tax_rate_percent: Optional[float] = None
        tax_amount: Optional[float] = None
        valid_until: Optional[str] = None
        notes: Optional[str] = None

    @tool("create_quotation", args_schema=CreateQuotationInput)
    def create_quotation_tool(**kwargs) -> str:
        """Generate and save a versioned draft quotation for an event using deterministic backend calculations."""
        ctx.record_tool("create_quotation")
        try:
            if kwargs.get("valid_until"):
                kwargs["valid_until"] = date.fromisoformat(kwargs["valid_until"])
            for dec_key in (
                "preparation_cost",
                "labour_cost",
                "transport_cost",
                "additional_cost",
                "discount_amount",
                "discount_percent",
                "tax_rate_percent",
                "tax_amount",
            ):
                if kwargs.get(dec_key) is not None:
                    kwargs[dec_key] = Decimal(str(kwargs[dec_key]))
            res = quotation_service.generate_quotation_for_event(db=db, save_draft=True, **kwargs)
            ctx.add_block("quotation_preview", f"Quotation Draft v{res['version']}", res)
            return _to_json(res)
        except Exception as exc:
            return _err(exc)

    class GetQuotationInput(BaseModel):
        quotation_id: int

    @tool("get_quotation", args_schema=GetQuotationInput)
    def get_quotation_tool(quotation_id: int) -> str:
        """Retrieve a quotation with customer, event, and breakdown details."""
        ctx.record_tool("get_quotation")
        try:
            q = quotation_service.get_quotation(db, quotation_id)
            detail = quotation_service.serialize_quotation_detail(db, q)
            ctx.add_block("quotation_preview", f"Quotation #{q.id} (v{q.version})", detail)
            return _to_json(detail)
        except Exception as exc:
            return _err(exc)

    class UpdateQuotationInput(BaseModel):
        quotation_id: int
        food_cost: Optional[float] = None
        labour_cost: Optional[float] = None
        transport_cost: Optional[float] = None
        additional_cost: Optional[float] = None
        discount_amount: Optional[float] = None
        tax_amount: Optional[float] = None
        guest_count: Optional[int] = None
        valid_until: Optional[str] = None
        notes: Optional[str] = None

    @tool("update_quotation", args_schema=UpdateQuotationInput)
    def update_quotation_tool(**kwargs) -> str:
        """Create a new revised quotation version while preserving prior revision history."""
        ctx.record_tool("update_quotation")
        try:
            quotation_id = kwargs.pop("quotation_id")
            if kwargs.get("valid_until"):
                kwargs["valid_until"] = date.fromisoformat(kwargs["valid_until"])
            for dec_key in ("food_cost", "labour_cost", "transport_cost", "additional_cost", "discount_amount", "tax_amount"):
                if kwargs.get(dec_key) is not None:
                    kwargs[dec_key] = Decimal(str(kwargs[dec_key]))
            detail = quotation_service.revise_quotation(db, quotation_id, QuotationUpdate(**kwargs))
            ctx.add_block("quotation_preview", f"Revised Quotation v{detail['version']}", detail)
            return _to_json(detail)
        except Exception as exc:
            return _err(exc)

    class GetQuotationVersionsInput(BaseModel):
        event_id: int

    @tool("get_quotation_versions", args_schema=GetQuotationVersionsInput)
    def get_quotation_versions_tool(event_id: int) -> str:
        """Retrieve all quotation versions for an event."""
        ctx.record_tool("get_quotation_versions")
        try:
            versions = quotation_service.get_quotation_versions(db, event_id)
            serialized = [quotation_service.serialize_quotation_detail(db, q) for q in versions]
            return _to_json(serialized)
        except Exception as exc:
            return _err(exc)

    class FinalizeQuotationInput(BaseModel):
        quotation_id: int
        target_status: str = Field(default="approved", description="approved or sent")

    @tool("finalize_quotation", args_schema=FinalizeQuotationInput)
    def finalize_quotation_tool(quotation_id: int, target_status: str = "approved") -> str:
        """Request authorization to approve or mark a quotation as sent."""
        ctx.record_tool("finalize_quotation")
        try:
            q = quotation_service.get_quotation(db, quotation_id)
            return _to_json(
                ctx.request_approval(
                    action_type="finalize_quotation",
                    summary=f"Mark Quotation #{q.id} (v{q.version}, total ₹{float(q.total_amount):,.2f}) as '{target_status}'?",
                    payload={"quotation_id": q.id, "target_status": target_status},
                )
            )
        except Exception as exc:
            return _err(exc)

    # ---- Event Tools ----

    class CreateEventInput(BaseModel):
        enquiry_id: int
        event_name: str
        event_type: str
        event_date: str
        event_location: str
        guest_count: int = Field(gt=0)
        event_time: Optional[str] = None
        budget: Optional[float] = None
        menu_package_id: Optional[int] = None
        custom_dish_ids: Optional[list[int]] = None
        food_preference: Optional[str] = None
        dietary_restrictions: Optional[str] = None
        special_requirements: Optional[str] = None

    @tool("create_event", args_schema=CreateEventInput)
    def create_event_tool(**kwargs) -> str:
        """Create a draft event linked to an enquiry."""
        ctx.record_tool("create_event")
        try:
            kwargs["event_date"] = date.fromisoformat(kwargs["event_date"])
            if kwargs.get("event_time"):
                kwargs["event_time"] = time.fromisoformat(kwargs["event_time"])
            if kwargs.get("budget") is not None:
                kwargs["budget"] = Decimal(str(kwargs["budget"]))
            ev = crud_service.create_event(db, EventCreate(**kwargs), initial_status="draft")
            data = _serialize_event(ev)
            ctx.add_block("event_summary", f"Event Created (Draft): {ev.event_name}", data)
            return _to_json({"status": "created", "event": data})
        except Exception as exc:
            return _err(exc)

    class GetEventInput(BaseModel):
        event_id: int

    @tool("get_event", args_schema=GetEventInput)
    def get_event_tool(event_id: int) -> str:
        """Retrieve an event, its assigned menu, and associated quotations."""
        ctx.record_tool("get_event")
        try:
            ev = crud_service.get_event(db, event_id)
            data = _serialize_event(ev)
            data["quotations"] = [
                quotation_service.serialize_quotation_detail(db, q)
                for q in quotation_service.get_quotation_versions(db, event_id)
            ]
            ctx.add_block("event_summary", f"Event: {ev.event_name}", data)
            return _to_json(data)
        except Exception as exc:
            return _err(exc)

    class ListEventsInput(BaseModel):
        status: Optional[str] = None

    @tool("list_events", args_schema=ListEventsInput)
    def list_events_tool(status: Optional[str] = None) -> str:
        """List catering events."""
        ctx.record_tool("list_events")
        try:
            events = [_serialize_event(ev) for ev in crud_service.list_events(db, status=status)]
            ctx.add_block("business_insights", "Events List", {"events": events})
            return _to_json(events)
        except Exception as exc:
            return _err(exc)

    class UpdateEventInput(BaseModel):
        event_id: int
        event_name: Optional[str] = None
        event_date: Optional[str] = None
        event_location: Optional[str] = None
        guest_count: Optional[int] = None
        budget: Optional[float] = None
        menu_package_id: Optional[int] = None
        custom_dish_ids: Optional[list[int]] = None
        food_preference: Optional[str] = None
        dietary_restrictions: Optional[str] = None
        special_requirements: Optional[str] = None

    @tool("update_event", args_schema=UpdateEventInput)
    def update_event_tool(**kwargs) -> str:
        """Update an event's details or selected menu."""
        ctx.record_tool("update_event")
        try:
            event_id = kwargs.pop("event_id")
            if kwargs.get("event_date"):
                kwargs["event_date"] = date.fromisoformat(kwargs["event_date"])
            if kwargs.get("budget") is not None:
                kwargs["budget"] = Decimal(str(kwargs["budget"]))
            ev = crud_service.update_event(db, event_id, EventUpdate(**kwargs))
            data = _serialize_event(ev)
            ctx.add_block("event_summary", f"Updated Event: {ev.event_name}", data)
            return _to_json({"status": "updated", "event": data})
        except Exception as exc:
            return _err(exc)

    class ConfirmEventInput(BaseModel):
        event_id: int
        menu_confirmed: bool = True
        quantities_confirmed: Optional[bool] = None

    @tool("confirm_event", args_schema=ConfirmEventInput)
    def confirm_event_tool(event_id: int, menu_confirmed: bool = True, quantities_confirmed: Optional[bool] = None) -> str:
        """Request authorization to confirm an event and its menu/quantities."""
        ctx.record_tool("confirm_event")
        try:
            ev = crud_service.get_event(db, event_id)
            return _to_json(
                ctx.request_approval(
                    action_type="confirm_event",
                    summary=f"Confirm Event #{ev.id} '{ev.event_name}' on {ev.event_date} for {ev.guest_count} guests?",
                    payload={
                        "event_id": ev.id,
                        "menu_confirmed": menu_confirmed,
                        "quantities_confirmed": quantities_confirmed,
                    },
                )
            )
        except Exception as exc:
            return _err(exc)

    # ---- Kitchen Tool ----

    class KitchenHandoverInput(BaseModel):
        event_id: int
        final_confirm: bool = Field(default=False, description="Set true only to finalize and save confirmed kitchen handover")
        notes: Optional[str] = None

    @tool("generate_kitchen_handover", args_schema=KitchenHandoverInput)
    def generate_kitchen_handover_tool(event_id: int, final_confirm: bool = False, notes: Optional[str] = None) -> str:
        """Prepare a structured kitchen handover summary; finalizing requires human approval."""
        ctx.record_tool("generate_kitchen_handover")
        try:
            if final_confirm:
                # Validate readiness before staging approval
                preview = kitchen_service.generate_kitchen_handover(
                    db=db, event_id=event_id, save_record=False, final_confirm=False, notes=notes
                )
                ctx.add_block("kitchen_handover", f"Kitchen Handover Draft: {preview['event_name']}", preview)
                if preview.get("missing_information"):
                    return _to_json({
                        "status": "incomplete",
                        "message": "Cannot finalize kitchen handover yet due to missing confirmations/information.",
                        "handover": preview,
                    })
                return _to_json(
                    ctx.request_approval(
                        action_type="finalize_kitchen_handover",
                        summary=f"Finalize and issue kitchen handover for Event #{event_id} '{preview['event_name']}'?",
                        payload={"event_id": event_id, "notes": notes},
                    )
                )

            handover = kitchen_service.generate_kitchen_handover(
                db=db, event_id=event_id, save_record=False, final_confirm=False, notes=notes
            )
            ctx.add_block("kitchen_handover", f"Kitchen Handover Preview: {handover['event_name']}", handover)
            return _to_json(handover)
        except Exception as exc:
            return _err(exc)

    # ---- Business Tools ----

    class UpcomingEventsInput(BaseModel):
        days: int = 30
        this_month: bool = False

    @tool("get_upcoming_events", args_schema=UpcomingEventsInput)
    def get_upcoming_events_tool(days: int = 30, this_month: bool = False) -> str:
        """Retrieve upcoming catering events from PostgreSQL."""
        ctx.record_tool("get_upcoming_events")
        try:
            events = business_service.get_upcoming_events(db, days=days, this_month=this_month)
            ctx.add_block("business_insights", "Upcoming Events", {"upcoming_events": events})
            return _to_json(events)
        except Exception as exc:
            return _err(exc)

    class PendingEnquiriesInput(BaseModel):
        incomplete_only: bool = False

    @tool("get_pending_enquiries", args_schema=PendingEnquiriesInput)
    def get_pending_enquiries_tool(incomplete_only: bool = False) -> str:
        """Retrieve pending enquiries and optionally filter to incomplete enquiries."""
        ctx.record_tool("get_pending_enquiries")
        try:
            enquiries = business_service.get_pending_enquiries(db, incomplete_only=incomplete_only)
            ctx.add_block("business_insights", "Pending Enquiries", {"pending_enquiries": enquiries})
            return _to_json(enquiries)
        except Exception as exc:
            return _err(exc)

    @tool("get_quotations_awaiting_approval")
    def get_quotations_awaiting_approval_tool() -> str:
        """Retrieve draft quotations awaiting approval."""
        ctx.record_tool("get_quotations_awaiting_approval")
        try:
            quotes = business_service.get_quotations_awaiting_approval(db)
            ctx.add_block("business_insights", "Quotations Awaiting Approval", {"quotations_awaiting_approval": quotes})
            return _to_json(quotes)
        except Exception as exc:
            return _err(exc)

    @tool("get_business_summary")
    def get_business_summary_tool() -> str:
        """Summarize today's catering business activities, enquiries, upcoming events, and quotations."""
        ctx.record_tool("get_business_summary")
        try:
            summary = business_service.get_business_summary(db)
            ctx.add_block("business_insights", "Business Operations Summary", summary)
            return _to_json(summary)
        except Exception as exc:
            return _err(exc)

    return [
        create_customer_tool,
        get_customer_tool,
        search_customers_tool,
        update_customer_tool,
        create_enquiry_tool,
        get_enquiry_tool,
        list_enquiries_tool,
        update_enquiry_tool,
        convert_enquiry_to_event_tool,
        create_dish_tool,
        get_dishes_tool,
        get_dish_details_tool,
        search_dishes_tool,
        filter_dishes_tool,
        update_dish_tool,
        delete_dish_tool,
        get_menu_packages_tool,
        get_menu_package_details_tool,
        create_menu_package_tool,
        update_menu_package_tool,
        delete_menu_package_tool,
        recommend_menu_tool,
        recommend_dishes_tool,
        calculate_food_quantities_tool,
        calculate_dish_cost_tool,
        calculate_event_cost_tool,
        create_serving_rule_tool,
        create_quotation_tool,
        get_quotation_tool,
        update_quotation_tool,
        get_quotation_versions_tool,
        finalize_quotation_tool,
        create_event_tool,
        get_event_tool,
        list_events_tool,
        update_event_tool,
        confirm_event_tool,
        generate_kitchen_handover_tool,
        get_upcoming_events_tool,
        get_pending_enquiries_tool,
        get_quotations_awaiting_approval_tool,
        get_business_summary_tool,
    ]
