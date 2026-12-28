from datetime import UTC, datetime, timedelta

from pymongo.asynchronous.database import AsyncDatabase
from queryproof.screening import Screening

from app.core.settings import settings
from app.models.audit import AuditAction, AuditEvent
from app.models.restrictions import Restriction
from app.repositories import audit, restrictions


async def apply_rules(
    db: AsyncDatabase, user_id: str, ip: str | None, screening: Screening | None, now: datetime
) -> Restriction | None:
    if screening is None or screening.failed or screening.decision == "allow":
        return None
    window = timedelta(hours=settings.BAN_WINDOW_HOURS)
    blocks = await restrictions.blocks_since(db, user_id, now - window)
    if blocks >= settings.BAN_AFTER_BLOCKS:
        reason = (
            f"{blocks} messages were blocked by the safety check "
            f"in {settings.BAN_WINDOW_HOURS} hours."
        )
        return await _restrict(db, user_id, ip, "ban", reason, None, now)
    if screening.decision == "timeout":
        until = now + timedelta(minutes=settings.PAUSE_MINUTES)
        reason = f"The safety check flagged a message as {screening.category}."
        return await _restrict(db, user_id, ip, "pause", reason, until, now)
    return None


async def _restrict(
    db: AsyncDatabase,
    user_id: str,
    ip: str | None,
    kind: str,
    reason: str,
    until: datetime | None,
    now: datetime,
) -> Restriction:
    restriction = await restrictions.add(
        db,
        Restriction(user_id=user_id, kind=kind, reason=reason, by="rule", at=now, until=until),
    )
    action = AuditAction.USER_BANNED if kind == "ban" else AuditAction.USER_PAUSED
    await audit.record(
        db,
        AuditEvent(action=action, user_id=user_id, ip=ip, detail={"by": "rule", "reason": reason}),
    )
    return restriction


def refusal(restriction: Restriction) -> tuple[str, int | None]:
    if restriction.kind == "ban":
        return f"This account is banned. {restriction.reason} Contact an admin.", None
    seconds = max(int((restriction.until - datetime.now(UTC)).total_seconds()), 1)
    return (
        f"This account is paused until {restriction.until:%H:%M} UTC. {restriction.reason}",
        seconds,
    )
