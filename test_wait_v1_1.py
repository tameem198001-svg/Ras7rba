from datetime import datetime, timedelta, timezone

import pytest

from wait_v1_1 import compute_missing, create_wait_session, reevaluate_wait


def test_critical_24h_6h_scenario():
    events: list[dict] = []
    t0 = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
    missing = compute_missing(L=True, H=False, A=False)

    session = create_wait_session(
        entry_id="REC-CRIT-001",
        reason="قرار مصيري بـ L=1, H=0, A=0",
        missing=missing,
        deadline_hours=24.0,
        cooldown_hours=6.0,
        on_event=events.append,
        now=t0,
    )

    # +2h: داخل Cooldown
    assert reevaluate_wait(session, True, False, False, now=t0 + timedelta(hours=2), on_event=events.append) == "COOLDOWN_ACTIVE"
    assert session.status == "WAIT"

    # +6h: انتهى Cooldown، الشروط ما زالت ناقصة
    assert reevaluate_wait(session, True, False, False, now=t0 + timedelta(hours=6), on_event=events.append) == "STAY_WAIT"
    assert session.status == "WAIT"

    # +24h: انتهى الموعد النهائي والشروط ناقصة -> HALT
    assert reevaluate_wait(session, True, False, False, now=t0 + timedelta(hours=24), on_event=events.append) == "WAIT_EXIT_HALT"
    assert session.status == "HALT"

    # +25h: الجلسة مغلقة ولا تُعاد معالجتها
    assert reevaluate_wait(session, True, True, False, now=t0 + timedelta(hours=25), on_event=events.append) == "ALREADY_CLOSED"

    logged_types = [e["type"] for e in events]
    assert logged_types == ["WAIT_ENTER", "STAY_WAIT", "WAIT_EXIT_HALT"]
    assert all(e["session_entry_id"] == "REC-CRIT-001" for e in events)


def test_deadline_beats_cooldown_lesson_179():
    t0 = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)

    s_halt = create_wait_session("REC-179-A", "deadline before cooldown halt", "H", 2.0, 6.0, now=t0)
    assert reevaluate_wait(s_halt, True, False, False, now=t0 + timedelta(hours=2)) == "WAIT_EXIT_HALT"
    assert s_halt.status == "HALT"

    s_pass = create_wait_session("REC-179-B", "deadline before cooldown pass", "H", 2.0, 6.0, now=t0)
    assert reevaluate_wait(s_pass, True, True, False, now=t0 + timedelta(hours=2)) == "WAIT_EXIT_PASS"
    assert s_pass.status == "PASS"


def test_validation_guards():
    with pytest.raises(ValueError):
        create_wait_session("REC-BAD-1", "neg deadline", "H", -1.0, 6.0)

    with pytest.raises(ValueError):
        create_wait_session("REC-BAD-2", "neg cooldown", "H", 24.0, -2.0)

    t0_naive = datetime(2026, 11, 26, 12, 0, 0)
    with pytest.raises(ValueError):
        create_wait_session("REC-BAD-3", "naive now", "H", 24.0, 6.0, now=t0_naive)
