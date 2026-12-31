const engine = process.env.ENG || 'chromium';
const { [engine]: browser } = require('playwright');
(async () => {
  const b = await browser.launch(); const p = await b.newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://127.0.0.1:8765/');
  await p.waitForFunction(() => document.querySelector('#status')?.textContent === 'connected', { timeout: 8000 });
  const ver = (await p.textContent('#ver')).trim();
  const running = /running/.test(await p.textContent('#view'));
  const navOn = await p.$eval('.navbtn.on', el => el.textContent);
  console.log(engine, 'OK — ver:', ver, '| running:', running, '| nav:', navOn, '| jsErrors:', errs.length);
  await b.close(); process.exit(errs.length || !running ? 1 : 0);
})().catch(e => { console.log('FAIL', e.message); process.exit(1); });
