from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional


def _ensure_utc(dt: datetime, name: str) -> datetime:
    if dt.tzinfo is None:
        raise ValueError(f"{name} يجب أن يكون بتوقيت UTC مع tzinfo")
    return dt.astimezone(timezone.utc)


@dataclass
class WaitSession:
    entry_id: str
    reason: str
    missing_condition: str
    deadline: str
    cooldown_until: str
    status: str = "WAIT"  # WAIT / PASS / HALT
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def compute_missing(L: bool, H: bool, A: bool) -> str:
    parts: list[str] = []
    if not L:
        parts.append("L")
    if not H:
        parts.append("H")
    if A:
        parts.append("A")
    return ",".join(parts) if parts else ""


def create_wait_session(
    entry_id: str,
    reason: str,
    missing: str,
    deadline_hours: float = 24.0,
    cooldown_hours: float = 6.0,
    on_event: Optional[Callable[[dict], None]] = None,
    now: Optional[datetime] = None,
) -> WaitSession:
    if not entry_id or not entry_id.strip():
        raise ValueError("entry_id مطلوب للربط بالديوان")
    if deadline_hours < 0 or cooldown_hours < 0:
        raise ValueError("المدد لا يمكن أن تكون سالبة")

    start_dt = datetime.now(timezone.utc) if now is None else _ensure_utc(now, "now")
    session = WaitSession(
        entry_id=entry_id.strip(),
        reason=reason,
        missing_condition=missing,
        deadline=(start_dt + timedelta(hours=deadline_hours)).isoformat(),
        cooldown_until=(start_dt + timedelta(hours=cooldown_hours)).isoformat(),
        created_at=start_dt.isoformat(),
    )

    if on_event:
        on_event(
            {
                "type": "WAIT_ENTER",
                "session_entry_id": session.entry_id,
                "reason": reason,
                "missing": missing,
                "deadline": session.deadline,
                "cooldown_until": session.cooldown_until,
                "timestamp": session.created_at,
            }
        )
    return session


def reevaluate_wait(
    session: WaitSession,
    L: bool,
    H: bool,
    A: bool,
    now: Optional[datetime] = None,
    on_event: Optional[Callable[[dict], None]] = None,
) -> str:
    if session.status in ("PASS", "HALT"):
        return "ALREADY_CLOSED"

    current = datetime.now(timezone.utc) if now is None else _ensure_utc(now, "now")
    deadline = _ensure_utc(datetime.fromisoformat(session.deadline), "deadline")
    cooldown_until = _ensure_utc(datetime.fromisoformat(session.cooldown_until), "cooldown_until")

    # الأولوية المطلقة للموعد النهائي (الدرس 179: Deadline > Cooldown)
    if current >= deadline:
        result = "WAIT_EXIT_PASS" if (L and H and not A) else "WAIT_EXIT_HALT"
        session.status = "PASS" if result == "WAIT_EXIT_PASS" else "HALT"
    elif current < cooldown_until:
        result = "COOLDOWN_ACTIVE"
    elif L and H and not A:
        result = "WAIT_EXIT_PASS"
        session.status = "PASS"
    else:
        result = "STAY_WAIT"

    if on_event and result != "COOLDOWN_ACTIVE":
        on_event(
            {
                "type": result,
                "session_entry_id": session.entry_id,
                "missing": compute_missing(L, H, A),
                "L": L,
                "H": H,
                "A": A,
                "timestamp": current.isoformat(),
            }
        )
    return result
