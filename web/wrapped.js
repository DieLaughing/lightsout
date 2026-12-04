// Season Wrapped (#/wrapped, lightsout/wrapped.py): your racing year on one card made to screenshot, the rest under
// it. Opens Dec 24 (the server says when). Loaded on demand by web/app.js wrappedView; helpers come in `ctx`.
const LOCK = `<svg class="lk-ico" viewBox="0 0 24 24" aria-hidden="true"><rect x="4.5" y="10.5" width="15" height="11" rx="2.5" fill="currentColor"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>`;   // same padlock as LOCK_ICON in app.js
export async function render(ctx) {
  const { fast, esc, view, backLink, showLoading, BY_ID } = ctx;
  showLoading("Wrapping up your season…");
  let w;
  try { w = await fast("/api/wrapped"); }
  catch (e) { view.innerHTML = `${backLink("#/", "Home")}<div class="empty">${e.status === 404 ? "Your Season Wrapped opens on December 24." : "Couldn't load it. Try again."}</div>`; return; }
  try { localStorage.setItem(`wrappedSeen${w.year}`, "true"); } catch { /* fine */ }
  if (w.empty) {
    view.innerHTML = `${backLink("#/", "Home")}<h1>${w.year} Wrapped</h1><div class="empty">Nothing to wrap from ${w.year} yet: follow a driver, make a Pick'em call or try the Reaction test, and next year's is yours.</div>`;
    return;
  }
  const p = w.pickem, r = w.reaction, champ = w.champions[0];
  const colour = BY_ID[p?.tables[0]?.series || champ?.series]?.color || "#e10600";
  const place = n => `${n}${["th", "st", "nd", "rd"][(n % 100 - 20) % 10] || ["th", "st", "nd", "rd"][n % 100] || "th"}`;
  const secs = ms => (ms / 1000).toFixed(3);
  const slot = n => ["", "to win", "P2", "P3"][n] || `P${n}`;
  const tile = (big, label) => `<div class="wr-tile"><b>${big}</b><span>${label}</span></div>`;
  const line = (k, v) => v ? `<li><span>${k}</span><b>${v}</b></li>` : "";
  const big = p ? `<b>${p.pts}</b><span>Pick'em point${p.pts === 1 ? "" : "s"} from ${p.races} race${p.races === 1 ? "" : "s"}</span>`
    : r ? `<b>${secs(r.best_ms)}s</b><span>your best start</span>` : `<b>${w.follows.length}</b><span>driver${w.follows.length === 1 ? "" : "s"} followed</span>`;
  const tiles = [p && tile(`${p.duels.won}–${p.duels.lost}`, "duels won–lost"), p && tile(`${LOCK} ${p.locks.won}–${p.locks.lost}`, "lock record"),
    p && tile(`🎯 ${p.exact}`, `exact podium spot${p.exact === 1 ? "" : "s"}`), r && tile(`${secs(r.best_ms)}s`, "best start"),
    !p && tile(`${w.follows.length}`, "followed"), !p && w.champions.length && tile(`🏆 ${w.champions.length}`, "series")].filter(Boolean).slice(0, 4);
  view.innerHTML = `${backLink("#/", "Home")}
    <div class="wrap-card" style="--c:${esc(colour)}">
      <div class="wr-k">Lights Out · Season</div><div class="wr-year">${w.year}</div><div class="wr-name">${esc(w.name)}'s year</div>
      <div class="wr-big">${big}</div>
      ${tiles.length ? `<div class="wr-tiles" style="--n:${tiles.length}">${tiles.join("")}</div>` : ""}
      <ul class="wr-lines">
        ${line("Best call", p?.best_call ? `${esc(p.best_call.name)} ${slot(p.best_call.slot)} at the ${esc(p.best_call.race.replace("Grand Prix", "GP"))}, called exactly` : "")}
        ${line("Pick'em finish", p?.tables[0] ? `${place(p.tables[0].place)} of ${p.tables[0].of} in ${esc(p.tables[0].name)}` : "")}
        ${line(champ ? `${esc(champ.short)} ${champ.done ? "champion" : "leader"}` : "", champ ? esc(champ.driver) : "")}
      </ul>
      <div class="wr-foot">lightsout${w.follows.length ? ` · following ${esc(w.follows.slice(0, 2).join(", "))}${w.follows.length > 2 ? ` +${w.follows.length - 2}` : ""}` : ""}</div>
    </div>
    <p class="muted small wr-hint">Screenshot the card for the group chat.</p>
    ${w.champions.length ? `<h2>Champions in your series</h2><div class="card"><ul class="wr-more">${w.champions.map(c => line(esc(c.name), `${esc(c.driver)}${c.done ? "" : " · leading"}`)).join("")}</ul></div>` : ""}
    ${p ? `<h2>Your Pick'em</h2><div class="card"><ul class="wr-more">
      ${line("Best race", `${esc(p.best_race.race.replace("Grand Prix", "GP"))}: ${p.best_race.pts} point${p.best_race.pts === 1 ? "" : "s"}`)}
      ${p.tables.map(t => line(`${esc(t.name)} finish`, `${place(t.place)} of ${t.of}, ${t.pts} point${t.pts === 1 ? "" : "s"}`)).join("")}</ul></div>` : ""}
    ${r ? `<h2>Reaction test</h2><div class="card"><ul class="wr-more">${line("Best start", `${secs(r.best_ms)} seconds`)}${line("Among friends", `${place(r.place)} fastest of ${r.of}`)}${line("Starts tried", `${r.tries}`)}</ul></div>` : ""}
    ${w.follows.length ? `<h2>You followed</h2><p class="muted">${w.follows.map(esc).join(" · ")}</p>` : ""}`;
}
