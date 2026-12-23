// Собирает папку www/ — то, что попадает внутрь мобильного приложения
// и в zip-архив обновления «по воздуху».
//
// Что делает:
//  1. Копирует файлы сайта (игры, картинки, иконки) в www/.
//  2. Кладёт three.js локально (www/vendor/three), чтобы «Машинки» работали без интернета.
//  3. Заменяет ссылки вида "cars/" на "cars/index.html" — внутри приложения
//     адреса без имени файла открывают главную страницу, а не игру.
//  4. Подключает app/app-shell.js ко всем страницам (в браузере он ничего не делает).
//     Перед этим из cars/index.html делает страницу второй игры — limassol/index.html (scripts/limassol/page.mjs).
//  5. Сжимает код внутри <script> в HTML (esbuild: без пробелов и комментариев, короткие
//     имена внутри функций) — файл игры меньше и быстрее скачивается. NO_MINIFY=1 — без сжатия.
//  6. Записывает версию сборки в www/app-version.json.
//
// Версия = 1.0.<время последнего коммита в секундах>. Можно задать вручную: BUNDLE_VERSION=1.0.123 npm run build

import { execSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { transformSync } from 'esbuild';
import { limassolPage } from './limassol/page.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const out = path.join(root, 'www');

// Что НЕ копируем из корня репозитория в приложение
const EXCLUDE = new Set([
  '.git', '.github', '.gitignore', 'node_modules', 'www', 'android', 'ios', 'scripts', 'app',
  'package.json', 'package-lock.json', 'capacitor.config.ts', 'capacitor.config.json',
  'README.md', 'CLAUDE.md', '.claude', 'robots.txt', '.nojekyll', '_site', 'assets',
]);

function version() {
  if (process.env.BUNDLE_VERSION) return process.env.BUNDLE_VERSION;
  const ts = execSync('git log -1 --format=%ct', { cwd: root }).toString().trim();
  return `1.0.${ts}`;
}

function walk(dir, fn) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, fn); else fn(p);
  }
}

// --- 1. Копирование сайта
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });
for (const e of fs.readdirSync(root, { withFileTypes: true })) {
  if (EXCLUDE.has(e.name) || e.name.startsWith('.')) continue;
  fs.cpSync(path.join(root, e.name), path.join(out, e.name), { recursive: true });
}
// страница «Лимассол» — тот же движок с другим городом (docs/limassol.md)
fs.writeFileSync(path.join(out, 'limassol', 'index.html'), limassolPage(fs.readFileSync(path.join(out, 'cars', 'index.html'), 'utf8')));
fs.copyFileSync(path.join(root, 'app', 'app-shell.js'), path.join(out, 'app-shell.js'));

// --- 2. three.js локально: главный модуль + нужные дополнения со всеми их зависимостями
const threeSrc = path.join(root, 'node_modules', 'three');
const threeOut = path.join(out, 'vendor', 'three');
const THREE_PREFIX = 'https://cdn.jsdelivr.net/npm/three@0.160.0/';
const neededAddons = new Set();

function copyThree(rel) {
  const dst = path.join(threeOut, rel);
  if (fs.existsSync(dst)) return;
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  const code = fs.readFileSync(path.join(threeSrc, rel), 'utf8');
  fs.writeFileSync(dst, code);
  // рекурсивно копируем относительные импорты дополнений ('./Pass.js', '../shaders/CopyShader.js')
  for (const m of code.matchAll(/from\s+['"](\.{1,2}\/[^'"]+)['"]/g)) {
    copyThree(path.posix.join(path.posix.dirname(rel), m[1]));
  }
}
copyThree('build/three.module.js');

// --- 5. Сжатие кода внутри <script>. Глобальные имена обычных скриптов не меняются (на них ссылаются
// onclick и другие скрипты страницы); внутри модуля и функций имена укорачиваются. Если esbuild не
// смог разобрать скрипт — он остаётся как был, сборка пишет предупреждение.
const minStat = { before: 0, after: 0 };
function minifyScripts(html, name) {
  return html.replace(/<script(\s[^>]*)?>([\s\S]*?)<\/script>/gi, (all, attrs = '', code) => {
    if (/\bsrc\s*=/i.test(attrs) || /type\s*=\s*["']?(importmap|application\/(ld\+)?json)/i.test(attrs) || code.trim().length < 200) return all;
    const mod = /type\s*=\s*["']?module/i.test(attrs);
    try {
      const r = transformSync(code, { minifyWhitespace: true, minifySyntax: true, minifyIdentifiers: true,
        format: mod ? 'esm' : undefined, target: 'esnext', charset: 'utf8', legalComments: 'none', logLevel: 'silent' });
      const min = r.code.replace(/<\/script/gi, '<\\/script');
      minStat.before += code.length; minStat.after += min.length;
      return `<script${attrs}>${min}</script>`;
    } catch (e) {
      console.warn(`Не сжат скрипт в ${name}: ${e.message.split('\n')[0]}`);
      return all;
    }
  });
}

// --- 3–4. Правка HTML-страниц
walk(out, (file) => {
  if (!file.endsWith('.html') || file.includes(`${path.sep}vendor${path.sep}`)) return;
  let html = fs.readFileSync(file, 'utf8');
  const depth = path.relative(out, path.dirname(file)).split(path.sep).filter(Boolean).length;
  const up = '../'.repeat(depth);

  // three.js с CDN -> локальная копия
  if (html.includes(THREE_PREFIX)) {
    for (const m of html.matchAll(/["']three\/addons\/([^"']+)["']/g)) neededAddons.add(m[1]);
    html = html.split(THREE_PREFIX).join(`${up}vendor/three/`);
  }

  // ссылки на папки -> на index.html
  html = html.replace(/href="([a-z0-9_-]+)\/"/gi, 'href="$1/index.html"');

  // подключаем app-shell.js
  if (!html.includes('app-shell.js')) {
    html = html.replace(/<\/body>/i, `<script src="${up}app-shell.js"></script>\n</body>`);
  }
  // сжатие кода внутри <script> (внешние файлы, importmap и JSON не трогаем)
  if (!process.env.NO_MINIFY) html = minifyScripts(html, path.relative(out, file));
  fs.writeFileSync(file, html);
});
for (const a of neededAddons) copyThree(`examples/jsm/${a}`);

// Проверка: внешних скриптов с CDN остаться не должно
walk(out, (file) => {
  if (!/\.(html|js)$/.test(file) || file.includes(`${path.sep}vendor${path.sep}`)) return;
  const bad = fs.readFileSync(file, 'utf8').match(/https:\/\/cdn\.[^"'\s)]+/g);
  if (bad) throw new Error(`Внешняя зависимость в ${path.relative(out, file)}: ${bad.join(', ')}`);
});

// --- 6. Версия
const v = version();
fs.writeFileSync(path.join(out, 'app-version.json'), JSON.stringify({ version: v }) + '\n');
if (minStat.before) console.log(`скрипты сжаты: ${(minStat.before / 1e6).toFixed(2)} → ${(minStat.after / 1e6).toFixed(2)} млн символов`);
console.log(`www/ собран, версия ${v}; дополнения three.js: ${[...neededAddons].join(', ') || 'нет'}`);
