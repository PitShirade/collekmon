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
# ---- Alternate Art (da nomi TCGplayer via tcgcsv) e Trainer/Galarian Gallery ----
import unicodedata
def norm(t):
    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()
sets_en = get(API + '/en/sets')
set_by_name = {norm(x['name']): x['id'] for x in sets_en}
def set_cards(lang, sid):
    try: return {c['localId'].lstrip('0') or '0': c for c in get(f"{API}/{lang}/sets/{sid}")['cards']}
    except Exception: return {}
def add(c_en, c_it, code, sid):
    if c_en['id'] in en or any(r[0] == c_en['id'] for r in out): return False
    path = re.sub(r'^https?://assets\.tcgdex\.net/[^/]+/', '', c_en['image']) if c_en.get('image') else ''
    out.append([c_en['id'], c_en['name'], (c_it or c_en)['name'], code, c_en['localId'], sid, path]); return True
TCG = 'https://tcgcsv.com/tcgplayer/3/'
groups = get(TCG + 'groups')['results']
n_alt = 0; unmatched = []
for g in groups:
    nm = re.sub(r'^(SWSH\d*|SM|SV\d*|XY|BW|ME\d*)\s*[:\-]\s*', '', g['name']).strip()
    sid = set_by_name.get(norm(nm))
    prods = [p for p in get(f"{TCG}{g['groupId']}/products")['results'] if re.search(r'Alternate (Full )?Art', p['name'])]
    if not prods: continue
    if not sid: unmatched += [(g['name'], p['name']) for p in prods]; continue
    cen, cit = set_cards('en', sid), set_cards('it', sid)
    for p in prods:
        ext = {e['name']: e['value'] for e in p.get('extendedData', [])}
        num = (ext.get('Number') or '').split('/')[0].lstrip('0')
        c = cen.get(num)
        if c and norm(re.sub(r'\(.*?\)', '', p['name'])) == norm(c['name']):
            n_alt += add(c, cit.get(num), 'ALT', sid)
        else: unmatched.append((g['name'], p['name'], num, c and c['name']))
n_tg = 0
for x in sets_en:
    if re.search(r'(tg|gg)$', x['id']):
        cen, cit = set_cards('en', x['id']), set_cards('it', x['id'])
        for k, c in cen.items(): n_tg += add(c, cit.get(k), 'TG', x['id'])
# lista manuale (tools/extra.json): carte a tutta carta che i dati non distinguono dalle normali
extra = json.load(open(os.path.join(ROOT, 'tools', 'extra.json'), encoding='utf-8'))
n_extra = 0
for cid, code in extra.items():
    try:
        ce = get(f"{API}/en/cards/{cid}")
        try: ci = get(f"{API}/it/cards/{cid}")
        except Exception: ci = None
        sid = cid[:cid.rindex('-')]
        n_extra += add(ce, ci, code, sid)
    except Exception as e: print('extra non trovata', cid, e)
print('extra manuali', n_extra)
print('alternate art', n_alt, 'gallery', n_tg, 'non agganciate', len(unmatched))
for u in unmatched[:15]: print('  ', u)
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
# ---- Immagini Trainer/Galarian Gallery (assenti su TCGdex): CDN di pokemontcg.io, ridotte in WebP ----
from PIL import Image
import io as _io
def dlgal(r):
    f = os.path.join(ROOT, 'img', 'en', r[0] + '.webp')
    if os.path.exists(f) and os.path.getsize(f) > 500: return None
    sid = r[5].replace('swsh12.5gg', 'swsh12pt5gg')
    try:
        im = Image.open(_io.BytesIO(get(f"https://images.pokemontcg.io/{sid}/{r[4]}.png", raw=True))).convert('RGB')
        im.thumbnail((245, 342)); im.save(f, 'WEBP', quality=80); return None
    except Exception as e: return (r[0], str(e))
with ThreadPoolExecutor(8) as ex: gf = [x for x in ex.map(dlgal, [r for r in out if r[3] == 'TG']) if x]
print('gallery immagini fallite', len(gf), gf[:5])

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
