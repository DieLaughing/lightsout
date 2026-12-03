"""Big races: each one's next edition from the schedules, and who's dropping in from another kind of racing."""
import asyncio
from datetime import date, datetime, time, timedelta, timezone

from lightsout import alerts, bigraces
from lightsout.db import Store
from lightsout.models import QUALIFYING, RACE, AdapterResult, Entry, Event, Session

NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


def _event(key, season, day, name, days=4, entrants=None):
    start = datetime.combine(day + timedelta(days=days - 1), time(18, 40), timezone.utc)
    return Event(key=key, season=season, name=name, venue="Daytona International Speedway", country="USA", start_day=day,
                 end_day=day + timedelta(days=days), entrants=entrants,
                 sessions=[Session("q", "Qualifying", QUALIFYING, start=start - timedelta(days=1)), Session("race", "Race", RACE, start=start)])


def _news(id, title, drivers, when="2026-12-02T15:00:00Z"):
    return {"id": id, "time": when, "title": title, "url": f"https://x/{id}", "source": "RACER", "drivers": drivers, "teams": []}


def _store(tmp_path):
    s = Store(tmp_path / "t.db")
    s.save("imsa", AdapterResult([_event("2026-rolex", 2026, date(2026, 1, 21), "Rolex 24 At DAYTONA"),
                                  _event("2027-roar", 2027, date(2027, 1, 22), "Roar Before The Rolex 24", 2),
                                  _event("2027-rolex", 2027, date(2027, 1, 27), "Rolex 24 At Daytona")], [2026, 2027],
                                 [Entry("Matt Campbell", "Porsche"), Entry("Connor Zilisch", "AO")]))
    s.save("f1", AdapterResult([], [], [Entry("Max Verstappen", "Red Bull Racing"), Entry("Alexander Albon", "Williams")]))
    s.save("gtwce", AdapterResult([], [], [Entry("Max Verstappen", "Verstappen Racing")]))
    s.save("cup", AdapterResult([], [], [Entry("Kyle Larson", "Hendrick"), Entry("Connor Zilisch", "Trackhouse")]))
    return s


def test_next_edition_and_guests_from_the_news(tmp_path):
    s = _store(tmp_path)
    bigraces.remember(s, [
        _news("a", "Max Verstappen confirms Daytona 24 Hours entry with surprise Mercedes team", ["Max Verstappen"]),
        _news("b", "Max Verstappen considering 2027 Daytona 24 Hours entry", ["Max Verstappen"], "2026-11-23T17:00:00Z"),
        _news("c", "Alex Albon hopes for future Daytona 24 Hours entry", ["Alexander Albon", "Max Verstappen"]),
        _news("d", "Why Kyle Larson has ruled out a Rolex 24 entry", ["Kyle Larson"]),
        _news("e", "Campbell joins Riley for the Rolex 24", ["Matt Campbell"]),
        _news("f", "AO Racing adds Connor Zilisch for Rolex 24", ["Connor Zilisch"]),
        _news("g", "Verstappen wins in Abu Dhabi", ["Max Verstappen"]),                   # no big race named: not kept
        _news("h", "Rolex 24 recap: Larson's debut", ["Kyle Larson"], "2026-01-26T10:00:00Z"),   # last year's edition
    ], NOW)
    assert {m["id"] for m in s.cached(bigraces.NEWS_KEY)[0]} == set("abcdefh")
    rolex = next(r for r in bigraces.summary(s, NOW) if r["id"] == "rolex24")
    assert rolex["event_key"] == "2027-rolex" and rolex["status"] == "soon" and rolex["place"]
    assert rolex["day"] == "2027-01-30" and rolex["start_utc"] == "2027-01-30T18:40:00Z"   # the race, not the first day
    # Max: the confirmed headline beats the "considering" one; Albon's "future" and Larson's "ruled out" don't count,
    # Campbell and Zilisch are on the IMSA grid (regulars, whatever else they race), last year's recap is too old.
    assert [(g["name"], g["how"], g["from"]) for g in rolex["guests"]] == [("Max Verstappen", "news", ["f1"])]
    assert rolex["guests"][0]["title"].startswith("Max Verstappen confirms")


def test_quoted_drivers_later_editions_and_other_le_mans_races(tmp_path):
    s = _store(tmp_path)
    s.save("igtc", AdapterResult([_event("2027-n24", 2027, date(2027, 5, 27), "ADAC RAVENOL 24h Nürburgring")], [2027]))
    s.save("f1", AdapterResult([], [], [Entry("Max Verstappen", "Red Bull Racing"), Entry("Andrea Kimi Antonelli", "Mercedes")]))
    s.save("wec", AdapterResult([_event("2027-lm", 2027, date(2027, 6, 6), "24 Hours of Le Mans")], [2027]))
    s.save("indycar", AdapterResult([], [], [Entry("Sting Ray Robb", "Juncos")]))
    plan = _news("a", "Antonelli's Nurburgring 24 plan explained (and Verstappen's view)", ["Andrea Kimi Antonelli", "Max Verstappen"])
    bigraces.remember(s, [plan, _news("b", "Sting Ray Robb secures United Autosports Asian Le Mans seat", ["Sting Ray Robb"])], NOW)
    by = {r["id"]: r for r in bigraces.summary(s, NOW)}
    assert [g["name"] for g in by["n24"]["guests"]] == ["Andrea Kimi Antonelli"]   # Verstappen is only quoted
    assert by["lemans"]["guests"] == []                                         # the Asian Le Mans Series isn't Le Mans
    s.save_cached(bigraces.NEWS_KEY, [{**plan, "text": "Toto Wolff has cleared him to race it in 2028."}])
    assert next(r for r in bigraces.summary(s, NOW) if r["id"] == "n24")["guests"] == []   # that's the 2028 race


def test_guest_from_another_series_of_the_same_kind_is_not_one(tmp_path):
    s = _store(tmp_path)
    s.save("cup", AdapterResult([], [], [Entry("Kyle Larson", "Hendrick")]))   # Zilisch only on the IMSA grid now
    bigraces.remember(s, [_news("f", "AO Racing adds Connor Zilisch for Rolex 24", ["Connor Zilisch"])], NOW)
    rolex = next(r for r in bigraces.summary(s, NOW) if r["id"] == "rolex24")
    assert rolex["guests"] == []


def test_entry_list_guests_and_undated_races(tmp_path):
    s = _store(tmp_path)
    s.save("imsa", AdapterResult([_event("2027-rolex", 2027, date(2027, 1, 27), "Rolex 24 At Daytona",
                                         entrants=["Matt Campbell", "Max Verstappen", "Kyle Larson"])], [2027]))
    bigraces.remember(s, [_news("b", "Max Verstappen considering 2027 Daytona 24 Hours entry", ["Max Verstappen"])], NOW)
    races = bigraces.summary(s, NOW)
    rolex = next(r for r in races if r["id"] == "rolex24")
    # Entered beats "considering"; the headline still comes along (and puts him first among the entered).
    assert [(g["name"], g["how"]) for g in rolex["guests"]] == [("Max Verstappen", "entered"), ("Kyle Larson", "entered")]
    assert rolex["guests"][0]["title"].startswith("Max Verstappen considering")
    lemans = next(r for r in races if r["id"] == "lemans")
    assert lemans["status"] == "tba" and lemans["usually"] == "June"
    assert [r["id"] for r in races].index("rolex24") < [r["id"] for r in races].index("lemans")   # calendar order
    assert bigraces.for_event(s, "imsa", "2027-rolex", NOW)["id"] == "rolex24"
    assert bigraces.for_event(s, "imsa", "2027-roar", NOW) is None


class _Pusher:
    def __init__(self):
        self.sent = []

    async def send(self, sub, payload):
        self.sent.append(payload)
        return "ok"


def test_alerts_baseline_then_entered_then_the_day_before(tmp_path, monkeypatch):
    s = _store(tmp_path)
    p = _Pusher()
    a = alerts.Alerts(s, p, "https://lo.test")
    people = [{"email": "x", "subs": [{"sub": {}, "endpoint": "e"}], "prefs": {k: True for k in alerts.KINDS},
               "series": set(), "enabled": set(), "follows": {"max verstappen"}}]
    monkeypatch.setattr(a, "people", lambda: people)
    s.save("imsa", AdapterResult([_event("2027-rolex", 2027, date(2027, 1, 27), "Rolex 24 At Daytona", entrants=["Kyle Larson"])], [2027]))
    assert asyncio.run(a.on_bigraces(NOW)) == 0                       # first run: what's already entered is the baseline
    s.save("imsa", AdapterResult([_event("2027-rolex", 2027, date(2027, 1, 27), "Rolex 24 At Daytona",
                                         entrants=["Kyle Larson", "Max Verstappen"])], [2027]))
    assert asyncio.run(a.on_bigraces(NOW)) == 1
    assert p.sent[-1]["title"] == "Max Verstappen is entered for the Rolex 24 at Daytona"
    assert p.sent[-1]["body"].endswith("· Jan 27–31")
    assert bigraces.span("2027-01-30", "2027-02-02") == "Jan 30 – Feb 2"
    assert asyncio.run(a.on_bigraces(NOW)) == 0                       # once
    eve = datetime(2027, 1, 29, 15, tzinfo=timezone.utc)              # the day before race day (Jan 30)
    assert asyncio.run(a.on_bigraces(eve.replace(hour=8))) == 0       # too early in the day
    assert asyncio.run(a.on_bigraces(eve)) == 1 and p.sent[-1]["title"] == "Tomorrow: Max Verstappen at the Rolex 24 at Daytona"
    assert asyncio.run(a.on_bigraces(eve)) == 0
