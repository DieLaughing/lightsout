"""Racing news for News and Home's Top stories: free RSS feeds, tagged with series, drivers and teams.

Motorsport.com has one feed per series, so its stories arrive knowing their series; the mixed feeds
(RACER, The Race, Motorsport.com's GT feed) get series from a series the headline names ("2027 IndyCar season"),
else the text, else from whoever the story mentions. We link out and never copy articles.

cluster() folds the same story from several outlets into one item (the first to publish it) with the others under
`also`, so News and Home's Top stories show each story once; repeats() keeps news alerts to one a story.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape

from .adapters.base import get_text
from .names import Tagger, fold

log = logging.getLogger("lightsout.news")

MS = "https://www.motorsport.com/rss/{}/news/"
NASCAR = ["cup", "noaps", "truck"]
# (feed url, source label, series the feed is about or None for mixed, series to search for names)
FEEDS = [
    (MS.format("f1"), "Motorsport.com", ["f1"], ["f1"]),
    (MS.format("f2"), "Motorsport.com", ["f2"], ["f2"]),
    (MS.format("fia-f3"), "Motorsport.com", ["f3"], ["f3"]),
    (MS.format("f1-academy"), "Motorsport.com", ["f1a"], ["f1a"]),
    (MS.format("formula-e"), "Motorsport.com", ["fe"], ["fe"]),
    (MS.format("indycar"), "Motorsport.com", ["indycar"], ["indycar"]),
    (MS.format("wec"), "Motorsport.com", ["wec"], ["wec"]),
    (MS.format("nascar-cup"), "Motorsport.com", ["cup"], NASCAR),
    (MS.format("nascar-truck"), "Motorsport.com", ["truck"], NASCAR),
    (MS.format("wrc"), "Motorsport.com", ["wrc"], ["wrc"]),
    (MS.format("motogp"), "Motorsport.com", ["motogp"], ["motogp"]),
    (MS.format("moto2"), "Motorsport.com", ["moto2"], ["moto2"]),
    (MS.format("moto3"), "Motorsport.com", ["moto3"], ["moto3"]),
    (MS.format("imsa"), "Motorsport.com", ["imsa"], ["imsa"]),
    (MS.format("wsbk"), "Motorsport.com", ["wsbk"], ["wsbk"]),
    (MS.format("dakar"), "Motorsport.com", ["w2rc"], ["w2rc"]),
    # All GT racing (GT4 America, IMSA GTD...): stories join a GT series only when they name someone on its grid.
    (MS.format("gt"), "Motorsport.com", None, None),
    # The series' own posts: no NLS grid to tag from, so names are looked up across every series (Verstappen in F1).
    ("https://www.nuerburgring-langstrecken-serie.de/language/en/feed/", "NLS", ["nls"], None),
    ("https://news.formulad.com/feed/", "Formula DRIFT", ["fd"], ["fd"]),
    ("https://www.autosport.com/rss/feed/f1", "Autosport", ["f1"], ["f1"]),
    ("https://racer.com/feed/", "RACER", None, None),
    ("https://www.the-race.com/feed/", "The Race", None, None),
    ("https://dirtfish.com/feed/", "DirtFish", ["wrc"], ["wrc", "ara"]),
]


# A series named outright in a mixed feed's story. Looked for in the headline first, then the text.
NAMED = [
    ("f1", r"\bF1\b|Formula 1\b|Formula One"), ("f2", r"\bF2\b|Formula 2\b"), ("f3", r"\bF3\b|Formula 3\b"),
    ("f1a", r"F1 Academy"), ("fe", r"Formula E\b"), ("indycar", r"\bIndyCar|\bIndy 500|Indianapolis 500"),
    ("wec", r"\bWEC\b|World Endurance|(?<!Petit )Le Mans\b"),
    ("imsa", r"\bIMSA\b|Rolex 24|Daytona 24|24 Hours of Daytona|Petit Le Mans|Sebring 12|12 Hours of Sebring"),
    ("cup", r"\bNASCAR\b|Cup Series"), ("noaps", r"O.Reilly Auto Parts Series|Xfinity Series"), ("truck", r"Truck Series"),
    ("wrc", r"\bWRC\b|World Rally Championship|Rallye Monte|Rally Finland|Safari Rally"), ("motogp", r"\bMotoGP\b"),
    ("moto2", r"\bMoto2\b"), ("moto3", r"\bMoto3\b"), ("wsbk", r"\bWorldSBK\b|World Superbike"),
    ("w2rc", r"\bDakar\b"), ("gtwce", r"GT World Challenge Europe"), ("gtwcam", r"GT World Challenge America"),
    ("igtc", r"Intercontinental GT|Bathurst 12|Spa 24"), ("nls", r"\bNLS\b|N.rburgring Langstrecken"),
    ("fd", r"Formula DRIFT|Formula D\b"),
]
_NAMED = [(sid, re.compile(rx)) for sid, rx in NAMED]

# The big one-off races drivers cross over for (Verstappen at the Rolex 24, Alonso at the Dakar). A headline naming one
# puts the story in that race's series too, whatever feed it came from, and in the home series of any guest in it.
BIG_RACES = [
    ("imsa", r"Rolex 24|Daytona 24|24 Hours of Daytona|Sebring 12|12 Hours of Sebring|Petit Le Mans"),
    ("wec", r"(?<!Petit )Le Mans\b"), ("indycar", r"\bIndy 500|Indianapolis 500"), ("cup", r"Daytona 500"),
    ("w2rc", r"\bDakar\b"), ("igtc", r"Bathurst 12|Spa 24|24 Hours of Spa"),
]
_BIG_RACES = [(sid, re.compile(rx)) for sid, rx in BIG_RACES]
NASCAR_ALL = {"cup": NASCAR}   # "NASCAR" alone could be any of its three national series: names decide


def named_series(text: str) -> list[str]:
    return [sid for sid, rx in _NAMED if rx.search(text)]


def _clean(s: str) -> str:
    s = unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.split(r"\bThe post\b|\bContinue reading\b|\bRead more\b", s)[0]
    return re.sub(r"\s+", " ", s).strip()


def _item(title: str, text: str, link: str, when: str, source: str, series: list[str] | None, scope: list[str] | None,
          tagger: Tagger) -> dict | None:
    named = []
    if series is None and scope is None:   # a mixed feed: a series it names outright narrows who it can be about
        named = named_series(title) or named_series(text)
        if named:
            scope = sorted({x for sid in named for x in NASCAR_ALL.get(sid, [sid])})
            series = [sid for sid in named if sid != "cup"] or None   # NASCAR: the drivers say which series
    big = [sid for sid, rx in _BIG_RACES if rx.search(title)]
    drivers, teams = tagger.tag(f"{title} {text}", scope, anywhere=bool(series is not None and (named or big)))
    tagged = sorted({s for d in drivers for s in tagger.people[d]} & set(scope or tagger.people_series()))
    found = sorted(set(series or []) | set(tagged)) or (tagger.team_series(teams) if series is None else []) \
        or (["cup"] if "cup" in named else [])   # "NASCAR" and no driver: the Cup Series
    head = fold(title)
    in_head = [d for d in drivers if d in tagger.last_re and tagger.last_re[d].search(head)] if big else []
    if in_head:   # a headline driver going to a big race: one with no race there brings their own series along
        guests = {s for d in in_head if not tagger.people[d] & set(big) for s in tagger.people[d]}
        found = sorted(set(found) | set(big) | guests)
    if not found:
        return None  # a mixed feed's story about a series we don't cover (IMSA, MotoGP...)
    return {"id": "news:" + hashlib.sha1(link.encode()).hexdigest()[:16], "time": when, "title": title,
            "text": text, "url": link, "source": source, "series": found, "drivers": drivers, "teams": teams}


def parse(xml: str, source: str, series: list[str] | None, scope: list[str] | None, tagger: Tagger) -> list[dict]:
    root = ET.fromstring(xml)
    out = []
    for item in root.iter("item"):
        title = _clean(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        text = _clean(item.findtext("description") or "")[:320]
        try:
            when = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            continue
        if x := _item(title, text, link, when, source, series, scope, tagger):
            out.append(x)
    return out


F1A_NEWS = "https://www.f1academy.com/Latest"


def parse_f1a(page: str, tagger: Tagger) -> list[dict]:
    """F1 ACADEMY's own stories (no RSS): the Latest page's Next.js data lists the newest 21."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    out = []
    for a in json.loads(m.group(1))["props"]["pageProps"]["pageData"].get("items") or []:
        stamp = (a.get("updatedAt") or a.get("realUpdatedAt") or "")[:19]
        if not a.get("id") or not a.get("slug") or not stamp:
            continue
        x = _item(" ".join(a["title"].split()), _clean(a.get("description") or a.get("metaDescription") or "")[:320],
                  f"https://www.f1academy.com/Latest/{a['id']}/{a['slug']}", stamp + "Z", "F1 ACADEMY", ["f1a"], ["f1a"], tagger)
        if x:
            out.append(x)
    return out


async def fetch_all(tagger: Tagger) -> tuple[list[dict], dict[str, str | None]]:
    """Every feed; returns (items, {source url: error or None})."""
    items, status = [], {}
    for url, source, series, scope in FEEDS:
        try:
            items += parse(await get_text(url), source, series, scope, tagger)
            status[url] = None
        except Exception as exc:  # one broken feed never stops the rest
            log.warning("news feed %s failed: %r", url, exc)
            status[url] = f"{type(exc).__name__}: {exc}"[:200]
    try:
        items += parse_f1a(await get_text(F1A_NEWS), tagger)
        status[F1A_NEWS] = None
    except Exception as exc:
        log.warning("news page %s failed: %r", F1A_NEWS, exc)
        status[F1A_NEWS] = f"{type(exc).__name__}: {exc}"[:200]
    return items, status


# ---- one story, several outlets -----------------------------------------------------------------
STOP = {"with", "from", "that", "this", "after", "before", "into", "over", "about", "their", "they", "have", "will",
        "says", "said", "what", "when", "were", "been", "more", "than", "just", "only", "being", "still", "first",
        "season", "race", "racing", "driver", "drivers", "team", "teams", "year", "2026", "2027", "news", "could", "would",
        "gets", "takes", "makes", "gives", "sets", "goes", "back", "next", "last", "ahead", "amid", "like", "much"}
SAME_WITHIN = 36 * 3600   # seconds: the same story published by another outlet within a day and a half


def _words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{4,}", fold(title).lower()) if w not in STOP}


def cluster(items: list[dict]) -> list[dict]:
    """News items (newest first) with the same story from other outlets folded in: the earliest copy leads and the
    others go under `also` ({source, url, title}). Same story, from different outlets within SAME_WITHIN = headlines
    sharing 3+ words and half of the shorter one's, or naming the same two or more drivers and sharing a third of the
    shorter one's other words. Driver names don't count as shared words (every Qatar story names Russell and
    Antonelli), and stories naming different drivers are never one story (two crew-chief changes)."""
    name_words = lambda i: {w for d in i["drivers"] for w in _words(d)}
    groups: list[list[dict]] = []
    recent: list[list[dict]] = []   # groups whose lead is within SAME_WITHIN of the item being placed
    for i in sorted(items, key=lambda i: i["time"]):            # oldest first: the first to publish leads
        t = datetime.strptime(i["time"], "%Y-%m-%dT%H:%M:%SZ").timestamp()
        w, ds = _words(i["title"]) - name_words(i), set(i["drivers"])
        recent = [g for g in recent if t - g[0]["_t"] <= SAME_WITHIN]
        for g in recent:
            lead = g[0]
            if any(x["source"] == i["source"] for x in g) or (ds and lead["_d"] and not ds & lead["_d"]):
                continue
            shared = len(w & lead["_w"])
            if not shared:
                continue
            small = min(len(w), len(lead["_w"]))
            if (shared >= 3 and shared >= small / 2) or \
               (len(ds) >= 2 and ds == lead["_d"] and shared >= small / 3):
                g.append(i)
                break
        else:
            g = [{**i, "_w": w, "_t": t, "_d": ds}]
            groups.append(g)
            recent.append(g)
    out = []
    for g in groups:
        lead = {k: v for k, v in g[0].items() if k not in ("_w", "_t", "_d")}
        if len(g) > 1:
            lead["also"] = [{"source": x["source"], "url": x["url"], "title": x["title"]} for x in g[1:]]
            lead["series"] = sorted({s for x in g for s in x["series"]})
            lead["drivers"] = sorted({d for x in g for d in x["drivers"]})
            lead["teams"] = sorted({d for x in g for d in x["teams"]})
        out.append(lead)
    out.sort(key=lambda i: i["time"], reverse=True)
    return out


def repeats(items: list[dict], recent: list[dict]) -> set[str]:
    """Ids among `items` (just arrived) that are another copy of a story: one already known (in `recent`, so already
    alerted or skipped), or that came in with an earlier copy in the same batch. The news alert goes out once a story."""
    fresh = {i["id"] for i in items}
    pool = {i["id"]: i for i in [*recent, *items] if i.get("time")}
    by_url = {i["url"]: i["id"] for i in pool.values()}
    out = set()
    for g in cluster(list(pool.values())):
        ids = [g["id"], *(by_url[a["url"]] for a in g.get("also", []))]
        known = any(x not in fresh for x in ids)
        out |= {x for x in ids if x in fresh and (known or x != g["id"])}
    return out
