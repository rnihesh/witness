from witness_api import routes_support


def reset():
    routes_support._recent.clear()
    routes_support._all.clear()


def test_support_rate_limit_per_address():
    reset()
    assert all(routes_support._allow("1.2.3.4") for _ in range(routes_support.PER_HOUR))
    assert not routes_support._allow("1.2.3.4")
    assert routes_support._allow("5.6.7.8")


def test_support_global_cap():
    reset()
    for i in range(routes_support.ALL_PER_HOUR):
        assert routes_support._allow(f"10.0.{i // 250}.{i % 250}")
    assert not routes_support._allow("9.9.9.9")
