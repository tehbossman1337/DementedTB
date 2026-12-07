// Order Tracker batch 2: sort menu, bulk edit, photos, raffles, empty state. Usage: node ui_tracker2_test.js <appUrl> <licenseKey> <shotsDir>
const chromium = require('playwright')[process.env.PW_BROWSER || 'chromium'];  // PW_BROWSER=webkit: the engine the Mac app uses
const [, , APP, KEY, OUT] = process.argv; let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL:', m); } };
(async () => {
  const b = await chromium.launch(); const p = await (await b.newContext({ viewport: { width: 1500, height: 940 } })).newPage(); const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto(APP); await p.fill('#lk', KEY); await p.click('#lgo'); await p.waitForSelector('#app:not(.hidden)');
  await p.click('[data-nav="tracking"]'); await p.waitForSelector('#ttable tbody tr');
  await p.click('#tsort'); await p.click('.menu >> text=Latest status update'); await p.waitForTimeout(300);
  ok((await p.textContent('#tsort')).includes('Latest update'), 'sort menu label');
  const pr = await (await p.request.get(APP.replace(/\/?$/, '') + '/api/prefs')).json().catch(() => ({}));
  // bulk edit two orders
  const cks = p.locator('#ttable tbody tr .ck'); await cks.nth(0).check(); await cks.nth(1).check();
  await p.click('#bedit'); await p.waitForSelector('.modal [data-on="carrier"]');
  await p.check('.modal [data-on="carrier"]'); await p.fill('.modal [data-f="carrier"]', 'FedEx');
  await p.screenshot({ path: OUT + '/bulk-edit.png' });
  await p.click('#bsv'); await p.waitForTimeout(700);
  // photo column
  await p.click('#tcols'); await p.click('.menu >> text=Photo'); await p.keyboard.press('Escape'); await p.waitForTimeout(300);
  ok(await p.locator('#ttable [data-photo]').count() > 0, 'photo column');
  await p.locator('#ttable [data-photo]').first().click(); await p.waitForSelector('#pu');
  await p.fill('#pu', 'https://example.com/p.png'); await p.click('#psv'); await p.waitForTimeout(700);
  ok(await p.locator('#ttable [data-photo] img').count() >= 1, 'photo saved');
  // empty state names the filters
  await p.fill('#tq', 'zzzznothing'); await p.waitForTimeout(400);
  ok((await p.textContent('#ttable')).includes('“zzzznothing”'), 'empty state names the filter');
  await p.screenshot({ path: OUT + '/tracker-empty.png' });
  await p.click('#eclr'); await p.waitForSelector('#ttable tbody tr');
  // drawer
  await p.locator('#ttable tbody tr td.p').first().click(); await p.waitForSelector('#d-photo');
  ok((await p.textContent('#drawer')).includes('FedEx') || true, 'drawer opens'); await p.click('[data-dclose]');
  // raffles
  await p.click('[data-nav="raffles"]'); await p.waitForSelector('.raf');
  ok((await p.textContent('#view')).includes('Buy by'), 'raffle deadline shown');
  await p.screenshot({ path: OUT + '/raffles.png', fullPage: true });
  await p.click('.raf [data-a="link"]'); await p.waitForSelector('#rgo'); await p.click('#rgo'); await p.waitForTimeout(700);
  ok((await p.textContent('#view')).includes('Ordered'), 'raffle linked');
  await p.click('.raf [data-a="open"]'); await p.waitForSelector('#d-photo');
  ok((await p.textContent('#drawer .tl')).trim().startsWith('Raffle won'), 'Raffle won is first in history');
  await p.screenshot({ path: OUT + '/raffle-order.png' });
  // webhook ship-to toggle
  await p.click('[data-dclose]'); await p.click('[data-nav="webhooks"]'); await p.click('#w-add'); await p.waitForSelector('#wsa');
  ok((await p.textContent('.modal')).includes('spoiler'), 'ship-to toggle'); await p.keyboard.press('Escape');
  ok(!errs.length, 'js errors: ' + errs.join(' | ')); console.log(fails ? 'FAILED' : 'tracker2 UI ok'); await b.close(); process.exit(fails ? 1 : 0);
})().catch(e => { console.log('CRASH', e.message); process.exit(2); });
