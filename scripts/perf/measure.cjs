// Замер загрузки «Машинок»: сколько миллисекунд до готовности игры (window.__gameReady) и ошибки страницы.
// Запуск: npm run build && node scripts/perf/measure.cjs [папка=www] [прогонов=2]
// THROTTLE=1 — медленная сеть (задержка 100 мс, 20 Мбит/с). Нужен Playwright с Chromium (require('playwright')).
// Цифры сильно зависят от машины (без видеокарты графику считает процессор) — сравнивай версии только между собой на одной машине.
const { chromium } = require('playwright'); const http = require('http'); const fs = require('fs'); const path = require('path');
const dir = process.argv[2] || 'www', runs = +process.argv[3] || 2;
const MT = { '.html':'text/html', '.js':'text/javascript', '.json':'application/json', '.png':'image/png', '.jpg':'image/jpeg', '.mp3':'audio/mpeg', '.glb':'model/gltf-binary', '.bin':'application/octet-stream' };
const srv = http.createServer((q, r) => { const f = path.join(dir, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': MT[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(0, async () => {
  const port = srv.address().port; const b = await chromium.launch({ args: ['--use-gl=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'] });
  for (let k = 0; k < runs; k++) {
    const p = await (await b.newContext({ viewport: { width: 1280, height: 720 } })).newPage(); const errs = [];
    if (process.env.THROTTLE) { const c = await p.context().newCDPSession(p); await c.send('Network.enable'); await c.send('Network.emulateNetworkConditions', { offline: false, latency: 100, downloadThroughput: 20e6 / 8, uploadThroughput: 5e6 / 8 }); }
    p.on('pageerror', e => errs.push(String(e).slice(0, 200))); p.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 200)); });
    const t0 = Date.now(); await p.goto(`http://127.0.0.1:${port}/cars/index.html`);
    await p.waitForFunction(() => window.__gameReady, null, { timeout: 300000, polling: 50 }); const tr = Date.now() - t0;
    console.log(`run ${k}: ready ${tr} ms, errors ${JSON.stringify(errs.filter(e => !/WebSocket/.test(e)))}`); await p.context().close();
  }
  await b.close(); srv.close();
});
