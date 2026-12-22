// Opens every page and tab, and fails on an empty table or a page error.
const { chromium } = require('playwright');
const [base, shots] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const problems = [];
  page.on('pageerror', e => problems.push(`page error: ${e.message}`));
  page.on('response', r => { if (r.url().startsWith(base) && r.status() >= 400) problems.push(`${r.status()} ${r.url()}`); });
  // Fonts come from another host; the pages have to work without them.
  await page.route(u => !u.href.startsWith(base), r => r.abort());

  const rows = async (name, selector) => {
    const n = await page.locator(`${selector} tr`).count();
    console.log(`${name}: ${n} rows`);
    if (n === 0) problems.push(`${name}: empty table`);
    await page.screenshot({ path: `${shots}/${name}.png` });
  };

  await page.goto(`${base}/index.html`);
  await page.waitForSelector('#fita span', { timeout: 10000 }).catch(() => problems.push('index.html did not load its data'));
  for (const tab of ['acoes', 'fiis', 'us', 'reits']) {
    await page.click(`#t-${tab}`);
    await rows(tab, '#tbody');
  }
  await page.click('#t-carteira');
  await page.screenshot({ path: `${shots}/carteira.png` });

  await page.goto(`${base}/reits.html`);
  await page.waitForSelector('#rows tr', { timeout: 10000 }).catch(() => {});
  await rows('reits-page', '#rows');
  await page.goto(`${base}/guia.html`);

  await browser.close();
  if (problems.length) { console.error('FAILED:\n  ' + problems.join('\n  ')); process.exit(1); }
  console.log('Pages OK');
})().catch(e => { console.error('FAILED:', e.message); process.exit(1); });
