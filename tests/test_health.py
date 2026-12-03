from lightsout import health


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def make():
    clock, events = Clock(), []
    h = health.Health(clock)
    h.on_change = lambda s, down, err: events.append((s, down))
    return h, clock, events


def test_a_series_is_down_after_a_few_failed_retries():
    h, clock, events = make()
    for _ in range(2):                     # a failed refresh retries every 30 minutes
        h.ran("imsa", False, "RuntimeError: source returned no events")
        clock.t += 30 * 60
    assert h.down() == []                  # two failures: could be a blip
    h.ran("imsa", False, "RuntimeError: source returned no events")
    assert h.down() == ["imsa"]
    assert events == [("imsa", True)]


def test_one_success_clears_it_and_says_so_once():
    h, clock, events = make()
    for _ in range(3):
        h.ran("news", False, "all feeds failed")
        clock.t += 10 * 60
    h.ran("news", True)
    h.ran("news", True)
    assert h.down() == []
    assert events == [("news", True), ("news", False)]


def test_quick_failures_alone_are_not_enough():
    h, clock, events = make()
    for _ in range(10):
        h.ran("f1-live", False, "ConnectionError")
        clock.t += 30
    assert h.down() == []                  # five minutes of reconnecting
    clock.t += health.DOWN_AFTER
    h.ran("f1-live", False, "ConnectionError")
    assert h.down() == ["f1-live"]


def test_a_finished_session_clears_live_timing():
    h, clock, events = make()
    for _ in range(3):
        h.ran("f1-live", False, "ConnectionError")
        clock.t += health.DOWN_AFTER
    h.clear("f1-live")
    assert h.down() == [] and events == [("f1-live", True), ("f1-live", False)]


def test_forgotten_when_nobody_has_tried_for_hours():
    h, clock, events = make()
    for _ in range(3):
        h.ran("wrc", False, "boom")
        clock.t += 30 * 60
    assert h.down() == ["wrc"]
    clock.t += health.FORGET_AFTER + 1
    assert h.down() == []


def test_api_answers_carry_the_down_list(tmp_path, monkeypatch):
    import importlib
    monkeypatch.setenv("LIGHTSOUT_DATA", str(tmp_path))
    monkeypatch.setenv("LIGHTSOUT_NO_REFRESH", "1")
    monkeypatch.setenv("LIGHTSOUT_ADMIN_EMAIL", "owner@example.com")
    from lightsout import access, app as app_module
    importlib.reload(access)
    app_module = importlib.reload(app_module)
    monkeypatch.setattr(access, "email_from", lambda headers: "owner@example.com")
    from fastapi.testclient import TestClient
    with TestClient(app_module.app) as c:
        assert c.get("/api/series").headers["x-down"] == ""
        now = health.sources.clock()
        monkeypatch.setitem(health.sources.failing, "imsa",
                            {"since": now - 3600, "last": now, "fails": 3, "error": "x", "told": True})
        for _ in range(2):   # the second answer comes from gate()'s ready cache
            assert c.get("/api/series").headers["x-down"] == "imsa"
            assert c.get("/api/me").headers["x-down"] == "imsa"
