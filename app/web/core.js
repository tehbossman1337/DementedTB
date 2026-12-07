/* Demented Toolbox UI core: helpers, shell, lock screen, router */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => n == null || n === '' ? '—' : '$' + Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fdate = d => { if (!d) return '—'; const t = new Date(String(d).replace(' ', 'T')); return isNaN(t) ? d : t.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }); };
const fdt = d => { if (!d) return '—'; const t = new Date(String(d).replace(' ', 'T')); return isNaN(t) ? d : t.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }); };
const store = { get(k, d) { try { const v = localStorage.getItem('dt.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } }, set(k, v) { try { localStorage.setItem('dt.' + k, JSON.stringify(v)); } catch (e) { } } };

const IC = {
  truck: '<path d="M3 7h11v9H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="17.5" r="1.7"/><circle cx="17" cy="17.5" r="1.7"/>',
  ticket: '<path d="M3 8a2 2 0 002-2h14a2 2 0 002 2v2a2 2 0 000 4v2a2 2 0 01-2 2H5a2 2 0 01-2-2v-2a2 2 0 000-4z"/><path d="M14 6v12" stroke-dasharray="2 2"/>',
  tag: '<path d="M3 12V4a1 1 0 011-1h8l9 9-9 9z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  box: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
  bell: '<path d="M6 16V11a6 6 0 0112 0v5l1.5 2h-15z"/><path d="M10 20a2 2 0 004 0"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3.5 7l8.5 6 8.5-6"/>',
  discord: '<path d="M7.5 6.5C9 5.8 10.5 5.5 12 5.5s3 .3 4.5 1c2 2.7 3 5.6 3.2 9-1.3 1-2.7 1.6-4.2 2l-.9-1.6c.5-.2 1-.4 1.4-.7-.3-.2-.6-.4-.9-.5-2.2 1-4.8 1-7 0-.3.1-.6.3-.9.5.4.3.9.5 1.4.7L7 17.5c-1.5-.4-2.9-1-4.2-2 .2-3.4 1.2-6.3 3.2-9z" stroke-linejoin="round"/><circle cx="9.3" cy="12" r="1.1" fill="currentColor"/><circle cx="14.7" cy="12" r="1.1" fill="currentColor"/>',
  target: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="7.5"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>',
  doc: '<path d="M7 3h8l4 4v14H7z"/><path d="M15 3v4h4M10 12h6M10 16h6"/>',
  layers: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z"/>',
  refresh: '<path d="M20 11a8 8 0 00-14-4L4 9M4 4v5h5M4 13a8 8 0 0014 4l2-2M20 20v-5h-5"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="9" cy="10" r="1.7"/><path d="M4 18l5-5 4 4 3-3 4 4"/>',
  min: '<path d="M5 12h14"/>', max: '<rect x="6" y="6" width="12" height="12" rx="1.5"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
  dots: '<circle cx="5" cy="12" r="1.6" fill="currentColor"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/><circle cx="19" cy="12" r="1.6" fill="currentColor"/>',
  user: '<circle cx="12" cy="8" r="3.6"/><path d="M4.5 20c.6-3.8 3.7-6 7.5-6s6.9 2.200 7.500 6"/>',
  card: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3 10h18M7 15h4"/>',
  key: '<circle cx="8" cy="15" r="3.5"/><path d="M10.500 12.500L19 4M16 7l2.500 2.500M13.500 9.500L15.500 11.500"/>',
  archive: '<rect x="3" y="4" width="18" height="5" rx="1.5"/><path d="M5 9v9a2 2 0 002 2h10a2 2 0 002-2V9M10 13h4"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  tag: '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.500" cy="8.500" r="1.400"/>',
  receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
  scan: '<path d="M4 8V5a1 1 0 011-1h3M16 4h3a1 1 0 011 1v3M20 16v3a1 1 0 01-1 1h-3M8 20H5a1 1 0 01-1-1v-3M4 12h16"/>',
  inbox: '<path d="M3 13l2.5-7.5A2 2 0 017.4 4h9.2a2 2 0 011.9 1.5L21 13v5a2 2 0 01-2 2H5a2 2 0 01-2-2z"/><path d="M3 13h5l1.5 2.5h5L16 13h5"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
  flag: '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  clip: '<path d="M20 11.5l-8 8a5 5 0 01-7-7l8.5-8.5a3.3 3.3 0 014.7 4.7L9.7 17.2a1.6 1.6 0 01-2.3-2.3l7.6-7.6"/>',
  dot: '<circle cx="12" cy="12" r="4" fill="currentColor"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
};
const icon = (n, s = 20) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${IC[n] || ''}</svg>`;
const LOGO = `<svg width="26" height="26" viewBox="0 0 40 40"><path d="M10 7h10.5c7 0 11.5 4.6 11.5 13S27.500 33 20.500 33H10z" fill="#0d0d13"/><path d="M16 14h4c3.300 0 5.500 2.300 5.500 6s-2.200 6-5.500 6h-4z" fill="#e5304f"/></svg>`;

/* ---------- api */
let locked = false;
async function api(path, body) {
  let r; const ac = new AbortController(); const to = setTimeout(() => ac.abort(), path.startsWith('/api/update') || path.includes('/export') || path.includes('/sync') ? 600000 : 45000);
  try {
    r = await fetch(path, body === undefined ? { signal: ac.signal } : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: ac.signal });
  } catch (e) { throw new Error(e.name === 'AbortError' ? 'The app took too long to answer. Try again in a moment.' : 'The app is not responding. Close and reopen it.'); } finally { clearTimeout(to); }
  let j = {};
  try { j = await r.json(); } catch (e) { }
  if (r.status === 403 && j.locked) { showLock(); throw new Error(j.error); }
  if (!r.ok) throw new Error(j.error || ('Error ' + r.status));
  return j;
}
const act = async (fn, okMsg) => { try { const r = await fn(); if (okMsg) toast(okMsg); return r; } catch (e) { toast(e.message, true); return null; } };

function toast(msg, isErr) {
  const t = document.createElement('div'); t.className = 'toast' + (isErr ? ' err' : ''); t.textContent = msg;
  $('#toasts').appendChild(t); setTimeout(() => t.remove(), isErr ? 6500 : 3500);
}

/* ---------- modal / drawer / menu */
function modal(html, { wide = false, onMount, onClose } = {}) {
  const ov = $('#overlay');
  if (ov._close && !ov.classList.contains('hidden')) ov._close(true);  // a dialog replacing another still settles the first (no stuck confirmations)
  const back = document.activeElement;
  ov.innerHTML = `<div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true" tabindex="-1">${html}</div>`; ov.classList.remove('hidden');
  const m = $('.modal', ov), h = $('h2', m); if (h) { h.id = 'mdl-t' + Date.now(); m.setAttribute('aria-labelledby', h.id); }
  let done = false;
  const close = replaced => {
    if (done) return; done = true;
    if (!replaced) { ov.classList.add('hidden'); ov.innerHTML = ''; ov._close = null; }
    try { onClose && onClose(); } catch (x) { console.error(x); }
    if (!replaced && back && back.focus && document.contains(back)) back.focus();
  };
  ov.onmousedown = e => { if (e.target === ov) close(); };
  ov._close = close;
  $$('[data-close]', ov).forEach(b => b.onclick = () => close());
  onMount && onMount(m, close);
  setTimeout(() => { if (!m.isConnected || m.contains(document.activeElement)) return; const f = $('input:not([disabled]):not([type=hidden]), select, textarea, .btn.p, .btn', m); (f || m).focus(); }, 30);
  return close;
}
const closeModal = () => { const ov = $('#overlay'); ov._close && ov._close(); };
function confirmBox(title, text, okLabel = 'Confirm', danger = false) {
  return new Promise(res => {
    modal(`<h2>${esc(title)}</h2><p>${text}</p><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn ${danger ? 'danger' : 'p'}" id="cok">${esc(okLabel)}</button></div>`,
      { onMount: (m, close) => { $('#cok', m).onclick = () => { res(true); close(); }; }, onClose: () => res(false) });  // Esc, backdrop or another dialog = Cancel
  });
}
function openDrawer(html, onMount) {
  const d = $('#drawer'); d.innerHTML = html; d.classList.remove('hidden');
  $$('[data-dclose]', d).forEach(b => b.onclick = closeDrawer); onMount && onMount(d);
}
const closeDrawer = () => { $('#drawer').classList.add('hidden'); $('#drawer').innerHTML = ''; };
function menu(ev, items) {
  ev.stopPropagation(); $$('.menu').forEach(m => m.remove());
  const m = document.createElement('div'); m.className = 'menu';
  m.innerHTML = items.map((it, i) => it === '-' ? '<hr>' : `<button class="${it.cls || ''}" data-i="${i}">${esc(it.label)}</button>`).join('');
  document.body.appendChild(m);
  const r = ev.currentTarget.getBoundingClientRect();
  m.style.left = Math.min(r.left, innerWidth - 220) + 'px'; m.style.top = Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 10) + 'px';
  m.onclick = e => { const b = e.target.closest('button'); if (b) { m.remove(); items[+b.dataset.i].fn(); } };
}
document.addEventListener('click', () => { $$('.menu').forEach(m => m.remove()); const bp = $('#bellpanel'); if (!bp.classList.contains('hidden') && !event.target.closest('#bellpanel')) bp.classList.add('hidden'); });
document.addEventListener('keydown', e => {
  const ov = $('#overlay'), open = ov && !ov.classList.contains('hidden');
  if (e.key === 'Escape') { if ($$('.menu').length) { $$('.menu').forEach(m => m.remove()); return; } if (open) closeModal(); else closeDrawer(); return; }
  if (e.key === 'Tab' && open) {  // keep keyboard focus inside the open dialog
    const f = $$('button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea, a[href], [tabindex="0"]', ov).filter(x => x.offsetParent !== null);
    if (!f.length) return; const i = f.indexOf(document.activeElement);
    if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); } else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
  }
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches && e.target.matches('tr[tabindex], .item[tabindex], [role=button][tabindex]')) { e.preventDefault(); e.target.click(); }
});

const busy = async (btn, fn) => { const old = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spin"></span>'; try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = old; } };
const pickFiles = (accept, multiple = true) => new Promise(res => { const i = document.createElement('input'); i.type = 'file'; i.accept = accept; i.multiple = multiple; i.onchange = () => res([...i.files]); i.click(); });
const readText = f => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsText(f); });

/* ---------- state + shell */
const S = { route: 'tracking', info: null, page: null, shell: null, tok: 0 };
const NAV = [
  { id: 'tracker', label: 'Order Tracker', icon: 'truck', items: [['tracking', 'Tracking', 'box'], ['raffles', 'Raffles', 'ticket'], ['stick', 'Stick rates', 'chart'], ['inbox', 'Inbox', 'inbox'], ['email', 'Email accounts', 'mail'], ['webhooks', 'Discord webhooks', 'discord']] },
  { id: 'arsenal', label: 'Arsenal', icon: 'target', items: [['checkouts', 'Checkouts', 'doc'], ['ars_attention', 'Needs attention', 'bell'], ['servers', 'Servers & channels', 'discord'], ['bots', 'Bots & proxies', 'layers'], ['rules', 'Price rules', 'tag']] },
  { id: 'inv', label: 'Inventory', icon: 'archive', items: [['inv_dash', 'Dashboard', 'chart'], ['inv_items', 'Items', 'box'], ['inv_sales', 'Sales', 'tag'], ['inv_receipts', 'Receipts', 'receipt'], ['inv_scan', 'Scan station', 'scan'], ['inv_tax', 'Tax summary', 'doc'], ['inv_settings', 'Fees & settings', 'gear']] },
  { id: 'vault', label: 'Profiles & Accounts', icon: 'user', items: [['profiles', 'Profiles', 'card'], ['siteaccts', 'Accounts', 'key']] },
];
const TITLES = { tracking: ['Order Tracker', 'Tracking'], raffles: ['Order Tracker', 'Raffles'], attention: ['Order Tracker', 'Needs attention'], stick: ['Order Tracker', 'Stick rates'], inbox: ['Order Tracker', 'Inbox'], email: ['Order Tracker', 'Email accounts'], webhooks: ['Order Tracker', 'Discord webhooks'],
  checkouts: ['Arsenal', 'Checkouts'], ars_attention: ['Arsenal', 'Needs attention'], servers: ['Arsenal', 'Servers & channels'], bots: ['Arsenal', 'Bots & proxies'], rules: ['Arsenal', 'Price rules'], profiles: ['Profiles & Accounts', 'Profiles'], siteaccts: ['Profiles & Accounts', 'Accounts'], inv_dash: ['Inventory', 'Dashboard'], inv_items: ['Inventory', 'Items'], inv_sales: ['Inventory', 'Sales'], inv_receipts: ['Inventory', 'Receipts'], inv_scan: ['Inventory', 'Scan station'], inv_tax: ['Inventory', 'Tax summary'], inv_settings: ['Inventory', 'Fees & settings'], settings: ['Demented Toolbox', 'Settings'] };

function renderShell() {
  const open = store.get('groups', { tracker: true, arsenal: true, inv: true, vault: true });
  $('#side').innerHTML = `
    <div class="brand"><div class="logo">${LOGO}</div><div><b>Demented Toolbox</b><span>v${esc(S.info.version)}</span></div></div>
    <div class="sec">MODULES</div>
    ${NAV.map(g => `<button class="grp ${open[g.id] ? '' : 'closed'}" data-grp="${g.id}">${icon(g.icon)}<span>${g.label}</span><span class="car">▼</span></button>
      <div class="sub ${open[g.id] ? '' : 'closed'}" id="sub-${g.id}">${g.items.map(([id, l, ic]) => `<button class="nav" data-nav="${id}">${icon(ic, 18)}<span>${l}</span><span class="side-ind" id="ind-${id}"></span></button>`).join('')}</div>`).join('')}
    <div class="sec">APP</div>
    <button class="grp" data-nav="settings" style="font-weight:500">${icon('gear')}<span>Settings</span></button>
    <div class="me">
      <div class="who"><div class="avatar" id="avatar"></div><div><b id="who-name"></b><span class="plan" id="who-plan"></span></div></div>
      <div class="live-line"><span class="dot" id="live-dot"></span><span id="live-text">…</span></div>
      <button class="upd" id="btn-upd">${icon('refresh', 18)}<span>Check for updates</span></button>
    </div>`;
  $('#side').onclick = e => {
    const g = e.target.closest('[data-grp]'); if (g) { const o = store.get('groups', { tracker: true, arsenal: true }); o[g.dataset.grp] = !o[g.dataset.grp]; store.set('groups', o); g.classList.toggle('closed'); $('#sub-' + g.dataset.grp).classList.toggle('closed'); return; }
    const n = e.target.closest('[data-nav]'); if (n) go(n.dataset.nav);
  };
  $('#btn-upd').onclick = checkUpdates;
  const hasWin = !!(window.pywebview || navigator.userAgent.includes('pywebview'));
  $('#top').innerHTML = `<div class="crumb" id="crumb"></div><div class="grow pywebview-drag-region"></div><div class="live off" id="live-pill"><span class="dot"></span>LIVE</div>
    <button class="iconbtn" id="bell" title="Notifications">${icon('bell', 20)}<span class="badge hidden" id="bell-n">0</span></button>
    <div class="winctl" id="winctl">${['min', 'max', 'x'].map(k => `<button class="${k}" data-win="${k}">${icon(k, 16)}</button>`).join('')}</div>`;
  $('#bell').onclick = e => { e.stopPropagation(); toggleBell(); };
  $('#winctl').onclick = e => { const b = e.target.closest('[data-win]'); if (!b) return; const a = window.pywebview && window.pywebview.api; if (a) a[{ min: 'minimize', max: 'maximize', x: 'close' }[b.dataset.win]](); };
  if (!hasWin) setTimeout(() => { if (!window.pywebview) $('#winctl') && $('#winctl').classList.add('hidden'); }, 1500);
}

async function go(route, force) {
  if (S.route === route && !force && S.page) { renderRoute(); return; }
  S.route = route; location.hash = '#/' + route; closeDrawer(); renderRoute();
}
function renderRoute() {
  const [a, b] = TITLES[S.route] || ['', ''];
  $('#crumb').innerHTML = `<b>${esc(a)}</b><i>/</i>${esc(b)}`;
  $$('[data-nav]').forEach(n => n.classList.toggle('on', n.dataset.nav === S.route));
  const fn = PAGES[S.route]; const v = $('#view'); v.scrollTop = 0;
  if (S.page !== S.route && typeof vstate !== 'undefined') vstate.q = '';
  if (S.page !== S.route || !v.querySelector('.page')) v.innerHTML = '<div class="page skel"><div class="sk h"></div><div class="sk"></div><div class="sk"></div><div class="sk b"></div></div>';
  S.page = S.route; S.tok++; runPage(fn, v);
}
/* Run a page; never leave the screen blank - show what went wrong (and log it) instead. */
function runPage(fn, v) {
  const T = S.tok; S.inflight = (S.inflight || 0) + 1;
  const slow = setTimeout(() => { if (T === S.tok && (!v.querySelector('.page') || v.querySelector('.skel'))) v.innerHTML = '<div class="page"><div class="empty plain" style="margin-top:20px">Still loading… <button class="btn sm" id="rl" style="margin-left:10px">Retry</button></div></div>', $('#rl').onclick = () => refreshPage(); }, 5000);
  Promise.resolve().then(() => fn(v)).catch(e => {
    if (T !== S.tok) return;
    clientLog('page ' + S.route + ': ' + (e && e.stack || e));
    v.innerHTML = `<div class="page"><div class="empty plain" style="margin-top:20px"><b>This page couldn't load</b>${esc(e && e.message || e)}<div style="margin-top:14px"><button class="btn sm p" id="rl">Try again</button> <button class="btn sm" id="rlog">Open the data folder</button></div></div></div>`;
    $('#rl').onclick = () => refreshPage(); $('#rlog').onclick = () => api('/api/open_folder', {}).catch(() => { });
  }).finally(() => { clearTimeout(slow); S.inflight = Math.max(0, (S.inflight || 1) - 1); });
}
function clientLog(msg) { try { fetch('/api/clientlog', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ msg: String(msg).slice(0, 3000) }) }); } catch (e) { } }
window.addEventListener('error', e => clientLog('js error: ' + e.message + ' @' + (e.filename || '').split('/').pop() + ':' + e.lineno));
window.addEventListener('unhandledrejection', e => clientLog('promise: ' + (e.reason && e.reason.stack || e.reason)));
const PAGES = {};
function refreshPage() { if (PAGES[S.route]) { const v = $('#view'); const y = v.scrollTop; S.tok++; runPage(PAGES[S.route], v); setTimeout(() => v.scrollTop = y, 250); } }

async function pollShell() {
  try {
    const s = await api('/api/shell'); S.shell = s;
    const lv = s.live, on = lv.total > 0 && lv.live > 0;
    $('#live-pill').classList.toggle('off', !on); $('#live-dot').className = 'dot ' + (on ? 'g' : '');
    $('#live-text').textContent = lv.total ? `${lv.live} of ${lv.total} inbox${lv.total > 1 ? 'es' : ''} live` : 'No inbox connected';
    const ind = $('#ind-email'); if (ind) ind.innerHTML = lv.total ? `<span class="dot ${on ? 'g' : 'r'}"></span>` : '';
    const iaa = $('#ind-ars_attention'); if (iaa) iaa.innerHTML = s.ars_attention ? `<span class="badge">${s.ars_attention}</span>` : '';
    const ia = $('#ind-attention'); if (ia) ia.innerHTML = s.attention ? `<span class="badge">${s.attention}</span>` : '';
    const bn = $('#bell-n'); bn.textContent = s.unread; bn.classList.toggle('hidden', !s.unread);
    const L = s.license; $('#who-name').textContent = L.user || 'Member'; $('#who-plan').textContent = L.open ? 'Open build' : ({ member: 'Member', pro: 'Pro', trial: 'Trial', dev: 'Developer' }[L.plan] || L.plan) + ' license';
    $('#avatar').innerHTML = `<svg width="38" height="38" viewBox="0 0 38 38"><defs><linearGradient id="ag" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff4d6a"/><stop offset="1" stop-color="#7c1d33"/></linearGradient></defs><rect width="38" height="38" fill="url(#ag)"/><text x="19" y="25" text-anchor="middle" font-size="18" font-weight="700" fill="#fff" font-family="Inter,Segoe UI,sans-serif">${esc((L.user || 'M')[0].toUpperCase())}</text></svg>`;
    const sig = s.unread + ':' + s.attention + ':' + lv.live + ':' + s.sync.running + ':' + s.discord.running;
    if (L.state !== 'active') showLock(); else { if (S.sig && S.sig !== sig) softRefresh(); S.sig = sig; }
  } catch (e) { }
}
function softRefresh() { if (S.inflight) return; const ae = document.activeElement; if (['tracking', 'attention', 'email', 'checkouts', 'servers', 'inv_dash'].includes(S.route) && $('#overlay').classList.contains('hidden') && $('#drawer').classList.contains('hidden') && !(ae && /INPUT|TEXTAREA|SELECT/.test(ae.tagName))) refreshPage(); }

async function toggleBell() {
  const p = $('#bellpanel');
  if (!p.classList.contains('hidden')) { p.classList.add('hidden'); return; }
  const j = await api('/api/notifications');
  p.innerHTML = `<div class="row" style="padding:8px 12px"><b style="flex:1">Notifications</b><button class="btn sm ghost" id="nrd">Mark all read</button><button class="btn sm ghost" id="ncl">Clear</button></div>` +
    (j.items.length ? j.items.map(n => `<div class="nt ${n.read ? '' : 'un'}" data-link="${esc(n.link)}"><b>${esc(n.title)}</b><span>${esc(n.body || '')} · ${fdt(n.ts)}</span></div>`).join('') : '<div class="empty plain" style="margin:8px;border:0">Nothing yet. New orders and checkouts show up here.</div>');
  p.classList.remove('hidden');
  p.onclick = e => { e.stopPropagation(); const n = e.target.closest('.nt'); if (n && n.dataset.link) { p.classList.add('hidden'); go(n.dataset.link); } };
  $('#nrd', p).onclick = async () => { await api('/api/notifications/read', {}); p.classList.add('hidden'); pollShell(); };
  $('#ncl', p).onclick = async () => { await api('/api/notifications/clear', {}); p.classList.add('hidden'); pollShell(); };
  api('/api/notifications/read', {}).then(pollShell);
}

function tokenModal() {
  modal(`<h2>GitHub token</h2><p>Only needed if the release repository is private. Create a token with read-only access to the repository's contents and paste it here, then check for updates again.</p><div class="fld"><input class="inp" id="gt" type="password" placeholder="ghp_…"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="gts">Save</button></div>`,
    { onMount: m => $('#gts', m).onclick = async () => { await act(() => api('/api/update/token', { token: $('#gt', m).value }), 'Saved'); closeModal(); } });
}
async function checkUpdates() {
  const b = $('#btn-upd'); const r = await busy(b, () => act(() => api('/api/update/check')));
  if (!r) return;
  if (!r.ok) { toast(r.error, true); if (/token|private|No release/i.test(r.error)) tokenModal(); return; }
  if (!r.update) return toast(`You're up to date (build ${r.current}).`);
  updateModal(r);
}
function installScreen(text) {  // the whole window, so nothing gets clicked while the new version is put in place
  let s = $('#upd-screen'); if (!s) { s = document.createElement('div'); s.id = 'upd-screen'; s.className = 'upd-screen'; document.body.appendChild(s); }
  s.innerHTML = `<div class="box"><div class="logo" style="margin:auto;width:56px;height:56px">${LOGO}</div><h1>Installing update…</h1><p class="muted">${esc(text)}</p><div class="prog big"><i style="width:100%;animation:pulse 1.2s ease-in-out infinite alternate"></i></div><p class="small muted">Don't turn off your computer. Demented Toolbox reopens on its own.</p></div>`;
}
function updateModal(r) {
  modal(`<h2>Update available</h2><p>Build ${r.latest} is ready (you have ${r.current}). Your data is never touched by an update.</p>${r.notes ? `<p class="small muted">${esc(r.notes).slice(0, 400)}</p>` : ''}
    <div class="prog hidden" id="up-p"><i></i></div><div class="small muted" id="up-t"></div>
    <div class="mfoot"><button class="btn" data-close>Later</button><button class="btn p" id="up-go">Download & install</button></div>`, {
    onMount: m => {
      $('#up-go', m).onclick = async e => {
        e.target.disabled = true; await api('/api/update/download', { url: r.url, size: r.size }); $('#up-p', m).classList.remove('hidden');
        const t = setInterval(async () => {
          const s = await api('/api/update/status');
          $('#up-p i', m).style.width = (s.total ? s.done / s.total * 100 : 5) + '%'; $('#up-t', m).textContent = s.phase === 'downloading' ? `Downloading… ${Math.round(s.done / 1048576)}${s.total ? ' of ' + Math.round(s.total / 1048576) : ''} MB${s.total ? ` (${Math.round(s.done / s.total * 100)}%)` : ''}` : s.phase === 'ready' ? 'Downloaded' : s.phase;
          if (s.phase === 'ready') { clearInterval(t); closeModal(); installScreen(navigator.userAgent.includes('Mac') ? 'Swapping in the new version.' : 'The installer is running — a small window shows its progress.'); const x = await api('/api/update/install', {}).catch(e => ({ ok: false, error: e.message })); if (x && x.ok === false) { $('#upd-screen').remove(); toast(x.error, true); } }
          if (s.phase === 'error') { clearInterval(t); $('#up-t', m).textContent = s.error; }
        }, 600);
      };
    }
  });
}

/* ---------- lock screen */
let lockOpen = false;
async function showLock(msg) {
  if (lockOpen) return; lockOpen = true;
  $('#app').classList.add('hidden'); $('#boot').classList.add('hidden');
  const st = await fetch('/api/license/status').then(r => r.json());
  const L = $('#lock'); L.classList.remove('hidden');
  const why = msg || st.error || st.last_error || '';
  L.innerHTML = `<div class="lockwin pywebview-drag-region" style="left:0;justify-content:flex-end"><div style="flex:1;height:44px" class="pywebview-drag-region"></div>${['min', 'x'].map(k => `<button data-win="${k}">${icon(k, 16)}</button>`).join('')}</div>
  <div class="lockcard"><div class="logo">${LOGO.replace('width="26" height="26"', 'width="34" height="34"')}</div>
    <h1>Activate Demented Toolbox</h1><p class="c">Enter the license key you were given. It unlocks the app on this computer.</p>
    ${why ? `<div class="err" style="text-align:center;margin:-8px 0 14px">${esc(why)}</div>` : ''}
    <div class="fld"><input class="inp keyinp" id="lk" placeholder="DT-XXXXX-XXXXX-XXXXX-XXXXX" autocomplete="off" spellcheck="false" maxlength="29"></div>
    <div class="fld"><label class="f">This computer's name</label><input class="inp" id="ldev" value="${esc(st.device_name)}"></div>
    <div id="lerr" class="err hidden" style="text-align:center"></div>
    <button class="btn p" id="lgo" style="width:100%;justify-content:center;padding:13px;margin-top:6px">Activate</button>
    <div class="row" style="justify-content:center;margin-top:16px;gap:8px;flex-wrap:wrap"><button class="btn sm ghost" id="lsrv">License server: ${esc(st.server)}</button><button class="btn sm ghost" id="lrst">Restore a backup…</button></div></div>`;
  $$('[data-win]', L).forEach(b => b.onclick = () => { const a = window.pywebview && window.pywebview.api; if (a) a[{ min: 'minimize', x: 'close' }[b.dataset.win]](); });
  const key = $('#lk', L);
  key.oninput = () => { let v = key.value.toUpperCase().replace(/[^A-Z0-9]/g, ''); if (v.startsWith('DT')) v = v.slice(2); v = v.slice(0, 20); key.value = v ? 'DT-' + (v.match(/.{1,5}/g) || []).join('-') : ''; };
  const submit = async (force) => {
    const err = $('#lerr', L); err.classList.add('hidden');
    const r = await busy($('#lgo', L), () => api('/api/license/activate', { key: key.value, device_name: $('#ldev', L).value, force }).catch(e => ({ ok: false, error: e.message })));
    if (r.ok) { lockOpen = false; L.classList.add('hidden'); startApp(); return; }
    err.classList.remove('hidden'); err.textContent = r.error;
    if (r.code === 'in_use') { err.innerHTML = esc(r.error) + '<br><button class="btn sm" id="lforce" style="margin-top:10px">Use it on this computer</button>'; $('#lforce', L).onclick = () => submit(true); }
  };
  $('#lgo', L).onclick = () => submit(false);
  key.onkeydown = e => { if (e.key === 'Enter') submit(false); }; key.focus();
  $('#lrst', L).onclick = async () => {  // data missing after a reinstall or a bad day: put a snapshot back before signing in
    const d = await api('/api/snapshots').catch(e => ({ items: [], error: e.message }));
    const sum = n => [n.mail_accounts && `${n.mail_accounts} inbox${n.mail_accounts > 1 ? 'es' : ''}`, n.orders && `${n.orders} orders`, n.checkouts && `${n.checkouts} checkouts`, n.inv_items && `${n.inv_items} items`].filter(Boolean).join(' · ') || 'empty';
    modal(`<h2>Restore a backup</h2><p>Puts your orders, email accounts and everything else back the way they were. What's there now is saved first, so this can be undone. Your license sign-in is kept.</p>
      ${d.items.length ? `<div class="tbl-wrap" style="max-height:300px;overflow:auto"><table class="t"><tbody>${d.items.map((x, i) => `<tr><td>${new Date(x.time * 1000).toLocaleString()}</td><td class="muted small">${sum(x.counts)}</td><td style="text-align:right"><button class="btn sm" data-rs="${i}">Restore</button></td></tr>`).join('')}</tbody></table></div>` : '<div class="note">No backups were found on this computer.</div>'}
      <div class="mfoot"><button class="btn" data-close>Close</button></div>`, {
      onMount: m => $$('[data-rs]', m).forEach(b => b.onclick = async () => {
        const x = d.items[+b.dataset.rs];
        if (!await confirmBox('Restore this backup?', `Everything goes back to ${new Date(x.time * 1000).toLocaleString()} (${sum(x.counts)}).`, 'Restore', true)) return;
        const r = await act(() => api('/api/snapshots/restore', { path: x.path })); if (r) { toast('Backup restored'); lockOpen = false; L.classList.add('hidden'); startApp(); }
      })
    });
  };
  $('#lsrv', L).onclick = () => modal(`<h2>License server</h2><p>The address of the server that checks license keys. You only change this if the seller gave you a different one.</p>
    <div class="fld"><input class="inp" id="surl" value="${esc(st.server)}"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="ssave">Save</button></div>`,
    { onMount: m => $('#ssave', m).onclick = async () => { const r = await act(() => api('/api/license/server', { url: $('#surl', m).value })); if (r) { closeModal(); lockOpen = false; L.classList.add('hidden'); showLock(); } } });
}

/* tracking page for a tracking number (or the carrier's own link, e.g. DoorDash) */
function trackUrl(t, carrier) {
  t = (t || '').trim(); if (!t) return '';
  if (/^https?:\/\//i.test(t)) return t;
  const n = t.replace(/\s/g, ''), c = (carrier || '').toLowerCase();
  if (c.includes('ups') || /^1Z/i.test(n)) return 'https://www.ups.com/track?tracknum=' + n;
  if (c.includes('usps') || /^9[2345]\d{18,22}$/.test(n)) return 'https://tools.usps.com/go/TrackConfirmAction?tLabels=' + n;
  if (c.includes('fedex')) return 'https://www.fedex.com/fedextrack/?trknbr=' + n;
  if (c.includes('amazon') || /^TBA/i.test(n)) return 'https://track.amazon.com/tracking/' + n;
  if (c.includes('dhl')) return 'https://www.dhl.com/us-en/home/tracking.html?tracking-id=' + n;
  return 'https://parcelsapp.com/en/tracking/' + n;
}
function trackLink(o) { const u = trackUrl(o.tracking, o.carrier); if (!u) return '—'; const label = /^https?:/i.test(o.tracking) ? (o.carrier || 'Track') + ' tracking page' : o.tracking; return `<a href="#" data-ext="${esc(u)}" class="mono">${esc(label)}</a>`; }
document.addEventListener('click', e => { const a = e.target.closest('[data-ext]'); if (!a) return; e.preventDefault(); e.stopPropagation(); api('/api/open_url', { url: a.dataset.ext }).catch(() => window.open(a.dataset.ext, '_blank')); });
