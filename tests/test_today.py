"""The landing page's "today" line: one session per race weekend (the biggest still to come), Dakar's stage."""
from datetime import date, datetime, timezone

from lightsout import today
from lightsout.db import Store
from lightsout.models import AdapterResult, Event, Session
from tests.test_dakar import D27, _store

T = lambda h, m=0: datetime(2026, 12, 6, h, m, tzinfo=timezone.utc)


def test_race_weekends(tmp_path):
    s = Store(tmp_path / "t.db")
    ev = Event(key="abu-dhabi", season=2026, name="Abu Dhabi Grand Prix", venue="Yas Marina", country="UAE",
               start_day=date(2026, 12, 4), end_day=date(2026, 12, 6), sessions=[
                   Session("q", "Qualifying", "qualifying", start=T(9)), Session("r", "Race", "race", start=T(13)),
                   Session("p", "Practice 1", "practice", start=T(8))])
    s.save("f1", AdapterResult([ev], [2026], []))
    ig = Event(key="x", season=2026, name="Off series", venue="", country="", start_day=date(2026, 12, 6),
               end_day=date(2026, 12, 6), sessions=[Session("r", "Race", "race", start=T(14))])
    s.save("igtc", AdapterResult([ig], [2026], []))     # off by default: left out
    out = today.items(s, T(11))
    assert [i["text"] for i in out] == ["F1: Abu Dhabi GP race, 8\u00a0AM"]
    assert out[0]["href"].endswith("#/event/f1/abu-dhabi") and not out[0]["live"]
    assert today.items(s, T(13, 30))[0]["text"] == "F1: Abu Dhabi GP race, live now"
    assert today.items(s, T(18)) == []                    # the race is over
    early = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
    assert [i["text"] for i in today.items(s, early)] == ["Next: F1 Abu Dhabi GP, Sun Dec 6"]
    s.save("f2", AdapterResult([Event(key="ad2", season=2026, name="Abu Dhabi Grand Prix", venue="", country="",
                                      start_day=date(2026, 12, 4), end_day=date(2026, 12, 6),
                                      sessions=[Session("r", "Feature race", "race", start=T(9))])], [2026], []))
    assert [i["text"] for i in today.items(s, T(1))] == ["Next: F1 Abu Dhabi GP, Sun Dec 6, 8\u00a0AM"]   # F1 over F2


def test_dakar_stage(tmp_path):
    s = _store(tmp_path, D27, 2027)
    out = today.items(s, datetime(2027, 1, 13, 12, tzinfo=timezone.utc))
    assert out[0]["text"] == "Dakar: Stage 3, around Bouârfa"
    assert today.items(s, datetime(2026, 12, 1, 12, tzinfo=timezone.utc))[0]["text"] == "Next: Dakar Rally starts Sat Jan 9" and out[0]["href"].endswith("#/event/w2rc/2027-dakar-rally")
