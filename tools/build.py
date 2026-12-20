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
# ---- Pokédex (nomi it/en + sprite) da PokeAPI ----
import csv, io
PB = 'https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/'
def rows(name): return list(csv.DictReader(io.StringIO(get(PB + name, raw=True).decode('utf-8'))))
names = {}
for r in rows('pokemon_species_names.csv'):
    if r['local_language_id'] in ('8', '9'): names.setdefault(int(r['pokemon_species_id']), {})[r['local_language_id']] = r['name']
ids = sorted(int(r['id']) for r in rows('pokemon_species.csv'))
def wre(n): return re.compile(r'(?<![\w])' + re.escape(n) + r'(?![\w])', re.I)
dexo = []
for i in ids:
    en_n = names[i]['9']; it_n = names[i].get('8', en_n)
    res = {wre(en_n), wre(it_n)}
    cnt = sum(1 for r in out if any(x.search(r[1]) or x.search(r[2]) for x in res))
    dexo.append([i, en_n, it_n, cnt])
json.dump(dexo, open(os.path.join(ROOT, 'data', 'pokedex.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
os.makedirs(os.path.join(ROOT, 'img', 'dex'), exist_ok=True)
def dlsprite(i):
    f = os.path.join(ROOT, 'img', 'dex', f'{i}.png')
    if os.path.exists(f) and os.path.getsize(f) > 100: return None
    try:
        data = get(f'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/{i}.png', raw=True)
        open(f, 'wb').write(data)
    except Exception as e: return (i, str(e))
with ThreadPoolExecutor(12) as ex: sf = [x for x in ex.map(dlsprite, ids) if x]
print('pokedex', len(dexo), 'con carte', sum(1 for d in dexo if d[3]), 'sprite fallite', len(sf))

# elenco file per il precaching offline
imgs = sorted(f'img/{l}/{f}' for l in ('it', 'en', 'dex') for f in os.listdir(os.path.join(ROOT, 'img', l)) if f.endswith(('.webp', '.png')))
json.dump(imgs, open(os.path.join(ROOT, 'data', 'images.json'), 'w'), separators=(',', ':'))
print('precache', len(imgs))
