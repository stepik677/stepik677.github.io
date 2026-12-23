#!/usr/bin/env python3
"""Лимассол, шаг 1: скачать из открытых данных слои карты и рельеф в папку RAW.
   python3 scripts/limassol/fetch.py <RAW>      (нужны pyarrow, requests)
Источник: Overture Maps (OpenStreetMap © участники OSM, ODbL; Microsoft ML Buildings, ODbL) и рельеф Mapzen/Tilezen (SRTM)."""
import io, os, pickle, re, sys
from concurrent.futures import ThreadPoolExecutor as TP
import pyarrow.compute as pc, pyarrow.parquet as pq, requests
H, REL = 'https://overturemaps-us-west-2.s3.amazonaws.com/', os.environ.get('OVERTURE', '2026-12-16.0')
X0, X1, Y0, Y1 = 32.83, 33.185, 34.535, 34.775
s = requests.Session(); s.mount('https://', requests.adapters.HTTPAdapter(pool_maxsize=64, max_retries=4))
LAYERS = {
 'buildings': ('buildings/type=building', 'names,height,min_height,num_floors,subtype,class,facade_color,sources,has_parts'),
 'parts': ('buildings/type=building_part', 'names,height,min_height,num_floors,facade_color,building_id'),
 'seg': ('transportation/type=segment', 'id,names,subtype,class,subclass,connectors,width_rules,level_rules,access_restrictions,road_flags,road_surface'),
 'places': ('places/type=place', 'names,basic_category,confidence,taxonomy,operating_status'),
 'land_use': ('base/type=land_use', 'names,subtype,class,source_tags'),
 'water': ('base/type=water', 'names,subtype,class,is_salt'),
 'land': ('base/type=land', 'names,subtype,class,source_tags'),
 'infra': ('base/type=infrastructure', 'names,subtype,class,height,source_tags'),
 'div': ('divisions/type=division', 'names,subtype,class,population'),
}
class F(io.RawIOBase):                                   # файл по HTTP Range
    def __init__(f, k, n): f.k, f.n, f.p = k, n, 0
    def readable(f): return True
    def seekable(f): return True
    def tell(f): return f.p
    def seek(f, o, w=0): f.p = o if w == 0 else f.p + o if w == 1 else f.n + o; return f.p
    def read(f, n=-1):
        if n < 0: n = f.n - f.p
        if n <= 0: return b''
        r = s.get(H + f.k, headers={'Range': f'bytes={f.p}-{min(f.n, f.p + n) - 1}'}, timeout=120); r.raise_for_status()
        f.p += len(r.content); return r.content
def ls(p):
    out, t = [], None
    while True:
        r = s.get(H, params={'list-type': 2, 'prefix': p, **({'continuation-token': t} if t else {})}, timeout=60); r.raise_for_status()
        out += [(k, int(n)) for k, n in re.findall(r'<Key>(.*?)</Key>.*?<Size>(\d+)</Size>', r.text)]
        m = re.search(r'<NextContinuationToken>(.*?)<', r.text)
        if not m: return out
        t = m[1]
def hits(a):
    md = pq.ParquetFile(F(*a)).metadata; ix = {md.schema.column(i).path: i for i in range(md.num_columns)}; g = []
    for i in range(md.num_row_groups):
        st = lambda c: md.row_group(i).column(ix['bbox.' + c]).statistics
        if st('xmin').min <= X1 and st('xmax').max >= X0 and st('ymin').min <= Y1 and st('ymax').max >= Y0: g.append(i)
    return a, g
def layer(raw, n):
    p, cols = LAYERS[n]; out = []
    with TP(16) as ex: hs = [h for h in ex.map(hits, ls(f'release/{REL}/theme={p}/')) if h[1]]
    for a, g in hs:
        T = pq.ParquetFile(F(*a)).read_row_groups(g, columns=cols.split(',') + ['geometry', 'bbox']); b = T['bbox'].combine_chunks(); f = lambda c: pc.struct_field(b, c)
        m = pc.and_(pc.and_(pc.less_equal(f('xmin'), X1), pc.greater_equal(f('xmax'), X0)), pc.and_(pc.less_equal(f('ymin'), Y1), pc.greater_equal(f('ymax'), Y0)))
        out += T.filter(m).drop_columns(['bbox']).to_pylist()
    pickle.dump(out, open(f'{raw}/{n}.pkl', 'wb')); print(n, len(out), flush=True)
if __name__ == '__main__':
    raw = sys.argv[1]; os.makedirs(raw, exist_ok=True)
    for t in ('N34E032', 'N34E033'):
        open(f'{raw}/{t}.hgt.gz', 'wb').write(s.get(f'https://s3.amazonaws.com/elevation-tiles-prod/skadi/N34/{t}.hgt.gz', timeout=120).content)
    with TP(4) as ex: list(ex.map(lambda n: layer(raw, n), LAYERS))
