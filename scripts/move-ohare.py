#!/usr/bin/env python3
"""Переносит О'Хару (левый верхний угол карты Чикаго) на новое место — западнее центра, у Мидуэя.

Один раз меняет данные в cars/chi: квадраты-тайлы, дороги, ЛЭП, заборы, площадки, мелочи OSM,
магазины, небоскрёбы, рельеф и обе картинки карты. В index.json пишется "mv" — по нему игра
сдвигает и всё, что задано широтой/долготой (миссии, аэропорт, самолёты). Повторный запуск ничего не делает.

Запуск: python3 scripts/move-ohare.py
"""
import gzip, json, os, struct, sys
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cars', 'chi')
P = lambda f: os.path.join(ROOT, f)

C1, R1 = 15, 18          # переносимый прямоугольник: столбцы 0..14, строки 0..17 (квадраты по 500 м)
DI, DJ = 17, 32          # сдвиг в квадратах: на 8,5 км восточнее и на 16 км южнее
TSF = 4000               # сторона квадрата в единицах файлов данных (500 м × 8)

idx = json.load(open(P('index.json')))
if idx.get('mv'):
    print('уже перенесено:', idx['mv']); sys.exit(0)
NX, NY, K = idx['nx'], idx['ny'], list(idx['k'])

def inr(x, y): return 0 <= x < C1 * TSF and 0 <= y < R1 * TSF
def mv(x, y): return (x + DI * TSF, y + DJ * TSF) if inr(x, y) else (x, y)

# ---- квадраты ----
src = [(i, j) for j in range(R1) for i in range(C1) if K[j * NX + i] == '1']
for i, j in src:
    assert K[(j + DJ) * NX + i + DI] == '0', (i, j)
left = [(i, j) for j in range(R1, R1 + 1) for i in range(C1) if K[j * NX + i] == '1']   # обрывок южнее (лес у О'Хары) — без него
for i, j in src:
    os.rename(P(f't/{i}_{j}.bin'), P(f't/{i + DI}_{j + DJ}.bin'))
    K[j * NX + i] = '0'; K[(j + DJ) * NX + i + DI] = '1'
for i, j in left:
    if os.path.exists(P(f't/{i}_{j}.bin')): os.remove(P(f't/{i}_{j}.bin'))
    K[j * NX + i] = '0'
moved = set((i + DI, j + DJ) for i, j in src)
def dst(x, y):   # точка на новом месте О'Хары, которая была там раньше (за городом, в море) — убираем
    return not inr(x, y) and (int(x // TSF), int(y // TSF)) in moved
print('квадратов перенесено', len(src), 'убрано', len(left))

# ---- картинки: карта (40 точек на квадрат) и рельеф (20 точек) ----
def images(fn, px, **kw):
    im = Image.open(P(fn)); im.load(); out = im.copy()
    for i, j in src:
        a = (i * px, j * px, (i + 1) * px, (j + 1) * px); b = ((i + DI) * px, (j + DJ) * px, (i + DI + 1) * px, (j + DJ + 1) * px)
        out.paste(im.crop(a), b[:2]); out.paste(im.crop(b), a[:2])
    for i, j in left:   # обрывок — как море вокруг
        a = (i * px, j * px, (i + 1) * px, (j + 1) * px); out.paste(im.crop((0, (NY - 1) * px, px, NY * px)), a[:2])
    out.save(P(fn), **kw)
images('map.jpg', 40, quality=90); images('mapg.jpg', 40, quality=90); images('hgt.png', 20)

# ---- JSON с координатами ----
def mvflat(a):
    for k in range(0, len(a) - 1, 2): a[k], a[k + 1] = mv(a[k], a[k + 1])
def mvwhole(a, x, y):   # весь контур целиком, по его первой точке
    if inr(x, y):
        for k in range(0, len(a) - 1, 2): a[k] += DI * TSF; a[k + 1] += DJ * TSF
def save(fn, d): json.dump(d, open(P(fn), 'w'), separators=(',', ':'), ensure_ascii=False)

d = json.load(open(P('aero.json')))
d = [a for a in d if not dst(a[3][0], a[3][1])]
for a in d: mvwhole(a[3], a[3][0], a[3][1])
save('aero.json', d)

d = json.load(open(P('areas.json')))
for a in d: a[2] = [r for r in a[2] if not dst(sum(r[0::2]) / (len(r) // 2), sum(r[1::2]) / (len(r) // 2))]
d = [a for a in d if a[2]]
for a in d:
    for r in a[2]:
        n = len(r) // 2; cx = sum(r[0::2]) / n; cy = sum(r[1::2]) / n
        if inr(cx, cy):
            for k in range(0, len(r), 2): r[k] += DI * TSF; r[k + 1] += DJ * TSF
save('areas.json', d)

for fn in ('extras.json', 'street.json'):
    d = json.load(open(P(fn)))
    d['p'] = [q for q in d['p'] if not dst(q[1], q[2])]; d['a'] = [q for q in d['a'] if not dst(q[1][0], q[1][1])]
    if 'f' in d: d['f'] = [q for q in d['f'] if not dst(q[2][0], q[2][1])]
    for q in d['p']: q[1], q[2] = mv(q[1], q[2])
    for q in d['p']:
        if q[0] == 11 and q[5:6] == ["O'Hare"]: q[1], q[2] = round((7.8 + DI) * TSF), round((11.8 + DJ) * TSF)   # подпись района — над самим аэропортом
    for q in d['a']: mvwhole(q[1], q[1][0], q[1][1])
    for q in d.get('f', []): q[2][0], q[2][1] = mv(q[2][0], q[2][1])   # подпорные стенки: первая точка, дальше смещения
    save(fn, d)

d = json.load(open(P('fences.json')))
d = [q for q in d if not dst(q[2][0], q[2][1])]
for q in d: q[2][0], q[2][1] = mv(q[2][0], q[2][1])
save('fences.json', d)

d = json.load(open(P('pitches.json')))
d = [q for q in d if not dst(q[1], q[2])]
for q in d:
    if inr(q[1], q[2]): q[1] += DI * TSF; q[2] += DJ * TSF; q[7] += DI * TSF; q[8] += DJ * TSF
save('pitches.json', d)

d = json.load(open(P('power.json'))); out = []
for h, p, ty in d:   # линия рвётся там, где одна опора переехала, а соседняя нет
    cur, ct, st = [], [], None
    for k in range(len(p) // 2):
        s = inr(p[2 * k], p[2 * k + 1]) or (2 if dst(p[2 * k], p[2 * k + 1]) else 0)
        if st is not None and s != st:
            if len(cur) >= 4: out.append([h, cur, ct])
            cur, ct = [], []
        st = s; x, y = mv(p[2 * k], p[2 * k + 1]); cur += [x, y]; ct.append(ty[k] if k < len(ty) else 0)
    if len(cur) >= 4: out.append([h, cur, ct])
out = [q for q in out if not dst(q[1][0], q[1][1])]
save('power.json', out)

d = json.load(open(P('stands.json')))
d['s'] = [q for q in d['s'] if not dst(q[0], q[1])]; d['jb'] = [q for q in d['jb'] if not dst(q[0], q[1])]
for q in d['s']: q[0], q[1] = mv(q[0], q[1])
for q in d['jb']: mvwhole(q, q[0], q[1])
save('stands.json', d)

# ---- магазины (по квадратам, координаты внутри квадрата) ----
raw = open(P('poi.bin'), 'rb').read(); gz = raw[:2] == b'\x1f\x8b'
poi = json.loads(gzip.decompress(raw) if gz else raw); np = {}
for key, L in poi.items():
    i, j = map(int, key.split('_'))
    if (i, j) in src: key = f'{i + DI}_{j + DJ}'
    elif (i, j) in left or (i, j) in moved: continue
    np[key] = L
b = json.dumps(np, separators=(',', ':'), ensure_ascii=False).encode()
open(P('poi.bin'), 'wb').write(gzip.compress(b, 9) if gz else b)

# ---- небоскрёбы издалека: номер квадрата у каждого дома ----
raw = bytearray(open(P('tall.bin'), 'rb').read()); o = 4
for _ in range(struct.unpack_from('<I', raw, 0)[0]):
    i, j, n = struct.unpack_from('<HHH', raw, o)
    if (i, j) in src: struct.pack_into('<HH', raw, o, i + DI, j + DJ)
    elif (i, j) in moved: struct.pack_into('<HH', raw, o, 0, 0)   # дом, стоявший там раньше в море, — в угол карты (там вода, он не рисуется)
    o += 14 + n * 4
open(P('tall.bin'), 'wb').write(raw)

# ---- граф дорог навигатора: точки сдвигаем, рёбра через «шов» помечаем битом 128 (игра их не использует) ----
raw = open(P('roads.bin'), 'rb').read(); gz = raw[:2] == b'\x1f\x8b'
buf = bytearray(gzip.decompress(raw) if gz else raw)
nN, nE, nG = struct.unpack_from('<iii', buf, 0); o = 12
oN = o; o += 8 * nN; oAB = o; o += 8 * nE; o += 4 * nE; oF = o; o += nE; o += (4 - o % 4) % 4; oG = o; o += 4 * nE; oGP = o
fl = []
for n in range(nN):
    x, y = struct.unpack_from('<ff', buf, oN + 8 * n); fl.append(2 if dst(x, y) else inr(x, y)); struct.pack_into('<ff', buf, oN + 8 * n, *mv(x, y))
EG = struct.unpack_from(f'<{nE}i', buf, oG)
for e in range(nE):
    a, b2 = struct.unpack_from('<ii', buf, oAB + 8 * e); g0 = EG[e]; g1 = EG[e + 1] if e + 1 < nE else nG; bad = fl[a] != fl[b2]
    for g in range(g0, g1):
        x, y = struct.unpack_from('<ff', buf, oGP + 8 * g)
        if (2 if dst(x, y) else inr(x, y)) != fl[a]: bad = True
        struct.pack_into('<ff', buf, oGP + 8 * g, *mv(x, y))
    if bad or fl[a] == 2: buf[oF + e] |= 128
# перемычки остров ↔ город для навигатора: самый близкий узел города к каждому узлу острова у «шва» (не чаще, чем раз в ~1 км)
NXY = struct.unpack_from(f'<{2 * nN}f', buf, oN); EAB = struct.unpack_from(f'<{2 * nE}i', buf, oAB); EFl = buf[oF:oF + nE]
deg = [0] * nN
for e in range(nE):
    if not EFl[e] & 128: deg[EAB[2 * e]] += 1; deg[EAB[2 * e + 1]] += 1
cell = {}
for n in range(nN):
    if fl[n] is False and deg[n]: cell.setdefault((int(NXY[2 * n] // 2000), int(NXY[2 * n + 1] // 2000)), []).append(n)
best = {}
for n in range(nN):
    if fl[n] is not True or not deg[n]: continue
    x, y = NXY[2 * n], NXY[2 * n + 1]; cx, cy = int(x // 2000), int(y // 2000)
    for i in range(cx - 1, cx + 2):
        for j in range(cy - 1, cy + 2):
            for m in cell.get((i, j), []):
                dd = ((NXY[2 * m] - x) ** 2 + (NXY[2 * m + 1] - y) ** 2) ** .5
                k = (int((x + NXY[2 * m]) / 2 // 8000), int((y + NXY[2 * m + 1]) / 2 // 8000))
                if dd < 2400 and (k not in best or dd < best[k][0]): best[k] = (dd, n, m)
add = list(best.values()); print('перемычек дорог', len(add))
nE2 = nE + len(add)
EL = list(struct.unpack_from(f'<{nE}f', buf, oAB + 8 * nE)); EG2 = list(EG)
out = bytearray(struct.pack('<iii', nN, nE2, nG)) + buf[oN:oN + 8 * nN]
out += buf[oAB:oAB + 8 * nE] + b''.join(struct.pack('<ii', n, m) for _, n, m in add)
out += struct.pack(f'<{nE2}f', *EL, *[dd for dd, _, _ in add])
out += bytes(EFl) + bytes(len(add)); out += bytes((4 - len(out) % 4) % 4)
out += struct.pack(f'<{nE2}i', *EG2, *[nG] * len(add)) + buf[oGP:oGP + 8 * nG]
buf = out
open(P('roads.bin'), 'wb').write(gzip.compress(bytes(buf), 9) if gz else bytes(buf))

idx['k'] = ''.join(K); idx['mv'] = [C1, R1, DI, DJ]
json.dump(idx, open(P('index.json'), 'w'))
print('готово')
