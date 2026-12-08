import pytest

from app.core.rate_limit import RateLimiter


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def limiter(clock):
    return RateLimiter(clock=clock)


def test_allows_up_to_the_limit_then_blocks(limiter):
    assert [limiter.check("k", 3, 60) for _ in range(3)] == [None, None, None]
    assert limiter.check("k", 3, 60) == pytest.approx(60)


def test_the_wait_shrinks_as_time_passes(limiter, clock):
    for _ in range(3):
        limiter.check("k", 3, 60)
    clock.advance(45)
    assert limiter.check("k", 3, 60) == pytest.approx(15)


def test_old_hits_slide_out_of_the_window(limiter, clock):
    for _ in range(3):
        limiter.check("k", 3, 60)
    clock.advance(60)
    assert limiter.check("k", 3, 60) is None


def test_keys_are_independent(limiter):
    for _ in range(3):
        limiter.check("a", 3, 60)
    assert limiter.check("a", 3, 60) is not None
    assert limiter.check("b", 3, 60) is None


def test_a_blocked_attempt_is_not_counted(limiter, clock):
    for _ in range(3):
        limiter.check("k", 3, 60)
    for _ in range(50):
        limiter.check("k", 3, 60)  # insistir no alarga el bloqueo
    clock.advance(60)
    assert limiter.check("k", 3, 60) is None


def test_peek_does_not_consume(limiter):
    for _ in range(10):
        assert limiter.peek("k", 3, 60) is None
    assert limiter.check("k", 3, 60) is None


def test_record_and_peek_count_failures_only(limiter):
    for _ in range(2):
        limiter.record("fail")
    assert limiter.peek("fail", 3, 60) is None
    limiter.record("fail")
    assert limiter.peek("fail", 3, 60) is not None


def test_clear_forgets_a_key(limiter):
    for _ in range(3):
        limiter.record("k")
    limiter.clear("k")
    assert limiter.peek("k", 3, 60) is None


def test_disabled_limiter_never_blocks(limiter):
    limiter.enabled = False
    assert all(limiter.check("k", 1, 60) is None for _ in range(20))


def test_unknown_keys_do_not_pile_up_when_only_peeking(limiter):
    for i in range(500):
        limiter.peek(f"correo-{i}", 3, 60)
    assert limiter._hits == {}


def test_stale_keys_are_cleaned_up(clock, monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.MAX_KEYS", 5)
    limiter = RateLimiter(clock=clock)
    for i in range(5):
        limiter.record(f"viejo-{i}")
    clock.advance(7200)
    limiter.record("nuevo")
    limiter.record("nuevo-2")
    assert set(limiter._hits) == {"nuevo", "nuevo-2"}