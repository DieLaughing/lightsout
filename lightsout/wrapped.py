"""Season Wrapped: each person's racing year in Lights Out. Built to screenshot.

From what the app keeps: race Pick'em (duels and podium calls, lightsout/picks.py), the Reaction test's best start,
who and what you follow, and the champions of the series you follow (from the standings). It opens by itself at
midnight on Dec 24 (Eastern) with the sibling apps' year-end pages, shows a card on Home until Jan 10 and then lives on
in Settings until next year's replaces it. Nothing is fetched to build it.
"""
from __future__ import annotations

import os
from collections import defaultdict
from datetime import date, datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
UNLOCK = (12, 24)
BANNER_UNTIL = (1, 10)
ANNOUNCE = (9, 21)          # the "it's here" push: 9 AM to 9 PM on Dec 24, never at night
FIRST_YEAR = 2026
SERIES_NAMES = {"f1": "Formula 1", "cup": "NASCAR Cup", "indycar": "IndyCar"}


def _today(now: datetime | None = None) -> date:
    return (now or datetime.now(EASTERN)).astimezone(EASTERN).date()


def wrap_year(now: datetime | None = None) -> int | None:
    """The year whose Wrapped is open, or None before the first one. LIGHTSOUT_WRAPPED_SHOW=1 opens this year's early
    (for trying it on a staging copy)."""
    t = _today(now)
    if os.environ.get("LIGHTSOUT_WRAPPED_SHOW") == "1":
        return t.year if t.month >= 7 else t.year - 1
    y = t.year if (t.month, t.day) >= UNLOCK else t.year - 1
    return y if y >= FIRST_YEAR else None


def banner(now: datetime | None = None) -> bool:
    t = _today(now)
    return wrap_year(now) is not None and ((t.month, t.day) >= UNLOCK or (t.month, t.day) <= BANNER_UNTIL
                                           or os.environ.get("LIGHTSOUT_WRAPPED_SHOW") == "1")


def announce_due(now: datetime | None = None) -> str | None:
    t = (now or datetime.now(EASTERN)).astimezone(EASTERN)
    if (t.month, t.day) == UNLOCK and ANNOUNCE[0] <= t.hour < ANNOUNCE[1]:
        return f"wrapped:{t.year}"
    return None


def _picks(store, year: int) -> list[dict]:
    return [dict(r) for r in store.read().execute(
        "SELECT p.email, p.series, p.event_key, p.kind, p.slot, p.name, p.lock, p.outcome, p.points, r.name AS race, r.start "
        "FROM race_pick p JOIN pick_race r ON r.series=p.series AND r.event_key=p.event_key "
        "WHERE r.season=? AND p.outcome IS NOT NULL ORDER BY r.start", (year,))]


def has_year(store, email: str, year: int) -> bool:
    """Whether this person's Wrapped has anything in it (who the "it's here" push goes to)."""
    st = store.settings(email) or {}
    return bool(any(r["email"] == email for r in _picks(store, year)) or any(r["email"] == email for r in store.reactions())
                or st.get("follows"))


def build(store, email: str, names: dict[str, str], year: int, champions: list[dict]) -> dict:
    """One person's year. `champions`: [{series, name, label, driver, points, done}] for the series they follow, worked
    out by the app from the standings (done = the season is over)."""
    st = store.settings(email) or {}
    rows = [r for r in _picks(store, year) if r["email"] in names]
    mine = [r for r in rows if r["email"] == email]
    out: dict = {"year": year, "name": names.get(email, email.split("@")[0])}

    if mine:
        duels = [r for r in mine if r["kind"] == "duel" and r["outcome"] in ("won", "lost")]
        locks = [r for r in duels if r["lock"]]
        exact = [r for r in mine if r["kind"] == "podium" and (r["points"] or 0) >= 2]
        best_call = min(exact, key=lambda r: (r["slot"], r["start"]), default=None)   # an exact winner beats an exact P3
        per_race = defaultdict(int)
        for r in mine:
            per_race[(r["series"], r["event_key"], r["race"])] += r["points"] or 0
        (bs, _, brace), bpts = max(per_race.items(), key=lambda kv: kv[1])
        tables = []
        for series in sorted({r["series"] for r in mine}):
            pts = defaultdict(int)
            for r in rows:
                if r["series"] == series:
                    pts[r["email"]] += r["points"] or 0
            order = sorted(pts.items(), key=lambda kv: (-kv[1], names.get(kv[0], kv[0]).lower()))
            tables.append({"series": series, "name": SERIES_NAMES.get(series, series.upper()), "pts": pts[email],
                           "place": next(i for i, (e, _) in enumerate(order, 1) if e == email), "of": len(order)})
        out["pickem"] = {
            "races": len(per_race), "pts": sum(r["points"] or 0 for r in mine),
            "duels": {"won": sum(1 for r in duels if r["outcome"] == "won"), "lost": sum(1 for r in duels if r["outcome"] == "lost")},
            "locks": {"won": sum(1 for r in locks if r["outcome"] == "won"), "lost": sum(1 for r in locks if r["outcome"] == "lost")},
            "exact": len(exact),
            "best_call": {"name": best_call["name"], "slot": best_call["slot"], "race": best_call["race"],
                          "series": best_call["series"]} if best_call else None,
            "best_race": {"race": brace, "series": bs, "pts": bpts},
            "tables": sorted(tables, key=lambda t: (t["place"], -t["pts"])),
        }

    reacts = [r for r in store.reactions() if r["email"] in names]
    me = next((r for r in reacts if r["email"] == email), None)
    if me:
        out["reaction"] = {"best_ms": me["best_ms"], "tries": me["tries"],
                           "place": next(i for i, r in enumerate(reacts, 1) if r["email"] == email), "of": len(reacts)}

    follows = [f["name"] for f in st.get("follows") or [] if f.get("name")]
    out["follows"] = follows
    out["champions"] = champions
    out["empty"] = not mine and not me and not follows
    return out
