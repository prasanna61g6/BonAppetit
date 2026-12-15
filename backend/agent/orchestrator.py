import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy.orm import Session

from agent.config import get_llm_config
from agent.prompts import BON_APETITE_SYSTEM_PROMPT
from agent.state import (
    extract_context_from_user_message,
    load_or_create_session,
    save_session,
)
from agent.tools import TurnToolContext, build_tools, execute_approved_action
from models.agent_session import AgentSession
from services import (
    business_service,
    dish_recommendation_service,
    quantity_service,
    recommendation_service,
)


def _format_state_context(state: dict[str, Any]) -> str:
    compact = {
        "guest_count": state.get("guest_count"),
        "food_preference": state.get("food_preference"),
        "budget": state.get("budget"),
        "budget_per_person": state.get("budget_per_person"),
        "event_requirements": state.get("event_requirements"),
        "customer_info": state.get("customer_info"),
        "enquiry_info": state.get("enquiry_info"),
        "selected_menu": state.get("selected_menu"),
        "approval_status": state.get("approval_status"),
        "pending_operations": state.get("pending_operations"),
    }
    return "Current Conversation State (do not re-ask known details):\n" + json.dumps(compact, default=str)


def _derive_suggested_actions(state: dict[str, Any], blocks: list[dict[str, Any]], pending: Optional[dict[str, Any]]) -> list[str]:
    if pending:
        return ["Review and approve or cancel the pending action above."]
    block_types = {b.get("type") for b in blocks}
    if "menu_recommendations" in block_types or "dish_recommendations" in block_types:
        return [
            "Calculate food quantities for this selection",
            "Estimate total catering cost",
            "Save as an enquiry or draft event",
        ]
    if "quantity_summary" in block_types:
        return ["Estimate catering cost", "Prepare a draft quotation"]
    if "cost_breakdown" in block_types:
        return ["Generate a draft quotation for this event"]
    if "quotation_preview" in block_types:
        return ["Show quotation version history", "Show upcoming events"]
    if state.get("event_requirements") and not state.get("guest_count"):
        return ["Provide expected guest count", "Specify food preference (Veg / Non-Veg / Mixed)"]
    return [
        "Show upcoming events",
        "Show pending enquiries",
        "Recommend vegetarian starters",
        "Summarize today's business activities",
    ]

_DISH_LIST_TOOLS = {"get_dishes", "search_dishes", "filter_dishes", "recommend_dishes"}


def _short_reply_for_dish_list(ctx: TurnToolContext) -> Optional[str]:
    """If the turn only listed dishes, the dish cards are the answer; keep the text to one line."""
    blocks = ctx.structured_blocks
    if not blocks or not ctx.tools_used:
        return None
    if not set(ctx.tools_used) <= _DISH_LIST_TOOLS:
        return None
    if any(b.get("type") != "dish_recommendations" for b in blocks):
        return None
    count = len(blocks[-1].get("data") or [])
    return f"Here {'is' if count == 1 else 'are'} {count} matching dish{'' if count == 1 else 'es'}."

class BonApetiteAgent:
    def __init__(self, llm_override: Any = None):
        self.llm_override = llm_override

    def _get_llm(self):
        if self.llm_override is not None:
            return self.llm_override
        cfg = get_llm_config()
        if not cfg.is_configured:
            return None
        kwargs: dict[str, Any] = {
            "api_key": cfg.api_key,
            "model": cfg.model,
            "temperature": cfg.temperature,
        }
        if cfg.base_url:
            kwargs["base_url"] = cfg.base_url
        return ChatOpenAI(**kwargs)

    def _run_langgraph(
        self,
        llm: Any,
        tools: list,
        history_messages: list[dict[str, Any]],
        user_message: str,
        state: dict[str, Any],
    ) -> str:
        llm_with_tools = llm.bind_tools(tools)
        tool_node = ToolNode(tools)

        def agent_node(graph_state: MessagesState):
            response = llm_with_tools.invoke(graph_state["messages"])
            return {"messages": [response]}

        builder = StateGraph(MessagesState)
        builder.add_node("agent", agent_node)
        builder.add_node("tools", tool_node)
        builder.add_edge(START, "agent")
        builder.add_conditional_edges("agent", tools_condition)
        builder.add_edge("tools", "agent")
        graph = builder.compile()

        lc_messages: list[Any] = [
            SystemMessage(content=BON_APETITE_SYSTEM_PROMPT + "\n\n" + _format_state_context(state))
        ]
        # Include recent turns for multi-turn memory
        for msg in history_messages[-12:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user":
                lc_messages.append(HumanMessage(content=content))
            elif role == "assistant":
                lc_messages.append(AIMessage(content=content))
        lc_messages.append(HumanMessage(content=user_message))

        result = graph.invoke({"messages": lc_messages}, config={"recursion_limit": 25})
        final_msg = result["messages"][-1]
        if isinstance(final_msg, AIMessage):
            if isinstance(final_msg.content, str):
                return final_msg.content
            return str(final_msg.content)
        if isinstance(final_msg, ToolMessage):
            return str(final_msg.content)
        return str(final_msg)

    def _run_deterministic_fallback(
        self,
        db: Session,
        user_message: str,
        state: dict[str, Any],
        ctx: TurnToolContext,
    ) -> str:
        """Safe fallback when no LLM API key is configured; routes clear intents to real DB tools."""
        lower = user_message.lower()

        if any(k in lower for k in ("upcoming event", "events scheduled", "show me events", "list events")):
            this_month = "this month" in lower
            events = business_service.get_upcoming_events(db, days=30, this_month=this_month)
            ctx.record_tool("get_upcoming_events")
            ctx.add_block("business_insights", "Upcoming Events", {"upcoming_events": events})
            if not events:
                return "There are no upcoming events found in PostgreSQL for that period."
            lines = [f"- **{e['event_name']}** ({e['event_date']}) — {e['guest_count']} guests, {e['event_location']} [{e['status']}]" for e in events]
            return f"Found {len(events)} upcoming event(s):\n" + "\n".join(lines)

        if any(k in lower for k in ("pending enquir", "incomplete enquir", "how many enquir")):
            incomplete = "incomplete" in lower
            enquiries = business_service.get_pending_enquiries(db, incomplete_only=incomplete)
            ctx.record_tool("get_pending_enquiries")
            ctx.add_block("business_insights", "Pending Enquiries", {"pending_enquiries": enquiries})
            return f"Found {len(enquiries)} {'incomplete ' if incomplete else ''}pending enquiry(ies) in PostgreSQL."

        if any(k in lower for k in ("awaiting approval", "draft quotation", "recent quotation")):
            quotes = business_service.get_quotations_awaiting_approval(db)
            ctx.record_tool("get_quotations_awaiting_approval")
            ctx.add_block("business_insights", "Quotations Awaiting Approval", {"quotations_awaiting_approval": quotes})
            return f"Found {len(quotes)} draft quotation(s) awaiting approval."

        if any(k in lower for k in ("business summary", "today's business", "summarize today")):
            summary = business_service.get_business_summary(db)
            ctx.record_tool("get_business_summary")
            ctx.add_block("business_insights", "Business Operations Summary", summary)
            c = summary["counts"]
            return (
                f"Business Summary ({summary['as_of_date']}): {c['upcoming_events_30d']} upcoming events (30d), "
                f"{c['pending_enquiries']} pending enquiries, {c['quotations_awaiting_approval']} quotations awaiting approval."
            )

        if any(k in lower for k in ("quantity", "quantities", "how much")):
            guests = state.get("guest_count")
            if not guests:
                return "How many guests are you preparing for? Please also mention the dishes or event."
            dish_queries = []
            for word in ("biryani", "paneer", "tikka", "starter", "dessert", "rice", "main course"):
                if word in lower:
                    dish_queries.append(word)
            res = quantity_service.calculate_food_quantities(
                db=db,
                guest_count=guests,
                dish_queries=dish_queries or None,
            )
            ctx.record_tool("calculate_food_quantities")
            ctx.add_block("quantity_summary", "Food Quantity Estimate", res)
            if res.get("items"):
                return f"Calculated estimated quantities for {guests} guests across {len(res['items'])} item(s)."
            return res.get("message") or "Serving rules or dish selection are needed to calculate exact quantities."

        if any(k in lower for k in ("dish", "dishes", "starter", "starters", "dessert", "desserts", "main course", "recommend", "menu")):
            categories = []
            for cat in ("starter", "dessert", "main course", "rice", "biryani", "bread", "beverage", "snack"):
                if cat in lower:
                    categories.append(cat)
            pref = state.get("food_preference")
            if "recommend" in lower and "menu" in lower and state.get("guest_count") and pref:
                res = recommendation_service.recommend_menu_with_fallback(
                    db=db,
                    guest_count=int(state["guest_count"]),
                    food_preference=pref,
                    budget=state.get("budget"),
                    budget_per_person=state.get("budget_per_person"),
                    categories=categories or None,
                )
                ctx.record_tool("recommend_menu")
                if res.get("packages"):
                    ctx.add_block("menu_recommendations", "Recommended Menu Packages", res["packages"])
                if res.get("custom_dish_suggestions"):
                    ctx.add_block("dish_recommendations", "Individual Dish Options", res["custom_dish_suggestions"])
                return res["explanation"]

            dishes = dish_recommendation_service.recommend_dishes(
                db=db,
                categories=categories or None,
                food_type=pref,
            )
            ctx.record_tool("recommend_dishes")
            if dishes:
                ctx.add_block("dish_recommendations", "Available Dishes", dishes)
                return f"Found {len(dishes)} matching dish(es) from Menu Studio."
            return "No matching available dishes were found in Menu Studio."

        # Multi-turn enquiry slot gathering fallback
        req = state.get("event_requirements") or {}
        if req.get("event_type") or state.get("guest_count") or state.get("food_preference"):
            missing = []
            if not state.get("guest_count"):
                missing.append("expected guest count")
            if not state.get("food_preference"):
                missing.append("food preference (Vegetarian, Non-Vegetarian, or Mixed)")
            if not state.get("budget") and not state.get("budget_per_person"):
                missing.append("approximate budget per person")
            if missing:
                return f"Got it! To recommend the best menu options, please share: {', '.join(missing)}."
            res = recommendation_service.recommend_menu_with_fallback(
                db=db,
                guest_count=int(state["guest_count"]),
                food_preference=str(state["food_preference"]),
                budget=state.get("budget"),
                budget_per_person=state.get("budget_per_person"),
                event_type=req.get("event_type"),
            )
            ctx.record_tool("recommend_menu")
            if res.get("packages"):
                ctx.add_block("menu_recommendations", "Recommended Menu Packages", res["packages"])
            if res.get("custom_dish_suggestions"):
                ctx.add_block("dish_recommendations", "Individual Dish Options", res["custom_dish_suggestions"])
            return res["explanation"]

        return (
            "Bon Apetite Agent is running in local tool-routing mode because no LLM API key "
            "(GROQ_API_KEY, LLM_API_KEY, or OPENAI_API_KEY) is configured in backend/.env. "
            "You can still ask for upcoming events, pending enquiries, available dishes, menu recommendations, "
            "food quantity estimates, or configure an API key in backend/.env for full conversational AI."
        )

    def chat(self, db: Session, message: str, conversation_id: Optional[str] = None) -> dict[str, Any]:
        conv_id = (conversation_id or "").strip() or str(uuid.uuid4())
        session, history, state = load_or_create_session(db, conv_id)

        state = extract_context_from_user_message(message, state)
        ctx = TurnToolContext()
        tools = build_tools(db, ctx)

        llm = self._get_llm()
        llm_failed = False
        if llm is not None:
            try:
                reply = self._run_langgraph(llm, tools, history, message, state)
                reply = _short_reply_for_dish_list(ctx) or reply
            except Exception as exc:
                # Never fabricate success; surface real error clearly
                llm_failed = True
                reply = (
                    f"I encountered an error while communicating with the language model ({type(exc).__name__}: {exc}). "
                    "Please verify your LLM credentials/network in backend/.env and try again."
                )
        else:
            reply = self._run_deterministic_fallback(db, message, state, ctx)

        # Merge tool-derived state updates
        for key, val in ctx.state_updates.items():
            if val is not None:
                state[key] = val

        if ctx.pending_approval:
            earlier = [
                op for op in (state.get("pending_operations") or [])
                if op.get("approval_id") != ctx.pending_approval["approval_id"]
            ]
            state["pending_operations"] = earlier + [ctx.pending_approval]
            state["approval_status"] = "pending"

        now_iso = datetime.now(timezone.utc).isoformat()
        # Do not store LLM error text as history, or it is fed back to the model next turn
        if not llm_failed:
            history.append({"role": "user", "content": message, "timestamp": now_iso})
            history.append(
                {
                    "role": "assistant",
                    "content": reply,
                    "structured_blocks": ctx.structured_blocks,
                    "pending_approval": ctx.pending_approval,
                    "tools_used": ctx.tools_used,
                    "timestamp": now_iso,
                }
            )

        title = session.title
        if not title or title == "New Bon Apetite Conversation":
            title = message.strip()[:60]

        save_session(db, session, history, state, title=title)
        suggested_actions = _derive_suggested_actions(state, ctx.structured_blocks, ctx.pending_approval)

        return {
            "conversation_id": conv_id,
            "reply": reply,
            "structured_blocks": ctx.structured_blocks,
            "pending_approval": ctx.pending_approval,
            "state": state,
            "tools_used": ctx.tools_used,
            "suggested_actions": suggested_actions,
        }

    def handle_approval(
        self,
        db: Session,
        conversation_id: str,
        approval_id: str,
        approved: bool,
        notes: Optional[str] = None,
    ) -> dict[str, Any]:
        session, history, state = load_or_create_session(db, conversation_id)
        pending_list = state.get("pending_operations") or []
        matching = next((op for op in pending_list if op.get("approval_id") == approval_id), None)
        if not matching:
            raise HTTPException(status_code=404, detail=f"Pending approval '{approval_id}' not found.")

        blocks: list[dict[str, Any]] = []
        if approved:
            try:
                reply, blocks = execute_approved_action(db, matching)
                state["approval_status"] = "approved"
            except HTTPException:
                raise
            except Exception as exc:
                state["approval_status"] = "failed"
                save_session(db, session, history, state)
                raise HTTPException(status_code=400, detail=str(exc))
        else:
            reply = f"Action cancelled by user: {matching.get('summary')}"
            if notes:
                reply += f" (Note: {notes})"
            state["approval_status"] = "rejected"

        state["pending_operations"] = [op for op in pending_list if op.get("approval_id") != approval_id]

        now_iso = datetime.now(timezone.utc).isoformat()
        history.append(
            {
                "role": "assistant",
                "content": reply,
                "structured_blocks": blocks,
                "pending_approval": None,
                "tools_used": [matching.get("action_type")],
                "timestamp": now_iso,
            }
        )
        save_session(db, session, history, state)

        return {
            "conversation_id": conversation_id,
            "reply": reply,
            "structured_blocks": blocks,
            "pending_approval": None,
            "state": state,
            "tools_used": [matching.get("action_type")],
            "suggested_actions": _derive_suggested_actions(state, blocks, None),
        }


def list_agent_sessions(db: Session) -> list[dict[str, Any]]:
    sessions = db.query(AgentSession).order_by(AgentSession.updated_at.desc()).all()
    out = []
    for s in sessions:
        try:
            msgs = json.loads(s.messages_json or "[]")
        except json.JSONDecodeError:
            msgs = []
        out.append(
            {
                "conversation_id": s.conversation_id,
                "title": s.title,
                "updated_at": s.updated_at,
                "message_count": len(msgs),
            }
        )
    return out


def get_agent_session(db: Session, conversation_id: str) -> dict[str, Any]:
    s = db.query(AgentSession).filter(AgentSession.conversation_id == conversation_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {
        "conversation_id": s.conversation_id,
        "title": s.title,
        "messages": json.loads(s.messages_json or "[]"),
        "state": json.loads(s.state_json or "{}"),
    }


def delete_agent_session(db: Session, conversation_id: str) -> dict[str, str]:
    s = db.query(AgentSession).filter(AgentSession.conversation_id == conversation_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(s)
    db.commit()
    return {"message": "Conversation deleted successfully"}
