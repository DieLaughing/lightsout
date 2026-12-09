"""Big races: the one-off races everyone tunes in for (data/bigraces.yaml), and who's dropping in for them.

Each race's next edition comes from the stored schedules (the first of its series with an event whose name matches),
so dates, places and sessions are the ones the rest of the app shows. A guest is a driver racing it from another kind
of racing (series.category: an F1 driver at the Rolex 24, a NASCAR driver at the Indy 500), found two ways:
  * entry lists (event_entry: Le Mans, Spa, the Nürburgring 24...): an entrant whose grid elsewhere is another kind
  * the news: a headline naming the race and the driver (kept in the cache table under NEWS_KEY for NEWS_DAYS, longer
    than the News page's 30 days, since signings are announced months ahead). Headlines that rule it out ("why
    Verstappen has ruled out the Indy 500", "hopes for a future entry") don't count; ones that only say it might
    happen ("considering", "report:") count as `maybe`.
A driver who also races the race's own series (a GTWCE regular at Spa) is never a guest.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import yaml

from . import places
from .follow import normalise
from .models import EVENT, RACE, RALLY_DAY, SPRINT
from .names import _word, fold, surname
from .series import BY_ID

DATA = Path(__file__).resolve().parent / "data" / "bigraces.yaml"
NEWS_KEY = "bigraces:news"
NEWS_DAYS = 400
EDITION_DAYS = 300     # news older than this before the start belongs to an earlier edition
RECENT_DAYS = 10       # a finished race stays on the list this long ("just happened")
SOON_DAYS = 60         # Home shows a big race from this many days out
RACING = (RACE, SPRINT, RALLY_DAY, EVENT)

NOT_GOING = re.compile(r"\b(rul(e|es|ed|ing) out|won'?t|will not|not (to )?(race|racing|return|be)|turns? down|rejects?|"
                       r"no plans|denies|pulls? out|withdraws?|future|one day|some ?day|dream|regrets?|missed)\b", re.I)
MAYBE = re.compile(r"\b(consider(s|ed|ing)?|eyes?|eyeing|hopes?|hoping|could|may|might|rumou?r(s|ed)?|report:?|"
                   r"reportedly|talks?|open to|wants?|keen|linked|set to discuss|in line)\b", re.I)


_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _month(usually: str) -> int:
    """0-11 for the month a race is usually held ("May or June" = May), 12 when unknown."""
    word = (usually or "").split(" ")[0]
    return _MONTHS.index(word) if word in _MONTHS else 12


@lru_cache(maxsize=1)
def races() -> list[dict]:
    rows = yaml.safe_load(DATA.read_text()) or []
    return [{**r, "series": list(r["series"]), "_event": re.compile(r["event"], re.I),
             "_head": re.compile(r["headline"], re.I) if r.get("headline") else None} for r in rows]


def headline_series() -> list[tuple[str, str]]:
    """(series, headline regex) for news.py: a story naming a big race belongs to that race's (first) series too."""
    return [(r["series"][0], r["headline"]) for r in races() if r.get("headline")]


def remember(store, items: list[dict], now: datetime | None = None) -> int:
    """Keeps the news items whose headline names a big race and a driver (for the guest lists). Returns how many were new."""
    now = now or datetime.now(timezone.utc)
    cut = (now - timedelta(days=NEWS_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    hit = store.cached(NEWS_KEY)
    kept = {m["id"]: m for m in (hit[0] if hit else []) if m["time"] >= cut}
    before = len(kept)
    changed = False
    for n in items:   # a story still in its feed is filed again: its tags (and fields) stay current, as News does
        if n["time"] < cut or not n.get("drivers") or not any(r["_head"] and r["_head"].search(fold(n["title"])) for r in races()):
            continue
        row = {k: n.get(k) for k in ("id", "time", "title", "text", "url", "source", "drivers")}
        changed |= kept.get(n["id"]) != row
        kept[n["id"]] = row
    if changed or not hit or {m["id"] for m in hit[0]} != kept.keys():
        store.save_cached(NEWS_KEY, sorted(kept.values(), key=lambda m: m["time"], reverse=True))
    return len(kept) - before


def _at(name: str, title: str) -> int:
    """Where the headline names the driver (full name or surname), or -1."""
    t = fold(title)
    m = _word(name).search(t) or (len(surname(name)) >= 3 and _word(surname(name)).search(t))
    return m.start() if m else -1


def _subjects(title: str, drivers: list[str], race: dict) -> list[str]:
    """The drivers a headline is about: named before the race ("Verstappen to contest the Daytona 24 Hours"), or
    the first one named ("Alonso says Dakar is on his mind"). Not someone quoted after it ("...plan (and
    Verstappen's view)")."""
    where = {d: _at(d, title) for d in drivers}
    named = sorted((at, d) for d, at in where.items() if at >= 0)
    race_at = race["_head"].search(fold(title))
    race_at = race_at.start() if race_at else len(title)
    return [d for at, d in named if at < race_at or d == named[0][1]]


def _later_only(n: dict, season: int) -> bool:
    """A story that only names years after this edition's ("eyes a 2028 Nürburgring outing") is about a later one."""
    years = {int(y) for y in re.findall(r"\b(20\d\d)\b", f"{n['title']} {n.get('text') or ''}")}
    return bool(years) and season not in years and min(years) > season


def _matching(store, sid: str, race: dict) -> list[dict]:
    return [dict(e) for e in store.read().execute("SELECT key, name, venue, country, season, start_day, COALESCE(end_day, start_day) AS end_day "
                                                  "FROM event WHERE series=? AND start_day IS NOT NULL ORDER BY start_day", (sid,))
            if race["_event"].search(e["name"])]


def _editions(store, race: dict) -> list[dict]:
    """Every stored edition of the race (oldest first): its first series' events whose name matches, with the other
    listed series that hold the same race (same name pattern, overlapping days) under `also`."""
    sid, found = next(((sid, f) for sid in race["series"] if (f := _matching(store, sid, race))), (None, []))
    others = {o: _matching(store, o, race) for o in race["series"] if o != sid}
    return [{**e, "series": sid, "also": [{"series": o, "event_key": x["key"]} for o, xs in others.items() for x in xs
                                          if x["start_day"] <= e["end_day"] and x["end_day"] >= e["start_day"]]} for e in found]


def _race_start(store, ev: dict) -> dict:
    """The edition's first race session: when the green flag falls (else its first day)."""
    s = store.read().execute(f"SELECT start_utc, day FROM session WHERE series=? AND event_key=? AND kind IN ({','.join('?' * len(RACING))}) "
                             "ORDER BY sort_utc LIMIT 1", (ev["series"], ev["key"], *RACING)).fetchone()
    return {"start_utc": s["start_utc"] if s else None, "day": (s["day"] if s else None) or ev["start_day"]}


def _grids(store) -> dict[str, set[str]]:
    by: dict[str, set[str]] = {}
    for g in store.entries():
        by.setdefault(normalise(g["name"]), set()).add(g["series"])
    return by


def _from(series: set[str], race: dict) -> list[str]:
    """The series someone races outside the race's own kind of racing ([] when they're a regular of the race's series)."""
    own = set(race["series"])
    if series & own:
        return []
    kinds = {BY_ID[s].category for s in own if s in BY_ID}
    return [s for s in BY_ID if s in series and BY_ID[s].category not in kinds]


RANK = {"entered": 0, "news": 1, "maybe": 2}


def guests(store, race: dict, ev: dict, prev_end: str | None, grids: dict[str, set[str]], kept: list[dict]) -> list[dict]:
    """Who's dropping in: entrants first, then the news (newest headline at the surest level per driver)."""
    out: dict[str, dict] = {}
    for sid, key in [(ev["series"], ev["key"]), *((a["series"], a["event_key"]) for a in ev["also"])]:
        for (name,) in store.read().execute("SELECT name FROM event_entry WHERE series=? AND event_key=?", (sid, key)):
            if (frm := _from(grids.get(normalise(name), set()), race)):
                out.setdefault(normalise(name), {"name": name, "from": frm, "how": "entered"})
    lo = max(prev_end or "", (date.fromisoformat(ev["start_day"]) - timedelta(days=EDITION_DAYS)).isoformat())
    for n in sorted(kept, key=lambda n: n["time"], reverse=True):   # newest first
        if not race["_head"] or not (lo < n["time"][:10] <= ev["end_day"]) or not race["_head"].search(fold(n["title"])) \
                or NOT_GOING.search(n["title"]) or _later_only(n, ev["season"]):
            continue
        how = "maybe" if MAYBE.search(n["title"]) else "news"
        for d in _subjects(n["title"], n["drivers"], race):
            k = normalise(d)
            if not (frm := _from(grids.get(k, set()), race)):
                continue
            g = out.get(k)
            if g and (g.get("title") and RANK[g["how"]] <= RANK[how]):
                continue   # already have a headline at least this sure (and newer)
            out[k] = {"name": g["name"] if g else d, "from": frm, "how": "entered" if g and g["how"] == "entered" else how,
                      "title": n["title"], "url": n["url"], "source": n.get("source"), "time": n["time"]}
    rows = sorted(out.values(), key=lambda g: g["name"])
    rows.sort(key=lambda g: g.get("time") or "", reverse=True)   # newest headline first...
    return sorted(rows, key=lambda g: RANK[g["how"]])            # ...within entered, news, maybe


def summary(store, now: datetime | None = None) -> list[dict]:
    """Every big race's current edition (on now, coming up within a year, or finished in the last RECENT_DAYS), in date
    order, with its guests. Shared and read-only: kept until the schedules, the kept headlines or the day change."""
    if now:
        return _summary(store, now)
    now = datetime.now(timezone.utc)
    hit = store.cached(NEWS_KEY)
    return store._memoised("bigraces", (now.date(), hit[1] if hit else None), lambda: _summary(store, now))


def _summary(store, now: datetime) -> list[dict]:
    today = now.date().isoformat()
    since = (now.date() - timedelta(days=RECENT_DAYS)).isoformat()
    until = (now.date() + timedelta(days=370)).isoformat()
    grids, hit = _grids(store), store.cached(NEWS_KEY)
    kept = hit[0] if hit else []
    out = []
    for race in races():
        eds = _editions(store, race)
        for i, ev in enumerate(eds):
            if ev["end_day"] < since or ev["start_day"] > until:
                continue
            if ev["end_day"] < today and any(x["start_day"] >= today for x in eds[i + 1:]):
                continue   # last year's is done and this year's is on file: show the next one
            start = _race_start(store, ev)
            status = "done" if ev["end_day"] < today else "now" if ev["start_day"] <= today else "soon" \
                if (date.fromisoformat(ev["start_day"]) - now.date()).days <= SOON_DAYS else "later"
            place = places.for_event(ev.get("venue"), ev["name"])
            out.append({"id": race["id"], "name": race["name"], "kind": race["kind"], "about": race["about"],
                        "usually": race.get("usually") or "", "series": ev["series"], "also": ev["also"], "event_key": ev["key"], "event": ev["name"],
                        "season": ev["season"], "start_day": ev["start_day"], "end_day": ev["end_day"], **start,
                        "place": place["label"] if place else ev.get("venue") or ev.get("country") or "", "status": status,
                        "guests": guests(store, race, ev, eds[i - 1]["end_day"] if i else None, grids, kept)})
            break
        else:   # next edition not in the schedules yet: on the list with the month it's usually held
            out.append({"id": race["id"], "name": race["name"], "kind": race["kind"], "about": race["about"],
                        "series": race["series"][0], "event_key": "", "also": [], "status": "tba", "usually": race.get("usually") or "",
                        "start_day": "", "end_day": "", "guests": []})
    # Calendar order; a race without dates yet sits mid-way through the month it's usually held.
    soon = lambda r: r["start_day"] or f"{now.year + (_month(r['usually']) + 1 < now.month)}-{_month(r['usually']) + 1:02d}-15"
    return sorted(out, key=soon)


def span(start: str, end: str) -> str:
    """"Jan 27–31", "Jan 30 – Feb 2" (for alerts)."""
    a, b = date.fromisoformat(start), date.fromisoformat(end or start)
    if a == b:
        return f"{a:%b} {a.day}"
    return f"{a:%b} {a.day}–{b.day}" if a.month == b.month else f"{a:%b} {a.day} – {b:%b} {b.day}"


def for_event(store, series: str, event_key: str, now: datetime | None = None) -> dict | None:
    """The big race an event page is about (any of its series), or None."""
    return next((r for r in summary(store, now) if (r["series"], r["event_key"]) == (series, event_key)
                 or any((a["series"], a["event_key"]) == (series, event_key) for a in r["also"])), None)
