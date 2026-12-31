"use strict";
const $ = (s, r = document) => r.querySelector(s);
const api = async (path, body) => {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.status);
  return data;
};

const NAV = [["home", "Home"]];
const PAGES = {};
let route = "home";

function renderNav() {
  $("#nav").innerHTML = NAV.map(([id, label]) =>
    `<button class="navbtn${id === route ? " on" : ""}" data-nav="${id}">${label}</button>`).join("");
  $("#nav").onclick = e => { const b = e.target.closest("[data-nav]"); if (b) go(b.dataset.nav); };
}

function go(r) {
  route = r;
  document.getElementById("app").classList.remove("open");
  renderNav();
  $("#crumb").textContent = (NAV.find(n => n[0] === r) || [, r])[1];
  (PAGES[r] || PAGES.home)($("#view"));
}

PAGES.home = async (v) => {
  v.innerHTML = `<div class="card"><h2>Demented Toolbox</h2><p>Rebuilt for Mac. The foundation is live.</p>
    <div class="kv" id="kv"><span>Status</span><b id="hs">checking…</b></div></div>`;
  try {
    const h = await api("/api/health");
    $("#ver").textContent = "v" + h.version + (h.build ? " · build " + h.build : "");
    $("#kv").innerHTML = `
      <span>Status</span><b style="color:var(--green)">running</b>
      <span>Version</span><b>${h.version}</b>
      <span>Build</span><b>${h.build}</b>
      <span>Schema</span><b>${h.schema}</b>
      <span>Platform</span><b>${h.mac ? "macOS" : "other"}</b>
      <span>Server time</span><b class="mono">${h.time}</b>`;
    setStatus(true, "connected");
  } catch (e) {
    $("#hs").textContent = "error: " + e.message;
    setStatus(false, "offline");
  }
};

function setStatus(ok, text) {
  $("#dot").className = "dot " + (ok ? "ok" : "bad");
  $("#status").textContent = text;
}

async function boot() {
  renderNav();
  go("home");
}
boot();
