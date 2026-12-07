/* Start-up: license check, then the app */
function applyAppearance(p) {  // Settings → Appearance; cached so it applies on the sign-in screen too
  p = p || store.get('appearance', {}); store.set('appearance', p);
  const h = document.documentElement;
  h.classList.toggle('cb-rg', p['appearance.cb'] === 'rg'); h.classList.toggle('cb-by', p['appearance.cb'] === 'by');
  h.classList.toggle('hc', p['appearance.contrast'] === '1'); h.classList.toggle('rm', p['appearance.motion'] === '1');
  h.classList.toggle('icons', p['appearance.icons'] === '1' || p['appearance.cb'] === 'rg' || p['appearance.cb'] === 'by' || p['appearance.contrast'] === '1');
  const z = Math.max(90, Math.min(150, +p['appearance.scale'] || 100)); h.style.zoom = z === 100 ? '' : z / 100;
}
applyAppearance();

// Keyboard and screen readers: name icon-only buttons, make clickable rows reachable with Tab and Enter, announce toasts.
function a11y(root) {
  $$('button[title]:not([aria-label])', root).forEach(b => b.setAttribute('aria-label', b.title));
  $$('button:not([aria-label])', root).forEach(b => { if (!(b.innerText || '').trim()) { const l = b.title || b.dataset.win && ({ min: 'Minimize', max: 'Maximize', x: 'Close' }[b.dataset.win]) || (b.hasAttribute('data-menu') ? 'More actions' : '') || (b.hasAttribute('data-dclose') ? 'Close' : ''); if (l) b.setAttribute('aria-label', l); } });
  $$('tbody tr[data-id]:not([tabindex]), .item[data-cid]:not([tabindex]), .raf:not([tabindex])', root).forEach(r => r.tabIndex = 0);
  $$('.nav[data-nav]', root).forEach(n => n.setAttribute('aria-current', n.classList.contains('on') ? 'page' : 'false'));
}
let a11yT; new MutationObserver(() => { clearTimeout(a11yT); a11yT = setTimeout(() => a11y(document.body), 60); }).observe(document.body, { childList: true, subtree: true });
(() => { const t = $('#toasts'); if (t) { t.setAttribute('role', 'status'); t.setAttribute('aria-live', 'polite'); } const d = $('#drawer'); if (d) { d.setAttribute('role', 'dialog'); d.setAttribute('aria-label', 'Details'); } })();

// Updates: check at launch and every 15 minutes; offer each new build once.
async function autoUpdateCheck() {
  try {
    const p = await api('/api/prefs'); if (p['updates.auto'] === '0') return;
    if (!$('#overlay').classList.contains('hidden')) return;  // never on top of something you're doing
    const r = await api('/api/update/check'); if (!r || !r.ok || !r.update) return;
    if (store.get('upd.offered') === r.latest) return; store.set('upd.offered', r.latest);
    updateModal(r);
  } catch (x) { /* offline: try again later */ }
}
async function updateNote() {
  try { const n = await api('/api/update/note'); if (n && n.failed) toast('The last update didn\'t finish — you are still on the previous build. Try Check for updates again.', true); if (n && n.to != null) modal(`<h2>Updated to build ${esc(String(n.to))}</h2><p>Demented Toolbox reopened after the update${n.from ? ` (from build ${esc(String(n.from))})` : ''}. Your data came along with it.</p>${n.notes ? `<p class="small muted">${esc(n.notes).slice(0, 500)}</p>` : ''}<div class="mfoot"><button class="btn p" data-close>Nice</button></div>`); } catch (x) { }
}

async function startApp() {
  try {
    S.info = await fetch('/api/version').then(r => r.json());
    const lic = await fetch('/api/license/status').then(r => r.json());
    $('#boot').classList.add('hidden');
    if (lic.state !== 'active') return showLock();
    renderShell(); $('#app').classList.remove('hidden');
    const r = (location.hash || '#/tracking').replace('#/', ''); S.route = TITLES[r] ? r : 'tracking'; renderRoute();
    pollShell(); if (!S.timer) S.timer = setInterval(pollShell, 8000);
    api('/api/prefs').then(p => applyAppearance(p)).catch(() => {});
    setTimeout(updateNote, 1200);
    if (!S.updT) { S.updT = setInterval(autoUpdateCheck, 15 * 60 * 1000); setTimeout(autoUpdateCheck, 20000); }
  } catch (e) { $('#boot').textContent = 'Could not start: ' + e.message; }
}
window.addEventListener('hashchange', () => { const r = location.hash.replace('#/', ''); if (TITLES[r] && r !== S.route && !$('#app').classList.contains('hidden')) { S.route = r; renderRoute(); } });
document.addEventListener('click', e => { const a = e.target.closest('a[href^="http"]'); if (a) { e.preventDefault(); api('/api/open_url', { url: a.href }); } });
startApp();
