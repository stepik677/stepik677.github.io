#!/usr/bin/env python3
"""Лимассол, шаг 2: из слоёв RAW (fetch.py) собрать мир игры в том же формате, что cars/chi.
   python3 scripts/limassol/build.py <RAW> limassol/chi      (нужны numpy, pillow, shapely)
Формат файлов — docs/chicago.md, особенности Лимассола — docs/limassol.md."""
import collections, gzip, json, math, os, pickle, random, struct, sys
import numpy as np, shapely
from PIL import Image, ImageDraw, ImageFilter
from shapely import wkb, STRtree
from shapely.geometry import box, LineString, Point, Polygon
from shapely.ops import substring, unary_union, voronoi_diagram
RAW, OUT = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.dirname(__file__)); from names import EL, BEACH, HEIGHT, NOWHERE, EXTRA, SHOPS, JOBS, HOMES
TS, NX, NY = 500.0, 61, 48
KY = 110940.0; KX = 111320.0 * math.cos(math.radians(34.69)); LON0, LAT0 = 32.94 - 18 * TS / KX, 34.745 + 4 * TS / KY   # карта расширена на запад на 18 и на север на 4 целых квадрата
W, H = NX * TS, NY * TS
rnd = random.Random(677)
def load(n):
    out = pickle.load(open(f'{RAW}/{n}.pkl', 'rb')); g = shapely.from_wkb([x.pop('geometry') for x in out])
    g = shapely.transform(g, lambda a: np.column_stack(((a[:, 0] - LON0) * KX, (LAT0 - a[:, 1]) * KY)))
    for x, q in zip(out, g): x['g'] = q
    return out
def name(x, ru=False):                                   # английское имя, если есть: греческие буквы игроку не прочесть
    n = x.get('names')
    if not n: return ''
    c = dict(n.get('common') or [])
    return translit((ru and c.get('ru')) or c.get('en') or n.get('primary') or '')
GR = {'α':'a','β':'v','γ':'g','δ':'d','ε':'e','ζ':'z','η':'i','θ':'th','ι':'i','κ':'k','λ':'l','μ':'m','ν':'n','ξ':'x','ο':'o','π':'p','ρ':'r','σ':'s','ς':'s','τ':'t','υ':'y','φ':'f','χ':'ch','ψ':'ps','ω':'o',
      'ά':'a','έ':'e','ή':'i','ί':'i','ό':'o','ύ':'y','ώ':'o','ϊ':'i','ϋ':'y','ΐ':'i','ΰ':'y'}
def translit(s):                                         # ELOT 743 (упрощённо)
    if not any(ch.lower() in GR for ch in s): return s
    for a, b in (('ου', 'ou'), ('Ου', 'Ou'), ('ού', 'ou'), ('Ού', 'Ou'), ('ευ', 'ef'), ('αυ', 'af'), ('γγ', 'ng'), ('Μπ', 'B'), ('μπ', 'mp'), ('ΟΥ', 'OU')): s = s.replace(a, b)
    return ''.join((GR[c.lower()].capitalize() if c != c.lower() else GR[c]) if c.lower() in GR else c for c in s)
def real(x):                                             # имя как на настоящей табличке: [первая строка, вторая строка] — греческая и английская, если обе есть
    n = x.get('names') or {}; c = dict(n.get('common') or []); a = n.get('primary') or ''; a = ' '.join(a.split())
    g = EL.get(a) or (c.get('el') or a); e = c.get('en') or (a if a != g else ''); e = ' '.join((e or '').split()); g = ' '.join(g.split())
    return [g, e if e.lower() != g.lower() else '']
def polys(g):
    if g.is_empty: return []
    if g.geom_type == 'Polygon': return [g]
    return [p for q in getattr(g, 'geoms', []) for p in polys(q)]
def lines(g):
    if g.is_empty: return []
    if g.geom_type == 'LineString': return [g]
    return [p for q in getattr(g, 'geoms', []) for p in lines(q)]
def tags(x): return dict(x.get('source_tags') or [])
WORLD = box(0, 0, W, H)
def clean(g): return g if g.is_valid else g.buffer(0)

# ---------- море, пирсы, молы ----------
water, land, use, infra = load('water'), load('land'), load('land_use'), load('infra')
sea = unary_union([clean(x['g']).intersection(WORLD.buffer(600)) for x in water if x['class'] in ('ocean',)])
pier = []
for x in infra:
    if x['class'] in ('pier', 'breakwater'):
        g = x['g']; pier.append(clean(g) if g.geom_type in ('Polygon', 'MultiPolygon') else g.buffer(2.2 if x['class'] == 'pier' else 5))
pier = unary_union(pier).intersection(sea); SEA = sea.difference(pier); shapely.prepare(SEA)
print('море км²', round(SEA.intersection(WORLD).area / 1e6, 1), 'пирсы га', round(pier.area / 1e4, 1), flush=True)

# ---------- площади ----------
AK = {'park': 2, 'village_green': 2, 'garden': 2, 'grass': 2, 'recreation_ground': 2, 'playground': 2, 'zoo': 2, 'nature_reserve': 3, 'fairway': 13, 'green': 13, 'tee': 13, 'driving_range': 13, 'bunker': 4,
      'cemetery': 12, 'orchard': 20, 'vineyard': 18, 'farmland': 18, 'meadow': 20, 'rough': 20, 'greenfield': 20,   # 12 в движке — кладбище с надгробиями, поля туда не относить
      'industrial': 6, 'landfill': 6, 'quarry': 6, 'farmyard': 6, 'brownfield': 6,
      'retail': 8, 'commercial': 8, 'pedestrian': 9, 'plaza': 9, 'marina': 9,
      'wood': 3, 'forest': 3, 'scrub': 20, 'heath': 20, 'grassland': 20, 'shrubbery': 2, 'beach': 4, 'sand': 4}
areas = []                                               # (вид, полигон)
for x in use + land:
    k = AK.get(x['class'])
    if k and x['g'].geom_type in ('Polygon', 'MultiPolygon'):
        for p in polys(clean(x['g']).intersection(WORLD).difference(SEA)): areas.append((k, p, x['class']))
for x in infra:
    if x['class'] == 'parking' and x['g'].geom_type != 'Point':
        for p in polys(clean(x['g']).intersection(WORLD).difference(SEA)): areas.append((5, p, 'parking'))
for x in infra:                                          # солнечные электростанции (OSM: plant:source = solar)
    if x['class'] == 'plant' and 'solar' in str(x.get('source_tags')) and x['g'].geom_type in ('Polygon', 'MultiPolygon'):
        for p in polys(clean(x['g']).intersection(WORLD).difference(SEA)): areas.append((19, p, 'solar'))
for x in use:                                            # скейт-парк — бетонная площадка
    if x['class'] == 'pitch' and 'skateboard' in tags(x).get('sport', '') and x['g'].geom_type == 'Polygon' and WORLD.contains(x['g']) and x['g'].area < 9000: areas.append((9, clean(x['g']), 'skate'))
for p in polys(pier.intersection(WORLD)): areas.append((9, p, 'pier'))
for x in infra:
    if x['class'] in ('apron', 'helipad') and x['g'].geom_type in ('Polygon', 'MultiPolygon'):
        for p in polys(clean(x['g']).intersection(WORLD)): areas.append((9, p, 'apron'))
for x in water:
    if x['class'] in ('lake', 'pond', 'reservoir', 'lagoon', 'water', 'basin') and x['g'].geom_type in ('Polygon', 'MultiPolygon'):
        for p in polys(clean(x['g']).intersection(WORLD).difference(SEA)): areas.append((1, p, 'water'))

# ---------- дороги ----------
CLS = {'motorway': (1, 8.5), 'trunk': (2, 8.5), 'primary': (3, 7.5), 'secondary': (4, 7.5), 'tertiary': (5, 7), 'unclassified': (7, 6.5), 'residential': (7, 6), 'living_street': (7, 5.5), 'service': (8, 4.5), 'unknown': (8, 4),
       'pedestrian': (9, 5), 'footway': (10, 1.8), 'cycleway': (11, 2), 'path': (12, 1.5), 'steps': (12, 2), 'bridleway': (12, 1.5), 'track': (13, 3)}
def half(k, w):                                          # половина ширины проезжей части в метрах, как её рисует игра (chwWiden)
    return (w * 1.15 if k <= 6 else max(w, 6) * 1.1 if k == 7 else w * 1.1 if k == 8 else w) / 2
def rng(rules, val):                                     # участки [a, b] отрезка, где действует правило
    return [tuple(r['between']) if r.get('between') else (0.0, 1.0) for r in rules or [] if val(r)]
roads, nodes, edges = [], {}, []                         # roads: (k, w, fl, lay, имя, линия)
segs = load('seg')
for x in segs:
    if x['subtype'] != 'road' or x['class'] not in CLS: continue
    if rng(x['road_flags'], lambda r: 'is_abandoned' in r['values'] or 'is_under_construction' in r['values']): continue
    k, w = CLS[x['class']]; link = bool(rng(x['road_flags'], lambda r: 'is_link' in r['values'])) or x['subclass'] == 'link'
    if link and k <= 5: k, w = 6, 5
    if x['subclass'] == 'crosswalk': k, w = 14, 3
    if x['subclass'] == 'driveway': w = 3.2
    g = x['g']; back = fwd = False
    for r in x['access_restrictions'] or []:
        q = r['when'] or {}
        if r['access_type'] == 'denied' and not r.get('between') and not q.get('mode') and not q.get('using') and not q.get('recognized'):
            back |= q.get('heading') == 'backward'; fwd |= q.get('heading') == 'forward'
    one = back != fwd; con = [(c['at'], c['connector_id']) for c in x['connectors'] or []]
    if fwd and not back: g = g.reverse(); con = [(1 - a, c) for a, c in con]
    if k in (3, 4, 5) and not one: w += 2                # двусторонняя: место для встречных
    con.sort(); nm = name(x) if k <= 9 else ''
    br, tn = rng(x['road_flags'], lambda r: 'is_bridge' in r['values']), rng(x['road_flags'], lambda r: 'is_tunnel' in r['values'])
    lv = [(r['between'] or (0, 1), r['value']) for r in x['level_rules'] or []]
    if fwd and not back: br, tn, lv = [(1 - b, 1 - a) for a, b in br], [(1 - b, 1 - a) for a, b in tn], [((1 - q[1], 1 - q[0]), v) for q, v in lv]
    cut = sorted({0.0, 1.0, *(v for r in br + tn for v in r)})
    for a, b in zip(cut, cut[1:]):
        if b - a < 1e-6: continue
        m = (a + b) / 2; inn = lambda L: any(p <= m <= q for p, q in L)
        fl = (1 if inn(br) else 0) | (2 if inn(tn) else 0) | (4 if one else 0); lay = next((v for q, v in lv if q[0] <= m <= q[1]), 0)
        p = substring(g, a, b, normalized=True) if (a, b) != (0.0, 1.0) else g
        if p.geom_type == 'LineString' and p.length > .5: roads.append((k, w, fl, lay, nm, p))
    if k <= 8:                                           # граф навигатора: узлы — общие точки отрезков
        for (a, ca), (b, cb) in zip(con, con[1:]):
            if b - a < 1e-7: continue
            p = substring(g, a, b, normalized=True)
            if p.geom_type != 'LineString' or p.length < .3 or not WORLD.contains(p): continue
            for c, xy in ((ca, p.coords[0]), (cb, p.coords[-1])): nodes.setdefault(c, (len(nodes), xy[0], xy[1]))
            edges.append((nodes[ca][0], nodes[cb][0], p, one))
print('дороги', len(roads), 'граф', len(nodes), len(edges), flush=True)

# ---------- здания ----------
CREAM = [(236, 230, 216), (228, 220, 202), (240, 238, 232), (222, 208, 184), (232, 214, 190), (214, 204, 190), (226, 196, 164), (245, 243, 238), (206, 192, 170), (218, 184, 150)]
STONE = [(214, 194, 150), (204, 184, 142), (222, 204, 164)]; GREY = [(176, 178, 178), (196, 196, 192), (160, 164, 168), (206, 200, 188)]; GLASS = [(96, 132, 150), (90, 115, 140), (170, 190, 200)]
rb = [r for r in roads if r[0] <= 9 and not r[2] & 3]; rbuf = [r[5].buffer(half(r[0], r[1]) + .7, quad_segs=3) for r in rb]; rtree = STRtree(rbuf)
BK = {'office': 4, 'retail': 4, 'commercial': 4, 'hotel': 4, 'supermarket': 4, 'industrial': 5, 'warehouse': 5, 'greenhouse': 5, 'roof': 8, 'carport': 8, 'garage': 3, 'shed': 3, 'hut': 3, 'service': 3, 'parking': 4, 'hangar': 5}
BS = {'commercial': 4, 'industrial': 5, 'religious': 7, 'education': 7, 'civic': 7, 'medical': 7, 'entertainment': 7, 'outbuilding': 3, 'transportation': 4}
LLP = lambda la, lo: ((lo - LON0) * KX, (LAT0 - la) * KY)
OLDT = Polygon([LLP(*p) for p in ((34.6702, 33.0395), (34.6722, 33.0372), (34.6765, 33.0398), (34.6795, 33.0432), (34.6788, 33.0478), (34.6755, 33.0482), (34.6712, 33.0438))])   # старый город
SAND = [(222, 196, 146), (214, 188, 140), (230, 208, 164), (205, 178, 132), (240, 232, 214), (236, 222, 192), (246, 242, 232)]
blds, st = [], collections.Counter()
coastd = shapely.simplify(SEA, 15)
hts = [(Point((lo - LON0) * KX, (LAT0 - la) * KY), rr, hh) for la, lo, rr, hh, _ in HEIGHT]
parts = [x for x in load('parts') if (x['height'] or x['num_floors']) and x['g'].geom_type in ('Polygon', 'MultiPolygon')]; ptr = STRtree([x['g'] for x in parts])
raw = load('buildings'); extra = []
for x in raw:                                            # дом из частей разной высоты: сам контур — по самой низкой части, части — сверху
    if x['g'].geom_type not in ('Polygon', 'MultiPolygon'): continue
    L = [parts[i] for i in ptr.query(clean(x['g']), 'intersects') if clean(parts[i]['g']).intersection(clean(x['g'])).area > .7 * parts[i]['g'].area and not parts[i].get('used')]
    if not L: continue
    hh = [p['height'] or p['num_floors'] * 3.2 + 1 for p in L]
    if sum(p['g'].area for p in L) < .3 * x['g'].area and max(hh) <= (x['height'] or 0): continue
    if sum(p['g'].area for p in L) > .8 * x['g'].area or not x['height']: x['height'] = min(hh) if not x['height'] and not x['num_floors'] else min(min(hh), x['height'] or x['num_floors'] * 3.2 + 1)
    for p, q in zip(L, hh): p['used'] = 1; extra.append({**x, 'g': p['g'], 'height': q, 'min_height': p['min_height'], 'num_floors': p['num_floors'], 'names': None}); st['части домов'] += 1
_lu = load('land_use'); edu = [clean(x['g']) for x in _lu if x['class'] in ('school', 'kindergarten', 'university', 'college') and x['g'].geom_type in ('Polygon', 'MultiPolygon')]; edt = STRtree(edu)
ind = [clean(x['g']) for x in _lu if x['class'] == 'industrial' and x['g'].geom_type in ('Polygon', 'MultiPolygon')]; idt = STRtree(ind)
_ll = lambda la0, lo0, la1, lo1: box((lo0 - LON0) * KX, (LAT0 - la1) * KY, (lo1 - LON0) * KX, (LAT0 - la0) * KY)
lowt = STRtree([clean(x['g']) for x in _lu if x['class'] in ('zoo', 'water_park', 'park', 'garden', 'playground') and x['g'].geom_type in ('Polygon', 'MultiPolygon')] + [_ll(34.6622, 32.8800, 34.6692, 32.8908), _ll(34.6712, 32.8605, 34.6748, 32.8662), _ll(34.6700, 32.8745, 34.6712, 32.8780), _ll(34.7105, 33.1405, 34.7135, 33.1470)])   # раскопки Куриона, святилище Аполлона, стадион, Аматус: навесы, а не многоэтажки
def kind(x, g):                                          # вид дома для движка: 20 — церковь, 24 — мечеть, 21 — школа, 22 — торговый зал; остальное — как в Чикаго
    A, c, s = g.area, x['class'], x['subtype']; nm = str((x['names'] or {}).get('primary') or '').lower(); q = g.representative_point()
    if s == 'religious' or c in ('church', 'chapel', 'cathedral', 'mosque'): return 24 if c == 'mosque' or 'mosque' in nm or 'τζαμ' in nm else 20
    if s == 'education' or c in ('school', 'kindergarten', 'university', 'college'): return 21
    if (c in ('retail', 'supermarket') and A > 900) or 'mall' in nm: return 22
    k = BK.get(c) or BS.get(s) or 2
    if k == 2 and A > 90 and len(edt.query(q, 'intersects')): return 21
    if k == 2 and A > 150 and len(idt.query(q, 'intersects')): return 5
    return k
for x in raw + extra:
    g = clean(x['g']); ps = polys(g)
    if not ps: continue
    g = max(ps, key=lambda p: p.area)
    if g.area < 9 or not WORLD.contains(g.centroid): continue
    A = g.area; k = kind(x, g); st[f'вид {k}'] += 1
    if k == 2 and A < 38: k = 3
    r = random.Random(int(g.centroid.x * 10) * 7919 + int(g.centroid.y * 10))
    if x['height']: h = x['height']; st['высота из данных'] += 1
    elif x['num_floors']: h = x['num_floors'] * 3.2 + 1; st['по этажам'] += 1
    else:                                                # высоты нет: по площади и назначению
        st['высота по правилу'] += 1; near = coastd.distance(g.centroid) < 900
        if k == 3: h = 3
        elif k == 8: h = 4.5
        elif x['class'] == 'hangar': h = 13 if A > 1500 else 9
        elif k == 5: h = r.choice((6, 7, 8))
        elif x['class'] == 'apartments': h = 3.2 * r.choice((3, 4, 4, 5)) + 1
        elif x['class'] == 'hotel': h = 3.2 * r.choice((5, 6, 7)) + 1
        elif k == 7: h = r.choice((7, 8, 10))
        elif k in (20, 24): h = 4.4 if A < 90 else 6.4 if A < 260 else 8.4
        elif k == 21: h = 4.4 if A < 160 else 7.8
        elif k == 22: h = 8 if A < 5000 else 11
        elif k == 4: h = r.choice((5, 8, 11))
        elif x['class'] in ('house', 'detached', 'semidetached_house', 'terrace') or A < 230: h = r.choice((4, 7, 7, 7.5))
        elif A < 650: h = 3.2 * r.choice((3, 4, 5) if near else (2, 3, 4)) + 1
        else: h = r.choice((7, 8, 10))
    for q, rr, hh in hts:
        if q.distance(g.centroid) < rr and h > 40: h = hh; st['высота из списка небоскрёбов'] += 1
    if not x['height'] and not x['num_floors'] and k not in (20, 24) and len(lowt.query(g.centroid, 'intersects')): h = min(h, 4); st['низкие: парк, зоопарк, раскопки'] += 1
    if not x['height'] and not x['num_floors'] and k in (1, 2, 4) and OLDT.contains(g.centroid): h = min(h, r.choice((4.4, 4.4, 7.4, 7.4, 7.4, 10.6) if A < 420 else (7.4, 10.6, 10.6)))   # старый город: 1–3 этажа (панорамы Google)
    mh = x['min_height'] or 0
    if k == 8 and not mh: mh = max(0, h - .6)
    if h >= 45: k = 11
    if k != 8:                                           # дом, который залез на проезжую часть (улицы в игре шире), подрезаем
        q = [rbuf[i] for i in rtree.query(g, 'intersects')]
        if q:
            d = polys(g.difference(unary_union(q)))
            d = max(d, key=lambda p: p.area) if d else None
            if d is None or d.area < max(12, A * .4): st['убрано с дороги'] += 1; continue
            d = d.simplify(.4); g = d if d.geom_type == 'Polygon' and d.is_valid else g; st['подрезано'] += 1
    pt = g.representative_point()
    if SEA.contains(pt): st['в море'] += 1; continue
    c = r.choice(GLASS if k == 11 else STONE if k in (7, 20, 24) else GREY if k in (3, 5, 8, 22) else CREAM)
    if k != 11 and h <= 13 and OLDT.contains(pt): c = r.choice(SAND)   # старый город — песчаник и белёная штукатурка (панорамы Google: Агора, Сариполу, замок)
    ex = shapely.remove_repeated_points(g.exterior.simplify(.25), .15)
    blds.append((min(h, 400), mh, k, c, list(ex.coords)[:-1], g))
print('здания', len(blds), dict(st), flush=True)
btree = STRtree([b[5] for b in blds])
yard = unary_union([b[5].simplify(1.5).buffer(14, quad_segs=1) for b in blds if b[5].area > 35]).buffer(-7, quad_segs=1)   # дворы — замощены: на панорамах Google между домами плитка, бетон и сухая земля, газонов нет
for p in polys(yard.difference(SEA).simplify(2)):
    if p.area > 250: areas.append((8, p, 'yard'))

# ---------- деревья, фонари, светофоры ----------
pts = []                                                 # (вид, подвид, x, y); дерево: 0 — лиственное, 1 — пальма, 2 — сосна/кипарис, 3 — олива/цитрус
allrd = STRtree([r[5].buffer(half(r[0], r[1]) + .6, quad_segs=2) for r in roads if r[0] <= 9])
def free(x, y, m=1.2):
    p = Point(x, y)
    return WORLD.contains(p) and not len(btree.query(p.buffer(m), 'intersects')) and not len(allrd.query(p, 'intersects')) and not SEA.contains(p)
def tree(x, y, s, m=1.2):
    if free(x, y, m): pts.append((1, s, x, y))
for x in land:
    if x['class'] == 'tree' and x['g'].geom_type == 'Point':
        t = tags(x); tree(x['g'].x, x['g'].y, 1 if 'alm' in json.dumps(t) else 0, .3)
    if x['class'] == 'tree_row':
        for l in lines(x['g']):
            for d in np.arange(0, l.length, 9): q = l.interpolate(d); tree(q.x, q.y, 1 if 'alm' in json.dumps(tags(x)) or coastd.distance(q) < 250 else 0, .3)
dual = [r for r in roads if 2 <= r[0] <= 5 and r[2] & 4 and not r[2] & 3]; du = unary_union([r[5].buffer(half(r[0], r[1]) + .25, quad_segs=2) for r in dual])   # разделительные полосы проспектов: просвет между двумя проезжими частями
oth = unary_union([r[5].buffer(half(r[0], r[1]) + 1) for r in roads if r[0] <= 9 and not (2 <= r[0] <= 5 and r[2] & 4)])
med = du.buffer(5, quad_segs=2).buffer(-5, quad_segs=2).difference(du).difference(oth).buffer(-.45).buffer(.45).simplify(.3); medt = []
for p in polys(med):
    if p.area > 45 and p.length > 40 and 4 * p.area / p.length < 18: areas.append((17, p, 'median')); medt.append(p)
print('разделительные полосы', len(medt), 'м²', round(sum(p.area for p in medt)), flush=True)
prom = unary_union([r[5].buffer(42) for r in roads if any(q in r[4] for q in ('28 Oktovriou', 'Araouzou', 'Chatzipavlou')) and r[0] <= 5])   # набережная: газон с соснами между дорогой и пляжем (панорамы Google у Энаэриоса)
road_u = unary_union([r[5].buffer(half(r[0], r[1]) + 3) for r in roads if r[0] <= 9 and r[5].distance(prom) < 1])
sandu = unary_union([a[1] for a in areas if a[0] in (4, 9, 5) and a[1].distance(prom) < 1]); bprom = unary_union([blds[n][5].buffer(4) for n in btree.query(prom, 'intersects')])
near = SEA.simplify(8).buffer(75); lawn = prom.intersection(near).difference(unary_union([road_u, sandu, bprom, SEA.buffer(5)])).buffer(-2.5).buffer(2.5).simplify(.8); la_ = 0
for p in polys(lawn):
    if p.area > 260: areas.append((13, p, 'prom')); la_ += p.area
print('газон набережной, м²', round(la_), flush=True)
for k, p, cl in areas:                                   # парки, рощи, сады — деревья по площади
    dens, s = {'prom': (210, 2), 'park': (260, None), 'garden': (200, None), 'village_green': (260, None), 'cemetery': (260, 2), 'wood': (170, 2), 'forest': (170, 2), 'orchard': (150, 3), 'vineyard': (900, 3), 'scrub': (900, 3), 'fairway': (2500, 1), 'rough': (900, 2)}.get(cl, (0, 0))
    if not dens: continue
    n = min(1500, int(p.area / dens)); x0, y0, x1, y1 = p.bounds; shapely.prepare(p); got = t = 0
    if n:
        xy = np.array([(rnd.uniform(x0, x1), rnd.uniform(y0, y1)) for _ in range(min(60000, int(n * (x1 - x0) * (y1 - y0) / max(p.area, 1)) + 4))]); ok = xy[shapely.contains_xy(p, xy[:, 0], xy[:, 1])][:n]
        for X, Y in ok: tree(X, Y, s if s is not None else rnd.choice((0, 0, 1, 2)))
for p in medt:                                           # кусты и деревца на разделительной полосе
    if 2 * p.area / p.length < 1.7: continue
    ring = p.exterior
    for d in np.arange(9, ring.length / 2, 24): z = ring.interpolate(d); o = p.buffer(-.8); z = o.exterior.interpolate(o.exterior.project(z)) if o.geom_type == 'Polygon' and not o.is_empty else z; pts.append((1, 3 if rnd.random() < .7 else 1, z.x, z.y))
for k, w, fl, lay, nm, l in roads:                       # деревья и фонари вдоль улиц
    if fl & 3 or k > 7 or l.length < 25: continue
    hw = half(k, w); step = 38 if k == 7 else 30
    for d in np.arange(rnd.uniform(6, step), l.length - 4, step):
        a, b = l.interpolate(d - .5), l.interpolate(d + .5); L = math.hypot(b.x - a.x, b.y - a.y) or 1; nx, ny = -(b.y - a.y) / L, (b.x - a.x) / L; sd = 1 if int(d / step) & 1 else -1
        if k >= 2: X, Y = a.x + nx * sd * (hw + 1), a.y + ny * sd * (hw + 1); (free(X, Y, .3) and pts.append((3, 0, X, Y)))
        if k >= 3 and k != 6 and rnd.random() < (.6 if k < 7 else .22):
            X, Y = l.interpolate(min(l.length, d + step / 2)).coords[0]; X, Y = X - nx * sd * (hw + 2.4), Y - ny * sd * (hw + 2.4)
            tree(X, Y, 1 if coastd.distance(Point(X, Y)) < 260 else rnd.choice((0, 0, 0, 3, 3, 2) if k == 7 else (0, 0, 0, 3, 1)), 1.5)
for x in infra:
    if x['class'] == 'traffic_signals' and x['g'].geom_type == 'Point' and WORLD.contains(x['g']): pts.append((4, 0, x['g'].x, x['g'].y))
    if x['class'] == 'fountain': c = x['g'].centroid; WORLD.contains(c) and pts.append((2, min(40, int(max(3, math.sqrt(x['g'].area) * 1)) if x['g'].area else 3), c.x, c.y))
print('точки', collections.Counter((p[0], p[1]) if p[0] == 1 else p[0] for p in pts), flush=True)

# ---------- запись квадратов ----------
os.makedirs(f'{OUT}/t', exist_ok=True)
for f in os.listdir(f'{OUT}/t'): os.remove(f'{OUT}/t/{f}')
def tree_of(items): return STRtree(items) if items else None
At, Lt, seaT = STRtree([a[1] for a in areas]), STRtree([r[5] for r in roads]), SEA
Bt, Pt = collections.defaultdict(list), collections.defaultdict(list)
for b in blds: c = b[5].centroid; Bt[int(c.x // TS), int(c.y // TS)].append(b)
for p in pts: Pt[int(p[2] // TS), int(p[3] // TS)].append(p)
class Enc:                                               # CHT2: первая точка фигуры — от первой точки прошлой, остальные — от предыдущей; дециметры
    def __init__(s, ox, oy): s.o, s.ox, s.oy, s.px, s.py = bytearray(), ox, oy, 0, 0
    def q(s, cs):
        out = []
        for x, y in cs:
            v = (round((x - s.ox) * 10), round((y - s.oy) * 10))
            if not out or out[-1] != v: out.append(v)
        return out
    def pts(s, V):
        x, y = s.px, s.py
        for i, (a, b) in enumerate(V):
            s.o += struct.pack('<hh', a - x, b - y); x, y = a, b
            if not i: s.px, s.py = a, b
kinds = []
for j in range(NY):
    for i in range(NX):
        ox, oy = i * TS, j * TS; T = box(ox, oy, ox + TS, oy + TS); sw = SEA.intersection(T)
        if sw.area > TS * TS * .9999: kinds.append('2'); continue
        kinds.append('1'); names, E, nA, nL, nB = {}, Enc(ox, oy), 0, 0, 0
        def area(k, g):
            global nA
            for p in polys(g):
                if p.area < 4: continue
                R = [V for V in (E.q(list(r.coords)[:-1]) for r in [p.exterior, *p.interiors][:255]) if len(V) >= 3]
                if not R: continue
                E.o += struct.pack('<BBH', k, len(R), 0); nA += 1
                for V in R: E.o += struct.pack('<H', len(V)); E.pts(V)
        area(16, sw)
        for n in sorted(At.query(T, 'intersects')): area(areas[n][0], areas[n][1].intersection(T).simplify(.4))
        for n in sorted(Lt.query(T, 'intersects')):
            k, w, fl, lay, nm, g = roads[n]
            for l in lines(g.intersection(T)):
                V = E.q(l.simplify(.15).coords)
                if len(V) < 2: continue
                ni = names.setdefault(nm, len(names) + 1) if nm else 0
                E.o += struct.pack('<BBBbHH', k, round(w * 4), fl, lay, ni, len(V)); E.pts(V); nL += 1
        for h, mh, k, c, cs, g in Bt[i, j]:
            V = E.q(cs)
            if len(V) < 3: continue
            E.o += struct.pack('<HHHBBBB', len(V), round(h * 10), round(mh * 10), k, *c); E.pts(V); nB += 1
        P = Pt[i, j]
        for k, s, x, y in P: E.o += struct.pack('<BBhh', k, s, round((x - ox) * 10), round((y - oy) * 10))
        js = json.dumps(list(names), ensure_ascii=False).encode(); js += b' ' * (len(js) & 1)
        open(f'{OUT}/t/{i}_{j}.bin', 'wb').write(gzip.compress(b'CHT2' + struct.pack('<5I', len(js), nA, nL, nB, len(P)) + js + E.o, 9, mtime=0))
# ---------- места игры: старт и миссии (прижаты к настоящим дорогам), свободные участки под магазины ----------
G_ = 8 * 1.4                                             # метры → растянутые единицы игры (CU·CHS)
PLACES = {'castle': (34.67238, 33.04178), 'oldport': (34.6712, 33.0425), 'marina': (34.6702, 33.0398), 'molos': (34.6751, 33.0475), 'garden': (34.6832, 33.0540), 'enaerios': (34.6848, 33.0600),
          'trilogy': (34.6860, 33.0622), 'oval': (34.68995, 33.0704), 'ajax': (34.6956, 33.0640), 'dasoudi': (34.6936, 33.0840), 'germ': (34.7097, 33.0874), 'dam': (34.7430, 33.0835), 'hotels': (34.7093, 33.1281),
          'amathus': (34.7118, 33.1430), 'raphael': (34.7143, 33.1675), 'ypsonas': (34.6880, 32.9600), 'tsirio': (34.7000, 33.0226), 'mymall': (34.6520, 32.9960), 'casino': (34.6478, 32.9950), 'newport': (34.6556, 33.0205),
          'waterpark': (34.6512, 32.9735), 'hospital': (34.7062, 32.9830), 'saripolou': (34.6757, 33.0431), 'heroes': (34.6792, 33.0458), 'police': (34.6783, 33.0382), 'gladstonos': (34.6800, 33.0380),
          'sea1': (34.6777, 33.0515), 'sea2': (34.6826, 33.0580), 'sea3': (34.6905, 33.0745), 'sea4': (34.6975, 33.0935), 'sea5': (34.7035, 33.1100),
          'kourion': (34.6655, 32.8895), 'kolossi': (34.6660, 32.9348), 'ladysmile': (34.6300, 33.0060), 'akrotiri': (34.6012, 32.9560), 'alphamega': (34.6935, 32.9370), 'skate': (34.7030, 33.1020), 'episkopi': (34.6700, 32.9010), 'icon': (34.6972, 33.0903), 'delmar': (34.7008, 33.1030)}
main = [r for r in roads if 3 <= r[0] <= 7 and not r[2] & 3 and r[5].length > 25]; hwy = [r for r in roads if r[0] == 1 and not r[2] & 3 and r[5].length > 25]
HWY = {}                                                 # точки на шоссе A1 через ~1,8 км: где оно пересекает меридиан
for n in range(9):
    x = (32.965 + .02 * n - LON0) * KX; c = [q for r in hwy if r[5].bounds[0] < x + 300 and r[5].bounds[2] > x - 300 for q in (r[5].interpolate(v) for v in np.arange(0, r[5].length, 60)) if abs(q.x - x) < 300 and q.y / KY > .017]
    if c: b = min(c, key=lambda q: abs(q.x - x)); HWY[f'a1_{n}'] = (LAT0 - b.y / KY, LON0 + b.x / KX)
def snap(la, lo, L, tree):
    q = Point((lo - LON0) * KX, (LAT0 - la) * KY); r = L[tree.nearest(q)]; d = r[5].project(q); d = min(max(d, 12), r[5].length - 12) if r[5].length > 24 else r[5].length / 2
    a, b = r[5].interpolate(d - 1), r[5].interpolate(d + 1); p = r[5].interpolate(d); return p, math.atan2(b.y - a.y, b.x - a.x), r, p.distance(q)
T1, T2, PT = STRtree([r[5] for r in main]), STRtree([r[5] for r in hwy]), {}
for n, (la, lo) in {**PLACES, **HWY}.items():
    p, a, r, d = snap(la, lo, hwy if n in HWY else main, T2 if n in HWY else T1); PT[n] = [round(p.x * G_), round(p.y * G_), round(a, 3), round(half(r[0], r[1]) * 8 * 1.4)]
    if d > 150 and n not in HWY: print('  далеко от дороги:', n, round(d), r[4])
def sidewalk(at):                                        # точка на тротуаре у места: не в доме и не на дороге (ящик с отмычкой)
    x, y, a, w = PT[at]; x /= G_; y /= G_; w /= G_
    for s in range(0, 60, 2):
        for t in (s, -s):
            for sd in (-1, 1):
                X, Y = x + math.cos(a) * t - math.sin(a) * sd * (w + 1.5), y + math.sin(a) * t + math.cos(a) * sd * (w + 1.5); q = Point(X, Y)
                if btree.query(q.buffer(1), 'intersects').size == 0 and allrd.query(q.buffer(.5), 'intersects').size == 0: return [round(X * G_), round(Y * G_), 0, 0]
PT['lpbox'] = sidewalk('saripolou')
SHP, ptree, SZ = [], STRtree([Point(q[2], q[3]) for q in pts]), {'big': (170, 120), 'mid': (120, 90), 'kiosk': (54, 38)}
def plot(kind, at, size):                                # ближайшее к месту свободное пятно у улицы; фасад (f: 0 — восток, 1 — юг, 2 — запад, 3 — север) смотрит на улицу
    w, d = (v / G_ for v in SZ[size]); q = Point((PLACES[at][1] - LON0) * KX, (LAT0 - PLACES[at][0]) * KY)
    for R in (250, 500, 900, 1500):
        best = None
        for n in T1.query(q.buffer(R), 'intersects'):
            r = main[n]
            if r[2] & 4 and r[0] <= 4: continue
            for s in np.arange(10, r[5].length - 10, 7):
                a, b, c = r[5].interpolate(s - 2), r[5].interpolate(s + 2), r[5].interpolate(s); L = math.hypot(b.x - a.x, b.y - a.y) or 1; ux, uy = (b.x - a.x) / L, (b.y - a.y) / L
                if min(abs(ux), abs(uy)) > .22 or c.distance(q) > R: continue
                for sd in (-1, 1):
                    nx, ny = -uy * sd, ux * sd; f = (2 if nx > 0 else 0) if abs(nx) > abs(ny) else (3 if ny > 0 else 1); off = half(r[0], r[1]) + 3.2 + d / 2; x, y = c.x + nx * off, c.y + ny * off
                    ww, dd = (d, w) if f in (0, 2) else (w, d); B = box(x - ww / 2 - 1.2, y - dd / 2 - 1.2, x + ww / 2 + 1.2, y + dd / 2 + 1.2); D = c.distance(q)
                    if best and D >= best[0] or not WORLD.buffer(-300).contains(B): continue
                    if len(btree.query(B, 'intersects')) or len(allrd.query(B, 'intersects')) or len(ptree.query(B, 'intersects')) or SEA.distance(B) < 12 or any(math.hypot(x - o[1] / G_, y - o[2] / G_) < 60 for o in SHP): continue
                    best = (D, x, y, f)
        if best: SHP.append([kind, round(best[1] * G_), round(best[2] * G_), best[3], size]); return
    print('  нет места:', kind, at)
strm = [r for r in roads if 3 <= r[0] <= 8 and not r[2] & 3 and r[5].length > 8]; T3 = STRtree([r[5] for r in strm])
def door(la, lo, a0=0, a1=1e9, hm=1e9, used=set()):      # дверь: у стены настоящего дома со стороны улицы → [x, y, угол наружу, широта и долгота нет]
    q = Point((lo - LON0) * KX, (LAT0 - la) * KY); L = sorted((blds[n][5].distance(q), n) for n in btree.query(q.buffer(60 if not a0 else 700), 'intersects'))
    for d, n in L:
        h, g = blds[n][0], blds[n][5]
        if n in used or not a0 <= g.area <= a1 or a0 and (h > hm or len(btree.query(g.buffer(-.5), 'intersects')) > 1): continue
        best, cs = None, list(g.exterior.coords); sg = 1 if g.exterior.is_ccw else -1
        for (ax, ay), (bx, by) in zip(cs, cs[1:]):
            l = math.hypot(bx - ax, by - ay)
            if l < 3.2: continue
            nx, ny = sg * (by - ay) / l, -sg * (bx - ax) / l
            for t in (.5, .3, .7):
                wx, wy = ax + (bx - ax) * t, ay + (by - ay) * t; p = Point(wx + nx * 1.3, wy + ny * 1.3); f = Point(wx + nx * 4, wy + ny * 4)
                if btree.query(p.buffer(.8), 'intersects').size or btree.query(f, 'intersects').size: continue
                rd = strm[T3.nearest(p)][5].distance(p); s = rd + (0 if l > 6 else 4)
                if best is None or s < best[0]: best = (s, p.x, p.y, math.atan2(ny, nx), rd)
        if best and (best[4] < 45 or not a0):
            if a0: used.add(n)
            c = g.centroid; return [round(best[1] * G_), round(best[2] * G_), round(best[3], 3)], (d, best[4], g.area, h, LAT0 - c.y / KY, LON0 + c.x / KX)
    return None, None
for k, n, la, lo in SHOPS:
    D, i = door(la, lo)
    if D: SHP.append([k, *D, n])
    print('  магазин', n, D, i and [round(v, 1) for v in i[:4]])
HM = {}
for k, q in HOMES.items():
    HM[k], i = door(*q); print('  жильё', k, HM[k], i and [round(v, 5) for v in i])
JB = [[k, *snapj[:2], n] for k, n, la, lo in JOBS for snapj in [(lambda p: (round(p.x * G_), round(p.y * G_)))(snap(la, lo, main, T1)[0])]]
print('магазины', len(SHP), flush=True)
# ---------- база Акротири: ангары (ворота — на длинной стороне, к ближайшей стоянке или рулёжке) и настоящие названия ----------
_ll2 = lambda x, y: (round(LAT0 - y / KY, 6), round(LON0 + x / KX, 6)); AKB = _ll(34.568, 32.950, 34.600, 33.020)
_ap = unary_union([clean(x['g']) if x['g'].geom_type in ('Polygon', 'MultiPolygon') else x['g'].buffer(5) for x in infra if x['class'] in ('apron', 'taxiway') and x['g'].intersects(AKB)])
def side(g):                                             # прямоугольник вокруг дома: сторона, которая ближе всего к перрону
    c = list(g.minimum_rotated_rectangle.exterior.coords)[:4]; ctr = g.minimum_rotated_rectangle.centroid; best = None
    for i in range(4):
        a, b_ = c[i], c[(i + 1) % 4]; L = math.hypot(b_[0] - a[0], b_[1] - a[1]); m = ((a[0] + b_[0]) / 2, (a[1] + b_[1]) / 2); n = (m[0] - ctr.x, m[1] - ctr.y); d = _ap.distance(Point(m[0] + n[0] / max(1, math.hypot(*n)) * 4, m[1] + n[1] / max(1, math.hypot(*n)) * 4)) - L * .4
        if best is None or d < best[0]: best = (d, m, math.atan2(n[1], n[0]), L)
    return best[1:]
AKR = {'hang': [], 'sig': []}
for x in raw:
    if x['g'].geom_type not in ('Polygon', 'MultiPolygon') or not x['g'].intersects(AKB): continue
    g = max(polys(clean(x['g'])), key=lambda p: p.area); nm = (x['names'] or {}).get('primary')
    if x['class'] == 'hangar': m, a, L = side(g); la, lo = _ll2(*m); AKR['hang'].append([la, lo, round(a, 4), round(L, 1), x['height'] or (13 if g.area > 1500 else 9)])
    elif nm and nm.isascii() and not any(ch.isdigit() for ch in nm) and x['subtype'] != 'religious' and Point(g.centroid).within(_ll(34.568, 32.957, 34.5985, 33.020)):
        rd = min((r for r in rb if r[5].distance(g) < 80), key=lambda r: r[5].distance(g), default=None)
        if rd is None: continue
        p = rd[5].interpolate(rd[5].project(g.centroid)); c = g.centroid; e = g.exterior.interpolate(g.exterior.project(p)); a = math.atan2(p.y - e.y, p.x - e.x); la, lo = _ll2(e.x + math.cos(a) * 2, e.y + math.sin(a) * 2); AKR['sig'].append([nm.upper(), la, lo, round(a, 4)])
for x in infra:
    nm = (x['names'] or {}).get('primary') if x['class'] == 'apron' else None
    if nm and x['g'].intersects(AKB) and x['g'].geom_type == 'Polygon':
        c = x['g'].centroid; e = min(x['g'].exterior.coords, key=lambda q: abs(q[1] - x['g'].bounds[1])); a = math.atan2(c.y - e[1], c.x - e[0]); la, lo = _ll2(e[0], e[1]); AKR['sig'].append([nm.upper(), la, lo, round(a, 4)])
print('база: ангаров', len(AKR['hang']), 'таблички', [s[0] for s in AKR['sig']], flush=True)
json.dump({'akr': AKR, 'city': 'limassol', 'ts': TS, 'nx': NX, 'ny': NY, 'lon0': LON0, 'lat0': LAT0, 'kx': KX, 'ky': KY, 'h16': .01, 'k': ''.join(kinds), 'pt': PT, 'shops': SHP, 'homes': HM, 'jobs': JB}, open(f'{OUT}/index.json', 'w'), separators=(',', ':'))
print('квадраты', collections.Counter(kinds), flush=True)

# ---------- граф дорог, высотки ----------
U = lambda v: v * 8                                      # метры → единицы файлов
edges = [e for e in edges if e[0] != e[1] or e[2].length > 5]; NXY = sorted(nodes.values()); mid, EG = [], []
for a, b, p, one in edges: EG.append(len(mid)); mid += list(p.simplify(.3).coords)[1:-1]
buf = struct.pack('<3i', len(NXY), len(edges), len(mid)) + np.array([[U(n[1]), U(n[2])] for n in NXY], '<f4').tobytes() + np.array([e[:2] for e in edges], '<i4').tobytes()
buf += np.array([U(e[2].length) for e in edges], '<f4').tobytes() + bytes(1 if e[3] else 0 for e in edges); buf += b'\0' * (-len(edges) % 4)
buf += np.array(EG, '<i4').tobytes() + np.array(mid, '<f4').__mul__(8).astype('<f4').tobytes(); open(f'{OUT}/roads.bin', 'wb').write(gzip.compress(buf, 9, mtime=0))
tl, o = 0, b''
for h, mh, k, c, cs, g in blds:
    if h < 26 or k == 8: continue
    q = g.centroid; i, j = int(q.x // TS), int(q.y // TS); tl += 1
    o += struct.pack('<5H4B', i, j, len(cs), round(h * 10), round(mh * 10), k, *c) + b''.join(struct.pack('<hh', round((x - i * TS) * 10), round((y - j * TS) * 10)) for x, y in cs)
open(f'{OUT}/tall.bin', 'wb').write(struct.pack('<I', tl) + o)

# ---------- магазины и кафе ----------
CAT = [(0, 'restaurant', 'casual_eatery', 'food_and_drink'), (1, 'coffee_shop', 'cafe'), (2, 'fast_food_restaurant', 'food_service'), (3, 'bar', 'lounge', 'dance_club'), (4, 'bank_or_credit_union',),
       (5, 'pharmacy_and_drug_store', 'dental_clinic', 'pediatric_clinic', 'vision_or_eye_care_clinic', 'outpatient_care_facility'), (6, 'food_and_beverage_store', 'convenience_store', 'warehouse_club_store', 'discount_store'),
       (7, 'fashion_and_apparel_store',), (8, 'personal_or_beauty_service', 'personal_care_and_beauty_store', 'wellness_service'), (9, 'hotel', 'lodging'),
       (10, 'shopping', 'hardware_home_and_garden_store', 'flowers_and_gifts_store', 'sporting_goods_store', 'books_music_and_video_store', 'toys_and_games_store', 'animal_and_pet_store', 'vehicle_parts_store', 'specialty_store', 'arts_crafts_and_hobby_store', 'auto_dealer', 'vehicle_dealer', 'automotive_service'),
       (11, 'electronics_store', 'laundry_service', 'real_estate_service', 'travel_service', 'printing_service', 'shipping_or_delivery_service'), (12, 'theatre_venue', 'museum', 'art_gallery'), (13, 'gym', 'fitness_studio')]
MORE = [(1, 'smoothie_juice_bar', 'non_alcoholic_beverage_venue'), (3, 'winery', 'brewery', 'music_venue'), (5, 'hospital', 'physical_medicine_and_rehabilitation', 'diagnostics_imaging_or_lab_service', 'specialized_health_care', 'health_care', 'surgery', 'medical_service', 'primary_care_or_general_clinic', 'reproductive_perinatal_and_womens_care', 'complementary_and_alternative_medicine'),
        (6, 'farmers_market'), (10, 'department_store', 'second_hand_store', 'vehicle_service', 'arcade', 'gaming_venue', 'musical_instrument_and_pro_audio_store', 'recreational_equipment_rental'),
        (11, 'financial_service', 'professional_service', 'attorney_or_law_firm', 'corporate_or_business_office', 'legal_service', 'specialty_school', 'tutoring_service', 'preschool', 'animal_or_pet_service', 'rental_service', 'media_service', 'design_service', 'event_or_party_service', 'casino', 'educational_service', 'place_of_learning', 'home_service', 'building_or_construction_service', 'technical_service'),
        (12, 'movie_theater', 'performing_arts_venue', 'cultural_center'), (13, 'sport_or_fitness_facility', 'sports_and_recreation'), (14, 'government_office', 'police_station', 'library', 'college_university', 'christian_place_of_worship', 'community_center', 'shopping_mall')]
MORE = {c: q[0] for q in MORE for c in q[1:]}; CAT = {c: q[0] for q in CAT for c in q[1:]}
SUB = {0: 'restaurant', 1: 'cafe', 2: 'fast_food', 3: 'bar', 4: 'bank', 5: 'pharmacy', 6: 'convenience', 7: 'clothes', 8: 'beauty', 9: 'hotel', 10: 'gift', 11: 'mobile_phone', 12: 'theatre', 13: 'fitness_centre', 14: 'plate'}
poi, gas, cand = collections.defaultdict(list), [], []; places = load('places')
for x in places:                                         # (уверенность, вид, имя, точка)
    c, g = x['basic_category'], x['g']; nm = ' '.join(((x.get('names') or {}).get('primary') or '').split()); q = x['confidence'] or 0; ll = (round(LAT0 - g.y / KY, 4), round(LON0 + g.x / KX, 4))
    if not nm or not WORLD.contains(g) or SEA.contains(g) or ll in NOWHERE: continue
    if c in ('gas_station', 'fueling_station') and q > .5: gas.append((g, nm))
    k = CAT.get(c); lim = .5
    if k is None: k, lim = MORE.get(c), .6
    if k is None or q < lim or nm.count('.com') or nm.count('.cy'): continue
    cand.append((q, k, nm, g))
BC2 = {'retail': 10, 'supermarket': 6, 'hotel': 9, 'office': 14, 'warehouse': 14, 'post_office': 14}
for x in raw:                                            # имена, записанные в карте прямо на домах, — самые надёжные
    nm, en = real(x); g = clean(x['g'])
    if not nm or len(nm) < 3 or nm.isdigit() or x['subtype'] in ('religious', 'transportation') or x['class'] in ('roof', 'garage', 'service'): continue
    q = g.representative_point(); near = [c for c in cand if c[3].distance(q) < 45 and (c[2].lower()[:6] in (nm + ' ' + en).lower() or nm.lower()[:6] in c[2].lower())]
    if WORLD.contains(q) and not near: cand.append((1.1, BC2.get(x['class'], 9 if 'otel' in nm + en else 14), nm if not en or len(nm) + len(en) > 40 else nm + ' · ' + en, q))
cand.sort(key=lambda c: -c[0]); kept = []; same = collections.defaultdict(list)
for q, k, nm, g in cand:                                 # одно и то же заведение, записанное дважды
    key = ''.join(ch for ch in translit(nm).lower() if ch.isalnum())[:9]
    if any(o.distance(g) < 60 for o in same[key]): continue
    same[key].append(g); kept.append((q, k, nm, g)); i, j = int(g.x // TS), int(g.y // TS)
    poi[f'{i}_{j}'].append([round(U(g.x - i * TS), 1), round(U(g.y - j * TS), 1), k, nm if len(nm) <= 44 else nm[:43].rstrip() + '…', SUB[k]])
print('заведения и таблички', len(kept), 'из них на домах из карты', sum(c[0] > 1 for c in kept), 'больше всего в квадрате', max(len(v) for v in poi.values()), flush=True)
open(f'{OUT}/poi.bin', 'wb').write(gzip.compress(json.dumps(poi, ensure_ascii=False, separators=(',', ':')).encode(), 9, mtime=0))

# ---------- мелочи ----------
p, a = [], []; xy = lambda g: [round(U(g.x)), round(U(g.y))]; ring = lambda g: [round(U(v)) for c in list(g.exterior.simplify(.3).coords)[:-1] for v in c]
IP = {'bench': 5, 'post_box': 3, 'drinking_water': 18, 'waste_basket': 60, 'bollard': 63, 'bicycle_parking': 64, 'artwork': 65, 'vending_machine': 66, 'information': 69, 'waste_disposal': 71, 'recycling': 71, 'lift_gate': 76, 'bicycle_rental': 4}
for x in infra:
    c = x['g'].centroid; k = IP.get(x['class'])
    if not WORLD.contains(c) or SEA.contains(c): continue
    if k: p.append([k, *xy(c), 10 if k == 64 else 0, 0])
    if x['class'] == 'bus_stop':                         # остановка: настоящие номера маршрутов (route_ref) и название
        t = tags(x); p.append([7 if t.get('shelter') == 'yes' else 8, *xy(c), 0, 0, ','.join((t.get('route_ref') or '').replace(' ', '').split(';')) or 'EMEL', '|'.join(v for v in real(x) if v)])
    if x['class'] == 'communication_tower': p.append([75, *xy(c), 1, round(x['height'] or 35)])
    if x['class'] == 'storage_tank': p.append([20, *xy(c), round(U(math.sqrt(x['g'].area / math.pi) if x['g'].area else 6)), 0])
FB = [('petrolina', 11), ('eko', 12), ('εκο', 12), ('esso', 13), ('shell', 2), ('agip', 14), ('total', 15), ('staroil', 16), ('fill', 17)]
roofs = [(x['g'].centroid, real(x)[0]) for x in raw if real(x)[0] and x['class'] == 'roof']
for g, nm in gas:
    nm = next((q[1] for q in roofs if q[0].distance(g) < 60), nm); b = next((v for k, v in FB if k in nm.lower()), 9); p.append([24, *xy(g), 0, b])
for g, nm in roofs:                                      # заправки, которые есть в карте только навесом с маркой
    b = next((v for k, v in FB if k in nm.lower()), 0)
    if b and WORLD.contains(g) and not any(g.distance(q[0]) < 80 for q in gas): p.append([24, *xy(g), 0, b])
for x in use:
    c = x['g'].centroid
    if x['class'] == 'playground' and WORLD.contains(c): p.append([27, *xy(c), round(U(max(4, min(10, math.sqrt(x['g'].area / math.pi))))), 0])
    if x['class'] == 'construction' and WORLD.contains(c):
        for q in polys(clean(x['g'])): a.append([31, ring(q)])
        if x['g'].area > 2500: p.append([32, *xy(x['g'].representative_point()), 45 + rnd.randrange(30), 0])
for x in water:
    if x['class'] == 'swimming_pool' and WORLD.contains(x['g'].centroid):
        for q in polys(clean(x['g'])): a.append([30, ring(q)])
hood, seen = [], set()
for x in load('div'):
    nm = name(x)
    if not nm or 'Community' in nm or 'Municipality' in nm or 'lateia' in nm or 'Square' in nm or nm.lower() in seen or not WORLD.contains(x['g']) or SEA.contains(x['g']): continue
    big = x['subtype'] in ('locality', 'macrohood') or x['class'] == 'town'; seen.add(nm.lower()); hood.append((nm, x['g'], big)); p.append([11, *xy(x['g']), 2 if big else 1, 0, nm])
# ---------- настоящие места: указатели, пляжи, скейт-парки, греческие названия улиц, забор базы ----------
sgn, taken = [], []                                      # [вид, x, y, угол нормали, строка 1, строка 2, уровень на карте, x места, y места]
SR = [r for r in roads if (r[0] in (3, 4, 5, 7, 8) or r[0] == 9) and not r[2] & 3 and r[5].length > 6]; stree = STRtree([r[5] for r in SR]); SW = {9: 60, 10: 90, 8: 14}
def board(kind, L, g, lv, far=170, wet=False):           # указатель ставится у ближайшей улицы, между ней и местом, лицом к улице
    if not L[0] or not WORLD.contains(g.centroid): return
    c = g.representative_point(); ed = g.boundary if g.geom_type in ('Polygon', 'MultiPolygon') else g; best = None
    for n in stree.query(g.buffer(far), 'intersects'):
        r = SR[n]; d = r[5].distance(ed)
        for s in {r[5].project(shapely.ops.nearest_points(r[5], ed)[0]), r[5].project(c)}:
            for off in (0, 6, -6, 13, -13, 22, -22, 34, -34):
                v = s + off
                if not 1 <= v <= r[5].length - 1: continue
                a, b, m = r[5].interpolate(v - 1), r[5].interpolate(v + 1), r[5].interpolate(v); ln = math.hypot(b.x - a.x, b.y - a.y) or 1; nx, ny = -(b.y - a.y) / ln, (b.x - a.x) / ln
                if (c.x - m.x) * nx + (c.y - m.y) * ny < 0: nx, ny = -nx, -ny
                h = half(r[0], r[1]) + 1.7; q = Point(m.x + nx * h, m.y + ny * h); D = q.distance(g) + SW.get(r[0], 0) + abs(off) * .6 + (0 if r[4] else 5)
                if best and D >= best[0]: continue
                if len(btree.query(q.buffer(1.2), 'intersects')) or len(allrd.query(q.buffer(.4), 'intersects')) or SEA.contains(q) or any(q.distance(o) < 5 for o in taken): continue
                best = (D, q, math.atan2(-ny, -nx))
    if not best: st['указатель некуда поставить'] += 1; return
    taken.append(best[1]); sgn.append([kind, *xy(best[1]), round(best[2], 3), L[0], L[1], lv, *xy(c)]); st[f'указатель {kind}'] += 1
seenb = []
def once(L, g):
    k = translit(L[0]).lower(); q = g.centroid
    if any(a == k and q.distance(b) < 260 for a, b in seenb): return False
    seenb.append((k, q)); return True
for x in use:
    L, c, g = real(x), x['class'], clean(x['g'])
    if not L[0] or L[0].isdigit() or L[0] == 'ZP' or g.geom_type not in ('Polygon', 'MultiPolygon') or not WORLD.contains(g.centroid): continue
    K = {'school': (1, 2), 'college': (1, 2), 'university': (1, 2), 'kindergarten': (1, 3), 'park': (3, 2 if g.area > 20000 else 3), 'garden': (3, 3), 'nature_reserve': (3, 1), 'hospital': (5, 1 if g.area > 40000 else 2), 'stadium': (7, 1 if g.area > 90000 else 2),
         'zoo': (8, 2), 'water_park': (8, 1), 'marina': (8, 1), 'cemetery': (9, 3), 'industrial': (10, 2), 'pedestrian': (12, 3), 'plaza': (12, 3), 'recreation_ground': (3, 3), 'commercial': (10, 3), 'playground': (3, 3), 'religious': (4, 2), 'farmyard': (10, 3), 'pitch': (7, 3)}.get(c)
    if K and once(L, g): board(K[0], L, g, K[1])
for x in raw:                                            # церкви, школы, стадионы, музеи, записанные на здании
    L, g = real(x), clean(x['g']); s, c = x['subtype'], x['class']
    if not L[0] or not WORLD.contains(g.centroid): continue
    K = (4, 2 if g.area > 500 else 3) if s == 'religious' else (1, 3) if s == 'education' and c != 'university' else (8, 2) if s == 'entertainment' else (6, 2) if s == 'civic' else None
    if K and once(L, g): board(K[0], L, g, K[1])
for x in places:                                         # школы и детские сады, у которых в карте нет ни участка, ни дома с именем
    c = x['basic_category']; q = x['confidence'] or 0; ll = (round(LAT0 - x['g'].y / KY, 4), round(LON0 + x['g'].x / KX, 4)); nm = (x.get('names') or {}).get('primary') or ''
    if c in ('elementary_school', 'high_school', 'middle_school') and q > .7 and ll not in NOWHERE and 'niversity' not in nm:
        if not any(a[0] == 1 and math.hypot(a[7] / 8 - x['g'].x, a[8] / 8 - x['g'].y) < 200 for a in sgn): board(1, [nm, ''], x['g'], 3, 90)
for x in infra:
    if x['class'] == 'viewpoint' and real(x)[0] and not real(x)[0].startswith('ZP'): board(8, real(x), x['g'].centroid, 3)
P_ = lambda la, lo: Point((lo - LON0) * KX, (LAT0 - la) * KY)
for k, a_, b_, la, lo in EXTRA: board(k, [a_, b_], P_(la, lo), 2, 400)
sand = [a[1] for a in areas if a[0] == 4 and a[2] in ('beach', 'sand')]; beds = 0; shore = SEA.boundary
for a_, b_, la, lo, org in BEACH:                        # пляж: указатель у дороги, зонтики в два ряда и вышка спасателя (настоящие места шезлонгов в карте не отмечены)
    c = P_(la, lo); board(2, [a_, b_], c, 1 if a_ in ('Παραλία Κουρίου', "Lady's Mile Beach", 'Dasoudi Beach') else 2, 420); n = 0
    if not org: continue
    A_ = unary_union([s_.intersection(c.buffer(190)) for s_ in sand if s_.distance(c) < 190])
    if A_.is_empty: print('  нет песка в карте:', a_, b_); continue
    for d in (8.5, 13.5):
        for l in lines(shore.buffer(d).boundary.intersection(A_)):
            for t in np.arange(3, l.length - 2, 5):
                q = l.interpolate(t)
                if n < 90 and free(q.x, q.y, 1.5): p.append([28, *xy(q), 0, 0]); n += 1
            if d < 9 and l.length > 40: q = l.interpolate(l.length / 2 + 2.5); p.append([29, *xy(q), 0, 0])
    beds += n
print('указатели', len(sgn), 'зонтики', beds, dict(st), flush=True)
sk = []
for x in use:
    if x['class'] == 'pitch' and 'skateboard' in tags(x).get('sport', '') and x['g'].geom_type == 'Polygon' and WORLD.contains(x['g']) and x['g'].area < 9000: sk.append([real(x)[0], ring(x['g'])])
grn = {}                                                 # улица: как в файлах квадратов → греческая строка таблички
for x in segs:
    a_, L = name(x), real(x)
    if a_ and L[0] and L[0] != a_: grn[a_] = L[0]
base = next((clean(x['g']) for x in infra if x['class'] == 'military_airport'), None); mil = [ring(q) for q in polys(base.difference(SEA.buffer(6))) if q.area > 5e4]
json.dump({'s': sgn, 'sk': sk, 'gr': grn, 'mil': mil}, open(f'{OUT}/real.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'p': p, 'a': a}, open(f'{OUT}/extras.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'p': [], 'a': [], 'f': []}, open(f'{OUT}/street.json', 'w'))
ar = []                                                  # «въехал в район»: ближайшая подпись района (границ районов в данных нет)
vd = voronoi_diagram(shapely.MultiPoint([h[1] for h in hood]), WORLD)
for g in vd.geoms:
    nm = next((h[0] for h in hood if g.contains(h[1])), None)
    if nm: ar.append([nm, 9, [ring(q) for q in polys(g.intersection(WORLD))]])
json.dump(ar, open(f'{OUT}/areas.json', 'w'), ensure_ascii=False, separators=(',', ':'))
fen = []
for x in infra:
    k = {'fence': 10, 'wall': 20, 'retaining_wall': 24, 'hedge': 30}.get(x['class'])
    if not k: continue
    g = x['g'] if 'Line' in x['g'].geom_type else x['g'].boundary
    for l in lines(g.intersection(WORLD)):
        V = [(round(U(q[0])), round(U(q[1]))) for q in l.simplify(.2).coords]; d = [*V[0]]
        for u, v in zip(V, V[1:]): d += [v[0] - u[0], v[1] - u[1]]
        if len(d) >= 4: fen.append([k, round((x['height'] or 0) * 10), d])
for q in polys(base.difference(SEA.buffer(6))):          # забор базы по границе аэродрома (граница — из карты), с проёмами там, где её пересекают дороги
    for l in lines(q.exterior.difference(SEA.buffer(9)).difference(unary_union([r[5].buffer(half(r[0], r[1]) + 1.5) for r in roads if r[0] <= 13 and r[0] != 10 and r[5].distance(q.exterior) < 1]))):
        V = [(round(U(v[0])), round(U(v[1]))) for v in l.simplify(.5).coords]; d = [*V[0]]
        for u, v in zip(V, V[1:]): d += [v[0] - u[0], v[1] - u[1]]
        if len(d) >= 4 and l.length > 6: fen.append([10, 24, d])
json.dump(fen, open(f'{OUT}/fences.json', 'w'), separators=(',', ':'))
pit = []
for x in use:
    if x['class'] != 'pitch' or not WORLD.contains(x['g']) or x['g'].geom_type != 'Polygon': continue
    r = list(x['g'].minimum_rotated_rectangle.exterior.coords); e = [math.dist(r[0], r[1]), math.dist(r[1], r[2])]; q = 0 if e[0] >= e[1] else 1
    if min(e) < 4: continue
    ux, uy = (r[q + 1][0] - r[q][0]) / e[q], (r[q + 1][1] - r[q][1]) / e[q]; c = x['g'].centroid; sp = tags(x).get('sport', '')
    k = 2 if 'soccer' in sp or 'futsal' in sp else 3 if 'basket' in sp else 4 if 'tennis' in sp or 'padel' in sp else 6 if 'volley' in sp else 0
    pit.append([k, *xy(c), round(ux * 1000), round(uy * 1000), round(U(max(e))), round(U(min(e))), 0, 0])
json.dump(pit, open(f'{OUT}/pitches.json', 'w'), separators=(',', ':'))
pw = []
for x in infra:
    if x['class'] in ('power_line', 'minor_line'):
        big = x['class'] == 'power_line'
        for l in lines(x['g'].intersection(WORLD)):
            V = [v for q in l.coords for v in (round(U(q[0])), round(U(q[1])))]
            if len(V) >= 4: pw.append([30 if big else 9, V, [1 if big else 2] * (len(V) // 2)])
json.dump(pw, open(f'{OUT}/power.json', 'w'), separators=(',', ':'))
stairs = [[round(v * 1e6) for q in (l.coords[0], l.coords[-1]) for v in (LAT0 - q[1] / KY, LON0 + q[0] / KX)] for r, l in ((r, r[5]) for r in roads if r[0] == 12 and r[1] == 2) if 2.5 <= l.length <= 40]
json.dump({'src': 'OpenStreetMap highway=steps via Overture Maps (ODbL)', 's': stairs}, open(f'{OUT}/stairs.json', 'w'), separators=(',', ':'))
ar = []                                                  # аэродром Акротири: полоса 10/28 (2745 × 45 м) и рулёжки
for x in infra:
    if x['class'] in ('runway', 'taxiway') and 'Line' in x['g'].geom_type:
        t = tags(x); big = x['class'] == 'runway'
        if big and not t.get('ref'): continue
        for l in lines(x['g'].intersection(WORLD)): ar.append([1 if big else 2, 360 if big else 120, t.get('ref') or '', [v for q in l.simplify(.3).coords for v in (round(U(q[0])), round(U(q[1])))]])
json.dump(ar, open(f'{OUT}/aero.json', 'w'), separators=(',', ':')); json.dump({'s': [], 'jb': []}, open(f'{OUT}/stands.json', 'w'))

# ---------- рельеф: 25 м, сглажен; к краям карты спускается к морю (город — остров) ----------
A = np.hstack([np.frombuffer(gzip.open(f'{RAW}/{t}.hgt.gz').read(), '>i2').reshape(3601, 3601)[:, :3600] for t in ('N34E032', 'N34E033')]).astype(float)
gx, gy = np.meshgrid((np.arange(NX * 20) + .5) * 25, (np.arange(NY * 20) + .5) * 25)
fx, fy = (LON0 + gx / KX - 32) * 3600, (35 - (LAT0 - gy / KY)) * 3600; ix, iy = fx.astype(int), fy.astype(int); u, v = fx - ix, fy - iy
A = np.maximum(A, 0); Z = (A[iy, ix] * (1 - u) + A[iy, ix + 1] * u) * (1 - v) + (A[iy + 1, ix] * (1 - u) + A[iy + 1, ix + 1] * u) * v
def blur(Z, s):
    r = int(s * 3); k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * s * s)); k /= k.sum()
    for ax in (0, 1): Z = np.apply_along_axis(lambda m: np.convolve(np.pad(m, r, 'edge'), k, 'valid'), ax, Z)
    return Z
wet = shapely.contains_xy(SEA, gx.ravel(), gy.ravel()).reshape(gx.shape); Z[wet] = 0; Z = blur(Z, 3.2)
ds = shapely.distance(shapely.points(gx.ravel(), gy.ravel()), coastd).reshape(gx.shape); Z = np.where(ds <= 25, 0, Z * np.clip((ds - 25) / 250, 0, 1))   # набережная — вровень с морем
ss = lambda t: (lambda q: q * q * (3 - 2 * q))(np.clip(t, 0, 1)); Z = blur(Z * ss((np.minimum.reduce([gx, W - gx, gy]) - 600) / 2200), 1.5)
Z[ds <= 25] = 0; V = np.round(Z / .01).astype(np.uint16); im = np.dstack([V >> 8, V & 255, np.zeros_like(V)]).astype(np.uint8); Image.fromarray(im).save(f'{OUT}/hgt.png', optimize=True)
print('рельеф: макс', round(Z.max()), 'м; уклон 99.9 %', round(np.percentile(np.hypot(*np.gradient(Z, 25)), 99.9), 3), flush=True)

# ---------- картинки карты ----------
def draw(bg, AC, RC, bc, wk):
    S = 4; k = 40 * S / TS; I = Image.new('RGB', (NX * 40 * S, NY * 40 * S), bg); d = ImageDraw.Draw(I); t = lambda cs: [(x * k, y * k) for x, y in cs]
    def pg(g, c):
        for q in polys(g):
            if len(q.exterior.coords) > 3: d.polygon(t(q.exterior.coords), fill=c)
    order = [6, 8, 20, 18, 19, 2, 13, 12, 3, 4, 5, 9, 1]; AC = {**AC, 18: AC.get(18, AC[12]), 19: AC.get(19, AC[6]), 20: AC.get(20, AC[12])}
    for a in sorted((a for a in areas if a[0] in order), key=lambda a: order.index(a[0])): pg(a[1], AC[a[0]])
    for q in polys(SEA.intersection(WORLD)):
        d.polygon(t(q.exterior.coords), fill=AC[16])
        for r in q.interiors: d.polygon(t(r.coords), fill=bg)
    for a in areas:
        if a[2] == 'pier': pg(a[1], AC[9])
    if bc:
        for b in blds: d.polygon(t(b[4]), fill=bc(b) if callable(bc) else bc)
    for q in (8, 7, 5, 4, 3, 6, 2, 1):
        for r in roads:
            if r[0] == q and not r[2] & 2: d.line(t(r[5].coords), fill=RC[q], width=max(1, round(half(q, r[1]) * 2 * k * wk)), joint='curve')
    return I.resize((NX * 40, NY * 40), Image.LANCZOS)
hx = lambda s: tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))
MGA = {16: '#1f4a6e', 1: '#1f4a6e', 6: '#2e333a', 8: '#30353b', 2: '#26432f', 13: '#2a4a33', 12: '#284530', 3: '#223d2a', 4: '#57513d', 5: '#33373d', 9: '#383c43'}
MGR = {1: '#f2b233', 2: '#e9c25e', 3: '#dfe3e8', 4: '#c6cbd2', 5: '#a9b0b8', 6: '#e3b84f', 7: '#737a84', 8: '#4c525a'}
AC = {16: '#2f7fa3', 6: '#aa9679', 8: '#c4bfb3', 2: '#8fa65c', 13: '#86b862', 12: '#a6a86c', 3: '#7c8c52', 4: '#e6d8ae', 5: '#96948f', 9: '#dcd4c2', 1: '#2f7fa3'}
h = lambda m: {k: hx(v) for k, v in m.items()}
for n, I in (('mapg', draw(hx('#2a2f35'), h(MGA), h(MGR), hx('#383e47'), 1.1)), ('map', draw(hx('#9ca378'), h(AC), {q: (120, 118, 114) for q in range(1, 9)}, lambda b: tuple(int(v * .92) for v in b[3]), 1))):
    I.save(f'{OUT}/{n}.jpg', quality=86, optimize=True); I.resize((NX * 20, NY * 20), Image.LANCZOS).save(f'{OUT}/{n}-half.jpg', quality=86, optimize=True)
print('готово', flush=True)
