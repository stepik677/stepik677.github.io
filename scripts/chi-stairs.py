#!/usr/bin/env python3
"""Лестницы Чикаго (OSM highway=steps) → cars/chi/stairs.json — трамплины-лестницы в игре.

Источник: Overture Maps (тема transportation, сегменты class=steps; данные OpenStreetMap, ODbL),
публичное хранилище S3 overturemaps-us-west-2. Читаются только нужные группы строк parquet (по bbox),
запросами Range — весь набор (~70 ГБ) не качается.

Запуск:  pip install pyarrow shapely
         python3 scripts/chi-stairs.py [release] > /dev/null     (по умолчанию — последний выпуск)
Пишет cars/chi/stairs.json: {"src": ..., "s": [[lat0*1e6, lon0*1e6, lat1*1e6, lon1*1e6], ...]}
— концы лестницы целыми (микроградусы). Какой конец внизу, игра решает сама (ближе к улице — низ),
высота и длина трамплина тоже считаются в игре (chwPrepare, раздел «Лестницы-трамплины» в docs/chicago.md).

Отбор:
- только лестницы на уровне земли (level пустой или 0) — на мостах и в переходах не берём;
- куски одной лестницы (общий конец, почти по прямой) склеиваются;
- длина от 2,5 до 40 м; ближе 6 м к уже взятой — пропуск.
"""
import io, json, math, os, re, ssl, sys, urllib.request
import concurrent.futures as cf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDX = json.load(open(os.path.join(ROOT, 'cars/chi/index.json')))
W = IDX['lon0']; N = IDX['lat0']; E = W + IDX['nx'] * IDX['ts'] / IDX['kx']; S = N - IDX['ny'] * IDX['ts'] / IDX['ky']
CA = '/root/.ccr/ca-bundle.crt'
CTX = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()
BASE = 'https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/'


class RF(io.RawIOBase):                     # файл по HTTP с чтением кусками (Range)
    def __init__(s, key, size): s.u = BASE + key; s.size = size; s.pos = 0
    def readable(s): return True
    def seekable(s): return True
    def tell(s): return s.pos
    def seek(s, o, w=0):
        s.pos = o if w == 0 else s.pos + o if w == 1 else s.size + o; return s.pos
    def read(s, n=-1):
        n = s.size - s.pos if n < 0 else min(n, s.size - s.pos)
        if n <= 0: return b''
        err = None
        for _ in range(5):
            try:
                r = urllib.request.Request(s.u, headers={'Range': f'bytes={s.pos}-{s.pos + n - 1}'})
                d = urllib.request.urlopen(r, context=CTX, timeout=120).read(); s.pos += len(d); return d
            except Exception as e: err = e
        raise err
    def readinto(s, b):
        d = s.read(len(b)); b[:len(d)] = d; return len(d)


def ls(prefix):
    s = urllib.request.urlopen(BASE + '?list-type=2&delimiter=/&prefix=' + prefix, context=CTX).read().decode()
    return s


def main():
    import pyarrow.parquet as pq, pyarrow.compute as pc, shapely.wkb as wkb
    rel = sys.argv[1] if len(sys.argv) > 1 else sorted(re.findall(r'<Prefix>release/([^/<]+)/</Prefix>', ls('release/')))[-1]
    keys = re.findall(r'<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>', ls(f'release/{rel}/theme=transportation/type=segment/'))
    print(rel, len(keys), 'files', file=sys.stderr)

    def st(rg, name):
        for c in range(rg.num_columns):
            col = rg.column(c)
            if col.path_in_schema == name and col.statistics is not None and col.statistics.has_min_max: return col.statistics.min, col.statistics.max

    def one(kv):
        pf = pq.ParquetFile(RF(kv[0], int(kv[1]))); md = pf.metadata; out = []
        for i in range(md.num_row_groups):
            rg = md.row_group(i); a, b, c, d = st(rg, 'bbox.xmin'), st(rg, 'bbox.xmax'), st(rg, 'bbox.ymin'), st(rg, 'bbox.ymax')
            if not (a and b and c and d) or a[0] > E or b[1] < W or c[0] > N or d[1] < S: continue
            t = pf.read_row_group(i, columns=['class', 'geometry', 'bbox', 'level_rules'])
            bb = t.column('bbox').combine_chunks()
            m = pc.and_(pc.and_(pc.greater_equal(bb.field('xmin'), W), pc.less_equal(bb.field('xmax'), E)), pc.and_(pc.greater_equal(bb.field('ymin'), S), pc.less_equal(bb.field('ymax'), N)))
            t = t.filter(m); t = t.filter(pc.equal(t.column('class'), 'steps'))
            for r in t.to_pylist():
                lv = r['level_rules'] or []
                if any(q.get('value') for q in lv): continue          # мост, эстакада, переход — не на земле
                g = wkb.loads(r['geometry'])
                if g.geom_type == 'LineString': out.append([(y, x) for x, y in g.coords])
        return out

    lines = []
    with cf.ThreadPoolExecutor(12) as ex:
        for o in ex.map(one, keys): lines += o
    print('steps', len(lines), file=sys.stderr)

    kx, ky = IDX['kx'], IDX['ky']
    dist = lambda a, b: math.hypot((a[1] - b[1]) * kx, (a[0] - b[0]) * ky)
    key = lambda p: (round(p[0], 5), round(p[1], 5))
    ends = {}
    for i, l in enumerate(lines):
        for e in (0, -1): ends.setdefault(key(l[e]), []).append(i)
    used = [False] * len(lines); segs = []
    for i, l in enumerate(lines):                     # склейка цепочек: идём от куска в обе стороны, пока конец общий ровно у двух
        if used[i]: continue
        used[i] = True; pts = list(l)
        for side in (0, 1):
            while True:
                p = pts[-1] if side == 0 else pts[0]; L = [j for j in ends.get(key(p), []) if not used[j]]
                if len(L) != 1 or len(ends.get(key(p), [])) != 2: break
                j = L[0]; used[j] = True; q = lines[j]
                q = q if key(q[0]) == key(p) else q[::-1]
                pts = pts + q[1:] if side == 0 else q[::-1][:-1] + pts
        tot = sum(dist(pts[k], pts[k + 1]) for k in range(len(pts) - 1))
        if dist(pts[0], pts[-1]) >= .8 * tot: segs.append((pts[0], pts[-1]))
        else: segs += [(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
    out = []; grid = {}
    for a, b in sorted(segs, key=lambda s: -dist(*s)):
        L = dist(a, b)
        if L < 2.5 or L > 40: continue
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); gc = (int(m[0] * 1e4), int(m[1] * 1e4))
        if any(dist(m, q) < 6 for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in grid.get((gc[0] + di, gc[1] + dj), [])): continue
        grid.setdefault(gc, []).append(m)
        out.append([round(a[0] * 1e6), round(a[1] * 1e6), round(b[0] * 1e6), round(b[1] * 1e6)])
    print('stairs', len(out), file=sys.stderr)
    json.dump({'src': f'OpenStreetMap highway=steps via Overture Maps {rel} (ODbL)', 's': out}, open(os.path.join(ROOT, 'cars/chi/stairs.json'), 'w'), separators=(',', ':'))


if __name__ == '__main__':
    main()
