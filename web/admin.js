// Admin (#/admin, owner only): approvals, invite links, approved people and page views. Loaded on demand by
// web/app.js adminView, so nobody else's first visit downloads it; helpers come in `ctx`.

// Page names for the page-view counts (the routes web/app.js countView files them under).
const VIEW_NAME = { home: "Home", wire: "News", new: "What's new", app: "Get the app", series: "Series list",
  settings: "Settings", standings: "Standings", picks: "Pick'em", report: "Report a problem", "series/:id": "A series' page",
  "live/:series": "Live timing", "driver/:name": "Driver page", "team/:name": "Team page", "story/:id": "Race story",
  "event/:id": "Event page", "track/:id": "Track page", "standings/:series": "Standings, a series",
  "picks/:sub": "Pick'em, a race or table", compare: "Compare" };

// Page views (anonymous, your own not counted): which pages friends actually open.
function usageBlock(u, esc) {
  if (!u?.pages.length) return `<h2>Page views</h2><div class="card"><div class="empty">No views counted yet.</div></div>`;
  const month = u.pages.reduce((n, p) => n + p.month, 0);
  return `<h2>Page views</h2>
    <div class="card"><table class="board"><tr><th>Page</th><th>7 days</th><th>30 days</th><th>Since ${esc(u.first)}</th></tr>
      ${u.pages.map(p => `<tr><td>${esc(VIEW_NAME[p.route] || p.route)}</td><td>${p.week}</td><td>${p.month}</td><td>${p.all}</td></tr>`).join("")}
    </table></div>
    <p class="small muted">${month} views in the last 30 days. Counted per page and day, never who; your own views aren't counted.</p>`;
}

export async function render(ctx) {
  const { ME, api, esc, ago, view, setNav, backLink } = ctx;
  const adminView = () => render(ctx);
  setNav("admin");
  if (!ME.admin) { view.innerHTML = `<div class="empty">Admin only.</div>`; return; }
  const send = (path, method, body) => fetch(path, { method, headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined }).then(r => r.json());
  const d = await api("/api/admin");
  const people = st => d.users.filter(u => u.status === st);
  const row = (u, buttons) => `<div class="person"><span class="em">${esc(u.email)}</span><span class="when">${esc(ago(u.requested || u.decided))}</span>${buttons}</div>`;
  const btn = (email, status, label, primary) => `<button class="${primary ? "btn primary" : "btn"}" data-email="${esc(email)}" data-status="${status}">${label}</button>`;
  const pending = people("pending"), approved = people("approved"), other = d.users.filter(u => ["denied", "revoked"].includes(u.status));
  const openInvites = d.invites.filter(i => i.uses.length < i.max_uses);
  view.innerHTML = `${backLink("#/settings", "Settings")}<h1>Admin</h1>
    <h2>Waiting for approval</h2>
    <div class="card">${pending.length ? pending.map(u => row(u, btn(u.email, "approved", "Approve", true) + btn(u.email, "denied", "Deny"))).join("") : `<div class="empty">Nobody waiting.</div>`}</div>
    <h2>Invite a friend</h2>
    <div class="card"><div class="copyrow"><input type="text" id="note" placeholder="Who it's for (optional)"><input type="number" id="uses" min="1" max="50" value="1" inputmode="numeric" aria-label="How many people" title="How many people can use it" style="flex:none;width:4.5em"><button class="btn primary" id="mkinvite">Make link</button></div>
      <div id="newlink"></div>
      ${openInvites.map(i => `<div class="person"><span class="em">${esc(i.note || "Unnamed invite")}
          <div class="when">${i.max_uses > 1 ? `${i.uses.length} of ${i.max_uses} joined` : "For one person"}${i.uses.length ? `: ${i.uses.map(u => esc(u.email)).join(", ")}` : ""}</div></span>
        <span class="when">${esc(ago(i.created))}</span>
        <button class="btn" data-copy="${esc(i.link)}">Copy link</button><button class="btn" data-del="${esc(i.code)}">${i.uses.length ? "Close" : "Delete"}</button></div>`).join("")}</div>
    <p class="small muted">Set how many people can use a link (one for a single friend, more for a group chat). Whoever signs in with it is approved straight away. Close a group link to stop it.</p>
    <h2>Approved (${approved.length})</h2>
    <div class="card">${approved.map(u => row(u, ME.email === u.email ? `<span class="small muted">You</span>` : btn(u.email, "revoked", "Revoke"))).join("")}</div>
    ${other.length ? `<h2>Denied or revoked</h2><div class="card">${other.map(u => row(u, btn(u.email, "approved", "Approve"))).join("")}</div>` : ""}
    ${usageBlock(d.usage, esc)}`;
  view.querySelectorAll("[data-status]").forEach(b => b.addEventListener("click", async () => {
    b.disabled = true;
    await send("/api/admin/users", "POST", { email: b.dataset.email, status: b.dataset.status });
    adminView();
  }));
  const copy = async (text, b) => {
    try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; } catch { prompt("Copy this link:", text); }
  };
  view.querySelectorAll("[data-copy]").forEach(b => b.addEventListener("click", () => copy(b.dataset.copy, b)));
  view.querySelectorAll("[data-del]").forEach(b => b.addEventListener("click", async () => {
    await send(`/api/admin/invites/${encodeURIComponent(b.dataset.del)}`, "DELETE");
    adminView();
  }));
  document.getElementById("mkinvite").addEventListener("click", async () => {
    const r = await send("/api/admin/invites", "POST", { note: document.getElementById("note").value, uses: +document.getElementById("uses").value || 1 });
    await adminView();
    document.getElementById("newlink").innerHTML = `<div class="copyrow"><input type="text" readonly value="${esc(r.link)}"><button class="btn" id="copynew">Copy</button></div>`;
    document.getElementById("copynew").addEventListener("click", e => copy(r.link, e.target));
  });
}
