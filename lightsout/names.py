"""Which drivers and teams a piece of text is about. Used for news stories and race events.

Drivers come from the grids Lights Out already imports (the entry table). A full name always matches;
a surname alone matches only when exactly one person in the relevant series has it, it isn't also an everyday
word, and it isn't part of a team or car make named in the text ("Arrow McLaren" isn't Daan Arrow, "Aston
Martin" isn't Armide Martín, "Andretti" is the team). Grid rows that aren't people (a car make in the driver
column, a one-word name) are left out. Teams come from data/teams.yaml (grids say "RB F1 Team", stories say
"Racing Bulls"). A story about a driver also counts for their team.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

TEAMS_FILE = Path(__file__).resolve().parent / "data" / "teams.yaml"
GROUP = {"cup": "nascar", "noaps": "nascar", "truck": "nascar"}   # series sharing one team list
SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}
# Surnames that are also ordinary words: "power unit", "a late block". These need the full name.
COMMON = {"Bell", "Hill", "Love", "Power", "Young", "Price", "Gray", "Wood", "Block", "Rose", "Day", "Little",
          "Brown", "White", "Green", "Black", "King", "Hunt", "Ware", "Dye", "Rice", "Lane", "Hand", "Cook",
          "Moss", "Mills", "Small", "Strong", "Long", "Major", "Page", "Burton", "Jones", "Smith", "Evans", "Daly"}


# Car makes: some entry lists put them where the drivers go, and stories use them as team names.
MAKES = ["Acura", "Alpine", "Aston Martin", "Audi", "Bentley", "BMW", "Cadillac", "Chevrolet", "Citroen", "Corvette", "Dodge",
         "Ferrari", "Ford", "Genesis", "Ginetta", "Honda", "Hyundai", "IRC", "KTM", "Lamborghini", "Lexus", "Maserati",
         "McLaren", "Mercedes", "Mercedes-AMG", "Nissan", "Peugeot", "Porsche", "Skoda", "Toyota"]
_MAKES = {m.lower() for m in MAKES}


def is_person(name: str) -> bool:
    """A grid row that names a person: two words or more, and not a car make ("Audi", "Aston Martin")."""
    n = fold(name or "").strip()
    return len(n.split()) >= 2 and n.lower() not in _MAKES


def fold(s: str) -> str:
    """Strip accents, keep case: 'Pérez' -> 'Perez'."""
    return unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode()


def surname(name: str) -> str:
    parts = [p for p in name.replace("(C)", "").split() if p]
    while len(parts) > 1 and parts[-1].lower() in SUFFIXES:
        parts.pop()
    return parts[-1] if parts else ""


def _word(s: str) -> re.Pattern:
    return re.compile(r"(?<![\w-])" + re.escape(fold(s)) + r"(?![\w-])")


def _title_case(t: str) -> bool:
    """Headline Case Like This: capitals say nothing about names there."""
    words = re.findall(r"[A-Za-z]{4,}", t)
    return len(words) >= 3 and sum(w[0].isupper() for w in words) >= 0.7 * len(words)


def _alone(t: str, m: re.Match, titled: bool) -> bool:
    """A surname standing for its driver, not a first name ("Mark Hughes" isn't van der Mark): in sentence case,
    the next word isn't another capitalised name."""
    return titled or not re.match(r"\s+[A-Z][a-z]", t[m.end():])


@lru_cache(maxsize=1)
def team_config() -> dict:
    return yaml.safe_load(TEAMS_FILE.read_text())


class Tagger:
    def __init__(self, entries: list[dict]):
        """entries: rows of the entry table (series, name, team, number)."""
        cfg = team_config()
        self.people: dict[str, set[str]] = {}             # driver name -> series they're in
        self.team_of: dict[tuple[str, str], str] = {}     # (series, driver) -> canonical team
        self.by_number: dict[tuple[str, str], str] = {}   # (series, car number) -> driver
        grid_to_team = {}
        for group, teams in cfg.items():
            for team, info in teams.items():
                for g in [team, *(info.get("grid") or [])]:
                    grid_to_team[(group, g)] = team
        for e in entries:
            name, series = e["name"], e["series"]
            if not is_person(name):
                continue
            self.people.setdefault(name, set()).add(series)
            team = grid_to_team.get((GROUP.get(series, series), e.get("team") or ""))
            if team:
                self.team_of[(series, name)] = team
            if e.get("number"):
                self.by_number[(series, str(e["number"]))] = name
        self.full = {n: _word(n) for n in self.people}
        self.last = {n: surname(n) for n in self.people}
        self.last_re = {n: _word(s) for n, s in self.last.items() if len(s) >= 4 and s not in COMMON}
        self.teams = []  # (group, canonical team, [patterns])
        for group, teams in cfg.items():
            for team, info in teams.items():
                self.teams.append((group, team, [_word(a) for a in {team, *(info.get("aliases") or [])}]))
        self.group_of: dict[str, set[str]] = {}   # canonical team -> its series groups
        for group, team, _ in self.teams:
            self.group_of.setdefault(team, set()).add(group)
        # Names a surname alone must not be read inside: every team name and alias in any series, and car makes.
        brands = {fold(a) for g in cfg.values() for team, info in g.items() for a in [team, *(info.get("aliases") or [])]}
        brands |= set(MAKES)
        self.brands = re.compile("|".join(r"(?<![\w-])" + re.escape(b) + r"(?![\w-])" for b in sorted(brands, key=len, reverse=True)))

    def tag(self, text: str, series: list[str] | None = None, anywhere: bool = False) -> tuple[list[str], list[str]]:
        """(drivers, teams) mentioned in text. `series` narrows the search when the source is single-series;
        with `anywhere`, full names still count from every series (a story naming F1 can be about an IMSA driver)."""
        t = fold(text)
        scope = set(series or [])
        candidates = [n for n, s in self.people.items() if not scope or s & scope]
        drivers = {n for n in (self.people if anywhere else candidates) if self.full[n].search(t)}
        # Surname alone: only if no other candidate shares it, and not inside a team or make ("Arrow McLaren").
        counts: dict[str, int] = {}
        for n in candidates:
            counts[self.last[n]] = counts.get(self.last[n], 0) + 1
        bare = self.brands.sub(lambda m: " " * len(m.group()), t)
        titled = _title_case(t)
        named_teams = {team for _, team, pats in self.teams if any(p.search(t) for p in pats)}
        shared: dict[str, list[str]] = {}
        for n in candidates:
            rx = self.last_re.get(n)
            if not rx or not any(_alone(bare, m, titled) for m in rx.finditer(bare)):
                continue
            if counts[self.last[n]] == 1:
                drivers.add(n)
            elif any(team in named_teams for (s, d), team in self.team_of.items() if d == n):
                shared.setdefault(self.last[n], []).append(n)
        # A surname two people share counts when the story names exactly one of their teams ("Hamilton" + "Ferrari").
        drivers |= {ns[0] for ns in shared.values() if len(ns) == 1}
        # A mixed-feed story: judge team names by the series of the drivers it mentions ("Penske" in a
        # NASCAR story is Team Penske, not Formula E's DS Penske).
        groups = {GROUP.get(s, s) for s in (scope or {x for d in drivers for x in self.people[d]})}
        teams = {team for group, team, pats in self.teams
                 if (not groups or group in groups) and any(p.search(t) for p in pats)}
        for n in drivers:
            for s in self.people[n] & (scope or self.people[n]):
                if (s, n) in self.team_of:
                    teams.add(self.team_of[(s, n)])
        return sorted(drivers), sorted(teams)

    def team_series(self, teams: list[str]) -> list[str]:
        """The one series the named teams point to, if they agree: for a mixed feed's story that names a team but no
        driver ("Vasseur says ... the Ferrari drivers"). Car makes count only as F1 teams ("Ford Racing" is no series)."""
        groups = set().union(*(self.group_of.get(x, set()) for x in teams if x.lower() not in _MAKES or "f1" in self.group_of.get(x, ())))
        return [{"nascar": "cup"}.get(g, g) for g in groups] if len(groups) == 1 else []

    def people_series(self) -> set[str]:
        return {s for ss in self.people.values() for s in ss}

    def driver_for_number(self, series: str, number: str) -> str | None:
        return self.by_number.get((series, str(number).lstrip("#")))

    def team_for(self, series: str, driver: str) -> str | None:
        return self.team_of.get((series, driver))

    def directory(self) -> dict:
        """Every driver and team, for the Wire's filter pickers."""
        teams: dict[str, set[str]] = {}
        for group, team, _ in self.teams:
            members = [s for s in ("cup", "noaps", "truck")] if group == "nascar" else [group]
            teams.setdefault(team, set()).update(members)
        return {"drivers": sorted(({"name": n, "series": sorted(s)} for n, s in self.people.items()), key=lambda d: d["name"]),
                "teams": sorted(({"name": t, "series": sorted(s)} for t, s in teams.items()), key=lambda d: d["name"])}
