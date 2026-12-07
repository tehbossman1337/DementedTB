// Arsenal batch 3: hit rate, needs attention, bulk edit, rename unsupported bot. Usage: node ui_arsenal2_test.js <appUrl> <licenseKey> <shotsDir>
const chromium = require('playwright')[process.env.PW_BROWSER || 'chromium'];  // PW_BROWSER=webkit: the engine the Mac app uses
const [, , APP, KEY, OUT] = process.argv; let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL:', m); } };
(async () => {
  const b = await chromium.launch(); const p = await (await b.newContext({ viewport: { width: 1500, height: 940 } })).newPage(); const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto(APP); await p.fill('#lk', KEY); await p.click('#lgo'); await p.waitForSelector('#app:not(.hidden)');
  await p.waitForTimeout(1500);
  ok(((await p.textContent('#ind-ars_attention')) || '').trim() !== '', 'attention badge');
  await p.click('[data-nav="checkouts"]'); await p.waitForSelector('#co-t');
  const stats = await p.textContent('#c-stats');
  ok(stats.includes('Hit rate') && !stats.includes('Tracker-confirmed'), 'recap shows hit rate, no Tracker-confirmed');
  ok((await p.textContent('#co-t')).includes('Held for review'), 'review pill');
  const cks = p.locator('#co-t tbody tr input.ck'); await cks.nth(0).check(); await cks.nth(1).check();
  await p.click('#cb-edit'); await p.check('.modal [data-on="proxy_list"]'); await p.fill('.modal [data-f="proxy_list"]', 'Resi Z');
  await p.screenshot({ path: OUT + '/co-bulk.png' }); await p.click('#cbsv'); await p.waitForTimeout(800);
  ok((await p.textContent('#co-t')).includes('Resi Z'), 'bulk edit applied');
  const opts = await p.$$eval('#cbot option', o => o.slice(1).map(x => x.textContent));
  ok(JSON.stringify(opts) === JSON.stringify([...opts].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: 'base' }))), 'bots A–Z ' + opts.join(','));
  await p.click('[data-nav="ars_attention"]'); await p.waitForSelector('[data-wh]');
  await p.screenshot({ path: OUT + '/ars-attention.png', fullPage: true });
  ok((await p.textContent('#view')).includes('Held for review'), 'review section');
  await p.click('[data-wh] [data-ren]'); await p.waitForSelector('#rn'); await p.fill('#rn', 'valor'); await p.click('#rngo'); await p.waitForTimeout(500);
  await p.click('[data-cid] [data-ok]'); await p.waitForTimeout(800);
  ok(!(await p.textContent('#view')).includes('Held for review ('), 'review cleared');
  ok(await p.locator('[data-nav="rules"] svg path[d^="M3 12V4"]').count() === 1, 'price tag icon');
  await p.click('[data-nav="settings"]'); await p.waitForSelector('#pr-ar'); ok(!(await p.isChecked('#pr-ar')), 'presence arsenal off by default');
  ok(!errs.length, 'js errors: ' + errs.join(' | ')); console.log(fails ? 'FAILED' : 'arsenal2 UI ok'); await b.close(); process.exit(fails ? 1 : 0);
})().catch(e => { console.log('CRASH', e.message); process.exit(2); });
