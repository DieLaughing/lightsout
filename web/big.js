// Big races (#/big, lightsout/bigraces.py, data/bigraces.yaml): the one-off races everyone tunes in for, each with a
// line for newcomers, its dates, and who's dropping in from another kind of racing. Loaded on demand by web/app.js:
// Home's cards (homeCards), the event page's band (band) and the page (render). Each race has a look of its own
// (kind: night, dusk, oval, street, desert, snow), drawn in CSS and still: nothing moves.
const CSS = `
.bgs { display: flex; gap: 10px; overflow-x: auto; scroll-snap-type: x mandatory; scrollbar-width: none; padding-bottom: 2px; }
.bgs::-webkit-scrollbar { display: none; }
.bg { position: relative; overflow: hidden; flex: 0 0 min(88%, 400px); scroll-snap-align: start; box-sizing: border-box;
  border-radius: 16px; padding: 14px 16px 16px; color: #fff; background: var(--sky); isolation: isolate; }
.bgs .bg:only-child { flex-basis: 100%; }
.bg a { color: inherit; }
.bg::before { content: ""; position: absolute; inset: 0; z-index: -1; background: var(--art, none); pointer-events: none; }
.bg::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: var(--edge-h, 0); background: var(--edge, none); }
.bg-top { display: flex; align-items: center; gap: 8px; font-size: 12px; letter-spacing: .08em; text-transform: uppercase; opacity: .9; }
.bg-tag { font-weight: 800; }
.bg-top .chip { letter-spacing: 0; }
.bg-name { display: block; margin: 6px 0 2px; font-size: 22px; font-weight: 800; line-height: 1.15; text-decoration: none; }
.bg-when { font-size: 14px; opacity: .88; }
.bg-count { display: flex; align-items: baseline; gap: 6px; margin: 10px 0 2px; }
.bg-count b { font-size: 34px; line-height: 1; font-variant-numeric: tabular-nums; }
.bg-count small { font-size: 14px; opacity: .85; }
.bg-count .live { font-size: 13px; }
.bg-about { margin: 8px 0 0; font-size: 14px; line-height: 1.45; opacity: .92; }
.bg-guests { margin: 12px 0 0; padding: 0; list-style: none; display: grid; gap: 6px; }
.bg-guests li { font-size: 14px; line-height: 1.35; }
.bg-guests .gname { font-weight: 700; text-decoration: none; }
.bg-guests .gfrom { font-size: 12px; padding: 1px 6px; margin-left: 4px; border-radius: 6px; background: #ffffff26; white-space: nowrap; }
.bg-guests .gyou { font-size: 12px; font-weight: 700; margin-left: 4px; color: #ffd166; }
.bg-guests .ghead { display: block; font-size: 12px; opacity: .8; text-decoration: none; }
.bg-guests .ghead:hover { text-decoration: underline; }
.bg-h { margin-top: 12px; font-size: 12px; letter-spacing: .08em; text-transform: uppercase; opacity: .8; }
.bg-more { margin-top: 10px; font-size: 13px; opacity: .85; }
.bg.followed { box-shadow: 0 0 0 2px #ffd166; }
/* The looks */
.bg-night { --sky: linear-gradient(165deg, #0a0f24, #18234a 55%, #2f2650);
  --art: radial-gradient(1.2px 1.2px at 12% 22%, #fff9, transparent), radial-gradient(1px 1px at 34% 12%, #fff8, transparent),
    radial-gradient(1.4px 1.4px at 58% 30%, #fffa, transparent), radial-gradient(1px 1px at 76% 14%, #fff7, transparent),
    radial-gradient(1.2px 1.2px at 88% 36%, #fff9, transparent), radial-gradient(1px 1px at 46% 6%, #fff6, transparent),
    radial-gradient(circle at 86% 18%, #fff3 0 18px, transparent 19px); }
.bg-dusk { --sky: linear-gradient(170deg, #241536, #6b2748 52%, #c4542e 90%);
  --art: radial-gradient(circle at 80% 105%, #ffb34766 0 60px, transparent 120px); }
.bg-oval { --sky: linear-gradient(165deg, #161618, #2c2c33);
  --art: repeating-linear-gradient(-58deg, #ffffff07 0 14px, transparent 14px 28px);
  --edge-h: 8px; --edge: conic-gradient(#fff 25%, #111 0 50%, #fff 0 75%, #111 0) 0 0 / 8px 8px; }
.bg-street { --sky: linear-gradient(165deg, #062a3f, #0b4f69 60%, #126b79);
  --edge-h: 6px; --edge: repeating-linear-gradient(90deg, #d62828 0 16px, #fff 16px 32px); }
.bg-desert { --sky: linear-gradient(172deg, #5a2a0c, #9c5426 48%, #c98a45);
  --art: radial-gradient(120% 60% at 20% 118%, #e3b06a55 0 60%, transparent 61%), radial-gradient(110% 55% at 90% 125%, #f1c78466 0 60%, transparent 61%); }
.bg-snow { --sky: linear-gradient(165deg, #12273f, #23486b 58%, #3d6a92);
  --art: radial-gradient(1.6px 1.6px at 10% 30%, #fffc, transparent), radial-gradient(1.4px 1.4px at 30% 70%, #fffa, transparent),
    radial-gradient(1.8px 1.8px at 52% 20%, #fffc, transparent), radial-gradient(1.2px 1.2px at 70% 60%, #fff9, transparent),
    radial-gradient(1.6px 1.6px at 90% 26%, #fffb, transparent), radial-gradient(1.2px 1.2px at 82% 84%, #fff9, transparent),
    linear-gradient(180deg, transparent 80%, #ffffff1f); }
/* The page */
.bg-list { display: grid; gap: 12px; }
.bg-month { margin: 18px 0 6px; font-size: 13px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.bg-row { padding: 12px 14px; }
.bg-row .bg-name { font-size: 18px; margin-top: 4px; }
.bg-row .bg-about { font-size: 13px; }
.bg-row .bg-count b { font-size: 26px; }
.bg-list { margin-bottom: 28px; }
.bg-band { margin: 14px 0 6px; }
.bg-row.tba { opacity: .82; }
.bg-row.done { opacity: .7; }
.bg-intro { color: var(--muted); margin: -4px 0 10px; }
@media (hover: hover) and (min-width: 1000px) {
  .bgs { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); overflow: visible; }
  .bg-list { grid-template-columns: 1fr 1fr; }
  .bg-list .bg-month { grid-column: 1 / -1; }
}`;

const HOME_MAX = 2;
const FROM_DAYS = 60;   // matches bigraces.SOON_DAYS
const HOW = { entered: "", news: "", maybe: "rumoured" };

function style() {
  if (!document.getElementById("big-css")) document.head.append(Object.assign(document.createElement("style"), { id: "big-css", textContent: CSS }));
}

const raceDay = (r, c) => r.start_utc ? c.localDay({ start_utc: r.start_utc }) : r.day || r.start_day;
const eventHref = r => r.event_key ? `#/event/${r.series}/${encodeURIComponent(r.event_key)}` : `#/series/${r.series}`;
const followedGuests = (r, c) => r.guests.filter(g => c.isFollowed(g.name));

function when(r, c) {
  if (r.status === "tba") return `Usually ${c.esc(r.usually)} · dates to come`;
  return `${c.esc(c.spanLabel(r.start_day, r.end_day))}${r.place ? ` · ${c.esc(r.place)}` : ""}`;
}

function count(r, c, today) {
  if (r.status === "now") return `<div class="bg-count"><span class="live">ON NOW</span></div>`;
  if (r.status === "done" || r.status === "tba") return "";
  const days = Math.max(0, c.daysBetween(today, raceDay(r, c)));
  return `<div class="bg-count"><b>${days}</b><small>${days === 1 ? "day to the green flag" : days ? "days to the green flag" : "Race day"}</small></div>`;
}

function guestLi(g, c, withHead) {
  const from = g.from.map(s => c.BY_ID[s]?.short || s).join(", ");
  const head = withHead && g.title ? `<a class="ghead" href="${c.esc(g.url)}" target="_blank" rel="noopener">${c.esc(g.title)} · ${c.esc(g.source || "")}${g.time ? `, ${c.esc(c.ago(g.time))}` : ""} ↗</a>` : "";
  const how = g.how === "entered" ? "on the entry list" : HOW[g.how];
  return `<li><a class="gname" href="#/driver/${encodeURIComponent(g.name)}">${c.esc(g.name)}</a><span class="gfrom">${c.esc(from)}</span>${
    how ? ` <span class="small">${how}</span>` : ""}${c.isFollowed(g.name) ? `<span class="gyou">★ You follow</span>` : ""}${head}</li>`;
}

function guestsBlock(r, c, { max = 3, heads = false, label = true } = {}) {
  if (!r.guests.length) return "";
  const mine = followedGuests(r, c), rest = r.guests.filter(g => !mine.includes(g));
  const shown = [...mine, ...rest].slice(0, max), more = r.guests.length - shown.length;
  return `${label ? `<div class="bg-h">Dropping in from other series</div>` : ""}<ul class="bg-guests">${shown.map(g => guestLi(g, c, heads)).join("")}</ul>${
    more > 0 ? `<div class="bg-more">and ${more} more</div>` : ""}`;
}

function card(r, c, today, { cls = "", heads = false, max = 3, about = true, title = true } = {}) {
  const mine = followedGuests(r, c).length;
  return `<section class="bg bg-${c.esc(r.kind)}${mine ? " followed" : ""}${cls}">
    <div class="bg-top"><span class="bg-tag">Big race</span>${c.chip(r.series)}</div>
    ${title ? `<a class="bg-name" href="${eventHref(r)}">${c.esc(r.name)}</a>
    <div class="bg-when">${when(r, c)}</div>` : ""}
    ${count(r, c, today)}
    ${about ? `<p class="bg-about">${c.esc(r.about)}</p>` : ""}
    ${guestsBlock(r, c, { max, heads })}
  </section>`;
}

// Home: the big races on now or within FROM_DAYS (one with a driver you follow in it, from any distance), yours
// first, at most HOME_MAX. `skip` = race ids Home already has a card for (the Dakar's stage card).
export function homeCards(c, list, today, skip = []) {
  style();
  const pick = (list || []).filter(r => !skip.includes(r.id) && r.status !== "tba" && r.status !== "done"
    && (r.status === "now" || c.daysBetween(today, r.start_day) <= FROM_DAYS || followedGuests(r, c).length));
  pick.sort((a, b) => (followedGuests(b, c).length > 0) - (followedGuests(a, c).length > 0) || a.start_day.localeCompare(b.start_day));
  if (!pick.length) return "";
  return `<div class="h2row"><h2>Big races</h2><a class="h2-more" href="#/big">All ›</a></div>
    <div class="bgs">${pick.slice(0, HOME_MAX).map(r => card(r, c, today)).join("")}</div>`;
}

// The event page of a big race: the look, the line for newcomers and everyone dropping in (with the headlines).
export function band(c, r, today) {
  style();
  return `${card(r, c, today, { heads: true, max: 20, title: false, cls: " bg-band" })}<p class="small"><a href="#/big">Every big race this year ›</a></p>`;
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const monthOf = r => r.start_day ? MONTHS[Number(r.start_day.slice(5, 7)) - 1] : r.usually.split(" ")[0];

export async function render(c) {
  c.setNav("big");
  style();
  let list;
  try { list = await c.fast("/api/bigraces"); }
  catch { c.view.innerHTML = `${c.backLink("#/", "Home")}<div class="empty">Couldn't load the big races. Try again.</div>`; return; }
  const today = c.localDay({ start_utc: new Date().toISOString() });
  let month = "", html = "";
  for (const r of list) {
    const m = monthOf(r);
    if (m !== month) { month = m; html += `<div class="bg-month">${c.esc(m)}</div>`; }
    html += card(r, c, today, { cls: ` bg-row ${r.status}`, max: 4 });
  }
  c.view.innerHTML = `${c.backLink("#/", "Home")}
    <h1>Big races</h1>
    <p class="bg-intro">The races people tune in for even when they don't follow the series, and drivers dropping in from other kinds of racing. Tap a race for its schedule and where to watch.</p>
    <div class="bg-list">${html}</div>`;
}
