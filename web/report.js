// Report a problem (#/report, footer link on every page) and Settings > Your reports: anonymous GitHub issues via
// /api/bug (lightsout/bugs.py). Loaded on demand by web/app.js; helpers come in `c`.
let c;

function deviceLabel() {
  const ua = navigator.userAgent;
  const os = { ios: /iPad/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1) ? "iPad" : "iPhone",
    "ios-other": "iPhone", android: "Android", desktop: /Mac/.test(ua) ? "Mac" : /Windows/.test(ua) ? "Windows" : /Linux/.test(ua) ? "Linux" : "Computer" }[c.device()];
  const browser = /EdgiOS|Edg\//.test(ua) ? "Edge" : /CriOS|Chrome\//.test(ua) ? "Chrome" : /FxiOS|Firefox\//.test(ua) ? "Firefox"
    : /Safari\//.test(ua) ? "Safari" : "browser";
  const e = c.screenEdges(), edges = e.left || e.right ? ` · sides ${e.left}/${e.right}` : "";
  return `${os} · ${browser}${c.isStandalone() ? " · home-screen app" : ""} · ${window.innerWidth}px wide${edges}`;
}

const REPORT_STATE = { open: ["Open", ""], fixed: ["Fixed", "ok"], closed: ["Closed", "warn"] };
function reportList(reports) {
  if (!reports.length) return "";
  return `<div class="card">${reports.map(r => {
    const [label, cls] = REPORT_STATE[r.state] || REPORT_STATE.open;
    return `<a class="report-row" href="${c.esc(r.url || "#")}" target="_blank" rel="noopener">
      <span class="report-head"><span class="pill ${cls}">${label}</span><b>${c.esc(r.title)}</b></span>
      <span class="muted small">${r.kind === "idea" ? "Idea" : "Bug"} #${r.issue} · sent ${c.esc(new Date(r.created).toLocaleDateString(undefined, { month: "short", day: "numeric" }))}</span>
      ${r.reply ? `<span class="report-reply small"><b>Reply:</b> ${c.esc(r.reply.length > 280 ? r.reply.slice(0, 279) + "…" : r.reply)}</span>` : ""}
    </a>`;
  }).join("")}</div>`;
}

export async function showMyReports(ctx, boxId) {
  c = ctx;
  const box = document.getElementById(boxId);
  if (!box) return;
  const d = await c.api("/api/bugs").catch(() => null);
  if (!d) { box.innerHTML = ""; return; }
  box.innerHTML = d.reports.length ? `<h2>Your reports</h2>${reportList(d.reports)}<p class="small muted help">Tap one to see it on GitHub. It says Fixed once it's been sorted out.</p>` : "";
}

export function reportView(ctx, kind = "bug") {
  c = ctx;
  c.setNav("");
  const page = c.reportFrom;
  c.view.innerHTML = `
    ${c.backLink(c.reportFrom || "#/")}<h1>Report a problem</h1>
    <div class="tabs" role="group" aria-label="Kind">
      <a href="#/report" data-kind="bug" class="${kind === "bug" ? "active" : ""}">Something's wrong</a>
      <a href="#/report" data-kind="idea" class="${kind === "idea" ? "active" : ""}">I have an idea</a>
    </div>
    <div class="card pad16">
      <textarea id="bugtext" class="field bugtext" rows="7" maxlength="4000" placeholder="${kind === "idea"
        ? "What would make the app better?" : "What happened, and what did you expect instead? Which series, race or driver, if it's about one."}"></textarea>
      <p class="small muted help" style="margin-top:10px">Sent with it: the page you were on (<code>${c.esc(page)}</code>), ${c.esc(deviceLabel())}, and the app version. Not your name or email.</p>
      <p class="small muted help"><b>Reports are posted publicly on GitHub</b>, so leave out anything private.</p>
      <div style="display:flex;gap:10px;align-items:center;margin-top:12px;flex-wrap:wrap">
        <button class="btn primary" id="bugsend">Send</button><a href="${c.esc(page)}" class="small">Cancel</a>
      </div>
      <p class="small muted help" id="bugmsg" role="status"></p>
    </div>
    <div id="myreports"></div>`;
  c.view.querySelectorAll("[data-kind]").forEach(b => b.addEventListener("click", ev => {
    ev.preventDefault();
    const text = document.getElementById("bugtext").value;
    reportView(c, b.dataset.kind);
    document.getElementById("bugtext").value = text;
  }));
  const msg = t => { document.getElementById("bugmsg").textContent = t; };
  document.getElementById("bugsend").addEventListener("click", async e => {
    const text = document.getElementById("bugtext").value.trim();
    if (text.length < 10) { msg("Tell us a bit more (at least a sentence)."); return; }
    e.target.disabled = true;
    msg("Sending…");
    try {
      const r = await c.postJSON("/api/bug", { kind, text, page, device: deviceLabel() });
      if (r.link) {  // this install isn't connected to GitHub: hand over GitHub's own form, filled in
        window.open(r.link, "_blank", "noopener");
        msg("Opened GitHub's form in a new tab (you'll need a GitHub account there).");
        e.target.disabled = false;
        return;
      }
      c.view.innerHTML = `<h1>Thanks!</h1>
        <div class="card pad16"><p style="margin-top:0">It's in as <a href="${c.esc(r.url)}" target="_blank" rel="noopener">#${r.issue}: ${c.esc(r.title)}</a>.</p>
        <p class="small muted help">You can follow it under <a href="#/settings">Settings → Your reports</a>; it says Fixed once it's been sorted out.</p>
        <div style="margin-top:12px"><a class="btn primary" href="${c.esc(page)}">Back to where I was</a></div></div>`;
    } catch (err) {
      msg(err.detail || "Couldn't send it. Check your connection and try again.");
      e.target.disabled = false;
    }
  });
  showMyReports(c, "myreports");
}
