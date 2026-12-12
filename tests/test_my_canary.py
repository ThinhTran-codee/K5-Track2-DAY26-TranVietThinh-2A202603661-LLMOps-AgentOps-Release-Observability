"""Test riêng cho B1 — canary sticky theo session (2A202603661)."""

from lab.canary import StickyRouter

SESSIONS = [f"TCK-{i:04d}" for i in range(400)]


def test_ramp_up_never_moves_open_sessions():
    """Tăng 5% -> 25% -> 50%: session đang mở giữ nguyên cohort ở mọi lượt.

    Nếu assign() bốc thăm lại theo tỉ lệ hiện tại, các session có bucket trong [5, 50) sẽ nhảy
    từ stable sang canary giữa chừng -> test fail.
    """
    r = StickyRouter()
    r.set_percent(5)
    first = {s: r.assign(s) for s in SESSIONS}
    assert 0 < sum(c == "canary" for c in first.values()) < len(SESSIONS)
    for pct in (25, 50):
        r.set_percent(pct)
        for _turn in range(3):
            for s in SESSIONS:
                assert r.assign(s) == first[s], f"{s} đổi bundle giữa chừng khi tăng lên {pct}%"


def test_new_sessions_follow_current_percent():
    r = StickyRouter()
    r.set_percent(50)
    fresh = [f"NEW-{i}" for i in range(400)]
    cohorts = [r.assign(s) for s in fresh]
    for s, c in zip(fresh, cohorts):
        assert c == ("canary" if r.bucket(s) < 50 else "stable")
    share = cohorts.count("canary") / len(cohorts)
    assert 0.35 < share < 0.65


def test_abort_drains_canary_and_routes_new_sessions_to_stable():
    r = StickyRouter()
    r.set_percent(25)
    before = {s: r.assign(s) for s in SESSIONS}
    expected_drain = sorted(s for s, c in before.items() if c == "canary")

    drained = r.abort()
    assert drained == expected_drain
    assert r.canary_percent == 0 and r.aborted
    # Session cũ vẫn giữ cohort (drain có kiểm soát, không cắt ngang hội thoại).
    assert all(r.assign(s) == before[s] for s in SESSIONS)
    # Session mới luôn về stable, kể cả khi có người set lại tỉ lệ.
    r.set_percent(100)
    assert all(r.assign(f"AFTER-{i}") == "stable" for i in range(100))


def test_end_session_releases_assignment():
    r = StickyRouter()
    r.set_percent(100)
    assert r.assign("S1") == "canary"
    r.end_session("S1")
    r.set_percent(0)
    assert r.assign("S1") == "stable"
