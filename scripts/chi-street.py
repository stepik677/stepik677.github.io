# Уличные мелочи Чикаго с настоящих мест из OpenStreetMap → cars/chi/street.json
# Запуск: python3 scripts/chi-street.py Chicago.osm.pbf cars/chi/index.json cars/chi/street.json (выгрузка: download.bbbike.org/osm/bbbike/Chicago/)
import osmium, json, sys, math
I = json.load(open(sys.argv[2])); NX, NY, K = I['nx'], I['ny'], I['k']; TS = I['ts'] * 8
lon0, lat0, kx, ky = I['lon0'], I['lat0'], I['kx'], I['ky']
def xy(lon, lat): return ((lon - lon0) * kx * 8, (lat0 - lat) * ky * 8)
def inside(x, y):
    i, j = int(x // TS), int(y // TS)
    return 0 <= i < NX and 0 <= j < NY and K[j * NX + i] == '1'
P, A, Fz = [], [], []
ART = {'statue': 0, 'bust': 1, 'sculpture': 2, 'installation': 2, 'totem_pole': 3, '-': 2, 'stone': 2}
def pt(k, lon, lat, r=0, h=0):
    x, y = xy(lon, lat)
    if inside(x, y): P.append([k, round(x), round(y), r, h])
class H(osmium.SimpleHandler):
    def node(s, n):
        t = n.tags; lon, lat = n.location.lon, n.location.lat
        am, bar = t.get('amenity'), t.get('barrier')
        if am == 'waste_basket' or (am == 'waste_disposal'): pt(60, lon, lat)
        elif t.get('emergency') == 'fire_hydrant': pt(61, lon, lat)
        elif t.get('leisure') == 'picnic_table' or am == 'picnic_table': pt(62, lon, lat)
        elif bar == 'bollard': pt(63, lon, lat)
        elif am == 'bicycle_parking':
            try: c = int(t.get('capacity', '0'))
            except: c = 0
            pt(64, lon, lat, max(0, min(c, 20)))
        elif t.get('tourism') == 'artwork' and t.get('artwork_type', '-') in ART: pt(65, lon, lat, ART[t.get('artwork_type', '-')])
        elif am == 'vending_machine': pt(66, lon, lat)
        elif t.get('natural') == 'shrub': pt(67, lon, lat)
        elif t.get('man_made') == 'street_cabinet': pt(68, lon, lat)
        elif t.get('tourism') == 'information' and t.get('information') in ('board', 'map'): pt(69, lon, lat)
        elif am == 'recycling' and t.get('recycling_type', 'container') == 'container': pt(71, lon, lat)
        elif t.get('leisure') == 'outdoor_seating': pt(72, lon, lat)
        elif t.get('man_made') in ('mast', 'tower') and t.get('tower:type', 'communication' if t.get('man_made') == 'mast' else '-') in ('communication', 'lighting'):   # антенная мачта / вышка связи
            try: h = float(t.get('height', '0').split()[0])
            except: h = 0
            ty = 0 if t.get('tower:type') == 'lighting' else 2 if 'lattice' in t.get('tower:construction', '') else 1   # 0 — мачта освещения, 1 — столб связи, 2 — решётчатая вышка
            pt(75, lon, lat, ty, round(min(h, 300)))
        elif bar == 'lift_gate': pt(76, lon, lat)
class W(osmium.SimpleHandler):
    def way(s, w):
        t = w.tags
        try: pts = [xy(nd.lon, nd.lat) for nd in w.nodes]
        except osmium.InvalidLocationError: return
        if len(pts) < 2: return
        if t.get('natural') == 'tree_row':                       # ряд деревьев — дерево каждые ~9 м
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                L = math.hypot(bx - ax, by - ay); n = max(1, round(L / (9 * 8)))
                for q in range(n + (1 if (bx, by) == pts[-1] else 0)):
                    x, y = ax + (bx - ax) * q / n, ay + (by - ay) * q / n
                    if inside(x, y): P.append([70, round(x), round(y), 0, 0])
            return
        if t.get('barrier') == 'retaining_wall':                  # подпорная стенка — бетонная стена (высота из OSM или 1,2 м)
            try: h = int(float(t.get('height', '1.2').split()[0]) * 10)
            except: h = 12
            d = [round(pts[0][0]), round(pts[0][1])]
            for (ax, ay), (bx, by) in zip(pts, pts[1:]): d += [round(bx) - round(ax), round(by) - round(ay)]
            if any(inside(x, y) for x, y in pts): Fz.append([24, max(5, min(h, 60)), d])
            return
        if t.get('man_made') == 'gantry' and len(pts) >= 2:      # ферма с указателями над дорогой: концы — опоры
            (ax, ay), (bx, by) = pts[0], pts[-1]; L = math.hypot(bx - ax, by - ay)
            if 6 * 8 < L < 80 * 8 and inside((ax + bx) / 2, (ay + by) / 2): P.append([74, round((ax + bx) / 2), round((ay + by) / 2), round(L), round(math.atan2(by - ay, bx - ax) * 1000)])
            return
        k = 80 if (t.get('landuse') == 'flowerbed' or t.get('garden:type', '').startswith('flower')) else 81 if t.get('leisure') == 'outdoor_seating' else 0
        if k and w.is_closed() and len(pts) >= 4:
            cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
            if inside(cx, cy): A.append([k, [v for p in pts[:-1] for v in (round(p[0]), round(p[1]))]])
H().apply_file(sys.argv[1])
W().apply_file(sys.argv[1], locations=True)
json.dump({'p': P, 'a': A, 'f': Fz}, open(sys.argv[3], 'w'), separators=(',', ':'))
from collections import Counter
print(Counter(q[0] for q in P), Counter(q[0] for q in A), len(Fz))
