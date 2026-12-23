# Pictures for an icon, found by a game's title: SteamGridDB (with the user's key), then the pages of GOG and Steam. Only when the user asks.
import io, json, os, re, unicodedata, urllib.error, urllib.parse, urllib.request
from dataclasses import dataclass

TIMEOUT, LARGEST, SIDE = 15, 25 << 20, 2048
HOSTS = ('.gog-statics.com', '.steamstatic.com', '.steamgriddb.com')   # where pictures come from
APIS = ('www.steamgriddb.com', 'catalog.gog.com', 'api.gog.com', 'store.steampowered.com', 'api.steamcmd.net')
GRIDDB = 'https://www.steamgriddb.com/api/v2/'
GRIDDB_FILTER = '?dimensions=1024x1024,512x512&types=static&nsfw=false&humor=false&limit=8'


@dataclass
class Art:
    store: str
    title: str
    url: str
    rank: int   # the lowest is best for an icon: 0 square without a logo, 1-2 wide pictures of the characters, 3 and up with a logo


class KeyRejected(OSError):
    pass


def allowed(url, hosts=HOSTS + APIS):
    a = urllib.parse.urlsplit(url); h = a.hostname or ''
    return a.scheme == 'https' and any(h.endswith(x) if x.startswith('.') else h == x for x in hosts)


class _SameRules(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl): raise ValueError(f'redirected to an unknown address: {urllib.parse.urlsplit(newurl).hostname}')
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new and urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname: new.remove_header('Authorization')
        return new


def download(url, headers=()):
    if not allowed(url): raise ValueError(f'unknown address: {urllib.parse.urlsplit(url).hostname}')
    with urllib.request.build_opener(_SameRules).open(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', **dict(headers)}), timeout=TIMEOUT) as r: data = r.read(LARGEST + 1)
    if len(data) > LARGEST: raise ValueError('the picture is too large')
    return data


def words(title):
    return re.findall(r'\w+', unicodedata.normalize('NFKC', re.sub(r"\(.*?\)|[®™©'’]", ' ', title)).lower())


def similarity(title, found):
    """2 for the same title, 1 for the same with a subtitle, 0 for another game: a further number is another game, and so is a demo"""
    a, b = words(title), words(found)
    if not a or not b or 'demo' in b: return 0
    if ''.join(a) == ''.join(b): return 2
    short, long = sorted((a, b), key=len); rest = long[len(short):]
    return int(bool(rest) and long[:len(short)] == short and not re.fullmatch(r'\d+|[ivx]+', rest[0]))


def best(title, results):   # results: [(id, title)] → the one that fits best, None when none does
    score, _, hit = max(((similarity(title, t), -i, (n, t)) for i, (n, t) in enumerate(results)), default=(0, 0, None))
    return hit if score else None


def _griddb_ask(path, key):
    try: return json.loads(download(GRIDDB + path, {'Authorization': f'Bearer {key}'}))['data']
    except urllib.error.HTTPError as e:
        if e.code in (401, 403): raise KeyRejected('SteamGridDB does not accept the key') from e
        raise


def check_key(key):
    if not re.fullmatch(r'[0-9A-Za-z]{16,128}', key): raise KeyRejected('this is not a key of SteamGridDB')
    _griddb_ask('search/autocomplete/chrono', key)


def _griddb(title, key):
    if not key: return []
    hit = best(title, [(str(g['id']), g['name']) for g in _griddb_ask('search/autocomplete/' + urllib.parse.quote(title, safe=''), key)])
    if not hit: return []
    clean = _griddb_ask(f'grids/game/{hit[0]}{GRIDDB_FILTER}&styles=no_logo', key)
    more = _griddb_ask(f'grids/game/{hit[0]}{GRIDDB_FILTER}', key) if len(clean) < 4 else []
    ids = {p['id'] for p in clean}
    return [Art('SteamGridDB', hit[1], p['url'], r) for p, r in ([(p, 0) for p in clean] + [(p, 3) for p in more if p['id'] not in ids])[:8]]


def _gog(title, key):
    q = urllib.parse.quote(title)
    hit = best(title, [(str(p['id']), p['title']) for p in json.loads(download(f'https://catalog.gog.com/v1/catalog?limit=20&productType=in:game&query=like:{q}'))['products']])
    if not hit: return []
    links = json.loads(download(f'https://api.gog.com/v2/games/{hit[0]}'))['_links']
    return [Art('GOG', hit[1], links[n]['href'], r) for n, r in (('galaxyBackgroundImage', 1), ('boxArtImage', 4)) if links.get(n, {}).get('href')]


def _steam(title, key):
    hit = best(title, [(str(i['id']), i['name']) for i in json.loads(download(f'https://store.steampowered.com/api/storesearch/?l=english&cc=US&term={urllib.parse.quote(title)}'))['items']])
    if not hit: return []
    assets = json.loads(download(f'https://api.steamcmd.net/v1/info/{hit[0]}'))['data'][hit[0]]['common'].get('library_assets_full', {})
    return [Art('Steam', hit[1], f'https://shared.steamstatic.com/store_item_assets/steam/apps/{hit[0]}/{f.get("english") or next(iter(f.values()))}', r)
            for n, r in (('library_hero', 2), ('library_capsule', 5)) if (f := assets.get(n, {}).get('image'))]


def find(title, key='', log=lambda s: None):
    """The pictures of a game, the best for an icon first. One source may fail; OSError when all that answered nothing failed"""
    short, found, errors = re.split(r' - |: | – | ~', title)[0], [], []
    for source in (_griddb, _gog, _steam):
        try: found += source(title, key) or (source(short, key) if short != title else [])
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as e: errors.append(e); log(f'a source of pictures failed: {source.__name__[1:]}: {e}')
    if errors and not found: raise OSError(f'no pictures: {errors[0]}')
    return sorted(found, key=lambda a: a.rank)


def load(art):
    """The picture as PNG, at most SIDE pixels long, and the square of it to propose: (png, [left, top, side])"""
    from PIL import Image
    if not allowed(art.url, HOSTS): raise ValueError('unknown address of a picture')
    im = Image.open(io.BytesIO(download(art.url)))
    if im.width * im.height > 64 << 20: raise ValueError('the picture is too large')
    im = im.convert('RGB'); im.thumbnail((SIDE, SIDE))
    out = io.BytesIO(); im.save(out, 'PNG')
    return out.getvalue(), liveliest_square(im)


def liveliest_square(im):
    """[left, top, side] of the largest square with the most detail: backgrounds are calm, characters are not"""
    side, long = min(im.size), max(im.size)
    if side == long: return [0, 0, side]
    wide, n = im.width > im.height, 48   # strips of the short side; the long side in the same scale
    m = max(n + 1, round(long * n / side)); px = im.convert('RGB').resize((m, n) if wide else (n, m)); at = px.load()
    get = (lambda a, c: at[a, c]) if wide else (lambda a, c: at[c, a])
    detail = [sum(abs(x - y) for c in range(n - 1) for o in (get(a + 1, c), get(a, c + 1)) for x, y in zip(get(a, c), o)) for a in range(m - 1)]
    weight = [min(1, 4 * min(i + 1, n - i) / n) for i in range(n)]   # detail at the edge of the square counts less
    start = max(range(m - n), key=lambda s: sum(d * w for d, w in zip(detail[s:s + n], weight)))
    off = min(round(start * long / m), long - side)
    return [off, 0, side] if wide else [0, off, side]


# ---- the user's key, in a file of its own that only they can read ----
def read_key(path):
    try: return path.read_text(encoding='utf-8').strip()
    except OSError: return ''


def save_key(path, key):
    if not key: path.unlink(missing_ok=True); return
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix('.tmp'); tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f: f.write(key + '\n')
    tmp.replace(path)
