// Страница игры «Лимассол» (www/limassol/index.html) получается из cars/index.html при сборке:
// движок один, поэтому все улучшения машин и персонажа попадают в обе игры сами.
// Город выбирает сам движок: относительный путь chi/… здесь ведёт в limassol/chi/, а в его index.json — city: 'limassol' (const LIM).
// Здесь меняются только адреса общих файлов (модели лежат в cars/), заголовки, ключи сохранений и сетевые комнаты.
export function limassolPage(html) {
  const rep = (a, b, n) => {
    const c = html.split(a).length - 1;
    if (n === undefined ? !c : c !== n) throw new Error(`Лимассол: ожидалось ${n ?? '≥1'} × «${a}», найдено ${c}`);
    html = html.split(a).join(b);
  };
  // общие файлы — из папки cars/
  for (const f of ['remy.glb', 'michelle.glb', 'soldier.glb', 'folk/p', 'folk/tex/', 'swim.json']) rep(`'${f}`, `'../cars/${f}`);
  rep('href="icon-180.png"', 'href="../cars/icon-180.png"');
  rep('content="og-image.png"', 'content="../img/limassol.jpg"');
  rep('"image": "og-image.png"', '"image": "../img/limassol.jpg"', 1);
  // название
  html = html.replace(/<title>[^<]*<\/title>/, '<title>Лимассол — Grand Heritage Auto</title>')
    .replace(/(<meta (?:property="og:title"|name="twitter:title") content=")[^"]*/g, '$1Лимассол — 3D-игра про машины в браузере')
    .replace(/(<meta (?:name="description"|property="og:description"|name="twitter:description") content=")[^"]*/g, '$1Настоящий Лимассол в 3D: набережная Молос, Марина, порт и весь город с настоящими улицами. Бесплатно, без скачивания.');
  // сохранения, гараж и рекорды — отдельные от Чикаго (язык, кэш моделей и галерея снимков — общие)
  html = html.replace(/(['"`])mashinki_(?!lang\b|cache\b|gallery\b)/g, '$1lim_mashinki_');
  rep("'lim_mashinki_resume'", "'lim_mashinki_resume2'", 1);   // карта расширена на запад и север — координаты сдвинулись, старое место выхода не годится
  // сетевая игра и перенос данных — свои комнаты: иначе друзья из Чикаго ездили бы по морю Лимассола
  html = html.replace(/(['"`])mashinki-(game|xfer)/g, '$1mashinki-lim-$2');
  rep("'chi/radio/' + key", "'../cars/chi/radio/' + key", 1);   // фразы полиции общие (названий улиц Лимассола среди них нет)
  return html;
}
