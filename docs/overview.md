# Общее устройство проекта

Документ описывает, из чего состоит репозиторий, как он собирается и публикуется, как устроен
главный файл игры «Машинки» (`cars/index.html`), где хранятся сохранения и настройки, как
работают языки и как проверять изменения. Всё написано по коду. Номеров строк нет — везде даны
**имена функций и переменных**: ищи их поиском по `cars/index.html`.

> **Правило работы.** Если код и документ расходятся, верь коду и исправь документ. Подробности
> про машины — в `docs/cars.md`, про мобильное приложение — в `app/README.md`.

---

## 1. Структура репозитория

| Путь | Что это |
|---|---|
| `index.html` | Главная страница сайта «Stepik677 — игры в браузере»: две карточки — «Футбольный симулятор» (`football/`) и «Машинки» (`cars/`). Подключает `school.js`. |
| `cars/index.html` | Игра «Машинки» (3D, Three.js 0.160) — один файл ~29 600 строк. |
| `cars/index_2d.html` | Старая 2D-версия игры на `<canvas>` (без Three.js). Ссылок на неё в коде сайта не найдено. |
| `cars/chi/` | Данные «Всего Чикаго» (~43 МБ): `index.json` (описание сетки квадратов), `t/<i>_<j>.bin` (≈2 860 квадратов 500×500 м), `roads.bin`, `tall.bin`, `poi.bin`, `hgt.png` (рельеф), `map.jpg` / `mapg.jpg` (картинки карты), `areas.json`, `aero.json`, `extras.json`, `fences.json`, `pitches.json`, `power.json`, `street.json`, `stands.json`, `radio/` (mp3 для полицейской рации и `streets.json`). |
| `cars/folk/` | 150 моделей горожан `p000…p149.glb` + `tex/` (MakeHuman, CC0 — см. `LICENSE.txt`). |
| `cars/remy.glb`, `michelle.glb`, `soldier.glb` | Модели персонажей (объект `REAL`). |
| `cars/swim.json` | Анимации плавания Mixamo для Remy (`SWIMA`, `swimLoad`). |
| `cars/manifest.json`, `icon-*.png`, `og-image.png`, `robots.txt` | PWA-манифест, иконки, картинка для соцсетей. |
| `football/` | Игра «Серия пенальти — футбольный симулятор»: `index.html` + `game.js`, `intro.js`, `freekick.js`, `season.js`, `music.js`, `style.css`. Ещё два отдельных HTML «Серия пенальти*.html». |
| `school.js` | «Школьный режим»: при первом входе — окно согласия (ключ `stepik_school_consent_v1`), кнопка «Showbie» (`window.__openShowbie`). Подключён к главной, к `cars/` и `football/`. |
| `app/` | Мобильное приложение: `app-shell.js` (код, работающий только внутри Capacitor), `update-config.json` (`paused`), `README.md`. |
| `scripts/` | `build-web.mjs` — сборка `www/`; `perf/measure.cjs`, `perf/verify.cjs` — замер и проверка загрузки ([loading.md](loading.md)); `chi-street.py` — уличные мелочи из OpenStreetMap → `cars/chi/street.json`; `move-ohare.py` — разовый перенос аэропорта О'Хара в данных `cars/chi` (пишет `mv` в `index.json`). |
| `docs/` | Документация (`cars.md`, этот файл). |
| `ios/`, `android/` | Нативные проекты Capacitor (Xcode / Gradle). |
| `www/` | Результат `npm run build` (в `.gitignore`). |
| `privacy/`, `terms/`, `support/` | Страницы Privacy Policy, Terms of Service, Support (на английском, для магазинов приложений). |
| `assets/` | Исходники иконки и заставки приложения. |
| `img/` | Картинки карточек главной. |
| `capacitor.config.ts` | Настройки Capacitor: `appId` `io.github.stepik677.games`, `webDir: 'www'`, плагин `CapacitorUpdater` в ручном режиме. |
| `tiktok…txt` | Строка `tiktok-developers-site-verification=…` — файл подтверждения сайта. |
| `manifest.json`, `favicon*`, `icon-*.png`, `apple-touch-icon.png`, `.nojekyll` | Манифест и иконки главной. |

## 2. Сборка и публикация

**`package.json` → `scripts`:**

| Команда | Что делает |
|---|---|
| `npm run build` | `node scripts/build-web.mjs` — собирает `www/` |
| `npm run sync` | `build` + `cap sync` (копирует `www/` в нативные проекты) |
| `npm run android` / `npm run ios` | `sync` + открыть Android Studio / Xcode |

**`scripts/build-web.mjs`** собирает `www/`:
1. Копирует корень репозитория, кроме списка `EXCLUDE` (`.git`, `node_modules`, `www`, `android`, `ios`,
   `scripts`, `app`, `package*.json`, `capacitor.config.*`, `README.md`, `CLAUDE.md`, `assets` и др.) и
   файлов на точку. Отдельно кладёт `app/app-shell.js` → `www/app-shell.js`.
2. three.js — локально в `www/vendor/three/`: `build/three.module.js` и нужные `examples/jsm/...`
   (найденные по `three/addons/...` в HTML) со всеми относительными импортами. Адрес
   `https://cdn.jsdelivr.net/npm/three@0.160.0/` в HTML заменяется на `vendor/three/`.
3. Ссылки `href="папка/"` → `href="папка/index.html"`.
4. В каждую HTML-страницу перед `</body>` добавляется `<script src="…app-shell.js">`.
5. **Проверка**: если в `.html`/`.js` остался адрес `https://cdn.…` — сборка падает с ошибкой
   «Внешняя зависимость в …».
6. **Сжимает код внутри `<script>`** (`minifyScripts`, esbuild): убирает пробелы и комментарии,
   укорачивает имена внутри модуля и функций; глобальные имена обычных скриптов не трогает. Внешние
   `src`, `importmap` и JSON не трогает. Если скрипт не разобрался — остаётся как был (предупреждение).
   `cars/index.html`: 3,8 → 2,5 млн символов. `NO_MINIFY=1 npm run build` — без сжатия.
   Следствие: в `www/` (и на сайте) имена внутри модуля другие — отладочные вставки вида
   `eval` в главной области работают только на исходнике `cars/index.html`.
7. Пишет `www/app-version.json`: версия `1.0.<время последнего коммита в секундах>`
   (или `BUNDLE_VERSION` из окружения).

**`.github/workflows/pages.yml`** (на push в `main` и вручную): `npm ci` → `npm run build` →
копирует `www/` в `_site/`, архивирует его в `_site/app/bundle-<версия>.zip`, пишет
`_site/app/version.json` (`version`, `url`, `checksum` sha256, `paused` из `app/update-config.json`)
→ публикует `_site` на GitHub Pages. То есть **сайт на GitHub Pages — это `www/`**, а не сырой
репозиторий (three.js на сайте тоже берётся из `vendor/`).

**Мобильное приложение** (Capacitor, iOS/Android) обновляет игры «по воздуху»: `app/app-shell.js`
проверяет `https://stepik677.github.io/app/version.json`, скачивает архив и включает его, когда игрок
в главном меню; при сбое — откат. Пауза обновлений — `"paused": true` в `app/update-config.json`.
Подробно — `app/README.md`. В браузере `app-shell.js` сразу выходит (нет `window.Capacitor`).

## 3. Как устроен `cars/index.html`

Порядок частей файла:

| Часть | Что внутри |
|---|---|
| `<head>` | мета-теги, ранняя загрузка данных Чикаго (`window.__pre`, см. [loading.md](loading.md)), JSON-LD, большой `<style>` (весь CSS игры) |
| HTML `<body>` | HUD (`#hud`: монеты, деньги, звёзды, часы, здоровье, музыка, оружие), подсказки (`#help`, `#prompt`, `#msg`), магазин (`#shop`), миникарта (`#minimap`) и большая карта (`#bigmap`), колесо оружия (`#wheel`), банк (`#bank`), телефон (`#phone`), гараж (`#garage`), спидометр, экранные кнопки (`#padL`, `#padR`, `#exitBtn`…), стартовое меню `#start` с панелями `.mpanel`: `mMain`, `mNick`, `mStepan`, `mProfile`, `mXfer`, `mXferIn`, `mHow`, `mSet`, `mFriends`, `mLb`, `mNet`, `mLang` |
| обычный `<script>` | `I18N` (все языки), `LANG`, `t()`, `applyLang`, `setLang`, `langHooks`; `showPanel` (меню), `IS_TOUCH`, компактная раскладка, полный экран. Сообщения о загрузке: «идёт медленно» через 10 с, ошибка с кнопкой «попробовать ещё раз» через 60 с или при ошибке запуска (`window.__initFail`). См. [loading.md](loading.md). |
| `<script type="importmap">` | `three` и `three/addons/` с jsDelivr (в `www/` подменяются на `vendor/`) |
| `<script type="module">` | вся игра (см. ниже) |
| `<script src="../school.js">` | школьный режим |

Модуль разбит заголовками-комментариями вида `// ================== Название ==================`.
Крупные блоки по порядку (ищи по названию):

- **Параметры мира** (`T`, `STEP`, `NB`, `ROAD_W`, `WORLD`) и **ВЕСЬ ЧИКАГО**: загрузка
  `chi/index.json` → `CHW`, рельеф `TERR` (`chi/hgt.png`, `terrAt`), прочие файлы `chi/*`.
- Живой город (`cityWarp`, `warpV`), мир за городом, материк «Карта мира», текстуры, сетка
  препятствий, генерация города, рендерер (`renderer`, журнал ошибок при потере WebGL), управление,
  3D-сцена.
- **Машины**: гараж `CARS`, кузова, сохранение (`save`, см. п. 5), `setCar`; трамплины, трюк-трасса,
  монеты, частицы; **Игра** (`update(dt)`, полёт, вода); машины на дорогах (`updateTraffic`).
- **Пешеходы** (NPC, `updatePeople`), полиция и розыск (`updatePolice`, `addWanted`),
  постобработка (`getComposer`, `renderFrame`), **Настройки** (`settings`, `applySettings`),
  **Пешком** (игрок вне машины: `walkUpdate`, `vstate`).
- Мир за городом 3D, аэропорт, стадион, острова, угон и военная техника, **комнаты** (`ROOM`,
  `enterRoom`, `roomKind`, `updateRooms`: квартира, офис, магазин, бар, чужой дом, магазины
  `sh_*`), прицел.
- Друзья, телефон, **мультиплеер** (`net`, `MQ_URLS`, `netUpdate`, лидерборд `lb`), банк Степана, чат,
  админ-абьюз, золотой жетон, профили и перенос данных, тюнинг, оружие.
- **Карта** (`drawMinimap`, `drawBigMap`, `bmView`, `tpTick`), камера (`updateCamera`), спидометр.
- **Миссии** (`MISSIONS`, `updateMissions`), города «Карты мира», квесты-цепочки, такси, фоторадары,
  работа (`updateJobs`), пустыня (`updateHabibi`).
- **ВЕСЬ ЧИКАГО: отрисовка квадратов** — `CHR` (подгрузка `chi/t/<i>_<j>.bin` вокруг игрока,
  загруженные — `CHT`).
- **Цикл**: дождь, небо, фонк-радио, United Center, тайники (`save.sec`, `save.sec2`),
  недвижимость (`PROPS`, `window.__realty`), `logErr`, счётчик кадров `PERF`, `loop`.

### Режимы мира

| Режим | Когда | Что |
|---|---|---|
| **CHIW** («весь Чикаго») | `netGet('chi/index.json')` вернул данные (`CHW` не `null`) | Настоящий Чикаго по OSM, квадратами вокруг игрока (`CHR`). Город растянут по горизонтали в `CHS = 1.4`. Деньги в долларах (`window.__usd = true`, `t()` меняет `€` на `$`). |
| старый мир | `chi/index.json` не загрузился (после повторов) | Сгенерированный город `WORLD` + мир за городом, острова, «Карта мира». На 2026-12-10 не запускается: падает на `CHW.lon0`, игра показывает ошибку загрузки (см. [loading.md](loading.md)). |

Параметр **`?flat`** в адресе: рельеф Чикаго не загружается (`TERR = null`, земля плоская).
Другие параметры: `?go=<ключ>` или `#go=<ключ>` — сразу перенестись в место из `goPlaces()`
(`window.__goHash`); `?abdemo` — демо сужающейся зоны админ-абьюза у себя.

## 4. Главный цикл

`requestAnimationFrame(loop)` → `loop(t)`:
- сразу заказывает следующий кадр; вызывает `loopBody(t)` внутри `try`: ошибка пишется `logErr`
  и **не останавливает игру**;
- при включённом счётчике кадров меряет время и зовёт `perfFrame`.

`loopBody(t)`:
1. `dt` = время кадра, не больше 0.033 с, × `window.__usjSlow` (замедление на уникальном трюке).
2. Если `dt > 0.018` — **2 подшага** `update(dt/2)`, иначе один (`update` — логика игрока).
3. **CHIW-блок**: `chwWaterFall` (машина упала в воду — вытащили на берег; пешком плывёшь), `airTick` (воздух), `CHR.frame()`, `tpTick`;
   вне гаража — `updateTraffic`, `drawTraffic`, `updatePeople`; вне меню/карты/гаража —
   `updatePolice`, `collideVehicles`, `updateJack`, `updateWeapons`, `updateRooms`,
   `updateStreetLife`, `updateBoard`, `__tankTick`, `__basesFrame`, `tickSoldiers`, `updateMissions`;
   туман и `camera.far` по высоте/погоде; `netUpdate`, `updateNav`, `drawMinimap`, `drawBigMap`;
   камера (`menuCamera` или `updateCamera`); `updateVisuals`, погода, небо, день/ночь, часы, `updateShops`.
4. **Старый мир** — свой набор: плюс `updateCopHeli`, `updateFriends`, `updateOuter`, `updateIsles`,
   `updateAirTraffic`, `updateTaxi`, `updateRadar`, `updateJobs`, `updateHabibi` и хуки `window.__*Frame`.
5. Двери домов `homeDoors` открываются, когда игрок рядом.
6. `renderFrame()`; затем HUD: монеты, джекпот, деньги, `drawSpeedo`.

`update(dt)` (подробно — `docs/cars.md`, п. 4): ничего не делает в гараже/меню/на карте; дальше
выбор режима: пешком `walkUpdate` → полёт `flyUpdate` → лодка/амфибия `boatUpdate` → мёртвая петля
`loopUpdate` → в воздухе `airUpdate` → езда по земле.

`renderFrame()`: один раз `tessellateCity` (режет длинные предметы, чтобы они изгибались с городом);
временно сдвигает камеру, точечные/прожекторные огни и солнце через `warpV`/`cityWarp`; отражения в
воде `__waterRefl`; рисует через `EffectComposer` со свечением (`UnrealBloomPass`) при
`gfx = high`, иначе `renderer.render`; возвращает всё на место.

### Картинка: цвета, небо, отражения (2026-12-22)
- **Цвета как в кино** — в начале скрипта (после импорта `RoundedBoxGeometry`) дописан кусок шейдера
  `tonemapping_pars_fragment` сразу после ACES: насыщенность ×1.13, лёгкая S-кривая контраста, тени
  чуть в синеву, светлое чуть в тёплое. Работает на всех уровнях графики и ничего не стоит по скорости
  (несколько операций на пиксель в уже существующем шейдере).
- **Облака** — `cloudTex()` рисует 3 вида кучевых облаков 512×256 (пухлый верх, плоское серое дно);
  спрайтов столько же (40). **Луна** — текстура `moonTex` (моря и кратеры). Звёзды над Чикаго ярче
  (`opacity .2` вместо `.08`).
- **Отражения на машинах** — `carRefl()` в `renderFrame()` перед основным рисованием: кубическая камера
  (`CubeCamera`, 128 точек на ПК, 64 на телефоне) у машины игрока (пешком — в 3 м перед ним) рисует
  **одну грань за кадр** (на телефоне — раз в 3 кадра; грань «вниз» — один раз), тени при этом не пересчитываются, саму машину
  игрока прячет. После 6 граней карта сглаживается (`needsPMREMUpdate`) и ставится как `envMap` краске
  и стёклам машины игрока, машинам потока (`tBodyMat`) и припаркованным (`CARREF_MATS`). В комнатах и
  при графике «низкая» — выключено, материалам возвращается обычная карта `scene.userData.env`.
  Подробно — `docs/cars.md` §14.

### Счётчик кадров `PERF` (Настройки → «Счётчик кадров»)

Окошко `#perfHud` слева, обновляется раз в 0,5 с (кадры дольше 4 с — игра свёрнута — не считаются).
Пока включён, `renderer.info.autoReset = false`, т.е. объекты/треугольники считаются за весь кадр
(с отражениями, тенями, миникартой).

| Строка | Что это |
|---|---|
| **к/с** | кадров в секунду (цвет: ≥50 зелёный, ≥30 жёлтый, иначе красный) |
| худший | к/с самого долгого кадра за период |
| кадр … мс | средний интервал между кадрами |
| игра | время `update()` (все подшаги) |
| город | остальной JS в `loopBody` (трафик, люди, Чикаго, карта, камера…) = весь JS − игра − рисование |
| рисование | время `renderFrame()` |
| ждём экран | интервал кадра − весь JS (ожидание видеокарты/vsync) |
| объектов | `renderer.info.render.calls` (вызовы отрисовки) |
| треуг. | `renderer.info.render.triangles` |
| квадратов | загруженные квадраты Чикаго `CHT.size` (в старом мире «—») |
| машин | `traffic.length` |
| `N.NNx` | `renderer.getPixelRatio()` |

Последние цифры — `window.__perf()`.

## 5. Сохранение

**Профили**: на устройстве может быть несколько игроков. Список — `mashinki_profiles`
(`[{nick, key}]`), текущий ключ — `mashinki_profile`. **`SAVE_KEY`** = `mashinki_save_v1` или
`mashinki_save_v1_<время>` для следующих игроков (`submitNick`, `switchTo` перезагружает страницу).

Объект `save` читается из `localStorage[SAVE_KEY]` поверх значений по умолчанию
`{ money: 0, owned: ['zhuk'], current: 'zhuk', friends: {...} }`. **`persist()`** пишет его целиком
(ничего не пишет, если `window.__saveLocked`). Время игры сохраняется каждые 30 с.

| Поле | Смысл |
|---|---|
| `money` | деньги |
| `owned`, `current` | купленные машины (id), выбранная |
| `allCars1` | флаг одноразового подарка: в `owned` добавлены все машины, кроме скрытых (`hidden`), но включая секретные (`secret`) |
| `paint`, `tune` | цвет и тюнинг по id машины (`save.tune[id]`, только внешний вид) |
| `weapons` | `{ owned: [], ammo: {id: n}, cur }` |
| `outfit` | одежда персонажа |
| `nick`, `nickSet` | ник; `nickSet` — ник настоящий (не «Гость NN»), игрок зарегистрирован |
| `roomCode` | код комнаты мультиплеера (тема MQTT `mashinki-game/v1/<код|city>`) |
| `friends` | `{ names: [2 имени], on }` — друзья-боты |
| `playSec` | секунд в игре (растёт раз в секунду, только когда игра идёт и окно видно) — для лидерборда |
| `lbId` | случайный id из 10 символов для записи в лидерборде |
| `lbSent` | сколько секунд сервер лидерборда уже подтвердил (остальное наиграно офлайн) |
| `coinsTotal` | монет за всю игру (каждые 150 — приз) |
| `wcoins` | собранные монеты в квадратах Чикаго: ключ → время сбора (появляются снова позже) |
| `missions` | `{ done: [id] }` — пройденные миссии |
| `lockpick` | есть отмычка (миссия «Отмычка»): можно входить в чужие дома и квартиры |
| `props` | купленная недвижимость (id из `PROPS`) |
| `homeSlot` | индекс своего дома `HOMES` |
| `sec` | тайники Чикаго: `{ open, seen, maps, items }` |
| `sec2` | «замысловатые» тайники (склад, гараж, лазеры): `{ open, seen, st }` |
| `auc` | аукционный дом: `{ day, done, cons, paddle }` (день, прошедшие торги, сданные находки, номерок) |
| `usj` | пройденные уникальные трюки (прыжки через фривей) |
| `stars` | собранные «звёзды» (индексы), +5000 за каждую |
| `radar` | рекорды скорости на фоторадарах (по индексу) |
| `jobs` | `{ n }` — число выполненных работ (уровень) |
| `taxiBest` | рекорд такси |
| `hbRides` | поездок с Хабиби в пустыне |
| `tickets` | билеты на стадион |
| `goldToken` | найден золотой пиратский жетон |
| `bankAsks` | `{ day, n }` — просьбы денег у банка за день |
| `bankOk`, `realStepan` | признак админа «Степан» (в код сохранения и перенос **не** попадают) |
| `chatMute` | до какого времени (мс) отключён чат |
| `camHintSeen` | подсказка про камеру уже показана |

**Код сохранения** (Меню → Профиль): `profExport` — строка `MK1:` + base64(JSON `save` без
`bankOk`/`realStepan`); `profImport` — проверка (`owned` — массив, `money` — число), повторное
нажатие для подтверждения, запись в `SAVE_KEY` и перезагрузка.

**Перенос на другое устройство** (панель `mXfer`, кнопка «Перенести информацию»): через те же MQTT-
серверы, что и мультиплеер. Сохранение (без `nick`, `nickSet`, `bankOk`, `realStepan`) публикуется
с retain в тему `mashinki-xfer/v1/<xfKey(ник)>` (ник хешируется). Устройство, где есть профиль с
этим ником, показывает `mXferIn` («Принять/Отказаться»), отвечает в `…/a` и стирает сообщение;
принятые id — `mashinki_xfer_done`, id устройства — `mashinki_device`. Срок — 14 дней.

**Другие ключи `localStorage`**: `mashinki_lang` (язык), `mashinki_settings_v1` (настройки),
`mashinki_resume` (где был игрок — продолжить после перезагрузки, до 30 мин, только CHIW),
`mashinki_errlog` (последние 30 ошибок), `mashinki_music`, `mashinki_track`, `mashinki_stadium_hint`,
`mashinki_bank_asklog`, ключи админ-абьюза (`AB_AUTO_KEY`, `AB_SCHED_KEY`, `PV_KEY`).

### Настройки `settings` (`SET_KEY = 'mashinki_settings_v1'`, панель `mSet`)

По умолчанию: `gfx` — `high` (на сенсорных `mid`), `traffic` — `many` (`mid`), `cam: 'mid'`,
`shake: 'soft'`, `fps: 'off'`. Клик по кнопке `.seg` → запись в `localStorage` → `applySettings()`.

| Ключ | Значения | Что меняет |
|---|---|---|
| `gfx` | `low` / `mid` / `high` | pixelRatio 1 / ≤1.5 / ≤2; тени солнца выключены на `low`; карта теней 4096 (телефон 2048) на `high`, иначе 1024; на `high` — свечение (`EffectComposer`) и отражения в воде (только не на сенсорных) |
| `traffic` | `few` / `mid` / `many` | число машин `setTrafficCount`: CHIW 60/110/170, старый мир 90/170/280 (не больше `TCAP = 320`) |
| `cam` | `near` / `mid` / `far` | `CAM_K` 0.8 / 1 / 1.3 — дистанция камеры |
| `shake` | `off` / `soft` / `strong` | `shakeK` 0 / 0.35 / 1 — тряска экрана |
| `fps` | `off` / `on` | счётчик кадров (`__perfShow`) |

## 6. Языки

- Языки в `I18N`: `ru`, `en`, `uk`, `de`, `fr`, `es`, `zh` (у каждого `label`, `locale`,
  `appName`, `title` и строки).
- `LANG`: из `mashinki_lang`, иначе первые 2 буквы `navigator.language`, иначе `ru`.
- `t(key, params)`: строка `I18N[LANG][key]` → иначе `I18N.ru[key]` → иначе сам ключ. `{имя}`
  заменяется из `params`. В Чикаго (`window.__usd`) `€` → `$`, 💶 → 💵.
- `applyLang()`: `document.title`, все `[data-i18n]` (innerHTML) и `[data-i18n-ph]` (placeholder),
  кнопки меню/гаража, затем все функции из `langHooks`. `setLang(l)` сохраняет язык и вызывает
  `applyLang`.
- **Как добавить строку**: рядом с кодом, который её использует, по общему образцу —
  ```js
  Object.entries({ ru: { myKey: 'Текст' }, en: { myKey: 'Text' }, /* uk, de, fr, es, zh */ })
    .forEach(([l, o]) => Object.assign(I18N[l], o));
  ```
  (есть и вариант с массивами: `[I18N[k].a, I18N[k].b] = v`). В HTML — атрибут `data-i18n="myKey"`;
  если текст строится в JS — перерисовка через `langHooks.push(fn)`. Нет перевода — покажется русский.

## 7. Как проверять изменения

- Правила из `CLAUDE.md` (копия-указатель для других агентов — `AGENTS.md`): перед любой работой
  прочитать `docs/README.md` и документы нужных частей игры; коммитить и пушить **прямо в `main`** (`git push origin main`), без веток и
  PR. Push сам публикует сайт и обновление приложения, поэтому **перед push обязательно
  `npm run build`** — он падает, если в HTML/JS появилась внешняя ссылка на CDN.
- Ошибки в кадре не роняют игру, но пишутся: `window.__errLog()` — последние 30 (с потерями WebGL).
- Быстрые проверки: `?flat` (без рельефа), `?go=<ключ>` (сразу на место).

**Отладочные хуки `window.__*`** (вызывать из консоли браузера):

| Хук | Что делает |
|---|---|
| `__perf()` / `__perfShow(on)` | цифры счётчика кадров / показать-скрыть его |
| `__errLog()` | журнал ошибок из `mashinki_errlog` |
| `__roomEnterTest(kind)` | войти в комнату вида `flat`, `office`, `store`, `bar`, `house`… вернуть текущий вид; `__roomIn()` — где сейчас |
| `__sec2`, `__secDbg`, `__SEC` | внутренности тайников (`SV2`/`SV`, войти/выйти, коды) |
| `__lbState()` | `{ play, sent, online }` — время игры, подтверждено сервером, есть ли связь |
| `__mapKey(a)` | управление списком на большой карте (`up`/`down`/`left`/`right`/`exit`) |
| `__realty` | недвижимость: `PROPS`, `openRealty`, `enterProp`, лифты и др. |
| `__missionList()`, `__startMission`, `__missionGo(id)` | миссии: список, запуск, маршрут на карте |
| `__setRain(on)` | включить/выключить дождь |
| `__boost()` | ракетный ускоритель |
| `__jackDbg` | угон: ближайшее, что можно угнать, `steal`, трафик, люди |
| `__goHash(force)`, `__goHome()` | перенестись по `go=` / домой |
| `__terrAt(x,y)`, `__chiArea(x,y)`, `__districtAt(x,y)` | высота рельефа, район Чикаго, тип района |
| `__wcoinList()`, `__tricks` | несобранные монеты Чикаго, счётчик трюков |
| `__persist()`, `__saveLocked` | сохранить сейчас / запретить запись |
| `__started`, `__gameReady`, `__gameLoaded`, `__loadSlow`, `__loadFailed`, `__usd` | флаги состояния |
| `__initFail(e)`, `__pre`, `__thumbsIdle()` | загрузка: ошибка запуска, заранее начатые загрузки, картинки гаража (см. [loading.md](loading.md)) |

Полный список хуков — поиск `window.__` в `cars/index.html` (их больше 150).

## Не выяснено

- Используется ли где-то `cars/index_2d.html` (ссылок нет).
- Точный формат файлов `chi/*.bin` и полей `chi/index.json` (кроме `nx`, `ny`, `k`, `ts`, `lon0`,
  `lat0`, `kx`, `ky`, `mv`, видных в скриптах).
- Состав `goPlaces()` полностью (видны `airport`, `terminal`, `apron`, `stands`, `fiji`, `stadium`,
  `giant`, `cargo`…).

---

## Журнал изменений

- **2026-12-10** — создан документ.
- **2026-12-10** — загрузка: `__pre`, `netGet`, сообщения о медленной загрузке и ошибке, ссылки на [loading.md](loading.md).
- **2026-12-17** — правило: любой агент перед работой читает `docs/README.md` и нужные документы (`CLAUDE.md`, новый `AGENTS.md`).
- **2026-12-17** — в `docs/README.md` таблица «Какой документ читать»: агент читает только документ своей задачи.
- **2026-12-18** — сборка сжимает код внутри `<script>` (esbuild, `minifyScripts`).
- **2026-12-22** — цвета как в кино (дописка к ACES), новые облака, луна с кратерами, звёзды ярче, живые отражения на машинах (`carRefl`).
