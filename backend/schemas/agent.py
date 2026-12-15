from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[str] = None


class AgentApprovalRequest(BaseModel):
    conversation_id: str = Field(min_length=1)
    approval_id: str = Field(min_length=1)
    approved: bool
    notes: Optional[str] = None


class StructuredBlock(BaseModel):
    type: str
    title: Optional[str] = None
    data: Any


class PendingApproval(BaseModel):
    approval_id: str
    action_type: str
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict)


class AgentChatResponse(BaseModel):
    conversation_id: str
    reply: str
    structured_blocks: list[StructuredBlock] = Field(default_factory=list)
    pending_approval: Optional[PendingApproval] = None
    state: dict[str, Any] = Field(default_factory=dict)
    tools_used: list[str] = Field(default_factory=list)
    suggested_actions: list[str] = Field(default_factory=list)


class ConversationSummary(BaseModel):
    conversation_id: str
    title: Optional[str] = None
    updated_at: Optional[datetime] = None
    message_count: int = 0


class ConversationDetail(BaseModel):
    conversation_id: str
    title: Optional[str] = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
    state: dict[str, Any] = Field(default_factory=dict)
