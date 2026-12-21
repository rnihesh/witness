from witness_api import routes_support


def test_support_rate_limit():
    routes_support._recent.clear()
    assert all(routes_support._allow("1.2.3.4") for _ in range(routes_support.PER_HOUR))
    assert not routes_support._allow("1.2.3.4")
    assert routes_support._allow("5.6.7.8")
