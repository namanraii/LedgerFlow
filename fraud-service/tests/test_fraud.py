import pytest
from rules import VelocityTracker, evaluate_amount_anomaly, evaluate_round_number_heuristic, compute_risk_score

def test_amount_anomaly_normal():
    score, reason = evaluate_amount_anomaly(100.0)
    assert score == 0.05

def test_amount_anomaly_extreme():
    score, reason = evaluate_amount_anomaly(30000.0)
    assert score >= 0.80
    assert "Large transaction" in reason

def test_round_number_heuristic():
    score, reason = evaluate_round_number_heuristic(5000.0)
    assert score == 0.40
    
    score_normal, _ = evaluate_round_number_heuristic(5000.50)
    assert score_normal == 0.0

def test_velocity_tracker():
    tracker = VelocityTracker(window_seconds=10.0, max_allowed=3)
    account_id = 999
    
    c1, r1 = tracker.record_and_check(account_id)
    assert c1 == 1
    assert r1 == 0.05

    c2, r2 = tracker.record_and_check(account_id)
    c3, r3 = tracker.record_and_check(account_id)
    assert c3 == 3
    assert r3 == 0.30

    c4, r4 = tracker.record_and_check(account_id)
    assert c4 == 4
    assert r4 >= 0.50

def test_composite_risk_score_flagged():
    tracker = VelocityTracker(window_seconds=10.0, max_allowed=2)
    account_id = 101
    
    # Large transaction + trigger velocity
    tracker.record_and_check(account_id)
    tracker.record_and_check(account_id)
    
    score, flagged, reason = compute_risk_score(account_id, 30000.0, tracker)
    assert score >= 0.70
    assert flagged is True

def test_velocity_reason_reports_configured_window():
    tracker = VelocityTracker(window_seconds=10.0, max_allowed=2)
    account_id = 202
    tracker.record_and_check(account_id)
    tracker.record_and_check(account_id)

    _, _, reason = compute_risk_score(account_id, 100.0, tracker)
    assert "High velocity: 3 txs in 10s" in reason


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

def test_velocity_window_expires_old_events():
    clock = FakeClock()
    tracker = VelocityTracker(window_seconds=10.0, max_allowed=3, clock=clock)
    for _ in range(3):
        tracker.record_and_check(7)

    clock.now += 10.0  # events exactly one window old fall out
    count, risk = tracker.record_and_check(7)
    assert count == 1
    assert risk == 0.05

def test_velocity_window_keeps_events_inside_window():
    clock = FakeClock()
    tracker = VelocityTracker(window_seconds=10.0, max_allowed=3, clock=clock)
    tracker.record_and_check(8)
    clock.now += 9.5
    count, _ = tracker.record_and_check(8)
    assert count == 2

def test_velocity_is_tracked_per_account():
    clock = FakeClock()
    tracker = VelocityTracker(window_seconds=10.0, max_allowed=3, clock=clock)
    for _ in range(4):
        tracker.record_and_check(1)
    count, risk = tracker.record_and_check(2)
    assert count == 1
    assert risk == 0.05

def test_velocity_tracker_defaults_to_monotonic_clock():
    import time
    assert VelocityTracker()._clock is time.monotonic


@pytest.mark.parametrize("window", [0, -5.0, float("nan"), float("inf")])
def test_velocity_tracker_rejects_bad_window(window):
    # A non-positive window empties itself on every call (or never expires with inf/nan),
    # so velocity checks would silently stop working.
    with pytest.raises(ValueError):
        VelocityTracker(window_seconds=window, max_allowed=3)


@pytest.mark.parametrize("max_allowed", [0, -1])
def test_velocity_tracker_rejects_bad_max_allowed(max_allowed):
    # max_allowed < 1 would flag every single transaction as high velocity.
    with pytest.raises(ValueError):
        VelocityTracker(window_seconds=10.0, max_allowed=max_allowed)


@pytest.mark.parametrize("kwargs", [{"window_seconds": "60"}, {"window_seconds": True}, {"max_allowed": 2.5}, {"max_allowed": True}])
def test_velocity_tracker_rejects_wrong_types(kwargs):
    with pytest.raises(TypeError):
        VelocityTracker(**kwargs)


def test_velocity_tracker_accepts_int_window():
    tracker = VelocityTracker(window_seconds=30, max_allowed=1)
    assert tracker.record_and_check(1)[0] == 1
