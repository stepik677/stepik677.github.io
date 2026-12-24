const { chromium, devices } = require('playwright'); const http = require('http'); const fs = require('fs'); const path = require('path');
// Проверка загрузки «Машинок»: игра стартует, гараж с картинками, телефон берёт уменьшенные карты,
// и что происходит при сбоях сети (квадрат карты не скачался, index.json не ответил, 3D-библиотека не загрузилась,
// ошибка при запуске, медленная сеть). Запуск: npm run build && node scripts/perf/verify.cjs [папка=www] [тесты через запятую]
// Вторая игра: GAME=limassol node scripts/perf/verify.cjs
// Нужен Playwright с Chromium. Ошибки WebSocket (мультиплеер) в изолированной сети — не ошибки игры.
const dir = process.argv[2] || 'www', only = process.argv[3];
const MT = { '.html':'text/html', '.js':'text/javascript', '.json':'application/json', '.png':'image/png', '.jpg':'image/jpeg', '.mp3':'audio/mpeg', '.glb':'model/gltf-binary', '.bin':'application/octet-stream' };
const srv = http.createServer((q, r) => { const f = path.join(dir, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': MT[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const sleep = ms => new Promise(f => setTimeout(f, ms));
srv.listen(0, async () => {
  const U = `http://127.0.0.1:${srv.address().port}/${process.env.GAME || 'cars'}/index.html`;
  const b = await chromium.launch({ args: ['--use-gl=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'] });
  async function page(ctxOpt = { viewport: { width: 1280, height: 720 } }, route) {
    const ctx = await b.newContext(ctxOpt); const p = await ctx.newPage(); const errs = [], reqs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 160))); p.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 160)); });
    p.on('request', r => reqs.push(r.url().replace(/^.*?\/\/[^/]+\//, '')));
    if (route) await route(p);
    return { p, ctx, errs, reqs };
  }
  const btn = p => p.evaluate(() => document.getElementById('goBtn').textContent);
  const T = {};
  T.desktop = async () => { const { p, ctx, errs, reqs } = await page(); await p.goto(U); await p.waitForFunction(() => window.__gameReady, null, { timeout: 300000 });
    await sleep(8000);
    const dup = Object.entries(reqs.reduce((a, u) => (a[u] = (a[u] || 0) + 1, a), {})).filter(([u, n]) => n > 1 && /chi\//.test(u));
    console.log('desktop: btn=', await btn(p), '| maps:', reqs.filter(u => /map/.test(u)).join(','), '| dup chi requests:', JSON.stringify(dup), '| tiles:', reqs.filter(u => /chi\/t\//.test(u)).length, '| errors', JSON.stringify(errs));
    await p.evaluate(() => window.__toggleGarage(true)); await sleep(500);
    await p.waitForFunction(() => !document.querySelector('#cars .card img[data-th]'), null, { timeout: 240000 }).catch(() => {});   // картинки машин дорисовываются по кадрам, пока гараж открыт
    const imgs = await p.evaluate(() => [...document.querySelectorAll('#cars .card img')].map(i => (i.getAttribute('src') || '').slice(0, 22)));
    console.log('garage cards', imgs.length, 'all data:image/png ->', imgs.every(s => s.startsWith('data:image/png')), '| errors', JSON.stringify(errs));
    await ctx.close(); };
  T.phone = async () => { const { p, ctx, errs, reqs } = await page({ ...devices['iPhone 13 landscape'] }); await p.goto(U); await p.waitForFunction(() => window.__gameReady, null, { timeout: 300000 });
    await sleep(6000); console.log('phone: btn=', await btn(p), '| maps:', reqs.filter(u => /map/.test(u)).join(','), '| errors', JSON.stringify(errs)); await ctx.close(); };
  T.tileRetry = async () => { let failed = 0; const { p, ctx, errs, reqs } = await page(undefined, p => p.route(/chi\/t\/.*\.bin$/, (r) => { if (failed < 6 && !r.request().url().includes('#')) { failed++; return r.fulfill({ status: 503, body: '' }); } return r.continue(); }));
    await p.goto(U); await p.waitForFunction(() => window.__gameReady, null, { timeout: 300000 }); await sleep(70000);
    const cnt = reqs.filter(u => /chi\/t\//.test(u)).reduce((a, u) => (a[u] = (a[u] || 0) + 1, a), {}); const retried = Object.entries(cnt).filter(([, n]) => n > 1);
    console.log('tileRetry: failed first', failed, '| tiles requested again:', retried.length, JSON.stringify(retried.slice(0, 3))); await ctx.close(); };
  T.indexRetry = async () => { let n = 0; const { p, ctx } = await page(undefined, p => p.route(/chi\/index\.json$/, r => (n++ < 1 ? r.abort() : r.continue())));
    await p.goto(U); await p.waitForFunction(() => window.__gameReady, null, { timeout: 300000 }); console.log('indexRetry: index.json attempts', n, '| Chicago world (usd):', await p.evaluate(() => !!window.__usd)); await ctx.close(); };
  T.initThrow = async () => { const { p, ctx, errs } = await page(undefined, p => p.route(/chi\/index\.json$/, r => r.fulfill({ status: 200, contentType: 'application/json', body: '{"broken":' })));
    await p.goto(U); await sleep(20000); console.log('initThrow: ready', await p.evaluate(() => !!window.__gameReady), '| btn=', await btn(p), '| errs', JSON.stringify(errs.filter(e=>!/WebSocket/.test(e))).slice(0,300)); await ctx.close(); };
  T.moduleFail = async () => { const { p, ctx, errs } = await page(undefined, p => p.route(/vendor\/three\/build\/three\.module\.js$/, r => r.abort()));
    await p.goto(U); await sleep(4000); console.log('moduleFail: btn=', await btn(p), '| failed flag', await p.evaluate(() => window.__loadFailed)); await ctx.close(); };
  T.evalThrow = async () => { const { p, ctx } = await page();   // в код игры подставляется ошибка сразу после загрузки index.json
    await p.route(/cars\/index\.html$/, async r => { const res = await r.fetch(); let body = await res.text(); body = body.replace("const CHIW = !!CHW;", "const CHIW = !!CHW; if (window.__boom) throw new Error('test boom');"); r.fulfill({ response: res, body }); });
    await p.addInitScript(() => { window.__boom = 1; });
    await p.goto(U); await sleep(8000); console.log('evalThrow: btn=', await btn(p), '| errlog', await p.evaluate(() => (localStorage.getItem('mashinki_errlog') || '').slice(0, 90))); await ctx.close(); };
  T.slow = async () => { const { p, ctx } = await page(undefined, p => p.route(u => /three\.module\.js/.test(String(u)), async r => { await sleep(13000); await r.continue(); }));
    await p.goto(U, { waitUntil: 'commit' }); await sleep(11500); const b1 = await btn(p); await p.waitForFunction(() => window.__gameReady, null, { timeout: 300000 }); console.log('slow: at 11.5s btn=', b1, '| after ready btn=', await btn(p)); await ctx.close(); };
  for (const k of Object.keys(T)) if (!only || only.split(',').includes(k)) { try { await T[k](); } catch (e) { console.log(k, 'TEST ERROR', String(e).slice(0, 200)); } }
  await b.close(); srv.close();
});
