"""Phase 3: name tagging, race events from each live feed, news parsing, settings on the account, alerts.
NASCAR fixtures are trimmed copies of the 2026-10-11 Cup race at Charlotte."""
import asyncio
import copy
import importlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

FIX = Path(__file__).parent / "fixtures"
ENTRIES = [
    {"series": "f1", "name": "Max Verstappen", "team": "Red Bull", "number": "3"},
    {"series": "f1", "name": "Lando Norris", "team": "McLaren", "number": "4"},
    {"series": "f1", "name": "Oscar Piastri", "team": "McLaren", "number": "81"},
    {"series": "f1", "name": "Isack Hadjar", "team": "RB F1 Team", "number": "6"},
    {"series": "indycar", "name": "Will Power", "team": "Andretti Global", "number": "26"},
    {"series": "cup", "name": "Kyle Larson", "team": "Chevrolet", "number": "5"},
    {"series": "noaps", "name": "Kyle Larson", "team": "Chevrolet", "number": "88"},
    {"series": "cup", "name": "Joey Logano", "team": "Ford", "number": "22"},
    {"series": "fe", "name": "Mitch Evans", "team": "JAGUAR TCS RACING", "number": "9"},
]


def load(name):
    return json.loads((FIX / name).read_text())


# ---- tagging ------------------------------------------------------------------------------
def test_tagging_full_names_surnames_and_teams():
    from lightsout.names import Tagger
    t = Tagger(ENTRIES)
    assert t.tag("Verstappen jokes as Red Bull phases in a new engineer", ["f1"]) == (["Max Verstappen"], ["Red Bull Racing"])
    assert t.tag("Hadjar on the Racing Bulls seat", ["f1"]) == (["Isack Hadjar"], ["Racing Bulls"])
    assert t.tag("Larson wins again", ["cup"])[0] == ["Kyle Larson"]  # same person in two series counts once
    # "Power" is also an everyday word: needs the full name.
    assert t.tag("New power unit rules for 2027", ["indycar"])[0] == []
    assert t.tag("Will Power to Andretti", ["indycar"])[0] == ["Will Power"]


def test_mixed_feed_team_follows_the_drivers_series():
    from lightsout.names import Tagger
    t = Tagger(ENTRIES)
    drivers, teams = t.tag("Logano looks for a boost with Team Penske")
    assert drivers == ["Joey Logano"] and teams == ["Team Penske"]  # not Formula E's DS Penske


def test_surname_not_read_inside_a_team_make_or_first_name():
    from lightsout.names import Tagger
    t = Tagger(ENTRIES + [{"series": "gtwce", "name": "Daan Arrow", "team": "Winward Racing", "number": "48"},
                          {"series": "wrc", "name": "Armide Mart\u00edn", "team": "Skoda", "number": "40"},
                          {"series": "truck", "name": "Adam Andretti", "team": "Toyota", "number": "1"},
                          {"series": "wsbk", "name": "Michael van der Mark", "team": "BMW", "number": "60"},
                          {"series": "igtc", "name": "Audi", "team": "Team MPC", "number": "2"}])
    assert t.tag("Penske keeps pace with Arrow McLaren and Andretti")[0] == []
    assert t.tag("Heart of Racing confirms Aston Martin line-up")[0] == []
    assert t.tag("Audi signs a new driver")[0] == []                    # a car make in an entry list isn't a person
    assert t.tag("Mark Hughes: Alan Jones terrified rivals and was perfect for Williams")[0] == []   # a first name
    assert t.tag("Arrow takes GT pole")[0] == ["Daan Arrow"]             # the surname alone still works


def test_shared_surname_settled_by_the_team_named():
    from lightsout.names import Tagger
    t = Tagger(ENTRIES + [{"series": "f1", "name": "Lewis Hamilton", "team": "Ferrari", "number": "44"},
                          {"series": "gtwce", "name": "Damien Hamilton", "team": "Garage 59", "number": "58"}])
    assert t.tag("As Ferrari tensions simmer, Hamilton doubles down")[0] == ["Lewis Hamilton"]
    assert t.tag("Hamilton doubles down")[0] == []                       # two Hamiltons, no team: can't tell


def test_mixed_feed_follows_the_series_its_headline_names():
    from lightsout import news
    from lightsout.names import Tagger
    t = Tagger(ENTRIES + [{"series": "imsa", "name": "Colton Herta", "team": "Andretti", "number": "98"},
                          {"series": "gtwce", "name": "Jake Power", "team": "X", "number": "1"}])
    a = news._item("Team Penske eyes the 2027 IndyCar season", "", "https://x/1", "2026-11-30T10:00:00Z", "RACER", None, None, t)
    assert a["series"] == ["indycar"]
    b = news._item("Herta gets another Cadillac F1 practice", "Colton Herta drives FP1 again.", "https://x/2", "2026-11-30T10:00:00Z", "The Race", None, None, t)
    assert b["series"] == ["f1"] and b["drivers"] == ["Colton Herta"]   # full names count from any series
    c = news._item("Vasseur says frustration has built up between the Ferrari drivers", "", "https://x/3",
                   "2026-11-30T10:00:00Z", "RACER", None, None, t)
    assert c["series"] == ["f1"]                                          # a team only one series has
    d = news._item("NASCAR's return to the Chase was the right call", "", "https://x/4", "2026-11-30T10:00:00Z", "RACER", None, None, t)
    assert d["series"] == ["cup"]


def test_big_race_headline_adds_its_series_and_the_guests_own():
    from lightsout import news
    from lightsout.names import Tagger
    t = Tagger(ENTRIES + [{"series": "imsa", "name": "Matt Campbell", "team": "Porsche", "number": "6"},
                          {"series": "f1", "name": "Fernando Alonso", "team": "Aston Martin", "number": "14"},
                          {"series": "gtwce", "name": "Max Verstappen", "team": "Verstappen Racing", "number": "3"}])
    item = lambda title, text, source, series, scope: news._item(title, text, "https://x/" + title, "2026-12-02T10:00:00Z",
                                                                 source, series, scope, t)
    # An F1 feed's story about Daytona: IMSA too.
    a = item("Max Verstappen names the main challenge of racing in the Daytona 24 Hours", "", "Motorsport.com", ["f1"], ["f1"])
    assert a["series"] == ["f1", "gtwce", "imsa"] and a["drivers"] == ["Max Verstappen"]
    # The IMSA feed's copy: the guest is tagged (full name from any series) and brings his own series.
    b = item("Max Verstappen confirms Daytona 24 Hours entry", "Max Verstappen will race a Mercedes.", "Motorsport.com", ["imsa"], ["imsa"])
    assert b["series"] == ["f1", "gtwce", "imsa"] and b["drivers"] == ["Max Verstappen"]
    c = item("Alonso, Loeb join Aston Martin for 2027 Dakar Rally", "", "Autosport", ["f1"], ["f1"])
    assert c["series"] == ["f1", "w2rc"]
    # A regular at the race adds nothing; neither does a big race with no driver in the headline.
    d = item("Matt Campbell joins Riley for the Rolex 24", "", "Motorsport.com", ["imsa"], ["imsa"])
    assert d["series"] == ["imsa"]
    e = item("Team adds investors, including an Indy 500 winner", "Max Verstappen fan.", "Motorsport.com", ["cup"], ["cup"])
    assert e is None or e["series"] == ["cup"]
    # "Petit Le Mans" is IMSA, not Le Mans.
    assert news.named_series("Petit Le Mans preview") == ["imsa"]
    assert news.named_series("Verstappen to tackle Daytona 24 Hours") == ["imsa"]


def test_cluster_folds_the_same_story_from_other_outlets():
    from lightsout import news
    n = lambda id, src, title, time, drivers=(): {"id": id, "source": src, "title": title, "time": time, "url": f"https://x/{id}",
                                                  "series": ["f1"], "drivers": list(drivers), "teams": []}
    items = [n("a", "Autosport", 'Wolff critical of "all show, no substance" mooted Cadillac TWG sale', "2026-11-30T14:56:30Z"),
             n("b", "Motorsport.com", '"All show, no substance" - Toto Wolff critical of mooted Cadillac TWG sale', "2026-11-30T14:59:35Z"),
             n("c", "Motorsport.com", "Marc Marquez to race golden Ducati on MotoGP farewell", "2026-11-30T10:00:00Z", ["Marc Marquez"]),
             n("d", "The Race", "Marquez to test for Ducati two days after retirement", "2026-11-30T11:00:00Z", ["Marc Marquez"]),
             n("e", "Autosport", "Racing Bulls keeps Lawson and Lindblad for 2027", "2026-11-29T09:00:00Z", ["Liam Lawson", "Arvid Lindblad"]),
             n("f", "RACER", "Liam Lawson retained by Racing Bulls alongside Arvid Lindblad", "2026-11-29T10:00:00Z", ["Liam Lawson", "Arvid Lindblad"]),
             n("g", "Autosport", "Wolff critical of mooted Cadillac TWG sale, again", "2026-11-30T15:30:00Z")]
    out = news.cluster(items)
    by = {i["id"]: i for i in out}
    assert [a["source"] for a in by["a"]["also"]] == ["Motorsport.com"]    # the first to publish leads
    assert "b" not in by and "c" in by and "d" in by                       # same driver, different story: both stay
    assert [a["url"] for a in by["e"]["also"]] == ["https://x/f"]
    assert "g" in by                                                       # an outlet never merges with itself


# ---- race control classification -------------------------------------------------------------
def test_race_control_classification():
    from lightsout.live.events import car_numbers, classify, tidy
    assert classify("FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 4 (NOR) - CAUSING A COLLISION") == "penalty"
    assert classify("TURN 1 INCIDENT INVOLVING CARS 4 (NOR) AND 81 (PIA) UNDER INVESTIGATION") == "investigation"
    assert classify("SAFETY CAR DEPLOYED", "SafetyCar") == "caution"
    assert classify("CHEQUERED FLAG", "Flag", "CHEQUERED") is None  # not a red flag
    assert classify("RED FLAG", "Flag", "RED") == "red_flag"
    assert classify("DRS ENABLED", "Drs") is None
    assert classify("YELLOW IN TRACK SECTOR 7", "Flag", "YELLOW") is None
    assert car_numbers("INCIDENT INVOLVING CARS 4 (NOR) AND 81 (PIA)") == ["4", "81"]
    assert tidy("FIA STEWARDS: CAR 4 (NOR)").startswith("FIA stewards: car 4 (NOR)")


def test_f1_events_from_feed_changes():
    from lightsout.live.f1 import F1State
    st = F1State()
    st.apply("SessionInfo", {"Key": 1, "Type": "Race", "Name": "Race", "Meeting": {"Name": "Test GP"}})
    st.apply("DriverList", {"3": {"FullName": "MAX VERSTAPPEN"}, "4": {"FullName": "LANDO NORRIS"}})
    st.apply("SessionStatus", {"Status": "Started"})
    st.apply("TimingData", {"Lines": {"3": {"Position": "1"}, "4": {"Position": "2"}}})
    assert st.log.take() == []  # the first picture after connecting isn't news
    st.apply("RaceControlMessages", {"Messages": [{"Utc": "2026-10-11T12:00:00", "Lap": 5, "Category": "Other",
                                                   "Message": "FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 4 (NOR)"}]})
    st.apply("TimingData", {"Lines": {"4": {"Position": "1"}, "3": {"Position": "2"}}})
    st.apply("LapCount", {"CurrentLap": 6})
    st.apply("TimingData", {"Lines": {"3": {"Retired": True}}})
    st.apply("SessionStatus", {"Status": "Finished"})
    kinds = [(e["kind"], e["names"]) for e in st.log.take()]
    assert ("penalty", ["Lando Norris"]) in kinds
    assert ("lead", ["Lando Norris"]) in kinds
    assert ("retired", ["Max Verstappen"]) in kinds
    assert any(k == "result" for k, _ in kinds)


def test_nascar_events_cautions_notes_and_outs():
    from lightsout.live.nascar import NascarState
    feed = load("nascar_feed.json")
    st = NascarState("cup")
    early = copy.deepcopy(feed)
    early["flag_state"], early["lap_number"], early["stage"] = 1, 70, {"stage_num": 1}
    for v in early["vehicles"]:
        v["status"] = 1
    st.apply(early)
    st.apply(feed)
    st.apply_flags(load("nascar_flags.json"))
    st.apply_notes(load("nascar_notes.json"))
    ev = st.log.take()
    cautions = [e for e in ev if e["kind"] == "caution"]
    assert any("incident turn 4" in e["text"] and e["numbers"] == ["54", "6"] for e in cautions)  # not "4" from "turn 4"
    assert any(e["kind"] == "retired" for e in ev) and any(e["kind"] == "result" for e in ev)
    notes = [e for e in ev if e["kind"] == "note"]
    assert notes and not any(e["important"] for e in notes)  # play-by-play stays off the Wire
    again = NascarState("cup")
    again.apply(early)
    again.apply_flags(load("nascar_flags.json"))
    assert {e["id"] for e in again.log.take() if e["kind"] == "caution"} == {e["id"] for e in cautions}  # stable ids


def test_indycar_dnf_with_reason():
    from lightsout.live.indycar import IndyState
    def feed(status, flag="GREEN", lap="10"):
        return {"timing_results": {"heartbeat": {"SessionType": "R", "currentFlag": flag, "lapNumber": lap, "EventID": "1",
                                                 "EventSessionID": "2", "eventName": "Test", "SessionName": "Race"},
                                   "Item": [{"rank": 1, "no": "26", "firstName": "Will", "lastName": "Power", "status": "Active"},
                                            {"rank": 2, "no": "19", "firstName": "Dennis", "lastName": "Hauger",
                                             "status": status, "comment": "Contact"}]}}
    st = IndyState()
    st.apply(feed("Active"))
    st.apply(feed("DNF", flag="YELLOW", lap="11"))
    ev = st.log.take()
    assert any(e["kind"] == "retired" and "(Contact)" in e["text"] for e in ev)
    assert any(e["kind"] == "caution" for e in ev)


# ---- news ------------------------------------------------------------------------------------
def test_news_parse_tags_and_drops_uncovered_series():
    from lightsout import news
    from lightsout.names import Tagger
    xml = """<rss><channel>
      <item><title>Verstappen wins in Singapore</title><link>https://x.test/a</link>
        <description><![CDATA[<p>Red Bull's driver held off Norris.</p>The post appeared first]]></description>
        <pubDate>Sun, 11 Oct 2026 14:00:00 GMT</pubDate></item>
      <item><title>Supercars: van Gisbergen's old team wins at Bathurst</title><link>https://x.test/b</link><pubDate>Sun, 11 Oct 2026 14:00:00 GMT</pubDate></item>
    </channel></rss>"""
    items = news.parse(xml, "RACER", None, None, Tagger(ENTRIES))
    assert len(items) == 1  # a mixed feed's story about a series we don't cover is dropped
    a = items[0]
    assert a["series"] == ["f1"] and "Max Verstappen" in a["drivers"] and "Red Bull Racing" in a["teams"]
    assert a["text"] == "Red Bull's driver held off Norris." and a["time"] == "2026-10-11T14:00:00Z"


# ---- app: settings on the account, Wire filters ------------------------------------------------
@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    monkeypatch.setenv("LIGHTSOUT_DATA", str(tmp_path))
    monkeypatch.setenv("LIGHTSOUT_NO_REFRESH", "1")
    monkeypatch.setenv("LIGHTSOUT_ADMIN_EMAIL", "owner@example.com")
    from lightsout import access, app as app_module
    importlib.reload(access)
    app_module = importlib.reload(app_module)
    monkeypatch.setattr(access, "email_from", lambda headers: "owner@example.com")
    from fastapi.testclient import TestClient
    with TestClient(app_module.app) as c:
        yield c, app_module


def test_settings_keep_only_what_was_sent(app_client):
    c, _ = app_client
    assert c.get("/api/me").json()["settings"] is None  # the browser's copy moves in on first visit
    c.put("/api/settings", json={"follows": [{"name": "Lia Block"}], "series": ["f1", "nope"]})
    st = c.get("/api/me").json()["settings"]
    assert st == {"follows": [{"name": "Lia Block"}], "series": ["f1"]}  # no empty "kinds" overwriting defaults
    c.put("/api/settings", json={"show": {"wec": "qualifying", "cup": "races", "nope": "races", "f1": "all", "f2": "x"}})
    assert c.get("/api/me").json()["settings"]["show"] == {"wec": "qualifying", "cup": "races"}  # all = no entry


def test_wire_filters(app_client):
    c, mod = app_client
    mod.store.add_news([{"id": "n1", "time": (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "title": "Norris news", "url": "https://x/1",
                         "source": "S", "series": ["f1"], "drivers": ["Lando Norris"], "teams": ["McLaren"]}])
    mod.store.add_events([{"id": "e1", "series": "cup", "time": "2099-10-11T10:00:00Z", "kind": "caution", "important": True,
                           "text": "Caution, lap 5", "drivers": [], "teams": []},
                          {"id": "e2", "series": "cup", "time": "2099-10-11T10:00:01Z", "kind": "note", "important": False,
                           "text": "#5 leads", "drivers": [], "teams": []}])
    assert {i["id"] for i in c.get("/api/wire").json()} == {"n1", "e1"}  # notes stay off the Wire
    assert [i["id"] for i in c.get("/api/wire?series=cup").json()] == ["e1"]
    assert [i["id"] for i in c.get("/api/wire?team=McLaren").json()] == ["n1"]
    c.put("/api/settings", json={"follows": [{"name": "Lando Norris"}]})
    assert [i["id"] for i in c.get("/api/wire?mine=1").json()] == ["n1"]


def test_wire_shows_each_story_once_and_stored_tags_follow_the_feed(app_client):
    c, mod = app_client
    now = datetime.now(timezone.utc)
    t = lambda m: (now - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ")
    story = lambda id, src, m: {"id": id, "time": t(m), "title": "Nike joins F1 as apparel partner", "url": f"https://x/{id}",
                                "source": src, "series": ["f1"], "drivers": [], "teams": []}
    mod.store.add_news([story("s1", "Autosport", 30), story("s2", "Motorsport.com", 20)])
    got = c.get("/api/wire?kind=news").json()
    assert [i["id"] for i in got] == ["s1"] and got[0]["also"][0]["source"] == "Motorsport.com"
    assert mod.store.add_news([{**story("s1", "Autosport", 30), "series": ["f1", "f1a"]}]) == []   # not new...
    assert next(n for n in mod.store.news() if n["id"] == "s1")["series"] == ["f1", "f1a"]        # ...but retagged


# ---- alerts ------------------------------------------------------------------------------------
class FakePusher:
    def __init__(self):
        self.sent = []

    async def send(self, sub, payload):
        self.sent.append(payload)
        return "ok"


def _alerts(tmp_path, follows):
    from lightsout import alerts
    from lightsout.db import Store
    store = Store(tmp_path / "a.db")
    store.set_status("fan@x.com", "approved")
    store.save_settings("fan@x.com", {"follows": [{"name": n} for n in follows]})
    store.add_push("fan@x.com", {"endpoint": "https://push.test/1", "keys": {"p256dh": "k", "auth": "a"}}, "t")
    with store.conn:
        store.conn.executemany("INSERT INTO entry (series, name, team, number) VALUES (?,?,?,?)",
                               [(e["series"], e["name"], e["team"], e["number"]) for e in ENTRIES])
    p = FakePusher()
    return alerts.Alerts(store, p, "https://lo.test"), p


def _event(kind, drivers=(), series="f1", minutes_ago=1, eid=None):
    from datetime import datetime, timedelta, timezone
    t = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": eid or f"{series}:{kind}:{minutes_ago}", "series": series, "kind": kind, "text": f"{kind} text",
            "time": t, "drivers": list(drivers), "teams": [], "important": True}


def test_alerts_personal_and_race_wide(tmp_path):
    al, p = _alerts(tmp_path, ["Lando Norris"])
    asyncio.run(al.on_events([_event("penalty", ["Lando Norris"]), _event("penalty", ["Max Verstappen"], eid="other"),
                              _event("caution", eid="sc"), _event("caution", series="cup", eid="cupsc")]))
    titles = [x["title"] for x in p.sent]
    assert any("Lando Norris: penalty" in t for t in titles)
    assert not any("Max Verstappen" in t for t in titles)          # not followed
    assert sum("caution" in t.lower() or "F1:" in t for t in titles) == 1  # F1 caution yes, NASCAR caution no
    asyncio.run(al.on_events([_event("penalty", ["Lando Norris"])]))
    assert len(p.sent) == len(titles)                               # never twice


def test_alerts_skip_old_history(tmp_path):
    al, p = _alerts(tmp_path, ["Lando Norris"])
    asyncio.run(al.on_events([_event("retired", ["Lando Norris"], minutes_ago=90)]))
    assert p.sent == []  # a reconnect replays history; that isn't news


def test_alerts_respect_switches(tmp_path):
    al, p = _alerts(tmp_path, ["Lando Norris"])
    al.store.save_settings("fan@x.com", {"follows": [{"name": "Lando Norris"}], "notify": {"incidents": False}})
    asyncio.run(al.on_events([_event("penalty", ["Lando Norris"])]))
    assert p.sent == []


def test_nascar_timing_results_fill_last_race_until_official_results():
    from lightsout.adapters.nascar import parse_timing_results
    feed = {"vehicles": [
        {"running_position": 2, "laps_completed": 266, "delta": -1, "status": 1, "vehicle_number": "20", "vehicle_manufacturer": "Tyt",
         "driver": {"full_name": "Christopher Bell (C)"}},
        {"running_position": 1, "laps_completed": 267, "status": 1, "vehicle_number": "19", "vehicle_manufacturer": "Tyt",
         "driver": {"full_name": "Chase Briscoe (C)"}},
        {"running_position": 3, "laps_completed": 76, "status": 3, "vehicle_number": "5", "vehicle_manufacturer": "Chv",
         "driver": {"full_name": "Kyle Larson"}},
    ]}
    feed["vehicles"].append({"running_position": 4, "laps_completed": 267, "delta": 4.9, "status": 1, "vehicle_number": "12",
                             "vehicle_manufacturer": "Frd", "driver": {"full_name": "Ryan Blaney"}})
    feed["vehicles"][1]["delta"] = 0
    rows = parse_timing_results(feed)
    assert [(r.pos, r.name, r.team, r.time) for r in rows] == [
        ("1", "Chase Briscoe", "#19 · Toyota", "Winner"),
        ("2", "Christopher Bell", "#20 · Toyota", "1 lap down"),
        ("3", "Kyle Larson", "#5 · Chevrolet", "Out (lap 76)"),
        ("4", "Ryan Blaney", "#12 · Ford", "+4.900"),
    ]


def test_places_labels_and_every_track_has_a_town():
    from lightsout import places, weather
    for p in weather.places():
        assert p.get("town") and str(p.get("cc")) in places.COUNTRIES, p["name"]
        assert isinstance(p.get("region", ""), str), p["name"]  # YAML reads a bare ON / NO as true / false: quote them
    lab = {p["name"]: places.label(p) for p in weather.places()}
    assert lab["Michelin Raceway Road Atlanta"] == "Braselton, GA"
    assert lab["Phillip Island"] == "Phillip Island, VIC"
    assert lab["Red Bull Ring"] == "Spielberg, Austria"
    assert lab["Marina Bay"] == "Singapore"  # town = country: said once
    assert lab["Canadian Tire Motorsport Park"] == "Bowmanville, ON"
    assert places.for_event("Misano Circuit Sic 58", "Pirelli Emilia-Romagna Round")["name"] == "Misano"
    assert places.for_event("Indianapolis Raceway Park", "Indianapolis: Midwest Mayhem")["name"].startswith("Lucas Oil")
    assert places.for_event("Road America", "Road America")["slug"] == "road-america"
    assert 590 < places.miles((33.75, -84.39), (30.13, -97.64)) < 860  # Atlanta to COTA, roughly


def test_track_page_and_home_setting(app_client):
    from datetime import datetime, timedelta, timezone
    from lightsout.models import AdapterResult, Event, Session
    c, mod = app_client
    soon = datetime.now(timezone.utc) + timedelta(days=3)
    for sid, name in (("indycar", "Grand Prix of Road America"), ("gtwcam", "Road America")):
        ev = Event(key=f"{soon.year}-ra", season=soon.year, name=name, venue="Road America",
                   sessions=[Session("race", "Race", "race", start=soon)]).normalised()
        mod.store.save(sid, AdapterResult([ev], [soon.year]))
    t = c.get("/api/track/road-america").json()
    assert t["label"] == "Elkhart Lake, WI" and {e["series"] for e in t["events"]} == {"indycar", "gtwcam"}
    assert len(t["sessions"]) == 2 and t["sessions"][0]["place"]["slug"] == "road-america"
    tracks = c.get("/api/tracks").json()
    assert any(x["slug"] == "road-america" and x["next"] for x in tracks)
    assert c.get("/api/track/nowhere").status_code == 404
    c.put("/api/settings", json={"home": {"label": "Ocala, FL", "lat": 29.18765, "lon": -82.1401}, "nearMiles": 500})
    st = c.get("/api/me").json()["settings"]
    assert st["home"] == {"label": "Ocala, FL", "lat": 29.19, "lon": -82.14} and st["nearMiles"] == 500
    c.put("/api/settings", json={"home": {"lat": "x"}, "nearMiles": 7})
    st = c.get("/api/me").json()["settings"]
    assert st["home"] is None and st["nearMiles"] == 300


def test_calendar_feed_follows_each_series_level(app_client):
    from datetime import datetime, timedelta, timezone
    from lightsout.models import AdapterResult, Event, Session
    c, mod = app_client
    soon = datetime.now(timezone.utc) + timedelta(days=3)
    ev = Event(key="x", season=soon.year, name="Test GP", sessions=[
        Session("p", "Practice 1", "practice", start=soon), Session("q", "Qualifying", "qualifying", start=soon + timedelta(hours=2)),
        Session("r", "Race", "race", start=soon + timedelta(days=1))]).normalised()
    mod.store.save("f1", AdapterResult([ev], [soon.year]))
    url = f"/cal/{mod.CAL_TOKEN}/f1.ics"
    count = lambda q="": c.get(url + q).text.count("BEGIN:VEVENT")
    assert count() == 3 and count("?show=f1:qualifying") == 2 and count("?show=f1:races") == 1
    assert count("?show=bogus") == 3


def test_reaction_leaderboard_keeps_the_best_and_refuses_impossible_starts(app_client, monkeypatch):
    c, mod = app_client
    monkeypatch.setattr(mod, "friend_names", lambda: {"owner@example.com": "owner", "pal@example.com": "Pal"})
    mod.store.save_reaction("pal@example.com", 190, "2026-11-10T20:00:00Z")
    assert c.post("/api/reaction", json={"ms": 250}).json()["me"] == {"rank": 2, "name": "owner", "ms": 250, "me": True}
    out = c.post("/api/reaction", json={"ms": 180}).json()      # a better one moves you up
    assert [(r["name"], r["ms"]) for r in out["top"]] == [("owner", 180), ("Pal", 190)] and out["players"] == 2
    assert c.post("/api/reaction", json={"ms": 300}).json()["me"]["ms"] == 180   # a slower one doesn't replace it
    assert c.post("/api/reaction", json={"ms": 40}).status_code == 422          # nobody reacts in 0.04 s
    assert c.post("/api/reaction", json={"ms": "x"}).status_code == 400
    assert "@" not in str(c.get("/api/reaction").json())                       # emails never leave the server


def test_a_name_inside_a_long_follow_needs_to_be_most_of_it():
    from lightsout.alerts import matches
    from lightsout.follow import normalise
    f = {normalise("Mercedes-AMG Team Verstappen Racing"), normalise("Oracle Red Bull Racing"), normalise("Norris")}
    assert matches(f, ["Mercedes"]) == []                      # not every Mercedes story
    assert matches(f, ["Red Bull Racing"]) == ["Red Bull Racing"]
    assert matches(f, ["Lando Norris"]) == ["Lando Norris"]


def test_stories_about_different_drivers_never_merge():
    from lightsout import news
    n = lambda id, src, title, drivers: {"id": id, "source": src, "title": title, "time": "2026-11-30T10:00:00Z",
                                         "url": f"https://x/{id}", "series": ["cup"], "drivers": drivers, "teams": []}
    out = news.cluster([n("a", "Motorsport.com", "Shane van Gisbergen gets new crew chief for 2027 NASCAR Cup season", ["Shane Van Gisbergen"]),
                        n("b", "RACER", "McDowell gets new crew chief as Doran returns to Spire for 2027 Cup season", ["Michael McDowell"])])
    assert len(out) == 2 and not any(i.get("also") for i in out)


def test_one_news_alert_per_story(tmp_path):
    al, p = _alerts(tmp_path, ["Lando Norris"])
    t = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    story = lambda id, src: {"id": id, "time": t, "title": "Lando Norris fears Mercedes on a different level in Qatar",
                             "url": f"https://x/{id}", "source": src, "series": ["f1"], "drivers": ["Lando Norris"], "teams": []}
    asyncio.run(al.on_news(al.store.add_news([story("n1", "RACER")])))
    assert len(p.sent) == 1
    asyncio.run(al.on_news(al.store.add_news([story("n2", "Motorsport.com"), story("n3", "Autosport")])))
    assert len(p.sent) == 1                                   # the other outlets' copies don't alert again
