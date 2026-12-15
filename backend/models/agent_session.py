from sqlalchemy import Column, String, Text, DateTime
from sqlalchemy.sql import func
from database import Base


class AgentSession(Base):
    __tablename__ = "agent_sessions"

    conversation_id = Column(String(100), primary_key=True, index=True)
    title = Column(String(200), nullable=True)
    messages_json = Column(Text, nullable=False, default="[]")
    state_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
