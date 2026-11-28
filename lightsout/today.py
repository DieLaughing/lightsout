"""What's on today, for the public landing page (gamesinpints.com shows it as one line under the logo).

Only series, events, session names and start times: nothing about anyone who uses the app. Read from the saved
calendar, so a visit to the landing page never makes the app fetch anything.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import dakar
from .models import EVENT, QUALIFYING, RACE, RALLY_DAY, SPRINT
from .series import BY_ID

APP = "https://lightsout.gamesinpints.com/"
EASTERN = ZoneInfo("America/New_York")
RANK = {RACE: 0, SPRINT: 1, RALLY_DAY: 2, QUALIFYING: 3}   # the one session per event that the line names
MAX = 3
NEXT_DAYS = 60   # "Next:" looks this far ahead when nothing is on today


def clock(t: datetime) -> str:
    t = t.astimezone(EASTERN)
    return (t.strftime("%-I %p") if t.minute == 0 else t.strftime("%-I:%M %p")).replace(" ", "\u00a0")  # "7 PM" stays on one line


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _when(s: dict) -> datetime:
    return datetime.fromisoformat(s["start_utc"].replace("Z", "+00:00"))


def items(store, now: datetime | None = None) -> list[dict]:
    """[{"text", "href", "live"}]: today's Dakar stage, then up to MAX race weekends with a race, sprint, rally day or
    qualifying still to come today (Eastern), each by its biggest session ("F1: Abu Dhabi GP race, 8 AM")."""
    now = now or datetime.now(timezone.utc)
    out = []
    dk = dakar.summary(store, now)
    if dk and (st := dk.get("today")):
        where = ("" if not st.get("finish") else f", around {st['start']}" if st["start"] == st["finish"]
                 else f", {st['start']} to {st['finish']}")
        text = {"rest": f"Dakar: rest day in {st['start']}", "transfer": "Dakar: transfer day"}.get(st["kind"], f"Dakar: {st['label']}{where}")
        out.append({"text": text, "href": f"{APP}#/event/w2rc/{dk['event_key']}", "live": False})
    local = now.astimezone(EASTERN)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    best: dict[tuple, dict] = {}
    for s in store.sessions(_iso(start), _iso(start + timedelta(days=1))):
        series = BY_ID.get(s["series"])
        if not series or not series.default_on or s["kind"] not in RANK or not s.get("start_utc"):
            continue
        if _when(s).astimezone(EASTERN).date() != local.date() or (s.get("end_utc") or s["start_utc"]) < _iso(now):
            continue   # starts another day, or already over
        key = (s["series"], s["event_key"])
        if key not in best or RANK[s["kind"]] < RANK[best[key]["kind"]]:
            best[key] = s
    if not best and not out:
        return [n] if (n := upcoming(store, now)) else []
    for s in sorted(best.values(), key=_when)[:MAX]:
        live = _when(s) <= now
        event = (s.get("event_name") or "").replace("Grand Prix", "GP")
        what = s["name"] if s["kind"] == RALLY_DAY else s["kind"]
        out.append({"text": f"{BY_ID[s['series']].short}: {event} {what}, {'live now' if live else clock(_when(s))}",
                    "href": f"{APP}#/event/{s['series']}/{s['event_key']}", "live": live})
    return out


def upcoming(store, now: datetime) -> dict | None:
    """The next race day within NEXT_DAYS, for days with nothing on: its biggest race (series in display order, F1
    first), with the time when it's within a week ("Next: F1 Qatar GP, Sun Nov 29, 11 AM"), or a multi-day event
    like the Dakar starting ("Next: Dakar Rally starts Sat Jan 9")."""
    order = {sid: i for i, sid in enumerate(BY_ID)}
    found = []   # (Eastern date, series order, text, href)
    for s in store.sessions(_iso(now), _iso(now + timedelta(days=NEXT_DAYS))):
        series = BY_ID.get(s["series"])
        if not series or not series.default_on or s["kind"] not in (RACE, EVENT):
            continue
        href = f"{APP}#/event/{s['series']}/{s['event_key']}"
        if s["kind"] == EVENT:
            first = datetime.fromisoformat(s.get("event_start") or s["day"]).date()
            if first <= now.astimezone(EASTERN).date():
                continue   # already under way: not "next"
            found.append((first, order[s["series"]], f"Next: {s['event_name']} starts {first:%a %b} {first.day}", href))
        elif s.get("start_utc") and _when(s) > now:
            t = _when(s).astimezone(EASTERN)
            soon = f", {clock(t)}" if t - now.astimezone(EASTERN) < timedelta(days=7) else ""
            event = (s.get("event_name") or "").replace("Grand Prix", "GP")
            found.append((t.date(), order[s["series"]], f"Next: {series.short} {event}, {t:%a %b} {t.day}{soon}", href))
    if not found:
        return None
    day = min(f[0] for f in found)
    _, _, text, href = min(f for f in found if f[0] == day)
    return {"text": text, "href": href, "live": False}
