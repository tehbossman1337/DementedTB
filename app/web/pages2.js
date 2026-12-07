/* Arsenal pages + Settings */
const CO = { q: '', retailer: '', bot: '', proxy: '', range: 'all', from: '', to: '', match: 'all', orders: true, data: null, sel: new Set() };

function checkoutBulk(ids, d) {
  const F = [['store', 'Store', d.retailers], ['bot', 'Bot', d.bots], ['proxy_list', 'Proxy list', d.proxies], ['profile', 'Profile', []], ['price', 'Price ($)', []], ['status', 'Status', null]];
  modal(`<h2>Edit ${ids.length} checkout${ids.length > 1 ? 's' : ''}</h2><p>Tick the fields to change. Everything else stays as it is.</p>
    ${F.map(([k, l, list]) => `<div class="fld bulkf"><label class="tog"><input type="checkbox" class="ck" data-on="${k}">${l}</label>${list === null
      ? `<select class="sel" data-f="${k}" disabled><option value="success">Checked out</option><option value="review">Held for review</option><option value="cancelled">Cancelled</option></select>`
      : `<input class="inp" data-f="${k}" list="bl-${k}" disabled><datalist id="bl-${k}">${list.map(x => `<option>${esc(x)}`).join('')}</datalist>`}</div>`).join('')}
    <div class="err hidden" id="cberr"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="cbsv">Save</button></div>`, {
    onMount: m => {
      $$('[data-on]', m).forEach(c => c.onchange = () => { const i = $(`[data-f="${c.dataset.on}"]`, m); i.disabled = !c.checked; if (c.checked) i.focus(); });
      $('#cbsv', m).onclick = async () => {
        const fields = {}; $$('[data-on]', m).filter(c => c.checked).forEach(c => fields[c.dataset.on] = $(`[data-f="${c.dataset.on}"]`, m).value);
        if (!Object.keys(fields).length) { $('#cberr', m).textContent = 'Tick at least one field'; $('#cberr', m).classList.remove('hidden'); return; }
        try { await api('/api/arsenal/checkouts/bulk', { ids, fields }); closeModal(); CO.sel.clear(); toast('Updated'); loadCheckouts(); }
        catch (x) { $('#cberr', m).textContent = x.message; $('#cberr', m).classList.remove('hidden'); }
      };
    }
  });
}

/* ---------------------------------------------------------------- Arsenal: Needs attention */
PAGES.ars_attention = async function (v) {
  const T = S.tok;
  const d = await api('/api/arsenal/attention'); if (T !== S.tok) return;
  const pre = await api('/api/prefs');
  const row = r => `<div class="item" data-cid="${r.id}"><div style="flex:1;min-width:0"><div class="t">${esc(r.product)}</div><div class="s">${esc(r.store || '—')} · ${esc(r.bot || '—')} · ${fdt(r.ts)}${r.order ? ' · order ' + esc(r.order.order_number) : ''}</div></div><div class="r">REPLACE</div></div>`;
  const sec = (title, note, body) => `<div class="card"><div class="hd"><h3>${title}</h3></div>${note ? `<p class="small muted" style="margin:0 0 10px">${note}</p>` : ''}${body}</div>`;
  v.innerHTML = `<div class="page"><div class="ph"><div><h1>Needs attention</h1><p>Checkouts that want a decision from you. When this list is empty, everything in Arsenal is priced, matched and read.</p></div></div>
    ${d.count || d.suggestions.length ? '' : '<div class="empty"><b>All clear</b>Nothing in Arsenal needs you right now.</div>'}
    ${d.suggestions.length ? sec('Price suggestions', 'Accepting one makes a price rule, so future checkouts of that product are priced too.', d.suggestions.map((s, i) => `<div class="item"><div style="flex:1"><div class="t">${esc(s.product)}</div><div class="s">${esc(s.store || 'Any store')} · ${s.count} unpriced · ${esc(s.why)}</div></div><div class="r"><b style="margin-right:10px">${money(s.price)}</b><button class="btn sm p" data-acc="${i}">Accept</button></div></div>`).join('')) : ''}
    ${d.review.length ? sec(`Held for review (${d.totals.review})`, 'The bot says the store is reviewing these. Mark them once you know.', d.review.map(r => row(r).replace('REPLACE', '<button class="btn sm" data-ok>Went through</button><button class="btn sm ghost" data-cx>Cancelled</button>')).join('')) : ''}
    ${d.suggested.length ? sec(`Suggested order matches (${d.totals.suggested})`, '', d.suggested.map(r => row(r).replace('REPLACE', '<button class="btn sm p" data-conf>Confirm</button><button class="btn sm ghost" data-rej>Not this order</button>')).join('')) : ''}
    ${d.unpriced.length ? sec(`Unpriced (${d.totals.unpriced})`, 'No price in the bot post and no price rule matches.' + (d.totals.unpriced > 100 ? ' Showing the newest 100 — accept a price suggestion above to clear many at once.' : ''), d.unpriced.map(r => row(r).replace('REPLACE', '<button class="btn sm" data-rule>Price rule…</button>')).join('')) : ''}
    ${d.unsupported.length ? sec('Not yet supported', 'Posts from these webhooks weren\'t recognised. Rename one or merge it into a bot you already have; export the logs (private details removed) so the format can be added.', d.unsupported.map(u => `<div class="item" data-wh="${esc(u.webhook_name)}"><div style="flex:1"><div class="t">${esc(u.webhook_name || '(no name)')}</div><div class="s">${u.n} post${u.n === 1 ? '' : 's'} · last ${fdt(u.last)}</div></div><div class="r"><button class="btn sm" data-ren>Rename / merge…</button><button class="btn sm ghost" data-dis>Dismiss</button></div></div>`).join('') + '<div class="row" style="margin-top:12px"><button class="btn sm" id="lg-exp">Export logs</button></div>') : ''}
    <div class="card"><label class="tog" style="margin:0"><span class="sw"><input type="checkbox" id="pl-on" ${pre['arsenal.price_lookup'] === '1' ? 'checked' : ''}><i></i></span>Look up prices on store websites</label><div class="note" style="margin:6px 0 0 52px">Off by default. When a bot post links to the product page, Toolbox opens that page (like a browser would) to read the price for a suggestion.</div></div></div>`;
  $('#pl-on').onchange = async e => { await api('/api/prefs', { 'arsenal.price_lookup': e.target.checked ? '1' : '0' }); refreshPage(); };
  $$('[data-acc]', v).forEach(b => b.onclick = async () => { const r = await act(() => api('/api/arsenal/suggestions/accept', d.suggestions[+b.dataset.acc])); if (r) { toast(`Rule made · ${r.priced} priced`); refreshPage(); } });
  const byId = id => [...d.review, ...d.suggested, ...d.unpriced].find(x => x.id == id);
  $$('[data-cid]', v).forEach(el => el.onclick = async e => {
    const r = byId(el.dataset.cid); const k = e.target.closest('button'); if (!k) return;
    if (k.hasAttribute('data-ok')) await act(() => api('/api/arsenal/checkouts/bulk', { ids: [r.id], fields: { status: 'success' } }));
    if (k.hasAttribute('data-cx')) await act(() => api('/api/arsenal/checkouts/bulk', { ids: [r.id], fields: { status: 'cancelled' } }));
    if (k.hasAttribute('data-conf')) await act(() => api('/api/arsenal/checkouts/match', { id: r.id, action: 'confirm' }));
    if (k.hasAttribute('data-rej')) await act(() => api('/api/arsenal/checkouts/match', { id: r.id, action: 'reject' }));
    if (k.hasAttribute('data-rule')) return ruleModal({ match: r.product, store: r.store, bot: r.bot, price: '' });
    refreshPage(); pollShell();
  });
  const ex = $('#lg-exp'); if (ex) ex.onclick = async () => { const r = await act(() => api('/api/arsenal/logs/export', {})); if (r) toast('Saved to ' + r.path); };
  $$('[data-wh]', v).forEach(el => el.onclick = async e => {
    const w = el.dataset.wh; const k = e.target.closest('button'); if (!k) return;
    if (k.hasAttribute('data-dis')) { await act(() => api('/api/arsenal/logs/dismiss', { webhook: w })); refreshPage(); pollShell(); }
    if (k.hasAttribute('data-ren')) {
      const bots = (await api('/api/arsenal/lists')).bots.map(b => b.name).sort((a, b) => a.localeCompare(b));
      modal(`<h2>Rename or merge</h2><p>Posts from <b>${esc(w)}</b> will count as this bot. Pick one of yours to merge, or type a new name.</p>
        <div class="fld"><input class="inp" id="rn" list="rn-l" value="${esc(w)}"><datalist id="rn-l">${bots.map(b => `<option>${esc(b)}`).join('')}</datalist></div>
        <div class="err hidden" id="rnerr"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="rngo">Save</button></div>`, {
        onMount: m => $('#rngo', m).onclick = async () => { try { await api('/api/arsenal/logs/name', { webhook: w, bot: $('#rn', m).value }); closeModal(); toast('Saved'); refreshPage(); } catch (x) { $('#rnerr', m).textContent = x.message; $('#rnerr', m).classList.remove('hidden'); } }
      });
    }
  });
};

PAGES.checkouts = async function (v) {
  const T = S.tok;
  v.innerHTML = `<div class="page"><div class="ph"><div><h1>Checkouts</h1><p>Every success webhook scraped from your watched channels, plus the orders your emails confirmed, joined to the Order Tracker where the retailer's own email confirms what actually happened.</p></div>
    <div class="acts"><button class="btn" id="c-pic">${icon('image', 18)} Success pic</button><button class="btn" id="c-exp">Export CSV</button><button class="btn p" id="c-add">Add checkout</button></div></div>
    <div id="c-stats"></div>
    <div class="filters"><input class="inp" id="cq" placeholder="Search order #, product, bot, profile…" style="max-width:380px" value="${esc(CO.q)}">
      <select class="sel" id="cret" style="width:170px"></select><select class="sel" id="cbot" style="width:150px"></select><select class="sel" id="cpx" style="width:180px"></select></div>
    <div class="row wrap" style="margin-bottom:18px;gap:16px"><div class="chips" id="crange">${[['all', 'All'], ['24h', '24h'], ['7d', '7d'], ['30d', '30d'], ['90d', '90d'], ['custom', 'Custom']].map(([k, l]) => `<button data-r="${k}" class="${CO.range === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <span id="ccust" class="row ${CO.range === 'custom' ? '' : 'hidden'}"><input type="date" class="inp" id="cfrom" style="width:150px" value="${CO.from}"><span class="muted">to</span><input type="date" class="inp" id="cto" style="width:150px" value="${CO.to}"></span>
      <label class="tog" style="margin:0"><span class="sw"><input type="checkbox" id="c-ord" ${CO.orders ? 'checked' : ''}><i></i></span>Include orders from Tracking</label>
      <div class="chips" id="cmatch">${[['all', 'All'], ['unmatched', 'Unmatched'], ['matched', 'Matched'], ['suggested', 'Suggested'], ['rejected', 'Rejected']].map(([k, l]) => `<button data-m="${k}" class="${CO.match === k ? 'on' : ''}">${l}</button>`).join('')}</div></div>
    <div id="co-bulk"></div><div id="c-list"></div></div>`;
  let t; const redraw = () => { clearTimeout(t); t = setTimeout(loadCheckouts, 120); };
  $('#cq').oninput = e => { CO.q = e.target.value; redraw(); };
  for (const [id, k] of [['cret', 'retailer'], ['cbot', 'bot'], ['cpx', 'proxy']]) $('#' + id).onchange = e => { CO[k] = e.target.value; loadCheckouts(); };
  $('#crange').onclick = e => { const b = e.target.closest('[data-r]'); if (!b) return; CO.range = b.dataset.r; $$('#crange button').forEach(x => x.classList.toggle('on', x === b)); $('#ccust').classList.toggle('hidden', CO.range !== 'custom'); loadCheckouts(); };
  $('#cfrom').onchange = e => { CO.from = e.target.value; loadCheckouts(); }; $('#cto').onchange = e => { CO.to = e.target.value; loadCheckouts(); };
  $('#cmatch').onclick = e => { const b = e.target.closest('[data-m]'); if (!b) return; CO.match = b.dataset.m; $$('#cmatch button').forEach(x => x.classList.toggle('on', x === b)); loadCheckouts(); };
  $('#c-ord').onchange = e => { CO.orders = e.target.checked; loadCheckouts(); };
  $('#c-add').onclick = () => checkoutForm();
  $('#c-pic').onclick = () => successPic();
  $('#c-exp').onclick = async () => { const r = await act(() => api('/api/arsenal/export', {})); if (r) toast('Saved to ' + r.path); };
  await loadCheckouts();
};

async function loadCheckouts() {
  const qs = new URLSearchParams({ limit: CO.limit || 300, q: CO.q, retailer: CO.retailer, bot: CO.bot, proxy: CO.proxy, range: CO.range, from: CO.from, to: CO.to, match: CO.match, orders: CO.orders ? 1 : 0 });
  const d = await api('/api/arsenal/checkouts?' + qs); if (S.route !== 'checkouts' || !$('#c-list')) return; CO.data = d; const st = d.stats;
  const fill = (id, label, list, cur) => { const s = $('#' + id); if (!s) return; s.innerHTML = `<option value="">${label}</option>` + list.map(x => `<option ${cur === x ? 'selected' : ''}>${esc(x)}</option>`).join(''); };
  fill('cret', 'All retailers', d.retailers, CO.retailer); fill('cbot', 'All bots', d.bots, CO.bot); fill('cpx', 'All proxy lists', d.proxies, CO.proxy);
  $('#c-stats').innerHTML = `<div class="stats">
    <div class="stat"><div class="k">Checkouts</div><div class="v">${st.count}</div><div class="d">${st.units} unit${st.units === 1 ? '' : 's'}</div></div>
    <div class="stat"><div class="k">Spend</div><div class="v">${money(st.spend)}</div><div class="d">Linked Order Tracker total where linked${st.unpriced ? ` · ${st.unpriced} unpriced` : ''}</div></div>
    <div class="stat"><div class="k">Stick rate</div>${st.stick_rate == null ? '<div class="dash"></div>' : `<div class="v green">${Math.round(st.stick_rate * 100)}%</div>`}<div class="d">${st.stick_rate == null ? 'No rated checkouts yet' : `${st.rated} confirmed by the tracker`}</div></div>
    <div class="stat"><div class="k">Hit rate</div>${d.hit.rate == null ? '<div class="dash"></div>' : `<div class="v">${Math.round(d.hit.rate * 100)}%</div>`}<div class="d">${d.hit.success} checked out · ${d.hit.failed} declined</div></div>
    <div class="stat"><div class="k">Bot-reported</div><div class="v red">${st.bot_reported}</div><div class="d">No linked order · rated from bot report</div></div></div>`;
  const L = $('#c-list');
  if (!d.items.length) {
    const none = st.count === 0 && !CO.q && !CO.retailer && !CO.bot && !CO.proxy && CO.match === 'all' && CO.range === 'all';
    L.innerHTML = `<div class="empty" style="padding:70px 24px"><b>${none ? 'No checkouts yet' : 'No checkouts match these filters'}</b>${none ? 'Link a server and watch a channel to start scraping success webhooks, or add one by hand.' : 'Try a different filter.'}${none ? '<br><button class="btn p" id="c-hand">Add a checkout by hand</button>' : ''}</div>`;
    const h = $('#c-hand'); if (h) h.onclick = () => checkoutForm(); return;
  }
  L.innerHTML = `<div class="card" style="padding:8px 24px 14px"><div class="tbl-wrap"><table class="t" id="co-t"><thead><tr><th style="width:34px"><input type="checkbox" class="ck" id="co-all"></th><th>Product</th><th>Store</th><th>Bot</th><th>Proxy list</th><th>Price</th><th>Qty</th><th>Date</th><th>Match</th><th></th></tr></thead><tbody>
    ${d.items.map(r => `<tr data-id="${r.id}" class="${CO.sel.has(r.id) ? 'sel' : ''}"><td>${r.kind === 'order' ? '' : `<input type="checkbox" class="ck" ${CO.sel.has(r.id) ? 'checked' : ''}>`}</td><td class="p"><div class="pcell">${r.image ? `<div class="pb"><img src="${esc(r.image)}" onerror="this.parentNode.innerHTML='${esc((r.store || '?')[0])}'"></div>` : `<div class="pb" style="background:#2a2a38;color:#cfd0dc">${esc((r.store || r.product || '?')[0].toUpperCase())}</div>`}<div><div>${esc(r.product)}${r.status === 'cancelled' ? ' <span class="pill cancelled"><i></i>Cancelled</span>' : r.status === 'review' ? ' <span class="pill delayed"><i></i>Held for review</span>' : ''}</div>${r.size ? `<div class="muted small">Size ${esc(r.size)}</div>` : ''}</div></div></td>
    <td>${esc(r.store || '—')}</td><td>${r.kind === 'order' ? '<span class="tag">From Tracking</span>' : esc(r.bot || '—')}</td><td>${esc(r.proxy_list || '—')}</td>
    <td style="font-weight:600">${r.price == null ? '<span class="muted">Unpriced</span>' : money(r.price)}${r.price_source === 'rule' ? '<span class="tag">From your price rule</span>' : ''}</td><td>${r.qty}</td><td>${fdt(r.ts)}</td>
    <td>${pill(r.match_status, r.match_status[0].toUpperCase() + r.match_status.slice(1))}${r.order ? `<div class="mono dim" style="margin-top:3px">${esc(r.order.order_number)}</div>` : ''}</td>
    <td><button class="iconbtn" data-menu>${icon('dots', 18)}</button></td></tr>`).join('')}</tbody></table></div>${d.total > d.items.length ? `<div style="text-align:center;padding:14px"><button class="btn sm" id="co-more">Show more (${d.total - d.items.length} more)</button></div>` : ''}</div>`;
  const more = $('#co-more'); if (more) more.onclick = () => { CO.limit = (CO.limit || 300) + 500; loadCheckouts(); };
  const bar = $('#co-bulk'); const ids = d.items.filter(x => x.kind !== 'order').map(x => x.id);
  for (const id of [...CO.sel]) if (!ids.includes(id)) CO.sel.delete(id);
  bar.innerHTML = CO.sel.size ? `<div class="bulk"><b>${CO.sel.size} selected</b><button class="btn sm" id="cb-edit">Edit…</button><button class="btn sm danger" id="cb-del">Delete</button><button class="btn sm ghost" id="cb-clr">Clear</button></div>` : '';
  if (CO.sel.size) {
    $('#cb-clr').onclick = () => { CO.sel.clear(); loadCheckouts(); };
    $('#cb-edit').onclick = () => checkoutBulk([...CO.sel], d);
    $('#cb-del').onclick = async () => { if (await confirmBox(`Delete ${CO.sel.size} checkout${CO.sel.size > 1 ? 's' : ''}?`, 'They stay hidden even if their channel is scanned again.', 'Delete', true)) { await act(() => api('/api/arsenal/checkouts/delete', { ids: [...CO.sel] })); CO.sel.clear(); loadCheckouts(); } };
  }
  const all = $('#co-all'); all.checked = ids.length > 0 && ids.every(i => CO.sel.has(i)); all.onclick = e => { ids.forEach(i => e.target.checked ? CO.sel.add(i) : CO.sel.delete(i)); loadCheckouts(); };
  $$('#co-t tbody tr').forEach(tr => {
    const r = d.items.find(x => x.id == tr.dataset.id);
    tr.onclick = e => { if (e.target.classList.contains('ck')) { e.target.checked ? CO.sel.add(r.id) : CO.sel.delete(r.id); loadCheckouts(); return; } if (!e.target.closest('[data-menu]')) checkoutForm(r); };
    if (r.kind === 'order') {  // an order from Tracking (no bot reported it): open it there
      tr.onclick = e => { if (!e.target.closest('[data-menu]')) orderDrawer(r.link_order_id); };
      $('[data-menu]', tr).onclick = e => menu(e, [{ label: 'Open order', fn: () => orderDrawer(r.link_order_id) }, { label: 'Add as a checkout…', fn: () => checkoutForm({ product: r.product, store: r.store, qty: r.qty, price: r.price, order_number: r.order_number, email: r.email, ts: r.ts }) }]);
      return;
    }
    $('[data-menu]', tr).onclick = e => menu(e, [
      { label: 'Edit…', fn: () => checkoutForm(r) },
      ...(r.match_status === 'suggested' ? [{ label: 'Confirm suggested order', fn: () => matchAct(r, 'confirm') }, { label: 'Not this order', fn: () => matchAct(r, 'reject') }] : []),
      { label: 'Link to an order…', fn: () => linkPicker(r) },
      ...(r.link_order_id ? [{ label: 'Unlink order', fn: () => matchAct(r, 'unlink') }] : []),
      { label: 'Set picture…', fn: () => setPicture(r) }, { label: 'Price rule…', fn: () => ruleModal({ match: r.product, store: r.store, bot: r.bot, price: r.price == null ? '' : r.price }) }, '-',
      { label: 'Delete', cls: 'd', fn: async () => { await act(() => api('/api/arsenal/checkouts/delete', { ids: [r.id] })); loadCheckouts(); } }]);
  });
}
const matchAct = async (r, action, order_id) => { if (await act(() => api('/api/arsenal/checkouts/match', { id: r.id, action, order_id }))) loadCheckouts(); };
function linkPicker(r) {
  modal(`<h2>Link to an order</h2><p>Pick the Order Tracker order this checkout turned into.</p><div class="fld"><select class="sel" id="lo">${CO.data.orders.map(o => `<option value="${o.id}" ${r.link_order_id === o.id ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="lgo2">Link</button></div>`,
    { onMount: m => $('#lgo2', m).onclick = async () => { await matchAct(r, 'link', +$('#lo', m).value); closeModal(); } });
}
function setPicture(r) {
  pickFiles('image/*', false).then(fs => {
    if (!fs[0]) return; const img = new Image(), u = URL.createObjectURL(fs[0]);
    img.onload = async () => { const k = 160 / Math.max(img.width, img.height, 160), c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k); c.getContext('2d').drawImage(img, 0, 0, c.width, c.height); await act(() => api('/api/arsenal/checkouts/image', { id: r.id, data: c.toDataURL('image/jpeg', .85) }), 'Picture set'); loadCheckouts(); };
    img.src = u;
  });
}
function checkoutForm(r) {
  const d = CO.data || {}, e = r || {};
  modal(`<h2>${r && r.id ? 'Edit checkout' : 'Add checkout'}</h2><p>${r && r.id ? 'Correcting the bot or proxy list here stops name mappings from changing this row.' : 'Log a checkout by hand.'}</p>
   <div class="fld"><label class="f">Product</label><input class="inp" id="cp" value="${esc(e.product || '')}"></div>
   <div class="col2"><div class="fld"><label class="f">Store</label><input class="inp" id="cs" list="cl-s" value="${esc(e.store || '')}"><datalist id="cl-s">${(d.retailers || []).map(x => `<option>${esc(x)}`).join('')}</datalist></div><div class="fld"><label class="f">Price each ($) — blank = unpriced</label><input class="inp" id="cpr" value="${e.price ?? ''}"></div></div>
   <div class="col2"><div class="fld"><label class="f">Quantity</label><input class="inp" id="cq2" type="number" min="1" value="${e.qty || 1}"></div><div class="fld"><label class="f">Size</label><input class="inp" id="csz" value="${esc(e.size || '')}"></div></div>
   <div class="col2"><div class="fld"><label class="f">Bot</label><input class="inp" id="cb" list="cl-b" value="${esc(e.bot || '')}"><datalist id="cl-b">${(d.bots || []).map(x => `<option>${esc(x)}`).join('')}</datalist></div><div class="fld"><label class="f">Proxy list</label><input class="inp" id="cx" list="cl-x" value="${esc(e.proxy_list || '')}"><datalist id="cl-x">${(d.proxies || []).map(x => `<option>${esc(x)}`).join('')}</datalist></div></div>
   <div class="col2"><div class="fld"><label class="f">Profile</label><input class="inp" id="cpf" value="${esc(e.profile || '')}"></div><div class="fld"><label class="f">Order number</label><input class="inp" id="con" value="${esc(e.order_number || '')}"></div></div>
   <div class="col2"><div class="fld"><label class="f">Account email</label><input class="inp" id="cem" value="${esc(e.email || '')}"></div><div class="fld"><label class="f">Date / time</label><input class="inp" id="cts" placeholder="2026-11-07 14:30" value="${esc((e.ts || '').slice(0, 16))}"></div></div>
   <div class="err hidden" id="cerr"></div><div class="mfoot">${r ? '<button class="btn danger" id="cdel" style="margin-right:auto">Delete</button>' : ''}<button class="btn" data-close>Cancel</button><button class="btn p" id="csv">Save</button></div>`, {
    onMount: m => {
      $('#csv', m).onclick = async () => { try { await api('/api/arsenal/checkouts/save', { id: r && r.id, product: $('#cp', m).value, store: $('#cs', m).value, price: $('#cpr', m).value, qty: $('#cq2', m).value, size: $('#csz', m).value, bot: $('#cb', m).value, proxy_list: $('#cx', m).value, profile: $('#cpf', m).value, order_number: $('#con', m).value, email: $('#cem', m).value, ts: $('#cts', m).value }); closeModal(); toast('Saved'); loadCheckouts(); } catch (x) { $('#cerr', m).textContent = x.message; $('#cerr', m).classList.remove('hidden'); } };
      if (r) $('#cdel', m).onclick = async () => { await act(() => api('/api/arsenal/checkouts/delete', { ids: [r.id] })); closeModal(); loadCheckouts(); };
    }
  });
}

/* ---------- success pic: a shareable image of your checkouts */
async function successPic() {
  const rows = (CO.data ? CO.data.items : []).filter(r => r.status === 'success').slice(0, 12);
  if (!rows.length) return toast('No checkouts to show yet.', true);
  const spend = CO.data.stats.spend;
  const imgs = await Promise.all(rows.map(r => new Promise(res => { if (!r.image) return res(null); const i = new Image(); i.crossOrigin = 'anonymous'; i.onload = () => res(i); i.onerror = () => res(null); i.src = r.image; })));
  const cols = Math.min(4, rows.length), cw = 260, ch = 250, pad = 28, W = pad + cols * (cw + pad), H = 150 + Math.ceil(rows.length / cols) * (ch + pad);
  const c = document.createElement('canvas'); c.width = W; c.height = H; const g = c.getContext('2d');
  g.fillStyle = '#0a0a0f'; g.fillRect(0, 0, W, H);
  const grad = g.createRadialGradient(W / 2, 0, 10, W / 2, 0, W * .6); grad.addColorStop(0, 'rgba(229,48,79,.25)'); grad.addColorStop(1, 'rgba(229,48,79,0)'); g.fillStyle = grad; g.fillRect(0, 0, W, 300);
  g.fillStyle = '#fff'; g.font = '700 34px Segoe UI, Inter, sans-serif'; g.fillText('Success', pad, 62);
  g.fillStyle = '#8c8d9f'; g.font = '16px Segoe UI, Inter, sans-serif'; g.fillText(`${rows.length} checkout${rows.length === 1 ? '' : 's'} · ${money(spend)} · Demented Toolbox`, pad, 92);
  const rr = (x, y, w, h, r) => { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); };
  rows.forEach((r, i) => {
    const x = pad + (i % cols) * (cw + pad), y = 130 + Math.floor(i / cols) * (ch + pad);
    g.fillStyle = '#14141d'; rr(x, y, cw, ch, 16); g.fill(); g.strokeStyle = '#242433'; g.stroke();
    g.save(); rr(x + 12, y + 12, cw - 24, 140, 12); g.clip();
    if (imgs[i]) { const k = Math.max((cw - 24) / imgs[i].width, 140 / imgs[i].height); g.drawImage(imgs[i], x + 12 + (cw - 24 - imgs[i].width * k) / 2, y + 12 + (140 - imgs[i].height * k) / 2, imgs[i].width * k, imgs[i].height * k); }
    else { g.fillStyle = '#20202d'; g.fillRect(x, y, cw, 160); g.fillStyle = '#e5304f'; g.font = '700 54px Segoe UI, sans-serif'; g.textAlign = 'center'; g.fillText((r.store || r.product)[0].toUpperCase(), x + cw / 2, y + 100); g.textAlign = 'left'; }
    g.restore();
    g.fillStyle = '#ecedf3'; g.font = '600 14px Segoe UI, Inter, sans-serif'; const t = r.product.length > 30 ? r.product.slice(0, 29) + '…' : r.product; g.fillText(t, x + 14, y + 180);
    g.fillStyle = '#8c8d9f'; g.font = '13px Segoe UI, Inter, sans-serif'; g.fillText(`${r.store || ''}${r.bot ? ' · ' + r.bot : ''}`.slice(0, 34), x + 14, y + 202);
    g.fillStyle = '#34d399'; g.font = '700 16px Segoe UI, Inter, sans-serif'; g.fillText(r.price == null ? 'Unpriced' : money(r.price), x + 14, y + 230);
  });
  let url; try { url = c.toDataURL('image/png'); } catch (e) { toast('A picture from Discord blocked the image export. Remove it with “Set picture…” and try again.', true); return; }
  modal(`<h2>Success pic</h2><p>The ${rows.length} newest checkouts in your current view.</p><img src="${url}" style="width:100%;border-radius:12px;border:1px solid var(--line)"><div class="mfoot"><button class="btn" data-close>Close</button><button class="btn" id="spc">Copy image</button><button class="btn p" id="spd">Download PNG</button></div>`, {
    wide: true, onMount: m => {
      $('#spd', m).onclick = () => { const a = document.createElement('a'); a.href = url; a.download = 'demented-success.png'; a.click(); };
      $('#spc', m).onclick = () => c.toBlob(async b => { try { await navigator.clipboard.write([new ClipboardItem({ 'image/png': b })]); toast('Copied'); } catch (e) { toast('Copy isn\'t available here — use Download.', true); } });
    }
  });
}

/* ---------- price rules */
function ruleModal(pre = {}) {
  let preview = null;
  modal(`<h2>Price rule</h2><p>Give unpriced items a price of your choosing. Rules apply to future checkouts by default. A price from a rule is labelled “From your price rule” and never rewrites a checkout that has its own price.</p>
   <div class="fld"><label class="f">When the product name contains</label><input class="inp" id="rm" value="${esc(pre.match || '')}"></div>
   <div class="col2"><div class="fld"><label class="f">Store (optional)</label><input class="inp" id="rs" value="${esc(pre.store || '')}"></div><div class="fld"><label class="f">Bot (optional)</label><input class="inp" id="rb" value="${esc(pre.bot || '')}"></div></div>
   <div class="fld"><label class="f">Price each ($)</label><input class="inp" id="rp" value="${esc(pre.price ?? '')}"></div><div id="rprev"></div><div class="err hidden" id="rerr"></div>
   <div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn" id="rprevb">Preview changes</button><button class="btn p" id="rsave" disabled>Save rule</button></div>`, {
    onMount: m => {
      const body = () => ({ match: $('#rm', m).value, store: $('#rs', m).value, bot: $('#rb', m).value, price: $('#rp', m).value });
      const err = x => { $('#rerr', m).textContent = x.message; $('#rerr', m).classList.remove('hidden'); };
      ['rm', 'rs', 'rb', 'rp'].forEach(i => $('#' + i, m).oninput = () => { preview = null; $('#rsave', m).disabled = true; $('#rprev', m).innerHTML = ''; });
      $('#rprevb', m).onclick = async () => {
        $('#rerr', m).classList.add('hidden');
        try { preview = await api('/api/arsenal/rules/preview', body()); } catch (x) { return err(x); }
        $('#rprev', m).innerHTML = preview.hits.length ? `<div class="cardt" style="margin-top:6px">This will price ${preview.hits.length} existing checkout${preview.hits.length === 1 ? '' : 's'}</div><div style="max-height:200px;overflow:auto">${preview.hits.map(h => `<label class="row small" style="padding:6px 0;border-bottom:1px solid var(--line)"><input type="checkbox" class="ck rh" value="${h.id}" checked><span style="flex:1">${esc(h.product)}</span><span class="muted">${h.old == null ? 'Unpriced' : money(h.old)}</span><span>→ <b>${money(h.new)}</b></span></label>`).join('')}</div>` : '<div class="note" style="margin-top:6px">No existing checkouts match — the rule will apply to future ones.</div>';
        $('#rsave', m).disabled = false;
      };
      $('#rsave', m).onclick = async () => { try { const r = await api('/api/arsenal/rules/save', { ...body(), apply_ids: $$('.rh', m).filter(x => x.checked).map(x => +x.value) }); closeModal(); toast(`Rule saved${r.applied ? ` — priced ${r.applied} checkout${r.applied === 1 ? '' : 's'}` : ''}`); refreshPage(); } catch (x) { err(x); } };
    }
  });
}
PAGES.rules = async function (v) {
  const T = S.tok;
  const d = await api('/api/arsenal/lists');
  if (T !== S.tok) return;
  v.innerHTML = `<div class="page"><div class="ph"><div><h1>Price rules</h1><p>Give unpriced items a price of your choosing. Rules apply to future checkouts by default. A price from a rule is labelled "From your price rule" and never rewrites a checkout.</p></div><div class="acts"><button class="btn p" id="r-add">Add rule</button></div></div>
   ${d.rules.length ? d.rules.map(r => `<div class="item big"><div><div class="t">${esc(r.match)}</div><div class="s">${r.store ? 'Store: ' + esc(r.store) + ' · ' : ''}${r.bot ? 'Bot: ' + esc(r.bot) + ' · ' : ''}Added ${fdate(r.created_at)}</div></div><div class="r"><b style="font-size:17px">${money(r.price)}</b><button class="btn sm ghost" data-rm="${r.id}">Delete</button></div></div>`).join('')
     : `<div class="empty"><b>No price rules yet</b>Some bots (Shikari, SWFT) report no price at all, so their checkouts count as unpriced. Open a checkout, choose <b style="display:inline;font-size:inherit;color:var(--text)">Price rule…</b><br>on an item, set a price, and review exactly what it will change before confirming.</div>`}</div>`;
  $('#r-add').onclick = () => ruleModal();
  $$('[data-rm]', v).forEach(b => b.onclick = async () => { if (await confirmBox('Delete this rule?', 'Checkouts already priced by it keep their price.', 'Delete', true)) { await act(() => api('/api/arsenal/remove', { kind: 'rule', id: +b.dataset.rm })); refreshPage(); } });
};

/* ---------- servers & channels */
PAGES.servers = async function (v) {
  const T = S.tok;
  const d = await api('/api/discord/status'); const linked = d.servers.filter(s => s.linked), avail = d.servers.filter(s => !s.linked);
  if (T !== S.tok) return;
  const srvIcon = s => s.icon ? `<img src="${esc(s.icon)}" style="width:50px;height:50px;border-radius:12px">` : `<div class="avatar" style="border-radius:12px;width:50px;height:50px;background:#1d1d2a;color:#fff;font-weight:700">${esc((s.name || '?')[0])}</div>`;
  v.innerHTML = `<div class="page"><div class="ph"><div><h1>Servers & channels</h1><p>Link the Discord servers your bots post into, then pick the success channels to watch. Only channels your own bot can read can be watched.</p></div>
    <div class="acts"><button class="btn" id="s-ref" ${d.bot.has_token ? '' : 'disabled'}>Refresh</button><button class="btn p" id="s-add">Add a server</button></div></div>
    <div class="item big"><span class="dot ${d.error ? 'r' : d.running ? 'a' : 'g'}"></span><div><div class="t" style="font-size:17px">${d.error ? 'Problem' : d.running ? 'Syncing…' : 'Up to date'}</div><div class="s">${d.error ? esc(d.error) : d.watching ? `Watching ${d.watching} channel${d.watching === 1 ? '' : 's'}${d.last ? ' · last synced ' + fdt(d.last) : ''}` : 'Watch a channel to start syncing'}</div></div>
      <div class="r"><button class="btn sm" id="s-sync" ${d.watching ? '' : 'disabled'}>Sync now</button><button class="btn sm" id="s-back" ${d.watching ? '' : 'disabled'}>Backfill all…</button><button class="btn sm" id="s-resc" ${d.watching ? '' : 'disabled'}>Rescan all</button></div></div>
    ${!d.bot.has_token ? `<div class="empty" style="margin-top:10px"><b>Connect your Discord bot</b>Create a bot in the Discord developer portal, invite it to your server, and paste its token. It only needs to read channels.<br><button class="btn p" id="s-add2">Add a server</button></div>` : ''}
    ${linked.length ? `<div class="muted" style="margin:22px 0 10px">Linked</div>${linked.map(s => `<div class="item big" data-g="${s.guild_id}" style="cursor:pointer;flex-wrap:wrap"><span class="dot g"></span><div><div class="t" style="font-size:17px">${esc(s.name)}</div><div class="s">${s.watched} channel${s.watched === 1 ? '' : 's'} watched</div></div><div class="r"><button class="btn sm ghost" data-unlink>Unlink</button><span class="muted car" style="font-size:12px">▸</span></div><div class="chlist" style="width:100%"></div></div>`).join('')}` : ''}
    ${avail.length ? `<div class="muted" style="margin:22px 0 10px">Available to link</div>${avail.map(s => `<div class="item big" data-link="${s.guild_id}">${srvIcon(s)}<div class="t" style="font-size:17px">${esc(s.name)}</div><div class="r"><button class="btn p sm" style="padding:10px 16px">Link this server</button></div></div>`).join('')}` : ''}</div>`;
  const doSync = async (o, m) => { if (await act(() => api('/api/discord/sync', o), m)) { const t = setInterval(async () => { const s = await api('/api/discord/status'); if (!s.running) { clearInterval(t); toast(s.error ? s.error : `Done — ${s.added} new checkout${s.added === 1 ? '' : 's'}`, !!s.error); refreshPage(); } }, 1000); } };
  $('#s-sync').onclick = () => doSync({}, 'Syncing…');
  $('#s-back').onclick = async () => { if (await confirmBox('Backfill all watched channels?', 'Reads each channel\'s older success posts (up to the last 3,000 messages per channel). Checkouts you deleted stay deleted.', 'Backfill')) doSync({ backfill: true }, 'Backfilling…'); };
  $('#s-resc').onclick = async () => { if (await confirmBox('Rescan all watched channels?', 'Forgets where each channel was last read and reads it again. Nothing is duplicated.', 'Rescan')) doSync({ rescan: true }, 'Rescanning…'); };
  $('#s-ref').onclick = async e => { const r = await busy(e.currentTarget, () => api('/api/discord/refresh', {})); if (!r.ok) toast(r.error, true); refreshPage(); };
  const add = () => serverModal(d); $('#s-add').onclick = add; const a2 = $('#s-add2'); if (a2) a2.onclick = add;
  $$('[data-link]', v).forEach(r => $('button', r).onclick = async () => { await act(() => api('/api/discord/link', { guild_id: r.dataset.link, linked: true })); refreshPage(); });
  $$('[data-g]', v).forEach(card => {
    const gid = card.dataset.g, box = $('.chlist', card); let open = false;
    $('[data-unlink]', card).onclick = async e => { e.stopPropagation(); await act(() => api('/api/discord/link', { guild_id: gid, linked: false })); refreshPage(); };
    card.onclick = async e => {
      if (e.target.closest('.chlist') || e.target.closest('button')) return;
      open = !open; if (!open) { box.innerHTML = ''; return; }
      box.innerHTML = '<div class="note" style="padding:14px 0 4px">Loading channels…</div>';
      const r = await api('/api/discord/channels?guild_id=' + gid);
      box.innerHTML = `<div style="border-top:1px solid var(--line);margin-top:14px;padding-top:8px">${r.ok ? '' : `<div class="err">${esc(r.error)}</div>`}${r.channels.length ? r.channels.map(c => `<div class="row" style="padding:9px 4px"><span class="muted">#</span><span style="flex:1">${esc(c.name)}${c.error ? `<span class="err" style="margin-left:10px">${esc(c.error)}</span>` : ''}</span><label class="sw"><input type="checkbox" data-ch="${c.channel_id}" ${c.watched ? 'checked' : ''}><i></i></label></div>`).join('') : '<div class="note" style="padding:10px 4px">No text channels visible to the bot. Check its permissions.</div>'}</div>`;
      $$('[data-ch]', box).forEach(i => i.onchange = async () => { await act(() => api('/api/discord/watch', { channel_id: i.dataset.ch, watched: i.checked })); if (i.checked) doSync({}, 'Reading the channel…'); });
    };
  });
};
function serverModal(d) {
  modal(`<h2>${d.bot.has_token ? 'Add another server' : 'Add a server'}</h2>
   ${d.bot.has_token ? `<p>Your bot <b>${esc(d.bot.name)}</b> is connected. Invite it to another server, then press Refresh.</p><div class="row"><button class="btn" id="inv">Open invite link</button><button class="btn danger" id="forget">Disconnect bot</button></div><div class="divider"></div><p class="small">Replace the bot token:</p>`
   : `<p>Arsenal reads success posts with a Discord bot that <b>you</b> own. Nothing is ever posted.</p>
   <ol class="small muted" style="line-height:1.8;padding-left:20px;margin:0 0 16px"><li>Open <a href="#" data-url="https://discord.com/developers/applications">discord.com/developers/applications</a> → New Application.</li><li>Bot tab → Reset Token → copy it (paste below).</li><li>OAuth2 → invite the bot to your server with <b>View Channels</b> + <b>Read Message History</b>.</li></ol>`}
   <div class="fld"><label class="f">Bot token</label><input class="inp" id="tk" type="password" placeholder="Paste the bot token" autocomplete="off"></div><div class="err hidden" id="terr"></div>
   <div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="tgo">Save token</button></div>`, {
    onMount: m => {
      $$('[data-url]', m).forEach(a => a.onclick = e => { e.preventDefault(); api('/api/open_url', { url: a.dataset.url }); });
      if (d.bot.has_token) { $('#inv', m).onclick = () => api('/api/open_url', { url: d.invite_url }); $('#forget', m).onclick = async () => { if (await confirmBox('Disconnect the bot?', 'Removes the token, linked servers and watched channels. Checkouts you already have stay.', 'Disconnect', true)) { await api('/api/discord/forget', {}); closeModal(); refreshPage(); } }; }
      $('#tgo', m).onclick = async e => { const r = await busy(e.currentTarget, () => api('/api/discord/token', { token: $('#tk', m).value })); if (!r.ok) { $('#terr', m).textContent = r.error; $('#terr', m).classList.remove('hidden'); return; } closeModal(); toast('Bot connected'); refreshPage(); };
    }
  });
}

/* ---------- bots & proxies */
PAGES.bots = async function (v) {
  const T = S.tok;
  const sa = store.get('showarch', { bots: false, proxies: false });
  const d = await api('/api/arsenal/lists?archived=1');
  if (T !== S.tok) return;
  const bots = d.bots.filter(b => sa.bots || !b.archived), pls = d.proxy_lists.filter(p => sa.proxies || !p.archived);
  const row = (kind, r, sub) => `<div class="item" data-k="${kind}" data-id="${r.id}"><span class="dot ${r.archived ? '' : 'g'}"></span><div><div class="t">${esc(r.name)}${r.archived ? ' <span class="tag" style="background:#23232f;color:var(--muted)">Archived</span>' : ''}</div><div class="s">${sub}</div></div><div class="r"><button class="btn sm" data-e>Edit</button><button class="btn sm ghost" data-d>Delete</button></div></div>`;
  v.innerHTML = `<div class="page"><div class="ph"><div><h1>Bots & proxies</h1><p>Correct how a checkout gets attributed, and teach the app to recognise a webhook name automatically next time.</p></div></div>
   <div class="card"><div class="hd"><h3>Bots</h3><div class="r"><label class="tog"><span class="sw"><input type="checkbox" id="sab" ${sa.bots ? 'checked' : ''}><i></i></span>Show archived</label><button class="btn p sm" id="b-add">Add bot</button></div></div>
     ${bots.length ? bots.map(b => row('bot', b, `${money(b.monthly_cost)} /month${b.active_from ? ' · active from ' + b.active_from : ''}`)).join('') : '<div class="note">No bots yet — one is created automatically the first time a webhook reports it.</div>'}</div>
   <div class="card"><div class="hd"><h3>Proxy lists</h3><div class="r"><label class="tog"><span class="sw"><input type="checkbox" id="sap" ${sa.proxies ? 'checked' : ''}><i></i></span>Show archived</label><button class="btn p sm" id="p-add">Add proxy list</button></div></div>
     <p class="small" style="margin-bottom:12px">A list name gets reused — give a repurchase a new row (with its own active-from date) rather than editing this one, or the stats will read as a trend when it's really a swap.</p>
     ${pls.length ? pls.map(p => row('proxy', p, `${money(p.cost)}${p.active_from ? ' · active from ' + p.active_from : ''}`)).join('') : '<div class="note">No proxy lists yet — one is created automatically the first time a bot reports one.</div>'}</div>
   <div class="card"><div class="hd"><h3>Name mappings</h3><div class="r"><button class="btn p sm" id="n-add">Add mapping</button></div></div>
     <p class="small">Correcting a bot or proxy list on any checkout is a one-off fix. A mapping makes it stick: every future post from that webhook name is attributed automatically. Saving one re-attributes matching rows immediately, except ones you've corrected by hand.</p>
     ${d.name_maps.length ? d.name_maps.map(n => row('name', { ...n, name: n.webhook_name }, `→ ${[n.bot && 'bot ' + esc(n.bot), n.proxy_list && 'proxy list ' + esc(n.proxy_list)].filter(Boolean).join(' · ')}`)).join('') : '<div class="note">No mappings yet.</div>'}</div></div>`;
  $('#sab').onchange = e => { sa.bots = e.target.checked; store.set('showarch', sa); refreshPage(); }; $('#sap').onchange = e => { sa.proxies = e.target.checked; store.set('showarch', sa); refreshPage(); };
  const bform = b => modal(`<h2>${b ? 'Edit bot' : 'Add bot'}</h2><div class="fld"><label class="f">Name</label><input class="inp" id="bn" value="${esc(b ? b.name : '')}"></div><div class="col2"><div class="fld"><label class="f">Monthly cost ($)</label><input class="inp" id="bc" value="${b ? b.monthly_cost : ''}"></div><div class="fld"><label class="f">Active from</label><input type="date" class="inp" id="ba" value="${esc(b ? b.active_from : '')}"></div></div>
     <label class="tog"><span class="sw"><input type="checkbox" id="bar" ${b && b.archived ? 'checked' : ''}><i></i></span>Archived (hide from lists, keep the history)</label><div class="err hidden" id="berr"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="bsv">Save</button></div>`,
     { onMount: m => $('#bsv', m).onclick = async () => { try { await api('/api/arsenal/bots/save', { id: b && b.id, name: $('#bn', m).value, monthly_cost: $('#bc', m).value, active_from: $('#ba', m).value, archived: $('#bar', m).checked }); closeModal(); refreshPage(); } catch (x) { $('#berr', m).textContent = x.message; $('#berr', m).classList.remove('hidden'); } } });
  const pform = p => modal(`<h2>${p ? 'Edit proxy list' : 'Add proxy list'}</h2><div class="fld"><label class="f">Name</label><input class="inp" id="pn" value="${esc(p ? p.name : '')}"></div><div class="col2"><div class="fld"><label class="f">Cost ($)</label><input class="inp" id="pc" value="${p ? p.cost : ''}"></div><div class="fld"><label class="f">Active from</label><input type="date" class="inp" id="pa" value="${esc(p ? p.active_from : '')}"></div></div>
     <label class="tog"><span class="sw"><input type="checkbox" id="par" ${p && p.archived ? 'checked' : ''}><i></i></span>Archived</label><div class="err hidden" id="perr"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="psv">Save</button></div>`,
     { onMount: m => $('#psv', m).onclick = async () => { try { await api('/api/arsenal/proxies/save', { id: p && p.id, name: $('#pn', m).value, cost: $('#pc', m).value, active_from: $('#pa', m).value, archived: $('#par', m).checked }); closeModal(); refreshPage(); } catch (x) { $('#perr', m).textContent = x.message; $('#perr', m).classList.remove('hidden'); } } });
  const nform = n => modal(`<h2>${n ? 'Edit mapping' : 'Add mapping'}</h2><p>Posts from this webhook name will be attributed to the bot and/or proxy list below.</p><div class="fld"><label class="f">Webhook name</label><input class="inp" id="nw" value="${esc(n ? n.webhook_name : '')}"></div><div class="col2"><div class="fld"><label class="f">Bot</label><input class="inp" id="nb" list="nbl" value="${esc(n ? n.bot : '')}"><datalist id="nbl">${d.bots.map(b => `<option>${esc(b.name)}`).join('')}</datalist></div><div class="fld"><label class="f">Proxy list</label><input class="inp" id="np" list="npl" value="${esc(n ? n.proxy_list : '')}"><datalist id="npl">${d.proxy_lists.map(b => `<option>${esc(b.name)}`).join('')}</datalist></div></div>
     <div class="err hidden" id="nerr"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="nsv">Save</button></div>`,
     { onMount: m => $('#nsv', m).onclick = async () => { try { const r = await api('/api/arsenal/names/save', { id: n && n.id, webhook_name: $('#nw', m).value, bot: $('#nb', m).value, proxy_list: $('#np', m).value }); closeModal(); toast(r.reattributed ? `Saved — re-attributed ${r.reattributed} checkout${r.reattributed === 1 ? '' : 's'}` : 'Saved'); refreshPage(); } catch (x) { $('#nerr', m).textContent = x.message; $('#nerr', m).classList.remove('hidden'); } } });
  $('#b-add').onclick = () => bform(); $('#p-add').onclick = () => pform(); $('#n-add').onclick = () => nform();
  $$('.item[data-k]', v).forEach(r => {
    const k = r.dataset.k, id = +r.dataset.id, rec = (k === 'bot' ? d.bots : k === 'proxy' ? d.proxy_lists : d.name_maps).find(x => x.id === id);
    $('[data-e]', r).onclick = () => (k === 'bot' ? bform : k === 'proxy' ? pform : nform)(rec);
    $('[data-d]', r).onclick = async () => { if (await confirmBox('Delete ' + (rec.name || rec.webhook_name) + '?', k === 'name' ? 'New posts will no longer be re-attributed.' : 'Checkouts keep the name they already have. To keep history but hide it, archive it instead.', 'Delete', true)) { await act(() => api('/api/arsenal/remove', { kind: k, id })); refreshPage(); } };
  });
};

/* ================================================================ Settings */
PAGES.settings = async function (v) {
  const T = S.tok;
  const [s, pf, ai] = await Promise.all([api('/api/settings'), api('/api/prefs'), api('/api/ai/status')]); const L = s.license;
  if (T !== S.tok) return;
  const kinds = s.exception_kinds;
  const exp = L.expires ? new Date(L.expires * 1000).toLocaleDateString() : 'never';
  v.innerHTML = `<div class="page" style="max-width:1100px"><div class="ph"><div><h1>Settings</h1><p>Demented Toolbox ${esc(s.version)} · build ${s.build}</p></div></div>
   <div class="card" id="ap-card"><h3>Appearance</h3><p>Colors, contrast and size. These apply right away and stay on the sign-in screen too.</p>
     <div class="col2"><div class="fld"><label class="f" for="ap-cb">Color vision</label><select class="sel" id="ap-cb"><option value="none">Standard colors</option><option value="rg" ${pf['appearance.cb'] === 'rg' ? 'selected' : ''}>Red-green friendly (protanopia / deuteranopia)</option><option value="by" ${pf['appearance.cb'] === 'by' ? 'selected' : ''}>Blue-yellow friendly (tritanopia)</option></select></div>
     <div class="fld"><label class="f" for="ap-sz">Text size: <b id="ap-szv">${pf['appearance.scale']}%</b></label><input type="range" id="ap-sz" min="90" max="150" step="10" value="${pf['appearance.scale']}" style="width:100%" aria-valuetext="${pf['appearance.scale']} percent"></div></div>
     <label class="tog"><span class="sw"><input type="checkbox" id="ap-hc" ${pf['appearance.contrast'] === '1' ? 'checked' : ''}><i></i></span>High contrast</label>
     <label class="tog"><span class="sw"><input type="checkbox" id="ap-rm" ${pf['appearance.motion'] === '1' ? 'checked' : ''}><i></i></span>Reduce motion</label>
     <label class="tog"><span class="sw"><input type="checkbox" id="ap-ic" ${pf['appearance.icons'] === '1' ? 'checked' : ''}><i></i></span>Show status icons (✓ ✕ ➜), not just colors</label>
     <div class="note">Everything works with the keyboard: Tab moves between controls, Enter opens a row, Esc closes a dialog. Screen readers get labels for icon buttons and announcements for messages.</div></div>
   <div class="card"><h3>Updates</h3><p>Toolbox checks for a new build when it opens and every 15 minutes, and asks before installing.</p>
     <label class="tog"><span class="sw"><input type="checkbox" id="up-auto" ${pf['updates.auto'] !== '0' ? 'checked' : ''}><i></i></span>Check for updates automatically</label>
     <div class="row" style="margin-top:6px"><button class="btn sm" id="up-now">Check now</button></div></div>
   <div class="card"><h3>Apple Intelligence <span class="tag">Mac · optional</span></h3><p>When an order email doesn't match any reader, Apple's on-device model can read it. Suggestions land in Needs attention as <b>AI-found</b>; gaps it fills on an order are marked <b>AI-filled</b>.</p>
     ${ai.supported ? `<label class="tog"><span class="sw"><input type="checkbox" id="ai-on" ${ai.enabled ? 'checked' : ''}><i></i></span>Use Apple Intelligence for emails the readers can't place</label>
       <div class="row" style="margin-top:6px"><button class="btn sm" id="ai-sweep" ${ai.enabled ? '' : 'disabled'}>Sweep mailboxes</button><span class="note" style="margin-left:10px">Reads what's waiting in Needs attention.</span></div>`
       : `<div class="note">${esc(ai.reason)}</div>`}</div>
   <div class="card"><h3>Connection security</h3><p>${esc(ai.tls.note)}</p><div class="note mono">${esc(ai.tls.openssl)}</div></div>
   <div class="card"><h3>Discord status</h3><p>Shows <b>Playing Demented Toolbox</b> on your Discord profile while the app is open, with how long it's been running. Needs the Discord desktop app on the same machine — the browser version can't be reached.</p>
     <label class="tog" style="margin-bottom:12px"><span class="sw"><input type="checkbox" id="pr-en" ${s.presence.enabled ? 'checked' : ''}><i></i></span>Show Demented Toolbox on my Discord profile</label>
     <label class="tog" style="margin-bottom:14px"><span class="sw"><input type="checkbox" id="pr-ct" ${s.presence.counts ? 'checked' : ''}><i></i></span>Include my order counts</label>
     <label class="tog" style="margin-bottom:14px"><span class="sw"><input type="checkbox" id="pr-ar" ${s.presence.arsenal ? 'checked' : ''}><i></i></span>Show my checkouts and hit rate (Arsenal)</label>
     <div class="fld" style="max-width:420px"><label class="f">Discord application ID</label><input class="inp" id="pr-id" placeholder="From discord.com/developers → your app → General Information" value="${esc(s.presence.client_id || '')}"></div>
     <div class="note">${esc(s.presence.note)}</div></div>
   <div class="card"><h3>Send logs for support</h3><p>Saves a text file describing what the app has seen — useful when an order isn't picked up. Email subjects are never included. Hiding email addresses additionally replaces them with labels like <code>account1</code> and strips webhook URLs and password-style values, so the file stays readable without exposing your inboxes.</p>
     <div class="row"><label class="tog"><span class="sw"><input type="checkbox" id="lg-h" checked><i></i></span>Hide email addresses</label><button class="btn p" id="lg-go">Export logs…</button></div></div>
   <div class="card"><h3>Backup and move to another computer</h3><p>Export everything to a single file, then import it on the new machine. Email passwords, your Discord bot token and webhook URLs are only included if you set a passphrase.</p>
     <div class="row wrap"><label class="tog"><span class="sw"><input type="checkbox" id="bk-pw"><i></i></span>Include email passwords</label><input class="inp hidden" id="bk-ph" type="password" placeholder="Passphrase (6+ characters)" style="width:260px"><button class="btn p" id="bk-ex">Export backup</button><button class="btn" id="bk-im">Import backup…</button></div></div>
   <div class="card" id="dk-card"><h3>This computer</h3><p>Keep the app watching your inboxes in the background.</p><div id="dk"><div class="note">Loading…</div></div></div>
   <div class="card"><div class="hd"><h3>Restore from a backup</h3><div class="r"><button class="btn sm" id="sn-make">Back up now</button></div></div><p>The app saves a copy of your data every day and before every update, in your app data folder and in Documents › Demented Toolbox › auto-backups. Restoring one replaces what's in the app now; your current data is saved first, so you can undo it.</p>
     <div id="sn-list"><div class="note">Loading…</div></div></div>
   <div class="card"><h3>This device</h3><p>Shown to you if you sign in somewhere else. Your license can be active on one computer at a time.</p>
     <label class="f">Device name</label><div class="row"><input class="inp" id="dv-n" value="${esc(s.device_name)}"><button class="btn" id="dv-s">Save</button><button class="btn ghost" id="dv-o">Sign out</button></div>
     <div class="note" style="margin-top:10px">Signed in as ${esc(L.user)} · ${esc(L.plan)} license${L.hint ? ' …' + esc(L.hint) : ''} · expires ${exp}. Signing out keeps your tracking data on this computer.</div></div>
   <div class="card"><h3>Delivery updates</h3><p>When a retailer doesn't email a shipping update, Demented Toolbox can check the carrier instead. To do that it sends only the parcel's tracking number to 17TRACK, a tracking provider, using your own free API key. Nothing else about your orders is sent.</p>
     <div class="row wrap"><label class="tog"><span class="sw"><input type="checkbox" id="dl-en" ${s.delivery.enabled ? 'checked' : ''}><i></i></span>Check carriers for delivery updates</label><input class="inp" id="dl-k" type="password" style="width:280px" placeholder="${s.delivery.has_key ? '17TRACK key saved — type to replace' : '17TRACK API key'}"><button class="btn" id="dl-s">Save</button><button class="btn" id="dl-r" ${s.delivery.has_key ? '' : 'disabled'}>Check now</button></div>
     ${s.delivery.last || s.delivery.error ? `<div class="note" style="margin-top:10px">${s.delivery.error ? esc(s.delivery.error) : 'Last checked ' + fdt(s.delivery.last)}</div>` : ''}</div>
   <div class="card"><h3>Deleted orders</h3><p>Orders you delete stay hidden, even if their emails are scanned again. Restore one to let it come back on the next backfill.</p>
     ${s.deleted_orders.length ? s.deleted_orders.map(o => `<div class="item"><div><div class="t">${esc(o.retailer)} · <span class="mono">${esc(o.order_number)}</span></div><div class="s">${esc(o.product || '')} ${o.total ? money(o.total) : ''} · deleted ${fdate(o.deleted_at)}</div></div><div class="r"><button class="btn sm" data-rest="${o.id}">Restore</button></div></div>`).join('') + '<button class="btn sm ghost" id="dd-purge">Forget all</button>' : '<div class="note">Nothing hidden.</div>'}</div>
   <div class="card"><h3>Exceptions</h3><p>Emails you tell the app to ignore. They are no longer picked up as orders. Removing one only affects emails from now on; it never brings back an order you deleted.</p>
     ${s.exceptions.length ? s.exceptions.map(e => `<div class="item"><div><div class="t">${esc(e.value)}</div><div class="s">${esc(kinds[e.kind] || e.kind)}</div></div><div class="r"><button class="btn sm ghost" data-xr="${e.id}">Remove</button></div></div>`).join('') : '<div class="note mark" style="margin-bottom:14px">No exceptions.</div>'}
     <div class="row wrap" style="align-items:flex-end;margin-top:6px"><div style="flex:1;min-width:220px"><label class="f">Ignore</label><select class="sel" id="ex-k">${Object.entries(kinds).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join('')}</select></div><div style="flex:2;min-width:260px"><label class="f">Email address or website</label><input class="inp" id="ex-v"></div><button class="btn" id="ex-a" style="padding:10px 22px">Add</button></div></div>
   <div class="card red"><h3>Reset tracker data</h3><p>Deletes every tracked order, its history, and activity, then starts fresh. Email accounts, passwords, webhooks, and your deleted-orders list are kept. Use Backfill all afterwards to pull orders in again — useful after a parser update.</p>
     <label class="f">Type <b style="color:var(--text)">reset</b> to confirm</label><div class="row"><input class="inp" id="rt-c" style="max-width:400px"><button class="btn danger" id="rt-go" disabled>Delete all tracked orders</button></div></div>
   <div class="card"><h3>Arsenal: deleted checkouts</h3><p>Checkouts you delete stay hidden, even if their channel is re-scanned. Restoring lets every one of them come back on the next backfill or rescan.</p>
     ${s.deleted_checkouts.length ? `<div class="note" style="margin-bottom:12px">${s.deleted_checkouts.length} hidden checkout${s.deleted_checkouts.length === 1 ? '' : 's'}.</div><div class="row"><button class="btn" id="dc-r">Restore all</button><button class="btn ghost" id="dc-p">Forget all</button></div>` : '<div class="note">Nothing hidden.</div>'}</div>
   <div class="card red"><h3>Reset Arsenal data</h3><p>Deletes every checkout, bot, proxy list, name mapping, linked server and channel, then starts fresh. Order Tracker data is never touched. Re-link your servers and channels afterwards to start scraping again.</p>
     <label class="f">Type <b style="color:var(--text)">reset</b> to confirm</label><div class="row"><input class="inp" id="ra-c" style="max-width:400px"><button class="btn danger" id="ra-go" disabled>Delete all Arsenal data</button></div></div>
   <div class="card red"><h3>Fresh start</h3><p>Erases everything in the app — orders, email accounts, webhooks, checkouts, settings — and leaves it like a new install. Your license stays signed in.</p>
     <label class="f">Type <b style="color:var(--text)">FRESH START</b> to confirm</label><div class="row"><input class="inp" id="fs-c" style="max-width:400px"><button class="btn danger" id="fs-go" disabled>Erase everything</button></div></div></div>`;
  const post = (p, b, m) => act(() => api(p, b), m);
  const ap = async () => { const p = await api('/api/prefs', { 'appearance.cb': $('#ap-cb').value, 'appearance.scale': $('#ap-sz').value, 'appearance.contrast': $('#ap-hc').checked ? '1' : '0', 'appearance.motion': $('#ap-rm').checked ? '1' : '0', 'appearance.icons': $('#ap-ic').checked ? '1' : '0' }); applyAppearance(p); };
  $('#ap-cb').onchange = ap; $('#ap-hc').onchange = ap; $('#ap-rm').onchange = ap; $('#ap-ic').onchange = ap;
  $('#ap-sz').oninput = e => { $('#ap-szv').textContent = e.target.value + '%'; e.target.setAttribute('aria-valuetext', e.target.value + ' percent'); }; $('#ap-sz').onchange = ap;
  $('#up-auto').onchange = e => api('/api/prefs', { 'updates.auto': e.target.checked ? '1' : '0' });
  $('#up-now').onclick = () => checkUpdates();
  const aion = $('#ai-on'); if (aion) aion.onchange = async e => {
    if (e.target.checked && !await confirmBox('Turn on Apple Intelligence?', esc(ai.disclaimer), 'Turn on')) { e.target.checked = false; return; }
    const r = await act(() => api('/api/ai/enable', { on: e.target.checked })); if (!r) e.target.checked = !e.target.checked; refreshPage();
  };
  const aisw = $('#ai-sweep'); if (aisw) aisw.onclick = async () => { if (await act(() => api('/api/ai/sweep', {}))) toast('Sweeping — suggestions appear in Needs attention'); };
  const pres = () => post('/api/settings/presence', { enabled: $('#pr-en').checked, counts: $('#pr-ct').checked, arsenal: $('#pr-ar').checked, client_id: $('#pr-id').value });
  $('#pr-en').onchange = pres; $('#pr-ct').onchange = pres; $('#pr-ar').onchange = pres; $('#pr-id').onchange = pres;
  $('#lg-go').onclick = async e => { const r = await busy(e.currentTarget, () => post('/api/logs/export', { hide_emails: $('#lg-h').checked })); if (r) { toast('Saved to ' + r.path); api('/api/open_folder', {}); } };
  const snaps = async () => {
    const box = $('#sn-list'); if (!box) return;
    const d = await api('/api/snapshots'); const kinds = { auto: 'Daily', 'pre-update': 'Before update', manual: 'Manual', 'before-restore': 'Before a restore' };
    const sum = n => [n.mail_accounts && `${n.mail_accounts} inbox${n.mail_accounts > 1 ? 'es' : ''}`, n.orders && `${n.orders} order${n.orders > 1 ? 's' : ''}`, n.checkouts && `${n.checkouts} checkout${n.checkouts > 1 ? 's' : ''}`, n.inv_items && `${n.inv_items} item${n.inv_items > 1 ? 's' : ''}`, n.vprofiles && `${n.vprofiles} profiles`].filter(Boolean).join(' · ') || 'empty';
    box.innerHTML = d.items.length ? `<div class="tbl-wrap" style="max-height:320px;overflow:auto"><table class="t"><tbody>${d.items.map((x, i) => `<tr><td>${new Date(x.time * 1000).toLocaleString()}</td><td>${kinds[x.kind] || esc(x.kind)}</td><td class="muted small">${sum(x.counts)}</td><td class="muted small">${x.where}</td><td style="text-align:right"><button class="btn sm" data-sn="${i}">Restore</button></td></tr>`).join('')}</tbody></table></div>` : '<div class="note">No backups yet. One is made automatically each day you open the app.</div>';
    $$('[data-sn]', box).forEach(b => b.onclick = async () => {
      const x = d.items[+b.dataset.sn];
      if (!await confirmBox('Restore this backup?', `Everything in the app goes back to ${new Date(x.time * 1000).toLocaleString()} (${sum(x.counts)}). What's there now is saved as a "Before a restore" backup first.`, 'Restore', true)) return;
      const r = await act(() => api('/api/snapshots/restore', { path: x.path })); if (r) { toast('Backup restored'); TR.data = null; pollShell(); refreshPage(); }
    });
  };
  snaps();
  (async () => {
    const box = $('#dk'); if (!box) return; const k = await api('/api/desktop');
    const tg = (id, on, label, sub, dis) => `<label class="tog" style="margin:6px 0;${dis ? 'opacity:.5' : ''}"><span class="sw"><input type="checkbox" id="${id}" ${on ? 'checked' : ''} ${dis ? 'disabled' : ''}><i></i></span><span>${label}${sub ? `<span class="note" style="display:block">${sub}</span>` : ''}</span></label>`;
    if (k.mac) {
      $('#dk-card h3').textContent = 'Mac';
      box.innerHTML = tg('dk-sw', k.start_with_windows, 'Open at login', 'Opens when you log in to your Mac, so your inboxes keep being watched.');
      $('#dk-sw').onchange = async e => { try { await api('/api/desktop', { start_with_windows: e.target.checked }); toast('Saved'); } catch (x) { e.target.checked = !e.target.checked; toast(x.message, true); } };
      return;
    }
    if (!k.windows) { box.innerHTML = '<div class="note">These options are for the Windows and Mac apps.</div>'; return; }
    box.innerHTML = tg('dk-sw', k.start_with_windows, 'Start with Windows', 'Opens when you sign in to Windows.') +
      tg('dk-sm', k.start_minimized, 'Start minimized to the tray', 'When it opens with Windows, it goes straight to the tray icon.', !k.tray_available) +
      tg('dk-ct', k.close_to_tray, 'Closing the window keeps it running in the tray', 'Right-click the tray icon and choose Quit to fully close it.', !k.tray_available) +
      (k.tray_available ? '' : '<div class="note">The tray icon isn\'t available on this computer.</div>');
    const save = async (key, el) => { try { await api('/api/desktop', { [key]: el.checked }); toast('Saved'); } catch (x) { el.checked = !el.checked; toast(x.message, true); } };
    $('#dk-sw').onchange = e => save('start_with_windows', e.target); $('#dk-sm').onchange = e => save('start_minimized', e.target); $('#dk-ct').onchange = e => save('close_to_tray', e.target);
  })();
  $('#sn-make').onclick = async e => { if (await busy(e.currentTarget, () => act(() => api('/api/snapshots/make', {}), 'Backup saved'))) snaps(); };
  $('#bk-pw').onchange = e => $('#bk-ph').classList.toggle('hidden', !e.target.checked);
  $('#bk-ex').onclick = async e => { const r = await busy(e.currentTarget, () => post('/api/backup/export', { include_passwords: $('#bk-pw').checked, passphrase: $('#bk-ph').value })); if (r) { toast('Backup saved to ' + r.path + (r.encrypted ? ' (encrypted)' : '')); api('/api/open_folder', {}); } };
  $('#bk-im').onclick = async () => {
    const f = (await pickFiles('.json', false))[0]; if (!f) return; const text = await readText(f); let pw = '';
    let info; try { info = await api('/api/backup/inspect', { text }); } catch (e) { return toast(e.message, true); }
    const run = async () => { const r = await act(() => api('/api/backup/import', { text, passphrase: pw })); if (r) { closeModal(); toast(`Restored ${r.rows} records`); pollShell(); go('tracking', true); } };
    modal(`<h2>Import backup?</h2><p>This <b>replaces</b> the orders, accounts, webhooks and checkouts on this computer with the ones in the file. Your license and device name are kept.</p>${info.encrypted ? '<div class="fld"><label class="f">Passphrase</label><input class="inp" id="ip" type="password"></div>' : ''}<div class="err hidden" id="ierr"></div><div class="mfoot"><button class="btn" data-close>Cancel</button><button class="btn p" id="igo">Replace and import</button></div>`,
      { onMount: m => $('#igo', m).onclick = async () => { pw = info.encrypted ? $('#ip', m).value : ''; try { const r = await api('/api/backup/import', { text, passphrase: pw }); closeModal(); toast(`Restored ${r.rows} records`); pollShell(); go('tracking', true); } catch (x) { $('#ierr', m).textContent = x.message; $('#ierr', m).classList.remove('hidden'); } } });
  };
  $('#dv-s').onclick = () => post('/api/license/device', { name: $('#dv-n').value }, 'Saved');
  $('#dv-o').onclick = async () => { if (await confirmBox('Sign out?', 'The license is released so you can use it on another computer. Your tracking data stays here.', 'Sign out')) { await api('/api/license/signout', {}); location.reload(); } };
  $('#dl-s').onclick = async () => { if (await post('/api/settings/delivery', { enabled: $('#dl-en').checked, key: $('#dl-k').value }, 'Saved')) refreshPage(); };
  $('#dl-r').onclick = async () => { await post('/api/delivery/refresh', {}, 'Checking carriers…'); setTimeout(refreshPage, 4000); };
  $$('[data-rest]', v).forEach(b => b.onclick = async () => { await post('/api/deleted_orders/restore', { id: +b.dataset.rest }, 'Restored — run Backfill to bring it back'); refreshPage(); });
  const dp = $('#dd-purge'); if (dp) dp.onclick = async () => { await post('/api/deleted_orders/purge', {}); refreshPage(); };
  $$('[data-xr]', v).forEach(b => b.onclick = async () => { await post('/api/exceptions/remove', { id: +b.dataset.xr }); refreshPage(); });
  $('#ex-a').onclick = async () => { if (await post('/api/exceptions/add', { kind: $('#ex-k').value, value: $('#ex-v').value }, 'Added')) refreshPage(); };
  const arm = (inp, btn, word, fn) => { const i = $(inp), b = $(btn); i.oninput = () => b.disabled = i.value.trim().toLowerCase() !== word.toLowerCase(); b.onclick = fn; };
  arm('#rt-c', '#rt-go', 'reset', async () => { const r = await post('/api/reset/tracker', { confirm: $('#rt-c').value }); if (r) { toast(`Removed ${r.removed} records. Use Backfill all to pull orders in again.`); pollShell(); refreshPage(); } });
  arm('#ra-c', '#ra-go', 'reset', async () => { const r = await post('/api/reset/arsenal', { confirm: $('#ra-c').value }); if (r) { toast(`Removed ${r.removed} records.`); refreshPage(); } });
  arm('#fs-c', '#fs-go', 'fresh start', async () => { const r = await post('/api/fresh_start', { confirm: $('#fs-c').value }); if (r) { toast(`Erased ${r.removed} records.`); pollShell(); refreshPage(); } });
  const r1 = $('#dc-r'); if (r1) r1.onclick = async () => { await post('/api/arsenal/checkouts/restore', {}, 'Restored'); refreshPage(); };
  const p1 = $('#dc-p'); if (p1) p1.onclick = async () => { await post('/api/arsenal/checkouts/purge', {}); refreshPage(); };
};
