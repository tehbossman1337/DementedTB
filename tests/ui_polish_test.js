// App polish: restore from the sign-in screen, update note, appearance, keyboard, dialogs that never get stuck.
// Usage: UPDATED=1 stack; node ui_polish_test.js <appUrl> <licenseKey> <shotsDir>
const chromium = require('playwright')[process.env.PW_BROWSER || 'chromium'];  // PW_BROWSER=webkit: the engine the Mac app uses
const [, , APP, KEY, OUT] = process.argv; let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL:', m); } };
(async () => {
  const b = await chromium.launch(); const p = await (await b.newContext({ viewport: { width: 1500, height: 940 } })).newPage(); const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto(APP); await p.waitForSelector('#lrst');
  await p.click('#lrst'); await p.waitForSelector('.modal h2'); ok((await p.textContent('.modal')).includes('Restore a backup'), 'restore from sign-in screen');
  await p.screenshot({ path: OUT + '/lock-restore.png' }); await p.keyboard.press('Escape');
  await p.fill('#lk', KEY); await p.click('#lgo'); await p.waitForSelector('#app:not(.hidden)');
  await p.waitForSelector('.modal h2', { timeout: 6000 }); ok((await p.textContent('.modal h2')).includes('Updated to build'), 'update note after reopening');
  await p.screenshot({ path: OUT + '/update-note.png' }); await p.keyboard.press('Escape');
  // a confirmation closed with Esc resolves as Cancel, and the next one still works
  const r = await p.evaluate(async () => { const a = confirmBox('One?', 'x'); setTimeout(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })), 50); const r1 = await a;
    const b2 = confirmBox('Two?', 'y'); setTimeout(() => modal('<h2>Other</h2><div class="mfoot"><button class="btn" data-close>x</button></div>'), 50); const r2 = await b2;
    const c3 = confirmBox('Three?', 'z'); setTimeout(() => document.querySelector('#cok').click(), 50); const r3 = await c3; closeModal(); return [r1, r2, r3]; });
  ok(JSON.stringify(r) === '[false,false,true]', 'dialogs never get stuck ' + JSON.stringify(r));
  ok(await p.evaluate(() => document.querySelector('#overlay').classList.contains('hidden')), 'overlay closed');
  // keyboard: Tab to a row and open it with Enter
  await p.click('[data-nav="tracking"]'); await p.waitForSelector('#ttable tbody tr[tabindex="0"]');
  await p.focus('#ttable tbody tr[tabindex="0"]'); await p.keyboard.press('Enter'); await p.waitForSelector('#drawer:not(.hidden)'); ok(true, 'Enter opens a row');
  await p.keyboard.press('Escape'); ok(await p.evaluate(() => document.querySelector('#drawer').classList.contains('hidden')), 'Esc closes the drawer');
  ok(await p.getAttribute('#bell', 'aria-label') === 'Notifications', 'icon buttons are labelled');
  // appearance
  await p.click('[data-nav="settings"]'); await p.waitForSelector('#ap-cb');
  await p.selectOption('#ap-cb', 'rg'); await p.waitForTimeout(400);
  await p.check('#ap-hc'); await p.waitForTimeout(400);
  await p.locator('#ap-sz').fill('120'); await p.locator('#ap-sz').dispatchEvent('change'); await p.waitForTimeout(500);
  const cls = await p.evaluate(() => [document.documentElement.className, document.documentElement.style.zoom]);
  ok(cls[0].includes('cb-rg') && cls[0].includes('hc') && cls[0].includes('icons') && String(cls[1]) === '1.2', 'appearance applied ' + JSON.stringify(cls));
  await p.screenshot({ path: OUT + '/appearance.png' });
  await p.click('[data-nav="tracking"]'); await p.waitForSelector('#ttable tbody tr'); await p.screenshot({ path: OUT + '/tracking-cb.png' });
  await p.reload(); await p.waitForSelector('#app:not(.hidden)'); ok((await p.evaluate(() => document.documentElement.className)).includes('cb-rg'), 'appearance kept after reload');
  await p.click('[data-nav="settings"]'); await p.waitForSelector('#ap-cb'); await p.selectOption('#ap-cb', 'none'); await p.uncheck('#ap-hc'); await p.locator('#ap-sz').fill('100'); await p.locator('#ap-sz').dispatchEvent('change'); await p.waitForTimeout(400);
  ok((await p.textContent('#view')).includes('Apple Intelligence') && (await p.textContent('#view')).includes('Connection security'), 'AI + TLS cards');
  ok(!errs.length, 'js errors: ' + errs.join(' | ')); console.log(fails ? 'FAILED' : 'polish UI ok'); await b.close(); process.exit(fails ? 1 : 0);
})().catch(e => { console.log('CRASH', e.message); process.exit(2); });
