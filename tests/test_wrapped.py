"""Season Wrapped: the year's Pick'em, Reaction test and follows per person, the Dec 24 opening and the one push."""
import asyncio
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from lightsout import picks, wrapped
from lightsout.db import Store

ET = ZoneInfo("America/New_York")


def store(tmp_path):
    s = Store(tmp_path / "t.db")
    picks.init(s.conn)
    for key, name, start in (("abu", "Abu Dhabi Grand Prix", "2026-12-06T13:00:00Z"), ("qat", "Qatar Grand Prix", "2026-11-29T16:00:00Z")):
        s.conn.execute("INSERT INTO pick_race (series, event_key, season, name, start, field, duels) VALUES ('f1',?,2026,?,?,'[]','[]')",
                       (key, name, start))
    rows = [("ann@x", "qat", "duel", 0, "Norris", 1, "won", 2), ("ann@x", "qat", "duel", 1, "Piastri", 0, "lost", 0),
            ("ann@x", "qat", "podium", 1, "Verstappen", 0, "won", 2), ("ann@x", "abu", "duel", 0, "Russell", 0, "won", 1),
            ("ann@x", "abu", "podium", 3, "Leclerc", 0, "won", 1), ("bo@x", "abu", "duel", 0, "Antonelli", 0, "lost", 0)]
    for email, ev, kind, slot, name, lock, outcome, pts in rows:
        s.conn.execute("INSERT INTO race_pick (email, series, event_key, kind, slot, name, lock, created, outcome, points) "
                       "VALUES (?,'f1',?,?,?,?,?,'2026-11-01',?,?)", (email, ev, kind, slot, name, lock, outcome, pts))
    s.conn.commit()
    s.save_reaction("ann@x", 211, "2026-11-10T00:00:00Z")
    s.save_reaction("bo@x", 190, "2026-11-11T00:00:00Z")
    for email, settings in (("ann@x", {"follows": [{"name": "Max Verstappen"}]}), ("bo@x", {}), ("cy@x", {})):
        s.set_status(email, "approved")
        s.save_settings(email, settings)
    return s


NAMES = {"ann@x": "Ann", "bo@x": "Bo", "cy@x": "Cy"}


def test_year(tmp_path):
    s = store(tmp_path)
    champs = [{"series": "f1", "name": "Formula 1", "short": "F1", "driver": "Lando Norris", "points": 420, "done": True}]
    w = wrapped.build(s, "ann@x", NAMES, 2026, champs)
    p = w["pickem"]
    assert (p["races"], p["pts"], p["duels"], p["locks"], p["exact"]) == (2, 6, {"won": 2, "lost": 1}, {"won": 1, "lost": 0}, 1)
    assert p["best_call"] == {"name": "Verstappen", "slot": 1, "race": "Qatar Grand Prix", "series": "f1"}
    assert p["best_race"] == {"race": "Qatar Grand Prix", "series": "f1", "pts": 4}
    assert p["tables"] == [{"series": "f1", "name": "Formula 1", "pts": 6, "place": 1, "of": 2}]
    assert w["reaction"] == {"best_ms": 211, "tries": 1, "place": 2, "of": 2}
    assert w["follows"] == ["Max Verstappen"] and w["champions"] == champs and not w["empty"]
    assert wrapped.build(s, "cy@x", NAMES, 2026, [])["empty"]


def test_opens_dec_24(monkeypatch):
    monkeypatch.delenv("LIGHTSOUT_WRAPPED_SHOW", raising=False)
    at = lambda *a: datetime(*a, tzinfo=ET)
    assert wrapped.wrap_year(at(2026, 12, 23, 23, 59)) is None and wrapped.wrap_year(at(2026, 12, 24)) == 2026
    assert wrapped.banner(at(2027, 1, 10)) and not wrapped.banner(at(2027, 1, 11))
    assert wrapped.announce_due(at(2026, 12, 24, 9)) == "wrapped:2026" and wrapped.announce_due(at(2026, 12, 24, 22)) is None


class Pusher:
    def __init__(self):
        self.sent = []

    async def send(self, sub, payload):
        self.sent.append((sub["endpoint"], payload["title"]))
        return "ok"


def test_push_once_to_people_with_a_year(tmp_path):
    from lightsout.alerts import Alerts
    s = store(tmp_path)
    for email in ("ann@x", "cy@x"):
        s.add_push(email, {"endpoint": f"https://push/{email}", "keys": {}}, None)
    pusher = Pusher()
    a = Alerts(s, pusher, "https://app")
    nine = datetime(2026, 12, 24, 9, 15, tzinfo=ET).astimezone(timezone.utc)
    assert asyncio.run(a.on_wrapped(nine)) == 1
    assert pusher.sent == [("https://push/ann@x", "Your 2026 Season Wrapped is here")]   # Cy: nothing to wrap
    assert asyncio.run(a.on_wrapped(nine)) == 0
