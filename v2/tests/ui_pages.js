const engine = process.env.ENG || 'chromium';
const browser = require('playwright')[engine];
(async () => {
  const b = await browser.launch(); const p = await b.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://127.0.0.1:8765/');
  await p.waitForFunction(() => document.querySelector('#status')?.textContent === 'connected', { timeout: 8000 });
  // inventory
  await p.click('[data-nav="inventory"]'); await p.waitForSelector('#inv-list table');
  const invRows = await p.$$eval('#inv-list tbody tr', r => r.length);
  const invTiles = await p.textContent('#inv-sum');
  // bump qty
  await p.click('#inv-list tbody tr .step[data-d="1"]'); await p.waitForTimeout(400);
  // orders
  await p.click('[data-nav="orders"]'); await p.waitForSelector('#ord-list table');
  const ordRows = await p.$$eval('#ord-list tbody tr', r => r.length);
  await p.click('#ord-list tbody tr'); await p.waitForSelector('#drawer.open');
  const drawer = await p.textContent('#drawer');
  console.log('inv rows:', invRows, '| tiles has Retail value:', /Retail value/.test(invTiles), '| ord rows:', ordRows,
              '| drawer shows history:', /History/.test(drawer), '| jsErrors:', errs.length, errs.slice(0,3).join(';'));
  await b.close(); process.exit(errs.length || invRows < 2 || ordRows < 2 ? 1 : 0);
})().catch(e => { console.log('FAIL', e.message); process.exit(1); });
