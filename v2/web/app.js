"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, m => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[m]));
const money = n => (n == null || n === "") ? "—" : "$" + Number(n).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

const STATUS = {
  placed: ["Placed", "#60a5fa"], shipped: ["Shipped", "#a78bfa"], out_for_delivery: ["Out for delivery", "#fbbf24"],
  delivered: ["Delivered", "#34d399"], delayed: ["Delayed", "#f97316"], cancelled: ["Cancelled", "#f87171"],
  refunded: ["Refunded", "#f87171"], returned: ["Returned", "#9ca3af"],
};
const pill = s => { const [t, c] = STATUS[s] || [s, "#9ca3af"]; return `<span class="pill" style="--c:${c}">${esc(t)}</span>`; };

const NAV = [["home", "Home", "◆"], ["inventory", "Inventory", "▦"], ["orders", "Orders", "✦"], ["settings", "Settings", "⚙"]];
const PAGES = {};
let route = "home";

function renderNav() {
  $("#nav").innerHTML = NAV.map(([id, label, ic]) =>
    `<button class="navbtn${id === route ? " on" : ""}" data-nav="${id}"><span class="ni">${ic}</span>${label}</button>`).join("");
  $("#nav").onclick = e => { const b = e.target.closest("[data-nav]"); if (b) go(b.dataset.nav); };
}
function go(r) {
  route = r; document.getElementById("app").classList.remove("open"); renderNav();
  $("#crumb").textContent = (NAV.find(n => n[0] === r) || [, r])[1];
  (PAGES[r] || PAGES.home)($("#view"));
}
function toast(msg, bad) {
  const t = document.createElement("div"); t.className = "toast" + (bad ? " bad" : ""); t.textContent = msg;
  $("#toasts").appendChild(t); setTimeout(() => t.remove(), 3200);
}
function tiles(items) { return `<div class="tiles">${items.map(([k, v]) => `<div class="tile"><div class="tv">${v}</div><div class="tk">${k}</div></div>`).join("")}</div>`; }

function modal(html) {
  const ov = $("#overlay"); ov.innerHTML = `<div class="modal">${html}</div>`; ov.classList.remove("hidden");
  const close = () => { ov.classList.add("hidden"); ov.innerHTML = ""; };
  ov.onclick = e => { if (e.target === ov) close(); };
  $$("[data-close]", ov).forEach(b => b.onclick = close);
  return close;
}

// ---- Home ----
PAGES.home = async (v) => {
  v.innerHTML = `<div class="card"><h2>Demented Toolbox</h2><p>Mac rebuild. Your orders and your stock — nothing else.</p>
    <div class="kv" id="kv"><span>Status</span><b>checking…</b></div></div>`;
  try {
    const h = await api("/api/health");
    $("#ver").textContent = "v" + h.version + (h.build ? " · build " + h.build : "");
    $("#kv").innerHTML = `<span>Status</span><b style="color:var(--green)">running</b>
      <span>Version</span><b>${esc(h.version)}</b><span>Build</span><b>${h.build}</b>
      <span>Platform</span><b>${h.mac ? "macOS" : "other"}</b>`;
    setStatus(true, "connected");
  } catch (e) { setStatus(false, "offline"); }
};
function setStatus(ok, text) { $("#dot").className = "dot " + (ok ? "ok" : "bad"); $("#status").textContent = text; }

// ---- Inventory ----
const INV = { q: "" };
PAGES.inventory = async (v) => {
  v.innerHTML = `<div class="pagehead">
      <div class="search"><input id="inv-q" placeholder="Search name, set, barcode…" value="${esc(INV.q)}"></div>
      <div class="actions"><button class="btn" id="inv-scan">Scan barcode</button><button class="btn p" id="inv-add">Add item</button></div>
    </div><div id="inv-sum"></div><div id="inv-list" class="tablewrap"></div>`;
  $("#inv-q").oninput = e => { INV.q = e.target.value; clearTimeout(INV._t); INV._t = setTimeout(loadInv, 180); };
  $("#inv-add").onclick = () => itemForm();
  $("#inv-scan").onclick = () => scanForm();
  await loadInv();
};
async function loadInv() {
  const d = await api("/api/inventory?q=" + encodeURIComponent(INV.q));
  const s = d.summary;
  $("#inv-sum").innerHTML = tiles([["Items", s.items], ["Units", s.units], ["Cost value", money(s.cost_value)], ["Retail value", money(s.retail_value)]]);
  $("#inv-list").innerHTML = d.items.length ? `<table class="t"><thead><tr>
      <th>Product</th><th>Set</th><th>Type</th><th class="r">Qty</th><th class="r">Cost</th><th class="r">Price</th><th></th></tr></thead><tbody>
    ${d.items.map(i => `<tr data-id="${i.id}">
      <td><b>${esc(i.name)}</b>${i.upc ? `<div class="sub mono">${esc(i.upc)}</div>` : ""}</td>
      <td>${esc(i.set_name) || "—"}</td><td>${esc(i.product_type) || "—"}</td>
      <td class="r"><button class="step" data-d="-1">−</button><span class="qv">${i.qty}</span><button class="step" data-d="1">+</button></td>
      <td class="r">${money(i.cost)}</td><td class="r">${money(i.price)}</td>
      <td class="r"><button class="link" data-edit>Edit</button></td></tr>`).join("")}</tbody></table>`
    : `<div class="empty">No items yet. Scan a barcode or add one by hand.</div>`;
  $$("#inv-list tr[data-id]").forEach(tr => {
    const id = +tr.dataset.id;
    $$(".step", tr).forEach(b => b.onclick = async () => { await api("/api/inventory/adjust", { id, delta: +b.dataset.d }); loadInv(); });
    const e = $("[data-edit]", tr); if (e) e.onclick = () => itemForm(d.items.find(x => x.id === id));
  });
}
function itemForm(it) {
  const f = (k, v = "") => it ? (it[k] ?? "") : v;
  const close = modal(`<h3>${it ? "Edit item" : "Add item"}</h3>
    <label>Name<input id="f-name" value="${esc(f("name"))}"></label>
    <div class="row2"><label>Set<input id="f-set" value="${esc(f("set_name"))}"></label><label>Type<input id="f-type" value="${esc(f("product_type"))}"></label></div>
    <div class="row2"><label>Qty<input id="f-qty" type="number" value="${it ? it.qty : 1}"></label><label>Barcode<input id="f-upc" value="${esc(f("upc"))}"></label></div>
    <div class="row2"><label>Cost<input id="f-cost" type="number" step="0.01" value="${esc(f("cost"))}"></label><label>Price<input id="f-price" type="number" step="0.01" value="${esc(f("price"))}"></label></div>
    <div class="mfoot">${it ? '<button class="btn danger" id="f-del">Delete</button>' : ""}<span style="flex:1"></span>
      <button class="btn" data-close>Cancel</button><button class="btn p" id="f-save">Save</button></div>`);
  $("#f-save").onclick = async () => {
    const body = { name: $("#f-name").value, set_name: $("#f-set").value, product_type: $("#f-type").value,
      upc: $("#f-upc").value, cost: $("#f-cost").value, price: $("#f-price").value };
    try {
      if (it) { await api("/api/inventory/set", { id: it.id, ...body }); if (+$("#f-qty").value !== it.qty) await api("/api/inventory/set", { id: it.id, qty: +$("#f-qty").value }); }
      else await api("/api/inventory/create", { ...body, qty: +$("#f-qty").value });
      close(); toast("Saved"); loadInv();
    } catch (e) { toast(e.message, true); }
  };
  const del = $("#f-del"); if (del) del.onclick = async () => { await api("/api/inventory/remove", { id: it.id }); close(); toast("Removed"); loadInv(); };
}
function scanForm() {
  const close = modal(`<h3>Scan / enter a barcode</h3><p class="muted">On the phone this is the camera. Here, type or paste a barcode.</p>
    <label>Barcode<input id="s-upc" autofocus></label><label>Qty<input id="s-qty" type="number" value="1"></label>
    <div class="mfoot"><span style="flex:1"></span><button class="btn" data-close>Cancel</button><button class="btn p" id="s-go">Scan</button></div>`);
  $("#s-go").onclick = async () => {
    const upc = $("#s-upc").value.trim(); if (!upc) return;
    try {
      const r = await api("/api/inventory/scan", { upc, qty: +$("#s-qty").value || 1 });
      if (r.matched) { close(); toast(`${r.item.name} → ${r.item.qty} in stock`); loadInv(); }
      else { close(); nameForm(r.upc, r.suggestion); }
    } catch (e) { toast(e.message, true); }
  };
}
function nameForm(upc, suggestion) {
  const sug = (suggestion && suggestion.name) ? suggestion.name : "";
  const close = modal(`<h3>New barcode</h3><p class="muted mono">${esc(upc)}</p><p>${sug ? "Found online — check the name and save." : "Name it once — it's remembered after this."}</p>
    <label>Name<input id="n-name" value="${esc(sug)}" autofocus></label>
    <div class="row2"><label>Set<input id="n-set"></label><label>Type<input id="n-type" placeholder="ETB, Booster Box…"></label></div>
    <div class="row2"><label>Qty<input id="n-qty" type="number" value="1"></label><label>Cost<input id="n-cost" type="number" step="0.01"></label></div>
    <div class="mfoot"><span style="flex:1"></span><button class="btn" data-close>Cancel</button><button class="btn p" id="n-go">Save</button></div>`);
  $("#n-go").onclick = async () => {
    try {
      await api("/api/inventory/name", { upc, name: $("#n-name").value, set_name: $("#n-set").value,
        product_type: $("#n-type").value, qty: +$("#n-qty").value || 1, cost: $("#n-cost").value });
      close(); toast("Added to stock"); loadInv();
    } catch (e) { toast(e.message, true); }
  };
}

// ---- Orders ----
const ORD = { q: "", status: "all" };
PAGES.orders = async (v) => {
  v.innerHTML = `<div class="pagehead">
      <div class="search"><input id="ord-q" placeholder="Search retailer, order #, tracking…" value="${esc(ORD.q)}"></div>
      <div class="actions"><select id="ord-status">${["all", "placed", "shipped", "out_for_delivery", "delivered", "delayed", "cancelled"].map(s => `<option value="${s}"${s === ORD.status ? " selected" : ""}>${s === "all" ? "All statuses" : (STATUS[s] ? STATUS[s][0] : s)}</option>`).join("")}</select></div>
    </div><div id="ord-sum"></div><div id="ord-list" class="tablewrap"></div>`;
  $("#ord-q").oninput = e => { ORD.q = e.target.value; clearTimeout(ORD._t); ORD._t = setTimeout(loadOrders, 180); };
  $("#ord-status").onchange = e => { ORD.status = e.target.value; loadOrders(); };
  await loadOrders();
};
async function loadOrders() {
  const d = await api(`/api/orders?q=${encodeURIComponent(ORD.q)}&status=${ORD.status}`);
  $("#ord-sum").innerHTML = tiles([["Orders", d.summary.total], ["Open", d.summary.open],
    ["Delivered", d.summary.by_status.delivered || 0], ["Cancelled", d.summary.by_status.cancelled || 0]]);
  $("#ord-list").innerHTML = d.orders.length ? `<table class="t"><thead><tr>
      <th>Retailer</th><th>Order #</th><th>Status</th><th class="r">Items</th><th class="r">Total</th><th>Updated</th></tr></thead><tbody>
    ${d.orders.map(o => `<tr data-id="${o.id}"><td><b>${esc(o.retailer)}</b></td><td class="mono">${esc(o.order_number)}</td>
      <td>${pill(o.status)}</td><td class="r">${o.item_count}</td><td class="r">${money(o.total)}</td>
      <td class="sub">${esc((o.updated_at || "").replace("T", " ").slice(0, 16))}</td></tr>`).join("")}</tbody></table>`
    : `<div class="empty">No orders yet. They appear as your confirmation emails come in.</div>`;
  $$("#ord-list tr[data-id]").forEach(tr => tr.onclick = () => orderDrawer(+tr.dataset.id));
}
async function orderDrawer(id) {
  const { order: o } = await api("/api/orders/get?id=" + id); if (!o) return;
  const dr = $("#drawer");
  dr.innerHTML = `<div class="dr-head"><div><div class="sub">${esc(o.retailer)}</div><h3>${esc(o.order_number)}</h3></div>
      <button class="x" data-close>✕</button></div>
    <div class="kv"><span>Status</span><b>${pill(o.status)}</b><span>Total</span><b>${money(o.total)}</b>
      ${o.tracking ? `<span>Tracking</span><b class="mono">${esc(o.carrier)} ${esc(o.tracking)}</b>` : ""}
      <span>In stock</span><b>${o.to_inventory ? "added" : "no"}</b></div>
    <h4>Items</h4>${o.items.length ? `<ul class="items">${o.items.map(i => `<li><span>${esc(i.name)}</span><span>×${i.qty} ${money(i.price)}</span></li>`).join("")}</ul>` : '<p class="muted">None read from the email.</p>'}
    <h4>History</h4><ul class="timeline">${o.events.map(e => `<li>${pill(e.status)}<span class="sub">${esc((e.ts || "").replace("T", " ").slice(0, 16))}</span><span>${esc(e.note)}</span></li>`).join("")}</ul>`;
  dr.classList.add("open"); $("[data-close]", dr).onclick = () => dr.classList.remove("open");
}

// ---- Settings (email accounts + phone pairing) ----
PAGES.settings = async (v) => {
  v.innerHTML = `<div class="card"><h2>Email accounts</h2>
      <p>Toolbox reads your own order confirmations to track orders. Use an app-specific password, not your main one.</p>
      <div id="mail-list"></div>
      <div class="row2" style="margin-top:12px"><input id="m-email" placeholder="you@icloud.com"><input id="m-pw" type="password" placeholder="app password"></div>
      <input id="m-host" placeholder="IMAP host (auto for iCloud/Gmail/Outlook/Yahoo)" style="margin-top:8px;width:100%">
      <div class="mfoot"><button class="btn" id="m-sync">Sync now</button><span style="flex:1"></span><button class="btn p" id="m-add">Add account</button></div>
    </div>
    <div class="card" style="margin-top:18px"><h2>Phone access</h2><div id="phone-box">…</div></div>
    <div class="card" style="margin-top:18px"><h2>Scanning</h2>
      <label class="rowtog"><input type="checkbox" id="lk-on"> Look up unknown barcodes online first</label>
      <p class="sub">On: a new barcode is checked against an online product database to pre-fill its name (you still confirm). Off: you name every new barcode yourself. Either way it's remembered after the first time.</p></div>
    <div class="card" style="margin-top:18px"><h2>Software update</h2><div id="upd-box">…</div></div>`;
  await loadMail(); await loadPhone(); await loadUpdate();
  const lk = await api("/api/lookup/settings", {});
  $("#lk-on").checked = lk.enabled;
  $("#lk-on").onchange = async e => { await api("/api/lookup/settings", { on: e.target.checked }); };
  $("#m-add").onclick = async () => {
    try { await api("/api/mail/add", { email: $("#m-email").value, password: $("#m-pw").value, host: $("#m-host").value }); toast("Account added"); $("#m-email").value = $("#m-pw").value = $("#m-host").value = ""; loadMail(); }
    catch (e) { toast(e.message, true); }
  };
  $("#m-sync").onclick = async () => { $("#m-sync").textContent = "Syncing…"; try { const r = await api("/api/mail/sync", {}); toast(`Synced — ${r.orders} order(s) from ${r.fetched} new email(s)`); } catch (e) { toast(e.message, true); } $("#m-sync").textContent = "Sync now"; loadMail(); };
};
async function loadMail() {
  const d = await api("/api/mail/accounts");
  $("#mail-list").innerHTML = d.accounts.length ? d.accounts.map(a => `<div class="acct" data-id="${a.id}">
    <div><b>${esc(a.email)}</b><div class="sub">${esc(a.host)}${a.last_sync ? " · synced " + esc(a.last_sync.replace("T", " ").slice(0, 16)) : " · not synced yet"}${a.last_error ? ` · <span style="color:var(--red)">${esc(a.last_error)}</span>` : ""}</div></div>
    <div><button class="btn sm" data-tog>${a.enabled ? "On" : "Off"}</button><button class="link" data-rm>Remove</button></div></div>`).join("")
    : `<div class="sub">No accounts yet.</div>`;
  $$("#mail-list .acct").forEach(el => {
    const id = +el.dataset.id, a = d.accounts.find(x => x.id === id);
    $("[data-tog]", el).onclick = async () => { await api("/api/mail/enable", { id, on: !a.enabled }); loadMail(); };
    $("[data-rm]", el).onclick = async () => { await api("/api/mail/remove", { id }); loadMail(); };
  });
}
async function loadPhone() {
  const s = await api("/api/phone/status");
  const box = $("#phone-box");
  if (!s.enabled) {
    box.innerHTML = `<p>Let the iPhone app reach this Mac to scan into inventory.</p><button class="btn p" id="ph-on">Turn on</button>`;
    $("#ph-on").onclick = async () => { await api("/api/phone/enable", { on: true }); loadPhone(); };
    return;
  }
  box.innerHTML = `<p>In the DT Scanner app, enter this address and code:</p>
    <div class="kv"><span>Address</span><b class="mono">${(s.addresses[0] || "this-mac.local:8765")}</b>
      <span>Pairing code</span><b class="mono" style="font-size:20px;letter-spacing:3px">${s.code || "— tap New code —"}</b></div>
    <div class="mfoot"><button class="btn" id="ph-code">New code</button><span style="flex:1"></span><button class="link" id="ph-off">Turn off</button></div>
    ${s.addresses.length > 1 ? `<div class="sub" style="margin-top:8px">Other addresses: ${s.addresses.slice(1).map(esc).join(", ")}</div>` : ""}`;
  $("#ph-code").onclick = async () => { await api("/api/phone/code", {}); loadPhone(); };
  $("#ph-off").onclick = async () => { await api("/api/phone/enable", { on: false }); loadPhone(); };
}

async function loadUpdate() {
  const box = $("#upd-box"); if (!box) return;
  let s;
  try { s = await api("/api/update/status"); } catch (e) { box.textContent = "Update check unavailable."; return; }
  if (s.phase === "downloading" || s.phase === "installing" || s.phase === "ready") {
    box.innerHTML = `<p>Installing update… the app will restart on its own.</p>`; return;
  }
  const line = s.available
    ? `<b>Update available — build ${s.latest}</b> <span class="sub">(you're on ${s.current})</span>${s.notes ? `<div class="sub" style="margin-top:6px">${esc(s.notes).slice(0, 300)}</div>` : ""}`
    : `<b>You're up to date</b> <span class="sub">build ${s.current}</span>`;
  box.innerHTML = `<div>${line}</div>${s.error ? `<div class="sub" style="color:var(--red)">${esc(s.error)}</div>` : ""}
    <div class="mfoot"><button class="btn" id="upd-check">${s.checking ? "Checking…" : "Check now"}</button><span style="flex:1"></span>
      ${s.available ? '<button class="btn p" id="upd-install">Install &amp; restart</button>' : ""}</div>`;
  $("#upd-check").onclick = async () => { $("#upd-check").textContent = "Checking…"; try { await api("/api/update/check", {}); } catch (e) {} loadUpdate(); };
  const inst = $("#upd-install");
  if (inst) inst.onclick = async () => {
    if (!confirm("Install the update and restart the app?")) return;
    inst.textContent = "Starting…";
    try { await api("/api/update/install", {}); box.innerHTML = "<p>Installing… the app will close and reopen in a moment.</p>"; }
    catch (e) { toast(e.message, true); loadUpdate(); }
  };
}

async function boot() { renderNav(); go("home"); }
boot();
