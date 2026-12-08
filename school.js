// Школьный режим: при первом входе — окно согласия (без галочек играть нельзя),
// и кнопка «Showbie», которая сразу открывает приложение Showbie.
// Подключается к главному меню и к играм: <script src="school.js"> / <script src="../school.js">.
(function () {
  'use strict';
  var KEY = 'stepik_school_consent_v1';
  // Официальный адрес Showbie. На телефоне ссылка уходит в систему: если приложение Showbie
  // привязано к этому адресу, откроется оно, иначе — Showbie в браузере.
  var SHOWBIE_URL = 'https://my.showbie.com/';
  var ITEMS = [
    'Разрешаю игре открывать приложение Showbie по кнопке «Showbie».',
  ];

  function agreed() { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; } }
  function remember() { try { localStorage.setItem(KEY, '1'); } catch (e) {} }

  // Сразу в приложение Showbie: просим систему открыть его по ссылке приложения (showbie://).
  // Если за 1,5 с телефон не переключился в Showbie — открываем адрес Showbie: на iPhone с установленным
  // Showbie он тоже открывается в приложении (универсальная ссылка), а если нет — на сайте.
  var APP_URL = 'showbie://';
  function openShowbie() {
    var C = window.Capacitor, native = C && C.isNativePlatform && C.isNativePlatform(), left = false;
    if (!native) { var w0 = window.open(SHOWBIE_URL, '_blank', 'noopener'); if (!w0) location.href = SHOWBIE_URL; return; }   // на сайте неизвестная ссылка showbie:// ломает страницу — сразу адрес Showbie
    var onHide = function () { if (document.hidden) left = true; };
    document.addEventListener('visibilitychange', onHide);
    window.addEventListener('pagehide', onHide);
    try { location.href = APP_URL; } catch (e) {}
    setTimeout(function () {
      document.removeEventListener('visibilitychange', onHide);
      if (left || document.hidden) return;                    // ушли в приложение Showbie — всё
      location.href = SHOWBIE_URL;                            // в нашем приложении внешний адрес открывает система телефона
    }, 1500);
  }
  window.__openShowbie = openShowbie;

  var css =
    '#sch-ov{position:fixed;inset:0;z-index:2147483600;background:rgba(8,12,20,.92);display:flex;align-items:center;justify-content:center;padding:16px;font-family:"Segoe UI",system-ui,-apple-system,Roboto,sans-serif}' +
    '#sch-box{width:100%;max-width:460px;max-height:100%;overflow:auto;background:#1a2233;color:#f1f3f5;border-radius:18px;padding:22px 20px;box-shadow:0 12px 40px rgba(0,0,0,.5)}' +
    '#sch-box h2{margin:0 0 6px;font-size:22px}#sch-box p{margin:0 0 14px;color:#adb5bd;font-size:14px}' +
    '#sch-box label{display:flex;gap:12px;align-items:flex-start;padding:12px;margin:0 0 10px;border-radius:12px;background:#222c40;font-size:16px;line-height:1.35;cursor:pointer}' +
    '#sch-box input{width:22px;height:22px;flex:none;margin:0;accent-color:#ffd23f}' +
    '#sch-ok{width:100%;min-height:48px;margin-top:6px;border:0;border-radius:999px;background:#ffd23f;color:#1a1a1a;font-size:17px;font-weight:800;cursor:pointer}' +
    '#sch-ok:disabled{background:#495057;color:#adb5bd;cursor:not-allowed}' +
    '#sch-btn{position:fixed;z-index:2147483000;display:flex;align-items:center;gap:6px;min-height:38px;padding:0 14px;border:0;border-radius:999px;' +
    'background:#2f9e44;color:#fff;font:800 14px "Segoe UI",system-ui,-apple-system,Roboto,sans-serif;box-shadow:0 4px 14px rgba(0,0,0,.4);cursor:pointer;touch-action:manipulation;-webkit-tap-highlight-color:transparent}' +
    '#sch-btn:active{transform:scale(.95)}';

  function addStyle() { var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st); }

  function showConsent() {
    var ov = document.createElement('div'); ov.id = 'sch-ov';
    var box = document.createElement('div'); box.id = 'sch-box';
    box.innerHTML = '<h2>Перед игрой</h2><p>Отметь все пункты, чтобы начать.</p>';
    var boxes = ITEMS.map(function (txt) {
      var l = document.createElement('label'), c = document.createElement('input'), s = document.createElement('span');
      c.type = 'checkbox'; s.textContent = txt; l.appendChild(c); l.appendChild(s); box.appendChild(l); return c;
    });
    var ok = document.createElement('button'); ok.id = 'sch-ok'; ok.type = 'button'; ok.textContent = 'Согласен — играть'; ok.disabled = true;
    box.appendChild(ok); ov.appendChild(box);
    boxes.forEach(function (c) { c.addEventListener('change', function () { ok.disabled = !boxes.every(function (b) { return b.checked; }); }); });
    ok.addEventListener('click', function () { if (ok.disabled) return; remember(); ov.remove(); });
    // окно не пропускает нажатия и клавиши в игру, пока не согласились
    ['keydown', 'keyup'].forEach(function (t) { window.addEventListener(t, function (e) { if (document.getElementById('sch-ov') && !(e.target && e.target.closest && e.target.closest('#sch-box'))) { e.stopImmediatePropagation(); e.preventDefault(); } }, true); });
    document.body.appendChild(ov);
  }

  function addButton() {
    var b = document.createElement('button'); b.id = 'sch-btn'; b.type = 'button'; b.textContent = '📚 Showbie';
    b.setAttribute('aria-label', 'Открыть Showbie');
    ['touchstart', 'pointerdown', 'mousedown'].forEach(function (t) { b.addEventListener(t, function (e) { e.stopPropagation(); }, { passive: true }); });
    b.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); openShowbie(); });
    document.body.appendChild(b);
    // место: под мини-картой в «Машинках», иначе — в правом нижнем углу (главное меню, футбол)
    function place() {
      var mm = document.getElementById('minimap'), r = mm && mm.getBoundingClientRect();
      if (r && r.width) { b.style.left = r.left + 'px'; b.style.top = (r.bottom + 10) + 'px'; b.style.right = b.style.bottom = 'auto'; }
      else { b.style.left = b.style.top = 'auto'; b.style.right = 'calc(14px + env(safe-area-inset-right,0px))'; b.style.bottom = 'calc(14px + env(safe-area-inset-bottom,0px))'; }
    }
    place(); setInterval(place, 1000); window.addEventListener('resize', place);
  }

  function init() { addStyle(); addButton(); if (!agreed()) showConsent(); }
  if (document.body) init(); else document.addEventListener('DOMContentLoaded', init);
})();
