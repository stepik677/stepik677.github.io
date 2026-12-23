// Код, который работает только внутри мобильного приложения (в браузере сразу выходит).
//
// Обновление игр «по воздуху» (app/README.md):
//  - при запуске, при возвращении в приложение и при появлении интернета
//    проверяем https://stepik677.github.io/app/version.json;
//  - если там версия новее текущей — начинаем скачивать архив в фоне;
//  - в главном меню при новой версии весь экран закрывает экран «Обновить»: игрок нажимает кнопку,
//    видит проценты скачивания, и приложение перезапускается уже с новой версией.
//    Во время игры экран не появляется — только в меню, чтобы не прерывать игру.
// Без интернета игра работает на последней скачанной (или встроенной) версии.
(function () {
  'use strict';
  var C = window.Capacitor;
  if (!C || !C.isNativePlatform || !C.isNativePlatform()) return;

  var P = C.Plugins || {};
  var U = P.CapacitorUpdater;
  var VERSION_URL = 'https://stepik677.github.io/app/version.json';
  var isMenu = !/\/(cars|football|limassol)\//.test(location.pathname);

  function log() { try { console.log.apply(console, ['[app]'].concat([].slice.call(arguments))); } catch (e) {} }

  // Версии вида 1.0.<число>: сравниваем по частям как числа
  function cmp(a, b) {
    var x = String(a || '0').split('.'), y = String(b || '0').split('.');
    for (var i = 0; i < Math.max(x.length, y.length); i++) {
      var d = (parseInt(x[i], 10) || 0) - (parseInt(y[i], 10) || 0);
      if (d) return d > 0 ? 1 : -1;
    }
    return 0;
  }

  // --- Полноэкранный режим
  if (P.StatusBar) P.StatusBar.hide().catch(function () {});

  function goMenu() { location.href = '../index.html'; }

  // --- Кнопка «Домой» в левом верхнем углу игр (на iPhone другого способа вернуться в меню нет)
  if (!isMenu) {
    var addHome = function () {
      if (document.getElementById('app-home')) return;
      var st = document.createElement('style');
      st.textContent =
        '#app-home{position:fixed;z-index:2147483000;' +
        'top:calc(6px + env(safe-area-inset-top,0px));left:calc(6px + env(safe-area-inset-left,0px));' +
        'width:38px;height:38px;padding:0;border:0;border-radius:50%;' +
        'background:rgba(15,21,34,.55);color:#fff;display:flex;align-items:center;justify-content:center;' +
        'opacity:.75;-webkit-tap-highlight-color:transparent;touch-action:manipulation;cursor:pointer}' +
        '#app-home:active{opacity:1;transform:scale(.92)}' +
        '#app-home svg{width:20px;height:20px;pointer-events:none}' +
        // «Машинки»: мини-карта стоит в том же углу — сдвигаем её под кнопку
        '#minimap{top:calc(52px + env(safe-area-inset-top,0px)) !important}';
      document.head.appendChild(st);
      var b = document.createElement('button');
      b.id = 'app-home';
      b.type = 'button';
      b.setAttribute('aria-label', 'Главное меню');
      b.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" ' +
        'stroke-linecap="round" stroke-linejoin="round"><path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v9.5h13V10"/></svg>';
      // не даём касанию «провалиться» в игру (джойстики, камера)
      ['touchstart', 'pointerdown', 'mousedown'].forEach(function (t) {
        b.addEventListener(t, function (e) { e.stopPropagation(); }, { passive: true });
      });
      b.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        if (window.confirm('Выйти в главное меню?')) goMenu();
      });
      document.body.appendChild(b);
    };
    if (document.body) addHome(); else document.addEventListener('DOMContentLoaded', addHome);
  }

  // --- Кнопка «Назад» на Android: из игры — в меню, из меню — выход
  if (P.App) {
    P.App.addListener('backButton', function () {
      if (!isMenu) { if (window.confirm('Выйти в главное меню?')) goMenu(); }   // случайный жест «назад» от края экрана не выкидывает из игры
      else P.App.exitApp();
    });
  }

  if (!U) return;

  // Сообщаем плагину, что текущая версия запустилась нормально.
  // Если новая версия «сломана» и до этого места не дойдёт, плагин сам откатится на предыдущую.
  U.notifyAppReady().catch(function () {});

  function currentVersion() {
    return U.current().then(function (c) {
      if (c.bundle && c.bundle.id !== 'builtin') return c.bundle.version;
      return U.getBuiltinVersion().then(function (b) { return b.version; });
    });
  }

  // Самая новая скачанная и исправная версия (или null)
  function newestDownloaded(cur) {
    return U.list().then(function (r) {
      var best = null;
      (r.bundles || []).forEach(function (b) {
        if (b.status === 'error' || b.status === 'downloading' || b.id === 'builtin') return;
        if (cmp(b.version, cur) > 0 && (!best || cmp(b.version, best.version) > 0)) best = b;
      });
      return best;
    });
  }

  // --- Экран «Обновить» (только в главном меню приложения, не во время игры).
  // Если есть версия новее — экран закрывает меню, пока игрок не нажмёт «Обновить».
  // Нажал — скачиваем (если ещё не скачано), показываем проценты и перезапускаем с новыми файлами.
  // Без интернета экран появляется, только если новая версия уже скачана (тогда она ставится без сети).
  var RU = /^ru|^uk|^be|^kk/i.test(navigator.language || '');
  var TX = RU
    ? { title: 'Есть обновление!', sub: 'Нажми «Обновить», чтобы поставить новую версию игры.', btn: 'Обновить',
        dl: 'Скачиваю…', inst: 'Устанавливаю…', err: 'Не получилось скачать. Проверь интернет.', retry: 'Повторить',
        skip: 'Играть без обновления' }
    : { title: 'Update available!', sub: 'Tap Update to install the new version of the game.', btn: 'Update',
        dl: 'Downloading…', inst: 'Installing…', err: 'Download failed. Check your internet connection.', retry: 'Try again',
        skip: 'Play without updating' };
  var gate = null, gateInfo = null, gateBundle = null, dlPromise = null, fails = 0, skipped = false, pressed = false;

  function gateEl(id) { return document.getElementById(id); }
  function gateState(mode, pct) {             // mode: ready | dl | inst | err
    if (!gate) return;
    gateEl('app-up-btn').style.display = mode === 'ready' || mode === 'err' ? '' : 'none';
    gateEl('app-up-btn').textContent = mode === 'err' ? TX.retry : TX.btn;
    gateEl('app-up-prog').style.display = mode === 'dl' || mode === 'inst' ? '' : 'none';
    gateEl('app-up-msg').textContent = mode === 'dl' ? TX.dl + ' ' + Math.round(pct || 0) + ' %' : mode === 'inst' ? TX.inst : mode === 'err' ? TX.err : TX.sub;
    gateEl('app-up-fill').style.transform = 'scaleX(' + (mode === 'inst' ? 1 : (pct || 0) / 100) + ')';
    gateEl('app-up-skip').style.display = mode === 'err' && fails >= 2 ? '' : 'none';   // ссылка на сломанный архив не должна запирать игру навсегда
  }
  function showGate() {
    if (!isMenu || skipped) return;
    if (gate) return;
    var st = document.createElement('style');
    st.textContent =
      '#app-up{position:fixed;inset:0;z-index:2147483600;display:flex;align-items:center;justify-content:center;' +
      'background:radial-gradient(ellipse at 50% 40%,#22304a,#0f1522 70%);color:#fff;font-family:system-ui,-apple-system,sans-serif;' +
      'padding:calc(16px + env(safe-area-inset-top,0px)) 16px calc(16px + env(safe-area-inset-bottom,0px));text-align:center;touch-action:none}' +
      '#app-up .box{max-width:420px;width:100%}' +
      '#app-up .ico{font-size:54px;line-height:1;margin-bottom:10px}' +
      '#app-up h1{margin:0 0 8px;font-size:26px;font-weight:800}' +
      '#app-up p{margin:0 0 20px;font-size:16px;opacity:.85;min-height:1.3em}' +
      '#app-up-btn{border:0;border-radius:16px;padding:16px 48px;font:800 20px system-ui,-apple-system,sans-serif;color:#fff;' +
      'background:linear-gradient(90deg,#ffb347,#ff5e8a);box-shadow:0 6px 20px rgba(255,94,138,.45);cursor:pointer;' +
      '-webkit-tap-highlight-color:transparent;touch-action:manipulation}' +
      '#app-up-btn:active{transform:scale(.96)}' +
      '#app-up-prog{height:10px;border-radius:5px;background:rgba(255,255,255,.15);overflow:hidden;margin:0 auto;max-width:320px}' +
      '#app-up-fill{height:100%;background:linear-gradient(90deg,#ffc35a,#ff5e8a);transform-origin:0 50%;transform:scaleX(0);transition:transform .25s}' +
      '#app-up-skip{display:block;margin:18px auto 0;background:none;border:0;color:#fff;opacity:.6;font-size:15px;text-decoration:underline;cursor:pointer}';
    document.head.appendChild(st);
    gate = document.createElement('div');
    gate.id = 'app-up';
    gate.innerHTML = '<div class="box"><div class="ico">⬆️</div><h1></h1><p id="app-up-msg"></p>' +
      '<button id="app-up-btn" type="button"></button><div id="app-up-prog"><div id="app-up-fill"></div></div>' +
      '<button id="app-up-skip" type="button"></button></div>';
    gate.querySelector('h1').textContent = TX.title;
    document.body.appendChild(gate);
    gateEl('app-up-skip').textContent = TX.skip;
    gateEl('app-up-btn').addEventListener('click', function () { pressed = true; doUpdate(); });
    gateEl('app-up-skip').addEventListener('click', function () { skipped = true; gate.remove(); gate = null; });
    // касания не проходят в меню под экраном
    ['touchstart', 'pointerdown', 'mousedown', 'click'].forEach(function (t) {
      gate.addEventListener(t, function (e) { e.stopPropagation(); }, { passive: true });
    });
    gateState('ready');
  }

  function install(b) {
    gateState('inst');
    log('switching to', b.version);
    return U.set({ id: b.id });                // перезагружает страницу уже с новыми файлами
  }
  function download() {                        // скачать версию gateInfo (одна загрузка на всех)
    if (dlPromise) return dlPromise;
    var opts = { url: gateInfo.url, version: gateInfo.version };
    if (gateInfo.checksum) opts.checksum = gateInfo.checksum;
    log('downloading', gateInfo.version);
    dlPromise = U.download(opts).then(function (b) { gateBundle = b; return b; }, function (e) { dlPromise = null; throw e; });
    return dlPromise;
  }
  function doUpdate() {
    if (gateBundle) return install(gateBundle).catch(fail);
    if (!gateInfo) return;
    gateState('dl', 0);
    download().then(install).catch(fail);
  }
  function fail(e) {
    fails++;
    log('update failed', e && e.message ? e.message : e);
    gateState('err');
  }
  if (U.addListener) U.addListener('download', function (e) {
    if (gate && pressed && e && typeof e.percent === 'number' && !gateBundle) gateState('dl', e.percent);
  });

  // Версия уже скачана и исправна — в меню сразу экран «Обновить»
  function gateIfDownloaded() {
    if (!isMenu) return Promise.resolve();
    return currentVersion().then(function (cur) {
      return newestDownloaded(cur).then(function (b) {
        if (!b) return;
        gateBundle = b;
        showGate();
      });
    });
  }

  var busy = false;
  function check() {
    if (busy || navigator.onLine === false) return;
    busy = true;
    var cur;
    currentVersion()
      .then(function (v) { cur = v; return fetch(VERSION_URL + '?t=' + Date.now(), { cache: 'no-store' }); })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (info) {
        // paused: true в app/update-config.json — временно не раздавать обновления (например, на время проверки в магазине)
        if (!info || info.paused || !info.url || cmp(info.version, cur) <= 0) return;
        return U.list().then(function (r) {
          var list = r.bundles || [];
          // эта версия уже сломалась у игрока (плагин откатил её) — не предлагаем её снова
          if (list.some(function (b) { return b.version === info.version && b.status === 'error'; })) return;
          gateInfo = info;
          var have = list.filter(function (b) { return b.version === info.version && b.status !== 'downloading'; })[0];
          if (have) gateBundle = have;
          if (isMenu) showGate();
          if (!have) return download().catch(function (e) { log('background download failed', e && e.message ? e.message : e); });
        });
      })
      .catch(function (e) { log('check failed', e && e.message ? e.message : e); })
      .then(function () { busy = false; });
  }

  gateIfDownloaded().catch(function () {});
  setTimeout(check, isMenu ? 0 : 2000);        // в меню — сразу, чтобы экран «Обновить» появился до выбора игры
  window.addEventListener('online', check);
  if (P.App) P.App.addListener('resume', check);
})();
