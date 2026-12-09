# Lights Out: how it works

Self-hosted racing schedule app: every series in one place, follows that find drivers wherever they race, live timing,
News (stories + race events), alerts, a calendar feed and US where-to-watch. These notes explain how every part works, where data comes from and the quirks of each source.

Operating rules shared with the sibling app (standards, speed budget, shared parts, ideas): docs/operating.md.
How the app moves (what animates, what must hold still, timings, rules for new UI): docs/motion.md, checked by
`.venv/bin/python tools/motioncheck.py` (PERF_CHROMIUM=/usr/bin/chromium locally; CI on every push).

## Shipping a feature (do this every time)
- Add an entry at the top of `lightsout/data/changes.yaml` (date, kind new|improved|fixed, title, text written for the
  people who use the app, link to try it). It feeds the What's new page (#/new), the dot on Settings and the home banner.
- `.venv/bin/python tools/changelog.py` rewrites CHANGELOG.md (a test fails if it's stale).
- `.venv/bin/python tools/release.py` creates/updates the day's GitHub Release (tag v<YYYY.MM.DD>) from the same
  entries; publishing a release builds the Docker image (.github/workflows/docker.yml).
- Tests: `.venv/bin/python -m pytest -q`. The follow-name matcher is web/match.js (node-testable).
- Speed budget: `.venv/bin/python tools/perfcheck.py` (needs `.venv/bin/pip install playwright` + a Chromium:
  `.venv/bin/playwright install chromium`, or PERF_CHROMIUM=/usr/bin/chromium). It runs tools/perf_server.py (the app
  seeded with made-up events, grids, standings and stories for every series, outside requests refused), opens it in a
  phone-sized Chromium with 200 ms added per request, and checks first visit < 1.5 s, revisits < 300 ms, API p95 <
  200 ms. CI runs it on every push and before every release image (blocks it; override: `tools/release.py
  --perf-override "why"`). Run it before staging.

## How it runs
- One container (Dockerfile), port 8787, all state in /data (SQLite, VAPID key, link secret, calendar token).
  Settings come from env vars: see .env.example. compose.yaml runs the published image (+ optional cloudflared).
- `./deploy.sh` (maintainers) rsyncs the source to a server over SSH, builds there and restarts; settings in deploy.env.
- `/` serves index.html with versioned asset URLs (Cloudflare caches .js otherwise). web/sw.js caches the shell and
  shows web/offline.html when the server can't be reached (Cloudflare 502/530).
- Source health (lightsout/health.py, one `sources` per process): Store.record_run (every series refresh and the
  news loop) and F1 live timing (connect / connection lost; cleared when the session's feed stops) report there. A
  source is down after 3+ failures over 10+ minutes with no success between (a failed series retries every 30 min, so
  about an hour; nobody trying for 3 h = not claimed); one success clears it. Every /api answer (ready-cache ones
  too) carries `X-Down` (ids); showDown() in web/app.js shows a bar under the menu bar with the series' short name and
  a Tell us link. Going down and coming back each send the owner one ntfy push. The app never answers 502/503/504 for
  a source problem (pages read saved data), so a broken source can't trigger web/offline.html.

## Speed and navigation (2026-10-13)
- Server: GZip on responses; gate() keeps finished, gzipped answers for READY_PATHS (same for everyone; /api/wire per
  person) for READY_TTL (30 s); /api/live, /api/events/, /api/story/ are never kept (they move during races). Requests
  over 0.5 s are logged ("slow request"). WAL + synchronous=NORMAL; the refresh loop (every 120 s) runs PASSIVE
  checkpoints on its own connection (Store.checkpoint) with automatic checkpoints off, so no request waits on one.
  Connections (lightsout/db.py Store): every write goes through `with store.tx():` on one write connection, one at a
  time (RLock; a tx() inside another joins it); reads use `store.read()`, each thread's own query_only connection.
  picks, dakar, bugs and the pages' own queries do the same (usage and slow keep their own connection). Until 2026-12
  everything shared one connection and most reads took no lock: a read overlapping a write could fail or come back
  half-read (Paddock and Home 500'd on 2026-12-06; tests/test_db_threads.py hammers it). _memoised takes the version
  before building, so a save landing mid-build can't leave old grids cached as new.
- Phone: api() keeps GET_CACHE; fast(path) waits up to FRESH_WAIT (150 ms) for fresh data, else draws the phone's copy
  and redraws once quietly (route(true): no animation) if it differs. prefetch() after startup and every 90 s (home
  sessions, News for the switched-on series and the News page's own view, standings, entries, names). Startup loads settings, What's new and the series list at once;
  /api/me goes out with series/config/What's new; the first follow-status load (FOLLOW_FIRST) is awaited with home's
  own data (other pages wait for it), later ones refresh behind the scenes. Home's get-the-app/alerts banner fills its
  slot after the page draws (BANNER keeps the last one). Pages fetch in parallel (series: standings + live + events;
  person: their News from the phone's copy of the person). showLoading() paints after 350 ms.
  Pages few people open load on demand (web/admin.js, web/wrapped.js, compare.js, welcome.js, start.js, dock.js),
  so a first visit only downloads app.js (~63 KB gzipped; at the speed check's 1600 kbps every 2 KB is ~10 ms).
- Navigation (menu bar, from Shots on Goal; index.html #top + #menu, web/app.js startBar/openMenu/brandLine/menuLines):
  one floating .navpill, at the bottom on phones by default (localStorage `navAt` = top|bottom, Settings > Display; an
  inline script in index.html sets html[data-nav] before the first paint), always on top at >= 900 px where the four
  main pages sit in the pill (Upcoming, Pick'em | name | Standings, Series; News is in the menu only, 2026-12) (.pill-link, underlined when active). Phone pill = Search, the name with brandLine()
  (a live session, followed series first, else the next timed session that counts and "in 2h 05m"; redrawn whenever
  /api/sessions lands and every 30 s), and the menu button. The menu (#menu) is full screen: the pages in big capitals,
  each with a line from the phone's own copies (menuLines: next session, News stories since `wireSeen` (about your follows first), the first
  follow's championship place, series switched on, unseen What's new); it reads upward from a bottom bar; Esc closes;
  view and footer go inert while it's open. The What's new dot sits on the menu button and the menu's Settings line.
  Gate pages add body.gated (just the name). Scrolling down slides the bar off its edge (.tucked), any scroll up
  brings it back. Page animation when a navigation's content lands in #view
  (Web Animations API): Rise (default; #view's blocks fade up 14 px, 35 ms apart, first 8 staggered, h1 un-blurs) or
  Slapshot (whole-pixel slide), per device in localStorage `motion` (Settings > Display); off with settings.animations
  = false or prefers-reduced-motion. backLink() has a chevron. Both from / like OpenUI's trip planner demo, as in SOG.
- Pills: liquid() stretches a highlight to the picked option (leading edge first, small overshoot, 380 ms): every switch (.series-pick, .tabs, .seg via placeSwitches). A MutationObserver that only reacts
  to changes touching a switch places pills once per frame (rAF), so a page built in steps is measured once (placing
  them synchronously cost ~45 ms on a first visit); placeSwitches drops its own mutation records and only writes when
  something changed (any class write wakes the observer: a switch with nothing picked froze SOG once). Redrawn
  switches are matched by option labels (pointerdown notes the spot being left, 1.5 s). While a pill slides the other
  options' outlines fade (.sliding); with a pill, options are see-through so it shows as it travels.
- In-page switches (data-swaps on the switch; standings series/tabs/classes, series tabs, Pick'em series and race
  arrows, Wire kinds/series): a capture-phase click on #view sets SWAP and lights the option at once; the hash change
  then skips scroll-to-top, the page animation and the bar reset, showLoading() stays away, and paint() morphs
  (idiomorph) so heading and pickers stay put; .swap regions dim while data loads and cross-fade back (settle(), no
  movement: a 6 px rise read as a bounce). #view keeps its height (min-height) until the next real page, so a shorter
  table can't pull the scroll up; scrollRowTo() scrolls the series row sideways only (scrollIntoView moved the page). A
  tap that never redraws un-dims after 4 s. Those pages bind listeners per draw with listen() (a morph keeps
  elements, so per-draw listeners would pile up).
- Search (#/search, web/app.js searchView): series, drivers, teams (/api/names) and tracks (/api/tracks, with the next
  race) filtered on the phone; accents/apostrophes/case ignored; under 3 hits adds names with a word whose
  match.js similarity >= 0.88 ("verstapen"). Followed names first.
- Shared-element morph (navigate() wraps hash changes in document.startViewTransition; docs/motion.md): going to an
  event, driver, team or series page (MORPH_PAGES), the tapped (or first on-screen) link to it and the new page's h1
  share view-transition-name "hero" (inline, cleared on vt.finished), and the h1 shrinks back into its link on the
  way back. In-page switches (SWAP, same pageOf) never morph. route() runs inside the callback with `morphing` set (no
  Rise), capped at MORPH_WAIT 800 ms; scroll-to-top happens inside it. Without the API, motion off or nothing on
  screen: plain route(). Checked in Chromium and Firefox; motioncheck has two morph cases.

## Access
- Cloudflare Access signs people in (one-time PIN) and passes a signed JWT; lightsout/access.py verifies it against the
  team's certs (LIGHTSOUT_ACCESS_TEAM / _AUD). Anyone with an email gets that far; the app keeps its own approved list
  (user/invite tables). The admin (LIGHTSOUT_ADMIN_EMAIL) is always approved.
- "Request access" pushes to ntfy (optional) with Approve/Deny buttons = single-use signed links at /act. Invite links
  (/invite/<code>) work for up to max_uses people (invite_use table; a group link can't re-admit someone denied or
  revoked; closing a used link sets max_uses to its use count) and an /admin page.
- Paths that must bypass Access (separate Access apps with a Bypass policy): /act (ntfy buttons), /cal (calendar apps),
  /icons, /manifest.webmanifest, /apple-touch-icon.png, /apple-touch-icon-precomposed.png (phones fetch home-screen
  icons without the sign-in cookie).
- Today feed for the landing page (GET /cal/today.json, lightsout/today.py, public under the /cal bypass): what's on
  today as short lines ({text, href, live}) that gamesinpints.com shows under its logo: today's Dakar stage, then up to
  3 race weekends with a race, sprint, rally day or qualifying still to come today (Eastern; default-on series only),
  each by its biggest session. With nothing on, "Next:" names the biggest race (series order, F1 first) on the next race
  day within 60 days, with the time when it's within a week, or a multi-day event starting. Series, events and times
  only; read from the saved calendar.
- LIGHTSOUT_LOCAL_EMAIL (alias LIGHTSOUT_DEV_EMAIL) skips Cloudflare and treats every request as that person: local
  runs and home-network installs only.

## Features and where they live
- Follows are names only (no series): /api/follow-status searches every grid (entry table) and published entry list
  (event_entry: WRC via its results API, WEC/Le Mans via the ACO API at api-he.lemans.org with Origin
  https://www.24h-lemans.com). first_seen marks "NEW" entries (14 days); a series' first import is the baseline.
  WRC/ARA/ERX/W2RC are pick-your-events: registration never confirms a session, only an event entry list does.
- Settings (follows, series, calendar kinds, alert switches) live in user.settings; PUT /api/settings keeps only the
  keys sent. New series are switched on once for people with a saved series list (settings.seenSeries,
  web/app.js switchOnNewSeries).
- Standings + last race: F1, F2, F3, F1 Academy, IndyCar, Formula E, GTWCE (Cups/classes as a class picker),
  WRC (WRC2/WRC3/Junior/Masters as a class picker),
  NASCAR. IndyCar publishes no team championship. NASCAR's official results (weekend feed) can lag a day or more;
  until then Last race comes from the race's final timing feed (live/feeds/series_<n>/<race>/live_feed.json),
  labelled unofficial. Standings tab (#/standings/<series>/<drivers|teams|last>) and series pages share
  standingsBody(). Pages reached from elsewhere get backLink() (history.back when the previous page was in the app).
- Team names (lightsout/teamnames.py, applied by refresh.py before saving grids and standings): a teams.yaml name in
  any case, or one of its `spell:` spellings, shows as that name; `grid:` is tagging-only (it merges separate entries
  such as Toyota WRT/WRT2). Stray whitespace is collapsed; "Rally1 · X" / "#24 · X" are tidied part by part. NASCAR
  standings rows become "#24 · <grid team> · <make>". F1 seats: f1.current_team() = the team in the latest race
  (a driver who swapped seats lists every team of the season in no promised order).
- News (#/wire; was the Race Wire, taken out of the menu bar 2026-12 after 2 visits in 6 weeks): stories
  (lightsout/news.py: Motorsport.com per series, Autosport, RACER, The Race, DirtFish, NLS; every 10 min) or race events
  (tabs Stories / Race events; the old mixed "All" is gone), then For you (mine=1) / All my series / one series (only
  series with stories, busiest first, one sideways row on phones); "Find a driver or team" is folded. /api/wire runs
  news.cluster(): the same story from other outlets (3+ shared headline words that aren't driver names and half of the
  shorter headline's, or the same 2+ drivers and a shared word, within 36 h, never two from one outlet, never two naming
  different drivers) folds into the
  first to publish it, the others under `also` ("Also in Autosport, RACER"); ~13% of stories. News alerts go out once a
  story (news.repeats in Alerts.on_news: a copy of a story already known in the last 36 h, or a later copy in the same
  batch, doesn't alert). Follow matching (alerts.matches, web isMine): a tag inside a longer follow counts only when
  it's 60%+ of it ("Mercedes" isn't "Mercedes-AMG Team Verstappen Racing"; "Red Bull Racing" is "Oracle Red Bull Racing"). Stored stories get their
  tags rewritten while still in their feed (Store.add_news), so tagging fixes reach them.
  Tagging (lightsout/names.py; grids + data/teams.yaml aliases): full names anywhere; a surname alone only when unique
  among the candidates, not an everyday word, not inside a team name/alias or car make (names.MAKES: "Arrow McLaren",
  "Aston Martin", "Andretti" the team) and, in sentence-case text, not followed by another capitalised word ("Mark
  Hughes"); a surname two people share counts when the story names exactly one of their teams ("Hamilton" + "Ferrari").
  Grid rows that aren't people (one word, a make: IGTC entry lists put the make in its own column) are skipped
  (names.is_person, also in gtwce.parse_entry_list). Mixed feeds (RACER, The Race, Motorsport.com GT): a series the
  headline names (news.NAMED: "IndyCar", "IMSA", "F1"...; else the text) sets the series and narrows surname matches,
  full names still count from any series; no driver found = the one series its teams point to (Tagger.team_series;
  makes only as F1 teams), or Cup for "NASCAR".
  Big races (news.BIG_RACES: Rolex 24/Daytona 24, Sebring 12, Petit Le Mans, Le Mans, Indy 500, Daytona 500, Dakar,
  Bathurst 12, Spa 24): a headline naming one plus a driver named in the headline adds that race's series, from any
  feed (single-series feeds look up full names from every series then); a headline driver with no entry in that series
  is a guest and adds their own series too (Verstappen's Daytona stories = F1 + GTWCE + IMSA). Series names alone in a
  single-series feed's headline add nothing ("F1 ACADEMY", "F2 title bid" would tag half the feeder stories).
- Home in chapters (2026-12, web/app.js homeView + chapHead/numberChapters/weekendChapter/yoursLine; end of
  web/style.css): 01 This weekend / On now / Next up (the weekend card, live timing, the Dakar card, Also on now; the line
  names the series on track up to that Sunday and your driver's place), 02 Your drivers (Following + "In the news about
  them" = Top stories that are yours), 03 Big races, 04 Around the paddock (winter cards + the other Top stories), 05
  Upcoming. Each = section.chap-sec with a number, a title and a line; a chapter with nothing in it isn't drawn (big
  races and the paddock's stories can arrive after the page draws: the section starts hidden and numberChapters()
  renumbers). Every other visible chapter gets .band, a full-width background (box-shadow spread + clip-path, so no
  sideways scroll). Wide-screen Home rules match main:has(#upcoming) (#upcoming is inside a chapter now).
- Top stories (Home, web/app.js topStories): up to 4 stories from the last 48 h of /api/wire?kind=news for the
  switched-on series: about your follows +4, a followed series +1.5, +1 per other outlet (max 3), minus an hour/12.
  Cards link straight to the article ("About Max Verstappen" when it's a follow); "All news ›" opens News. A side-
  scroller on phones, a grid with a mouse.
- Following on Home (web/app.js heroCards): one or two cards = the big team-colour cards; three or more (ROWS_FROM) =
  compact rows (.frow: the big card's faded surname behind it, chip, name, team, "P2 · 316 pts · 4 wins · −111 to the leader", last 10 rounds of form bars;
  bars and team hidden under 420 px; two or three columns with a mouse). "Next:" is left off when it's the weekend
  card's race (it said the same race on every F1 follow). 2026-11-30: 10 of 11 people followed nobody.
- Weekend card pick with nothing followed: the earliest session's meeting (same place, within 4 days) leads with its
  highest series in SERIES order (F1 at Abu Dhabi, not F2's qualifying the day before). Winter in the paddock with
  nothing followed: three series with a date to count down to first; testing shows the next two dates, the rest fold.
- Home on a wide screen (end of web/style.css; mouse + window >= 1000 px; Home = main:has(> #upcoming), other pages
  stay 760 px): the column grows with the window to 1240 px; the weekend card puts title/countdown/your driver/reaction
  test on the left and the timeline on the right (about half the height); Winter in the paddock, Following, Top stories
  and Upcoming's weekend cards flow into as many columns as fit (Upcoming in date order left to right). Narrower
  desktop windows: paddock cards in a row share one height (Silly season on the bottom edge), an odd last card spans.
- Race events: lightsout/live/events.py (EventLog, race control classifier). F1/F2/F3/F1A race control + retirements,
  leads (judged once per lap), pits, result; NASCAR flag history (caution reasons, free pass), lap notes (Race story
  only, except penalties), outs, leads, stages, result; IndyCar flags, DNFs with reason, leads; WRC stage winners,
  lead changes, penalties. Stored in race_event, linked to the schedule's event_key.
- Web push alerts (lightsout/alerts.py, VAPID key in the data dir): starts, cautions, followed drivers'
  incidents/penalties/outs/leads, results with your drivers' positions, news; never older than 15 min.
- Person pages (#/driver/<name>, #/team/<name>): /api/person/<name> = where they race (grid team + car number per
  series, events they're entered in), next qualifying/sprints/races across series (8), this season's cards (same as
  Home's /api/cards: points, position, wins, form), last race result, then their News stories.
- Driver profiles (lightsout/profiles.py, /api/profile/<name>, table `profile`): built on demand (no driver database),
  never waited on: get() answers from the table with pending=true and builds in the background; the page polls every
  2 s (waitForProfile) and redraws as parts land. Wikipedia (en, Api-User-Agent set): titles tried "<name> (racing
  driver)" etc. then a search; a page counts only when its short description names a racer (driver/racer/rider...) and
  its title matches the name. Photo = the page's Commons thumbnail (180 px) saved in /data/img/d/<hash>, served at
  /img/d/<file> (immutable) with author + licence shown. F1 career from Jolpica for drivers of the last F1_SEASONS
  seasons: results + sprints + per-season standings (past seasons saved forever; requests 2/s, 429s happen when
  hammered). Rebuilt after a day; followed names are warmed every 6 h (profiles.loop). Teams get no profile.
- F1 ACADEMY (lightsout/f1a.py): roster from /Racing-Series/Drivers (backer = `support`, wild cards = "(WCD)" in the
  name, stripped everywhere) saved as profile key f1a:roster (12 h; refreshed by profiles.loop, pages only read it).
  f1a.tag adds backer / f1_team (exact teams.yaml f1 name or alias) / f1_color / wildcard to F1A standings, results,
  entry lists and live rows; following an F1 team highlights its F1A driver and /api/person lists them (academy).
  F1A event pages get watch_list (top 3, home drivers by country, wild cards). Profiles of roster drivers add `f1a`
  (/Racing-Series/Drivers/<id>/x: bio, quote, born, socials, articles; Cloudinary face crop 240 px) shown before
  Wikipedia. The Wire also reads f1academy.com/Latest (Next.js data, no RSS) via news.parse_f1a.
- Betting odds (lightsout/odds.py): DraftKings' sportsbook JSON (sportsbook-nash.draftkings.com/api/sportscontent/
  dkusnj/v1/leagues/<id>; motorsport menu = .../navigation/dkusnj/v2/nav/sports/14). Akamai refuses data-centre IPs, so
  tools/odds_fetch.py runs on a home connection (timer), writes odds.json (race winner / podium / top 3 / top 10 per
  event, American odds + implied % incl. margin) and rsyncs it to the server; the app reads LIGHTSOUT_ODDS_FILE
  (default <data>/odds.json), hides it after 6 h (STALE). Matched to events by series + date (±1 day), to drivers
  by odds.find (tolerates middle names/initials). Event pages (upcoming), /api/person odds, Pick'em duel drivers.
  settings.odds = false hides them. The fetcher logs each run to runs.jsonl; --report [days] [--notify].
- Tickets: lightsout/data/tickets.yaml (series -> official tickets page). F1 race-specific pages (lightsout/tickets.py):
  f1_races in tickets.yaml (slug -> tickets.formula1.com/en/f1-<id>-<slug>), refreshed from the store twice a day when
  it isn't behind its Queue-Fair waiting room (never try to bypass it). Matched on race name, then venue (never
  country: Miami/Austin/Vegas). F2/F3/F1A use the GP page of the overlapping F1 weekend.

- Weather (lightsout/weather.py): places in lightsout/data/venues.yaml (first matching term on "<venue> <event name>"
  wins; rallies match on the rally name and use the service park town). Open-Meteo forecasts only for places with a
  session in the next 7 days, refreshed every 6 h (1 h when a session is < 36 h away), cached in /data/weather.json.
  Sessions get {c, rain, code} at the start hour or {hi, lo, rain, code} for untimed days; °C stored, user setting
  `units` (f/c). Unmatched venues are logged ("no weather place for ..."): add them to venues.yaml. W2RC skipped.
- First-run setup (web/welcome.js, on demand): only when /api/me has no settings, this browser has no saved copy and
  localStorage `welcomed` isn't set (loadSettings sets FIRST_RUN). Step 1 = series by category, default_on ones
  picked; step 2 = drivers: the top three of each picked series with standings (up to 6 series) plus a search over
  /api/names. Done saves series + follows (store.set, synced); Skip saves the default series so the server has
  settings and it never returns.
- Compare (#/compare/<a>[/<b>], web/compare.js loaded on demand by compareView; /api/compare?a=&b=): for each series
  both race in this season, their championship rows and, from round_result, the head-to-head (ahead at the finish when
  both were classified), wins, podiums, top 10s, average finish, retirements (a non-numeric finish), and every round's
  pair of finishes (the strip). Better number in bold; split header in the two team colours (same colour: the second
  side darker). One side: a picker with teammates by series (same series + team in /api/entries) and a name search over
  /api/names. Ways in: ⇄ Compare on driver pages, "X vs Y" in Search.
- Lights out (web/start.js, loaded on demand by lightsOut()): the start gantry, full screen (five pods, a light a
  second, a random 0.2-3 s hold, all out). When Home's countdown reaches a race / sprint / rally day in a followed
  series ([data-start] on .wk-count), startTicker plays it once per session per device (localStorage `started`) then
  redraws Home as live. The menu's Reaction test (a button set apart under the pages; its line shows your best) and "Mini game: reaction
  test" on the weekend card open it as the reaction test: tap when they go out,
  time in seconds, best kept in localStorage `reactionBest`; a tap before they go out is a jump start. Each finished
  start is POSTed to /api/reaction (table `reaction`: email, best_ms, tries, at; 100-2000 ms only, else 422) which keeps
  the person's best and returns the leaderboard (top 10 + your row, names from friend_names() like Pick'em, approved
  people only, never emails); the menu line adds "#5 of 6" from localStorage `reactionRank`. Again / Close after a
  result (a stray tap doesn't close it). Esc / ✕ /
  tap close. No dimming: Lights Out has no theme switch of its own yet (SOG's Dim at puck drop needs House lights).
- Live dock (web/dock.js, from Shots on Goal; loaded by startDock 1.5 s after the first page): polls /api/live every
  10 s while something is live (30 s otherwise, never while the tab is hidden) and /api/live/<series> for each
  connected feed in a switched-on series. One .dock-item per session (two swipe sideways): chip, session, lap or
  clock, a flag label (yellow / safety car / red), and your followed drivers' places (up to 2; else the leader) with
  ▲▼ for places changed since the last poll (30 s). Taps open #/live/<series>; hidden on that page. Sits above the
  menu bar (--dock-at), body.has-dock adds --dock-h of room; per device localStorage `dock` (Settings > Display).
  Testing with fake feeds: Playwright route() on /api/live needs service_workers="block", and page.wait_for_timeout
  (time.sleep blocks the route handlers).
- Home's race weekend card (web/app.js weekendHero/weekendPick): the weekend of a live session (followed series first),
  else of the next timed session that counts (practice only when nothing else is timed); the menu bar's line uses the
  same pick. Painted in the followed driver's team colour (their /api/cards row for that series) or the series colour;
  a countdown ticking every second (startTicker: one interval for every [data-until], stops when none are left and
  redraws Home when the session starts), the driver's place and points, and every session of the weekend as a timeline
  (done / live / next with where to watch and weather / later). /api/sessions now starts 3 days back (was 12 h) so a
  Sunday still shows Friday's sessions as done; Home filters finished sessions out of the list itself. Other live
  sessions follow as "Also on now".
- Winter in the paddock (lightsout/paddock.py, /api/paddock?series=; Home's off-season cards, web/app.js paddockCard/
  winterCards): a series is between seasons when nothing races for LEAD_DAYS (10) and its next race opens a new season,
  comes after a gap of BREAK_DAYS (75) or more (Formula E's summer inside one numbered season), or isn't on the calendar
  yet; a series with only next season on file (IndyCar, WRC drop the finished one) counts too. Racing = race, sprint,
  rally day, event. Card: champion (P1 of the saved table, drivers and teams; a label with a year must be the finished
  season; one without, like NASCAR's "Points", counts while the leader has points, so a reset table drops it), days to
  the next season's first race, testing (schedule events named test/Roar + hand-kept lightsout/data/testing.yaml, only
  announced dates; past ones drop off) and moves: news headlines with a tagged driver or team that read like a move
  (paddock.MOVE, minus race-day words), kept for 150 days in the profile cache table (key paddock:moves, filed by the
  news loop; the Wire's news table keeps 30 days), shown from a fortnight before the last race, folded under "Silly
  season · N moves". Home asks for every switched-on series, shows the followed ones (no follows found: the first
  three) as a side-scroller under the weekend card, and leaves every listed series out of the weekend card and the
  bar's line (headline()), so a race months away never leads Home; live sessions always count. A session under way
  is "next", not "last" (Store.race_edges uses the end time), so a series is never off-season mid-race. The champion
  needs a table saved after the last race. Race-weekend behaviour is
  otherwise untouched.
- The Dakar (lightsout/dakar.py, /api/dakar, event page `dakar`, Pick'em series w2rc): the English Wikipedia article
  "<year> Dakar Rally" (CC BY-SA, credited on every view; dakar.com refuses automated requests). Its tables are the same
  every year: Stages (date, start, finish, special/total km; rest days and transfers kept), Stage winners, Stage results
  per class (each row = the stage's Nth place then the overall Nth place: top three of each), Final standings (top ten;
  cars carry the co-driver). Parsed from wikitext (tables(): rows/cells with rowspan/colspan, clean() strips refs,
  templates and links). dakar.loop: from BEFORE_DAYS (45) before the start, daily; from the day before to AFTER_DAYS
  (3) after, every 15 min, a revision check first and the page only when it changed (cache key dakar:<year>);
  last year's article once (the Pick'em field). Which Dakar = the w2rc event named Dakar not over for 14 days (the
  calendar entry stays one spanning manual.yaml event; the stage list comes from the article). Alerts: each stage's
  Bikes and Cars winners (+ overall leader, your followed names in either top three, your pick), sent key
  dakar:<year>:<stage>:<class> to anyone with W2RC switched on and results alerts on, once the same winner has been
  read twice (a POLL apart: a reverted vandal edit never goes out); a later class repeats the earlier one (same
  notification tag); stages over a day old and the first copy ever read are marked, not sent. Home card (/api/dakar answers from the day before to the day after),
  event page = today's stage, Bikes/Cars switch (stage + overall top three), other classes folded, final top ten,
  every stage with its winners; it replaces the "timetable TBA" schedule card. Pick'em: Dakar tab from 14 days before
  to 10 days after (open_window, sent in `choices`), per stage a Bikes and a Cars winner (table dakar_pick), 1 point
  each, closing 05:00 UTC on the stage's day (6 am Morocco); points are worked out from the article on every read,
  so a corrected result corrects the table. Field (25 per class) = this year's overall order and stage top threes,
  then last year's top ten and stage top threes. Tests: tests/test_dakar.py with credited fixtures of the 2026/2027
  articles.
- Big races (#/big, GET /api/bigraces, lightsout/bigraces.py + data/bigraces.yaml, page in web/big.js loaded on
  demand): the one-off races people tune in for (Dakar, Monte-Carlo, Rolex 24, Bathurst 12, Daytona 500, Sebring,
  Indy 500, N24, Monaco, Le Mans, Spa 24, Petit Le Mans, Macau), hand-kept with a line for newcomers, the month it's
  usually held and a look (kind: night/dusk/oval/street/desert/snow, CSS only, nothing moves). Each one's edition = the
  first of its series with an event whose name matches `event` (other listed series on overlapping days go under
  `also`: Spa = GTWCE + IGTC); shown from RECENT_DAYS after to a year ahead, else status tba with `usually`. Guests =
  drivers from another kind of racing (series.category; anyone on one of the race's own series' grids is a regular, so
  last year's IMSA one-offs count as regulars while the standings carry them): entrants on its entry list (event_entry),
  and headlines naming the race and the driver (news items kept under cache key bigraces:news for 400 days by the news
  loop, since signings come months ahead; only since the previous edition ended or 300 days before the start). NOT_GOING
  headlines ("ruled out", "future") never count; MAYBE ones ("considering", "report") show as rumoured. Only the
  headline's subjects count (named before the race, or the first driver named: not "...(and Verstappen's view)"), and a
  story naming only years after the edition's season is about a later one. Le Mans' pattern leaves out the Asian/European
  Le Mans Series, Le Mans Cup and Lone Star Le Mans. summary() is
  memoised per day + kept-headlines version (~3 ms cold). news.BIG_RACES is built from the same file's `headline`.
  Home (chapter "Big races", #big-slot, filled after the page draws; BIG_HTML keeps the last cards for redraws; one
  quiet redraw the first time the data lands so Upcoming gets its tags): up to 2 races on now or soon (status, SOON_DAYS
  60), or any with a followed guest, yours first; the Dakar card steps aside while its stage card is up. Event pages of a big race get
  the band (look, countdown to the first race session, about, every guest with their headline). Upcoming's meeting
  cards get a quiet "Big race" tag. Menu line: your driver's race first, else the next one. Alerts (kind `big`,
  Alerts.on_bigraces from starts_loop): a followed guest appearing on an entry list (key big:<id>:<season>:entered:<name>;
  the first run only marks who's already there), and the day before race day from 14:00 UTC (key big:<id>:<season>:eve)
  to followers of a guest who isn't just rumoured.
- Season Wrapped (#/wrapped, GET /api/wrapped, lightsout/wrapped.py, page in web/wrapped.js loaded on demand; issue #2): each person's year: race Pick'em (races,
  points, duels and locks W-L, exact podium calls, best call = an exact podium spot (P1 first), best race, place per series
  among friends), the Reaction test (best start, place, tries), follows, and champions (P1 of each saved table for the year;
  `done` = season_story says no races left after 3+ rounds, else "leading") for the series their followed drivers race in
  and the ones they made Pick'em calls in (else their first three switched-on series), at most 6. "Races caught live" from
  the issue isn't kept per person, so it isn't there. Opens at midnight Dec 24 Eastern (wrap_year; 404 before; FIRST_YEAR
  2026; LIGHTSOUT_WRAPPED_SHOW=1 opens it early on a staging copy), stays in Settings until next year's. /api/me `wrapped`
  {year, banner}: Home's banner (wrappedBanner, ahead of What's new) Dec 24 - Jan 10, gone once dismissed or visited
  (localStorage wrappedSeen<year>). Alerts.on_wrapped (from starts_loop) sends one push 9 AM-9 PM Dec 24 (sent-key
  wrapped:<year>) to people whose Wrapped has something in it. What's new entries dated ahead stay hidden until their day
  (/api/changes; tools/release.py skips future days).
- Standings extras (app.season_story, added to /api/series/<id>/standings): `rounds` (every saved race this season,
  each name's finish: the season ribbon, winner tiles in the winner's team colour, your driver's finish under each),
  `left` (events after the newest round with a race, sprint or rally day: "N races left", "Season complete" at 0 with
  3+ rounds done), `moves` + `moves_at` (places gained/lost at the last race: points before it = points now minus what
  that round paid, re-sorted; only when the newest saved round is the table's last_event and the table is ordered by
  points, so NASCAR's playoff table gets none). Drivers tab without a class picked: title-fight card (leader, gap to
  P2) + ribbon (ribbonsToEnd scrolls it sideways to the newest race); every row gets a gap bar (points / leader's).
  Round results come from refresh.py's save_round (F1 + NASCAR backfilled; other series fill forward from 2026-10).
- Upcoming (web/app.js upcomingList/meetingsOf/meetingCard; the by-day version is git tag upcoming-by-day-2026-11-10):
  the filtered sessions become events (series + event), events at the same place.slug on overlapping days (±1) become
  one meeting (main = a followed series, else the earliest in SERIES; support series under it, or just named under
  "Also on track" when their lines and stream match the main event's), and meetings group by weekend (the Sunday ending
  their first day's week: "This weekend", "Next weekend", else the date span; followed meetings first). Each event shows
  one line per day (shortSes: P1, Quali; races bold in the accent colour, practice muted; an all-TBA timetable is one
  line) and where to watch once (watchLine: one badge, or "badge · P1, P2, P3" per service; a support series on the
  main event's service doesn't repeat it). "in 9d" = the meeting's next timed session. Kept calm on purpose (2026-11-10, "busy" feedback): one
  accent per card (the followed stripe; races stand out by weight, not colour), sessions spaced not dotted, plain-text
  "in 9d" / Tickets / place, where-to-watch as coloured words without the filled box (still saying PAID ONLY / FREE / TV),
  the race's service as the badge and other services as words ("P1–P3 free on Apple TV app"), support series on one
  line, an all-TBA timetable as a sentence. eventCards/eventCard (one card per
  event, a row per session) remain for Home's "Also on now" and track pages. Per-series "Show on Upcoming" = settings.show
  {series: qualifying|races} (absent = all), set on the series page (.show-bar) or the Series list select; applied by
  shows() in homeView. Series pages use the same compact lines (seriesRows).
- Places (lightsout/places.py): venues.yaml also has town / region (US, Canada, Australia only) / cc, hand-checked;
  places.label() = "Braselton, GA" or "Spielberg, Austria". /api/sessions, series events and event pages carry `place`
  {slug, name, label, lat, lon}; weather.place_for is lru_cached. Track page #/track/<slug> (/api/track/<slug>: every
  series' events there this season + next, sessions in the next 14 days). Near me: settings.home {label, lat, lon}
  (US ZIP via /api/home -> zippopotam.us, or the device's location; rounded to 0.01°), settings.nearMiles; the Near me
  filter chip uses the session's place, and /api/tracks lists tracks in range with their next race from ANY series.
- Upcoming filters (web/app.js filterBar/passes): day = .seg switch; Filters button (count, localStorage filtersOpen) opens
  #fpanel with groups Watch (free, near) / Sessions / Racing type (Series.category); closed = #factive removable chips;
  kept in localStorage. Series pages show season progress (seasonProgress) and official site/timing (Series.site/.timing).

- Event pages (#/event/<series>/<event_key>, /api/event/...): sessions with watch/tickets/weather, round N of M,
  entry list (event_entry joined with the grid for team/number; else the series grid), results when the standings'
  last_event is this event, Race story flag, other series at the same place (weather place, dates ±1 day) and news
  (series-tagged, -10/+4 days, mentioning a keyword from the name/venue/place terms minus GENERIC words).

- Pick'em (#/picks/<series>/<event_key>, lightsout/picks.py, tables pick_race + race_pick): F1, NASCAR Cup, IndyCar
  (picks.SERIES). Per race (kind race, first race of a double-header): DUELS = 5 head-to-heads drawn OPEN_DAYS (10)
  before the start from the standings + Last race field (up to 3 teammate battles, then non-teammates up to 2
  championship places apart, closest on points; back-of-field battles cost more), then frozen with the field. Duel =
  1 point, one lock per race 2/0; void when one didn't race or both retired. Podium call P1-P3: 1 per driver on the
  podium, 2 for the exact spot. Picks close at the race start; friends' picks show from then. Scored by picks.grade()
  after each standings save (and on GET /api/pickem) when the standings' last_event matches the race (loose name/venue
  match) and was saved after the start; re-scored for 7 days (NASCAR official results replace unofficial). Tables per
  series per season. Names = settings.nickname or the email's first part (friend_names()); emails never sent.
  The lock is drawn as a padlock (LOCK_ICON in web/app.js, a copy in web/wrapped.js). Table rows carry lock_pts (what
  locks added: 1 per right lock) and lock_w/lock_l, so Pts = duels right + lock bonus + podium; the lock column shows once
  someone in the table has locked, with a "Pts = ..." line under it. A scored race says how your points add up (raceSum)
  and a scored locked duel says what the lock did.
- Bug reports (#/report, footer link on every page, Settings > Your reports): lightsout/bugs.py files anonymous GitHub
  issues (labels from-app + bug|enhancement + needs-triage; @mentions broken; page/device/version table) with LIGHTSOUT_GITHUB_TOKEN
  (fine-grained, Issues read/write); bug_report table keeps who sent what; /api/bugs refreshes state + the
  owner's latest comment every 10 min. 5 a day per person. No token = GitHub's prefilled new-issue link.

## Series notes
- GT World Challenge Europe (`gtwce`; not `gtwc` = FIA GT World Cup at Macau): lightsout/adapters/gtwce.py scrapes
  gt-world-challenge-europe.com: /calendar (upcoming cards + a separate "past events" list; cross-month dates repeat
  the year), /event/<id>/<slug> timetables (GMT column = UTC; Bronze Test dropped), /entry-list/<year>/<slug>.
  Endurance races 3 h, Spa 24 h, Sprint 1 h. Other SRO series use the same site template.
  Standings (gtwce.standings): /standings?filter_standing_type=<cup>_<class>_<drivers|teams> (cup 0 overall, 42 Endurance,
  43 Sprint; class 81 Gold, 82 Silver, 80 Bronze); every driver of a crew has a row, merged into "A / B" (crews()).
  Overall = drivers/teams, Endurance/Sprint/Gold/Silver/Bronze = classes. Last race = the newest round's last race
  classification (/results -> round page -> race-1|race-2|main-race); teams and name spellings for the crews come from
  the newest Sprint and Endurance classifications (standings write 'VAN DER LINDE').
  Qualifying (Standings.quali_event/qualifying = {label: rows}) = every qualifying classification of the newest round
  that has one (gtwce.quali_sessions: super-pole, qualifying-combined, qualifying-N[-group]-x[-combined]); Combined
  prints Avg Time + Time 1..4 (no Gap), so quali_rows works gaps out from the times. UI tab "quali" (hasTab()).
- Other SRO championships (`igtc`, `gtwcam`, `gtwcasia`, `gtwcau`, `britgt`; adapter `sro` = gtwce.fetch, sites in
  gtwce.SITES): calendar + timetables (America prints 12-hour clocks; autograph/pit-walk rows dropped by OFF_TRACK) +
  entry lists from /entry-lists, matched to rounds by shared words (slugs differ). Asia/Australia/British GT publish
  entry lists only as PDFs, so no grids there yet. No championship tables (each site's differ), but gtwce.standings
  reads their /results: Last race + qualifying for America (qualifying only: it posts no race classifications), Asia
  and British GT (gt3-/gt4- sessions); IGTC and Australia post PDFs (sro.NO_STANDINGS, adapters.has_standings).
  parse_classification maps columns by heading (orders differ; Asia adds Cat). Off by default.
- MotoGP / Moto2 / Moto3 (`motogp`, `moto2`, `moto3`; lightsout/adapters/motogp.py): api.motogp.pulselive.com.
  /events?seasonYear= (kind GP; sessions = broadcasts of type SESSION per class acronym MGP/MT2/MT3; races listed
  with end = start, so LENGTH sets 25/45 min), /riders (current_career_step), /results/* for the last race, v2 /results/world-standings (type=rider) for standings (v1 standings is 410 since
  2026-12-05; the feed calls next year current after the finale, so it falls back to last season until a race)
  (no team table in the API). Next season's GPs show as "Race weekend" until timetables are out. Live timing is the
  paid TimingPass, so no timing link. Category `bikes`; only MotoGP on by default.
- IMSA (`imsa`, lightsout/adapters/imsa.py): imsa.com, rebuilt in Nov 2026 (Astro; class names are hashed, so the
  adapter reads tags and aria/data attributes). Season = /<year>/schedule (404 = not out, or a past season taken
  down: that season stays as stored); every series is on it, WeatherTech = the <ul data-series-index> matching the
  value="weathertech" radio; each <article> = h3 name, venue, aria-label "January 22, 2027 through January 24, 2027",
  Schedule link /events/<year>-<slug>?tab=schedule&series=weathertech. A page with no WeatherTech cards is an error.
  No race duration field any more (race_length reads "12 Hours of ..." from the name). The weekend tab sits behind a
  Cloudflare challenge for plain clients; parse_weekend() still expects the old WordPress markup (.day-event-header +
  .event-time/.event-name, ET, 24 split at midnight), so until it's checked against a posted 2027 weekend events show
  as one race weekend. Standings: POST /wp-admin/admin-ajax.php action=getImsaStandings per class (class ids from
  dvw6yynr86g3k.cloudfront.net/galaxy/api/classes?series_id=1&season_id=), from the old site: recheck in January.
  First class (GTP) = Drivers/Teams, the rest = class picker; crews merged with gtwce.crews. Grid for follows =
  everyone in the standings. No Last race yet.
- WorldSBK (`wsbk`, lightsout/adapters/wsbk.py): api.wsbk.pulselive.com (JSON:API; headers x-client FE + Referer).
  Sessions per round (category SBK), end times empty (LENGTH), "Superpole Race" = sprint. Standings + last race;
  results payloads lack rider names, so names come from the standings. Support classes not added. Off by default.
- Formula DRIFT (`fd`, lightsout/adapters/formulad.py): formulad.com pages (its Payload events API is closed: 403).
  Event pages' RSC strings: dates, "CITY, STATE, USA", Track, and a local-time schedule (zone from the state).
  Keeps Practice / Qualifying / Top 32 / Top 16 (double-headers get "(Fri)"/"(Sat)"); warm-ups, box office etc. skipped.
  Standings = the /standings/<year>/pro table. News: news.formulad.com/feed/. Category `drift`. Off by default.
  Between seasons /schedule may redirect to the news post announcing next year; its LEAGUE/LOCATION/DATE table then
  gives the PRO rounds as whole weekends until the event pages exist.
- Calendar feed: ?show=series:level,... carries each series' "On Upcoming" level (app.shows(), same rule as the web).
- NLS (`nls`, lightsout/adapters/nls.py): WordPress /wp-json API. This year = page
  calendar-nurburgring-langstrecken-serie-<year> (one race per date; split at dates, "(2x4h)" beats "24h" in a name);
  next year until that page exists = the news post announcing the dates. No timetable or entry lists; drivers are
  spotted via the series' EN RSS feed in the Wire.

## Live timing
- lightsout/live/: hub connects 15 min before a session, drops 45 min after. F1 = SignalR Core at livetiming.formula1.com
  (no login). Its CDN returns 403 to datacenter IPs, so a server sets LIGHTSOUT_F1_PROXY (socks5h://host:port, via
  python-socks) to send just this feed out through a home connection, e.g. an `ssh -R <port>` reverse SOCKS tunnel
  from a home machine. F1's own timing page needs F1 TV, so F1 has no "Official timing" link. Test with an archived session: LIGHTSOUT_REPLAY_F1=<dir of .jsonStream files> LIGHTSOUT_REPLAY_SPEED=30
  LIGHTSOUT_REPLAY_SKIP=<seconds>; archives at livetiming.formula1.com/static/<Path from Index.json>.
- F2, F3, F1 Academy: ASP.NET SignalR hub "Streaming" (GetData2/JoinFeeds with series "F2"/"F3"/"F1 Academy");
  F2+F3 at ltss.fiaformula2.com/streaming, F1A at f2f3-prod-livetiming.azurewebsites.net/streaming. No tyres/teams.
- WRC: polls p-p.redbull.com/rb-wrccom-lintegration-yv-prod/api every 30 s on rally days (events/<id>.json, itineraries,
  rallies/<id>/entries|results.json, stages/<id>/stagetimes.json?rallyId=). Same API gives standings
  (season-detail, championship-detail, championship-overall-results). Test: LIGHTSOUT_WRC_EVENT=638 (Croatia 2026).
- NASCAR (cup / noaps / truck): cf.nascar.com/cacher — <year>/race_list_basic.json (schedule UTC + per-race TV network,
  stored in session.tv and mapped by the `tv:` table in broadcasts.yaml), <year>/<n>/points-feed.json, <year>/<n>/<race>/
  weekend-feed.json, live/live-feed.json (one feed for whichever series is on track; polled every 5 s). ARCA not in feed.
- IndyCar: live/indycar.py (indycar.blob.core.windows.net/racecontrol). Formula E live feed is unmapped.
- LIGHTSOUT_FORCE_LIVE=f2,f3 connects a feed outside its sessions (they return the last session's final state).
- The web app polls /api/live/<series> every 2 s (simpler than SSE through the Cloudflare tunnel).

## Sources
- Driver profiles: Wikipedia (photo, two lines, credited) + Jolpica (F1 careers) + f1academy.com (F1A drivers).
- Scraped: F1 (Jolpica), F2/F3 (round pages), F1 Academy (Next.js data), Formula E (calendar JSON-LD; session times TBA),
  IndyCar (public JSON feeds), WEC (round JSON-LD), WRC (calendar page), ARA (<year>-ara-schedule page),
  Euro RX (fia-rallycross.com/calendar).
- Hand-kept in lightsout/data/manual.yaml: Macau GT/FR/F4 World Cups, World Rally-Raid.
- US where-to-watch: lightsout/data/broadcasts.yaml; recheck each January.
- wrc.com and fiawec.com block non-browser requests, so fetches impersonate Chrome (curl_cffi) by default. Open APIs
  (Jolpica: F1 + driver careers) use `get_json(..., browser=False)`, a plain client named LightsOut: Jolpica 403s the
  Chrome look from the VPS since 2026-12-05.
- wrc.com sometimes serves an empty page shell for event pages; use the calendar page instead.
- Refresh: lightsout/refresh.py, daily per series, hourly in race weeks, retries failures after 30 min. Be polite.

## Conventions
- Rallies: one calendar entry per day; rally-raids: one spanning entry. Calendar default: practice, qualifying, races.
- Where-to-watch badges must make PAID ONLY vs FREE (and the source) obvious.
- No league or team logos (trademarks); team marks are text.

## Issues and docs

### Issue tracker

Issues live in this repo's GitHub Issues, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default label names: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

One `GLOSSARY.md` and one `docs/adr/` at the repo root, created only when needed. See `docs/agents/domain.md`.
