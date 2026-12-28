from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.models.users import ObjectIdStr


class AuditAction(StrEnum):
    REGISTER = "register"
    LOGIN = "login"
    LOGIN_FAILED = "login_failed"
    TABLES_CHANGED = "tables_changed"
    QUERY = "query"
    RATE_LIMITED = "rate_limited"
    INPUT_REJECTED = "input_rejected"
    MAP_FEEDBACK = "map_feedback"
    USER_PAUSED = "user_paused"
    USER_BANNED = "user_banned"
    USER_UNBANNED = "user_unbanned"
    APPEAL_SENT = "appeal_sent"
    APPEAL_DECIDED = "appeal_decided"


class AuditEvent(BaseModel):
    action: AuditAction
    user_id: ObjectIdStr | None
    ip: str | None
    detail: dict[str, str] = Field(default_factory=dict)
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))
