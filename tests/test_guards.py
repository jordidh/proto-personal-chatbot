from app.guards import RateLimiter


def test_allows_up_to_limit_then_blocks():
    limiter = RateLimiter(limit=3, window_seconds=60, clock=lambda: 0.0)
    assert [limiter.allow("tg_1") for _ in range(4)] == [True, True, True, False]


def test_keys_are_independent():
    limiter = RateLimiter(limit=1, window_seconds=60, clock=lambda: 0.0)
    assert limiter.allow("tg_1")
    assert limiter.allow("tg_2")
    assert not limiter.allow("tg_1")


def test_window_slides_and_frees_capacity():
    now = [0.0]
    limiter = RateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    assert limiter.allow("k")
    now[0] = 30
    assert limiter.allow("k")
    assert not limiter.allow("k")
    now[0] = 61  # first hit has expired
    assert limiter.allow("k")
    assert not limiter.allow("k")
