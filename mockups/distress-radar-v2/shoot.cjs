/* Screenshots of every mockup screen at 390px and 1280px. Serve this folder first: python3 -m http.server 8123 */
const { chromium } = require('playwright'), path = require('path');
const OUT = process.argv[2] || path.join(__dirname, '../../quant/screenshots/ui_v2'), SCALE = +(process.argv[3] || 2);
const pages = [['1_today', 'today'], ['2_company_jeld-wen', 'company-1674335'], ['2b_company_sparse_pacbio', 'company-1299130'], ['3_explore', 'explore'], ['3b_explore_uptiers', 'explore?p=uptier'], ['3c_explore_clusters', 'explore?p=cluster'], ['4_deals', 'deals'], ['5_method', 'method']];
(async () => {
  const b = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {}); let bad = 0;
  await Promise.all([[390, 844], [1280, 900]].map(async ([w, h]) => {
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: SCALE }), p = await c.newPage();
    p.on('pageerror', e => { bad++; console.log('ERROR', w, e.message); });
    for (const [n, r] of pages) {
      await p.goto('about:blank'); await p.goto(`http://127.0.0.1:8123/#${r}`); await p.waitForFunction(() => document.body.dataset.ready); await p.evaluate(() => document.fonts.ready);
      const o = await p.evaluate(() => ({ sw: document.documentElement.scrollWidth, h: document.documentElement.scrollHeight, wide: [...document.querySelectorAll('main *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1 && !e.closest('.scroll,.pre')).slice(0, 3).map(e => e.outerHTML.slice(0, 90)) }));
      console.log(w, n, o.h, o.sw > w ? 'OVERFLOW ' + o.sw : 'ok', o.wide.join(' | '));
      await p.screenshot({ path: `${OUT}/${n}_${w}.png`, fullPage: true });
    }
  }));
  await b.close(); process.exit(bad ? 1 : 0);
})();
