"""Scarica catalogo AR/SAR e immagini da TCGdex nella cartella dell'app.
Rilancia questo script quando escono nuovi set: python tools/build.py"""
import json, os, re, sys, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = 'https://api.tcgdex.net/v2'
def get(u, raw=False):
    for _ in range(4):
        try:
            d = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'collekmon-build'}), timeout=60).read()
            return d if raw else json.loads(d)
        except Exception as e:
            err = e
    raise err
def cards(lang, rar):
    return get(f"{API}/{lang}/cards?rarity=eq:{urllib.parse.quote(rar)}")
sets = {s['id']: [s['name'], i] for i, s in enumerate(get(API + '/en/sets'))}
en = {}; 
for code, r in (('AR', 'Illustration rare'), ('SAR', 'Special illustration rare')):
    for c in cards('en', r): en[c['id']] = (c, code)
it = {}
for r in ('Rara illustrazione', 'Rara illustrazione speciale'):
    for c in cards('it', r): it[c['id']] = c
out = []
for id_, (c, code) in en.items():
    sid = id_[:id_.rindex('-')]
    path = re.sub(r'^https?://assets\.tcgdex\.net/[^/]+/', '', c['image']) if c.get('image') else ''
    out.append([id_, c['name'], it.get(id_, c)['name'], code, c['localId'], sid, path])
used = {r[5] for r in out}
json.dump({'sets': {k: v for k, v in sets.items() if k in used}, 'cards': out},
          open(os.path.join(ROOT, 'data', 'catalog.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
def dl(job):
    lang, id_, path = job
    f = os.path.join(ROOT, 'img', lang, id_ + '.webp')
    if os.path.exists(f) and os.path.getsize(f) > 500: return None
    try:
        data = get(f"https://assets.tcgdex.net/{lang}/{path}/low.webp", raw=True)
        open(f, 'wb').write(data); return None
    except Exception as e:
        return (lang, id_, str(e))
jobs = [(l, r[0], r[6]) for r in out if r[6] for l in ('it', 'en')]
with ThreadPoolExecutor(12) as ex:
    fails = [x for x in ex.map(dl, jobs) if x]
print('carte', len(out), 'immagini', len(jobs), 'fallite', len(fails))
for f in fails[:20]: print(f)
# elenco file per il precaching offline
imgs = sorted(f'img/{l}/{f}' for l in ('it', 'en') for f in os.listdir(os.path.join(ROOT, 'img', l)) if f.endswith('.webp'))
json.dump(imgs, open(os.path.join(ROOT, 'data', 'images.json'), 'w'), separators=(',', ':'))
print('precache', len(imgs))
