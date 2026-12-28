# The games the window shows: the folders of .gamedump/ (one per game: its dumps, and the ports made of them). It adds hard links and new folders, and deletes nothing
# but the links it has just made.
import errno, json, os, re, secrets, subprocess, threading, zipfile
from pathlib import Path

from gui.mac import options
from gui.mac.porter_cli import PorterError
from porter.dumps import ALL_EXTS
from porter.paths import REPO

DUMPS = tuple('.' + e for e in ALL_EXTS)
MANIFEST = 'nx2a-data.json'


class AddError(Exception):
    def __init__(self, message, reason): super().__init__(message); self.reason = reason


def games_folder():
    """.gamedump/ of the main checkout, also from a worktree (AGENTS.md); NX2A_GAMES names another one"""
    if e := os.environ.get('NX2A_GAMES'): return Path(e)
    try: common = subprocess.run(['git', '-C', str(REPO), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired): common = ''
    return (Path(common).parent if common.endswith('/.git') else REPO) / '.gamedump'


class Store:
    """What the app remembers between two starts, in one JSON file"""

    def __init__(self, path):
        self.path, self.lock = path, threading.RLock()
        try: self.data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError): self.data = {}
        if not isinstance(self.data, dict): self.data = {}

    def get(self, table, key, default=None):
        with self.lock: return self.data.get(table, {}).get(key, default)

    def set(self, table, key, value):
        with self.lock:
            t = self.data.setdefault(table, {})
            if value is None: t.pop(key, None)
            else: t[key] = value
            self.path.parent.mkdir(parents=True, exist_ok=True); tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding='utf-8'); tmp.replace(self.path)


def is_dump(p): return p.suffix.lower() in DUMPS and not p.name.startswith('.') and p.is_file()


def read_json(p):
    try: d = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
    return d if isinstance(d, dict) else None


def is_switch2(title_id): return str(title_id or '').startswith('04')   # a Switch 2 game: ported with an engine of its own, which has not every option


def bare_title(name):   # "Game [0100…][v0](eShop).nsp" → "Game"
    return re.sub(r'\s+', ' ', re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', re.sub(r'\.(nsp|nsz|xci|xcz|nup)$', '', name, flags=re.I))).strip() or name


class Library:
    """inspect(folder) is `porter inspect --json` (a PorterError says why a folder holds no game); answers keeps its results"""

    def __init__(self, root, store, answers, inspect):
        self.root, self.store, self.answers, self.inspect, self.adding = root, store, answers, inspect, threading.Lock()

    def folder(self, game):
        """The folder of a game the window named: one directly in the library, nothing else"""
        p = self.root / game
        if not game or p.name != game or game.startswith('.') or not p.is_dir(): raise KeyError(game)
        return p

    def dumps(self, d):
        out = []
        for p in sorted(d.iterdir()):
            if is_dump(p): s = p.stat(); out.append([p.name, s.st_size, s.st_mtime_ns])
        return out

    def ports(self, d):
        """The finished ports in a game's folder, the newest first: the APK and the data pack beside it"""
        out = []
        for m in d.glob(f'*-data/{MANIFEST}'):
            apk, man = m.parent.with_name(m.parent.name.removesuffix('-data') + '.apk'), read_json(m)
            if not man or not apk.is_file(): continue
            out.append({'name': apk.name, 'apk': str(apk), 'data': str(m.parent), 'title': man.get('name', ''), 'titleID': man.get('title_id', ''), 'package': man.get('package', ''), 'version': man.get('version', ''),
                        'display': man.get('display', ''), 'language': man.get('language', ''), 'made': man.get('made', ''), 'bytes': (man.get('bytes') or 0) + apk.stat().st_size})
        return sorted(out, key=lambda p: p['made'], reverse=True)

    def port(self, game):   # the one the window works with: the user's choice, else the newest
        have = self.ports(self.folder(game)); want = self.store.get('port', game)
        return next((p for p in have if p['name'] == want), have[0] if have else None)

    def options(self, game): return dict(self.store.get('options', game, {}))

    def set_option(self, game, name, value):
        self.folder(game); value = options.checked(name, value); now = self.options(game)
        now.pop(name, None)
        if value is not None: now[name] = value
        self.store.set('options', game, now or None)

    def built(self, game, cfg, dumps):   # after a successful port
        p = next(iter(self.ports(self.folder(game))), None)
        if p: self.store.set('port', game, p['name']); self.store.set('builds', f'{game}/{p["name"]}', {'made': p['made'], 'dumps': dumps, 'options': options.fingerprint(self.options(game), cfg, is_switch2(p['titleID']))})

    def outdated(self, game, port, dumps, info, cfg):
        """Why a port is not what a port now would be: 'files', 'options', 'version', or None"""
        chosen, was = self.options(game), self.store.get('builds', f'{game}/{port["name"]}')
        if was and was.get('made') == port['made']:
            if dumps and was.get('dumps') != dumps: return 'files'
            return 'options' if was.get('options') != json.loads(json.dumps(options.fingerprint(chosen, cfg, is_switch2(port['titleID'])))) else None
        # made in a terminal: only the version is known
        want = chosen.get('version') or (info or {}).get('pack')
        if want and port['version'] and want != port['version']: return 'version'
        return 'options' if options.port_args(chosen, cfg, is_switch2(port['titleID'])) else None

    def entry(self, d, cfg):
        game, dumps, ports = d.name, self.dumps(d), self.ports(d)
        chosen = self.options(game)
        out = {'name': game, 'title': bare_title(game), 'folder': str(d), 'dumps': [n for n, _, _ in dumps], 'dumpBytes': sum(s for _, s, _ in dumps), 'ports': ports, 'options': chosen,
               'state': 'none', 'info': None, 'error': '', 'port': None, 'outdated': None}
        info = None
        if dumps:
            key = ('inspect', game, json.dumps(dumps), cfg.get('keys', ''))
            got = self.answers.get(key, lambda: self.inspect(d), max_age=None)
            if isinstance(got, Exception): out.update(state='error', error=str(got))
            elif got is None: out['state'] = 'reading'
            else:
                info = got; android = info.get('android') or {}
                out.update(state='ok', title=info.get('name') or out['title'],
                           info={'titleID': info['title_id'], 'switch2': is_switch2(info['title_id']), 'needsKeys': any(not n.lower().endswith('.nup') for n, _, _ in dumps), 'supported': info['supported'], 'experimental': bool(info.get('experimental')), 'status': android.get('status', ''), 'tested': android.get('tested', ''),
                                 'package': android.get('package', ''), 'reason': info.get('reason', ''), 'pack': info.get('pack') or '', 'versions': info.get('versions') or [],
                                 'display': (info.get('registered') or {}).get(info.get('pack')) or '', 'updates': len(info['updates']), 'dlc': len(info['dlc']), 'compressed': len(info.get('compressed') or [])})
        want = self.store.get('port', game)
        port = next((p for p in ports if p['name'] == want), ports[0] if ports else None)
        if port:
            out['port'] = port['name']; out['outdated'] = self.outdated(game, port, dumps, info, cfg)
            if not dumps: out['title'] = port['title'] or out['title']
        if chosen.get('appName'): out['title'] = chosen['appName']
        out['icon'] = self.icon_stamp(chosen, port)
        return out

    def entries(self, cfg):
        out = []
        if self.root.is_dir():
            for d in sorted(self.root.iterdir(), key=lambda p: p.name.lower()):
                if d.name.startswith('.') or not d.is_dir(): continue
                try: e = self.entry(d, cfg)
                except OSError: continue   # it is being moved or deleted just now
                if e['dumps'] or e['ports']: out.append(e)
        return sorted(out, key=lambda e: e['title'].lower())

    # ---- the icon ----
    def icon_stamp(self, chosen, port):   # changes when the picture does
        for p in (chosen.get('icon'), port and port['apk']):
            if p and Path(p).is_file(): return f'{p} {Path(p).stat().st_mtime_ns}'
        return ''

    def icon(self, game):
        """The picture the app has or will have: the chosen one, else the port's own out of its APK, None before the first port"""
        chosen, port = self.options(game).get('icon'), self.port(game)
        try:
            if chosen and Path(chosen).is_file(): return Path(chosen).read_bytes()
            if port:
                with zipfile.ZipFile(port['apk']) as z: return z.read('res/drawable-nodpi-v4/icon.png')
        except (OSError, KeyError, zipfile.BadZipFile): pass
        return None

    # ---- adding games ----
    def add(self, paths, selected=None):
        """Dropped dumps, or folders of them, as hard links in .gamedump/<game>/ → the game's name. An update or DLC alone joins the game that has its title ID, or
        completes the selected one. Nothing is copied: another volume is refused"""
        with self.adding:
            root = self.root.resolve(); files = []
            for p in map(Path, paths):
                p = p.resolve()
                if root in p.parents: return p.relative_to(root).parts[0]   # already here
                if p == root or p in root.parents: raise AddError(f'{p}: holds the games folder itself', 'no_dump')
                files += [f for f in sorted(p.rglob('*')) if is_dump(f)] if p.is_dir() else [p] if is_dump(p) else []
            if not files: raise AddError('no NSP, XCI, NSZ, XCZ or NUP file', 'no_dump')
            self.root.mkdir(parents=True, exist_ok=True)
            stage = self.root / f'.adding-{secrets.token_hex(4)}'; stage.mkdir(); links = []
            try:
                for f in files: self._link(f, stage / f.name, links)
                info = self._identify(stage, links, selected)
                target = self._game_with(info['title_id'])
                if target is None:
                    base = next((f for f in files if f.name == info.get('base')), files[0])
                    name = re.sub(r'[\s/:\\\0]+', ' ', info.get('name') or bare_title(base.name)).strip(' .') or info['title_id']
                    target = self.root / name
                    if target.exists(): target = self.root / f'{name} [{info["title_id"]}]'
                    target.mkdir()
                for src, link in links:
                    to = target / link.name
                    if to.exists():
                        if os.path.samefile(to, link): continue
                        raise AddError(f'{target.name} already has another file named {link.name}', 'file_exists')
                    link.rename(to)
                return target.name
            finally:
                for src, link in links:   # only a link of ours whose original is still there
                    if link.exists() and src.exists() and os.path.samefile(src, link): link.unlink()
                try: stage.rmdir()
                except OSError: pass

    def _link(self, src, link, links):
        if link.exists():
            if os.path.samefile(src, link): return
            raise AddError(f'two different files are named {src.name}', 'file_exists')
        try: os.link(src, link)
        except OSError as e:
            if e.errno in (errno.EXDEV, errno.ENOTSUP, errno.EPERM): raise AddError(f'{src} is on another volume than {self.root}', 'other_volume') from e
            raise
        links.append((src, link))

    def _identify(self, stage, links, selected):
        try: return self.inspect(stage)
        except PorterError as e:
            first = e
        # an update or DLC without its base game: together with each game that is here, the selected one first
        names = [selected] if selected else []
        for name in names + [d.name for d in sorted(self.root.iterdir()) if d.is_dir() and not d.name.startswith('.') and d.name != selected]:
            try: d = self.folder(name)
            except KeyError: continue
            mine = [p for p in d.iterdir() if is_dump(p)]
            if not mine: continue
            tried = []
            try:
                for p in mine:
                    if not (stage / p.name).exists(): self._link(p, stage / p.name, tried)
                info = self.inspect(stage); used = {u['file'] for u in info['updates'] + info['dlc']}
                if any(l.name in used for _, l in links): return info
            except (PorterError, AddError): continue
            finally:
                for src, link in tried:
                    if src.exists() and os.path.samefile(src, link): link.unlink()
        raise AddError(str(first), _reason(first)) from first

    def _game_with(self, title_id):
        for d in sorted(self.root.iterdir()):
            if d.name.startswith('.') or not d.is_dir() or not self.dumps(d): continue
            try:
                if self.inspect(d)['title_id'] == title_id: return d
            except PorterError: continue
        return None


def _reason(e):
    from gui.mac.jobs import reason_of
    return reason_of(str(e)) or 'no_title'
