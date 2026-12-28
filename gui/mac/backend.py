# Answers the Mac app: one JSON object per line on stdin and stdout (docs/MAC_APP_GUIDE.md, The protocol). Every do_<action> method is a request. What it does with a
# game or a device is a `python -m porter` command; it reads porter's settings (porter.config) and never its pipeline.
import json, os, re, signal, sys, tempfile, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gui.mac import artwork, options, porter_cli
from gui.mac.jobs import Busy, Runner, Step, plain, reason_of
from gui.mac.journal import Cleaner, Journal, describe_computer
from gui.mac.library import AddError, Library, Store, games_folder, is_switch2
from gui.mac.porter_cli import Answers, PorterError, stop_asking
from porter import config
from porter.paths import user_dir

QUIET = ('state', 'output', 'icon')   # asked all the time: logged only when they fail
SETTINGS = ('keys', 'ndk', 'dotnet', 'adb', 'firmware', 'turnip', 'vulkan_driver', 'language', 'menu_button', 'settings', 'device')   # what the settings window edits (porter config)
MORE_PATH = ('/opt/homebrew/bin', '/usr/local/bin', '/usr/local/share/dotnet')   # the Finder starts programs without the shell's PATH
ON_DEVICE = ('install', 'export', 'import', 'host', 'driver', 'logs')


class RequestError(Exception):
    def __init__(self, message, reason=None): super().__init__(message); self.reason = reason


class Backend:
    def __init__(self, games=None, home=None, env=None):
        self.home, self.env = home or user_dir() / 'mac-app', env or {}
        self.key_file = self.home.parent / 'steamgriddb.key'
        self.store, self.answers = Store(self.home / 'state.json'), Answers()
        self.clean = Cleaner(lambda: [artwork.read_key(self.key_file)])
        self.journal = Journal(self.home, self.clean)
        self.library = Library(games or games_folder(), self.store, self.answers, lambda d: self.ask('inspect', d, '--json'))
        self.runner = Runner(self.journal.step_starts, self.journal.line, self._step_ended, self._job_ended, self.env)
        self.pictures = tempfile.TemporaryDirectory(prefix='nx2android-')

    def ask(self, *args, timeout=120): return porter_cli.ask(args, self.env, timeout)

    def close(self): self.runner.stop(); self.answers.close(); stop_asking(); self.pictures.cleanup()

    # ---- jobs ----
    def _step_ended(self, job, step, seconds, code):
        self.journal.step_ended(job, step, seconds, code)
        if code != 0: return
        self.store.set('seconds', f'{job.game}/{step.kind}', round(seconds))
        if step.kind == 'port': self.library.built(job.game, step.config, step.dumps)

    def _job_ended(self, job, status):
        self.journal.job_ended(job, status)
        kinds = {s.kind for s in job.steps}
        if kinds & {'tools'}: self.answers.forget('doctor', 'devices')
        if kinds & set(ON_DEVICE): self.answers.forget('apps', 'details')

    def _start(self, game, steps, serial=None):
        def before(job):
            about = [describe_computer(self.answers.get(('doctor',), self._doctor, default=[]) or [])]
            if serial: about.append('device: ' + json.dumps(next((d for d in self._devices() if d['serial'] == serial), serial), ensure_ascii=False))
            if game: about.append('game: ' + json.dumps(self.library.entry(self.library.folder(game), config.load()), ensure_ascii=False))
            self.journal.job_starts(job, '\n'.join(about))
        try: self.runner.start(game, steps, before)
        except Busy: raise RequestError('another job is running', 'busy') from None

    # ---- what the window shows ----
    def _doctor(self):
        rows = self.ask('doctor', '--json')
        return [{k: r.get(k) for k in ('name', 'ok', 'detail', 'required', 'fix')} for r in rows]

    def _devices(self):
        rows = self.answers.get(('devices',), lambda: self.ask('devices', '--json', timeout=40), 4, default=[])
        if isinstance(rows, Exception): return []
        out, ready = [], tuple(sorted(r['serial'] for r in rows if r['state'] == 'device'))
        details = self.answers.get(('details', ready), lambda: {r['serial']: r.get('details') for r in self.ask('devices', '--json', '--details')}, 300, default={}) if ready else {}
        for r in rows:
            d = (details.get(r['serial']) if isinstance(details, dict) else None) or {}
            model = re.search(r'model:(\S+)', r['info'])
            out.append({'serial': r['serial'], 'state': r['state'], 'name': d.get('model') or (model.group(1).replace('_', ' ') if model else r['serial']),
                        'arm64': 'arm64-v8a' in d['abis'] if d.get('abis') else None, 'android': d.get('android', ''), 'gpu': d.get('gpu', ''), 'free': d.get('free')})
        return out

    def _pick(self, devices, serial):   # the user's choice, else the configured device, else the first ready one
        ready = [d['serial'] for d in devices if d['state'] == 'device']
        return next((s for s in (serial, config.load().get('device')) if s in ready), ready[0] if ready else None)

    def do_state(self, serial=None):
        cfg, devices = config.load(), self._devices()
        serial = self._pick(devices, serial)
        apps = self.answers.get(('apps', serial), lambda: self.ask('saves', 'apps', '--device', serial, '--json'), 60, default=None) if serial else []
        games = self.library.entries(cfg)
        for g in games:
            port = next((p for p in g['ports'] if p['name'] == g['port']), None)
            g['installed'] = (port['package'] in apps if port else False) if isinstance(apps, list) else None
            g['seconds'] = {k: s for k in ('port', 'install') if (s := self.store.get('seconds', f'{g["name"]}/{k}'))}
        doctor = self.answers.get(('doctor',), self._doctor, 600)
        return {'games': games, 'gamesFolder': str(self.library.root), 'devices': devices, 'devicesKnown': self.answers.known(('devices',)), 'serial': serial,
                'job': self.runner.job.as_dict() if self.runner.job else None, 'defaults': options.defaults(cfg), 'hasKey': bool(artwork.read_key(self.key_file)),
                'setup': doctor if isinstance(doctor, list) else None, 'setupError': str(doctor) if isinstance(doctor, Exception) else '', 'pictures': str(self.home.parent / 'devices')}

    def do_output(self, start):
        job = self.runner.job
        if not job: return {'next': 0, 'lines': []}
        lines, dropped = list(job.lines), job.dropped
        start = max(start, dropped) if start <= dropped + len(lines) else dropped   # a new job starts at 0 again
        return {'next': dropped + len(lines), 'lines': lines[start - dropped:]}

    # ---- a game's jobs ----
    def _game(self, game):
        try: return self.library.folder(game)
        except KeyError: raise RequestError(f'{game}: no such game', 'no_game') from None

    def _serial(self, serial):
        rows = self.ask('devices', '--json', timeout=40); d = next((r for r in rows if r['serial'] == serial), None)   # now, not the last answer
        if not serial or not d or d['state'] != 'device': raise RequestError(f'device {serial or ""} is not connected', 'unauthorized' if d and d['state'] == 'unauthorized' else 'device')
        if next((x for x in self._devices() if x['serial'] == serial), {}).get('arm64') is False: raise RequestError('the device has no arm64-v8a', 'processor')
        return serial

    def _package(self, game):
        port = self.library.port(game)
        if not port or not port['package']: raise RequestError('no port of this game yet', 'no_port')
        return port['package']

    def do_run(self, game, steps, serial=None, replaceSigner=False):
        d = self._game(game)
        if not steps or any(s not in ('port', 'install') for s in steps): raise RequestError(f'unknown steps {steps}')
        cfg, chosen, todo = config.load(), self.library.options(game), []
        if 'install' in steps: serial = self._serial(serial)
        if 'port' in steps:
            dumps = self.library.dumps(d)
            if not dumps: raise RequestError('no game files in the folder', 'no_dump')
            try: info = self.ask('inspect', d, '--json')
            except PorterError: info = {'title_id': '', 'supported': False}   # the port says why itself, in its log
            args = ['port', d, '-o', d, '--progress', 'json', *options.port_args(chosen, cfg, is_switch2(info['title_id']))]
            if chosen.get('experimental') and not info['supported']: args.append('--experimental')
            todo.append(Step('port', args, config=cfg, dumps=dumps))
        elif not self.library.port(game): raise RequestError('no port of this game yet', 'no_port')
        if 'install' in steps:
            def install():   # when it starts: after the port, whose result it installs
                p = self.library.port(game)
                return ['install', p['data'], '--apk', p['apk'], '--device', serial, '--progress', 'json', *options.install_args(chosen, is_switch2(p['titleID'])), *(['--replace-signer'] if replaceSigner else [])]
            todo.append(Step('install', install))
        self._start(game, todo, serial)

    def do_cancel(self): self.runner.cancel()

    def do_saves(self, game, serial): return self.ask('saves', 'list', '--package', self._package(game), '--device', self._serial(serial), '--json')

    def do_export_save(self, game, serial, folder, name=''):
        args = ['saves', 'export', folder, '--package', self._package(game), '--device', self._serial(serial)]
        self._start(game, [Step('export', args + (['--name', name] if name else []))], serial)

    def do_import_save(self, game, serial, source):
        self._start(game, [Step('import', ['saves', 'import', source, '--package', self._package(game), '--device', self._serial(serial)])], serial)

    def do_update_host(self, game, serial): self._start(game, [Step('host', ['host', '--package', self._package(game), '--device', self._serial(serial)])], serial)

    def do_change_driver(self, game, serial, driver):
        self._start(game, [Step('driver', ['driver', '--system' if driver == 'system' else driver, '--package', self._package(game), '--device', self._serial(serial)])], serial)

    # ---- games, options, icon ----
    def do_add(self, paths, selected=None):
        try: return self.library.add(paths, selected)
        except AddError as e: raise RequestError(str(e), e.reason) from e

    def do_set_option(self, game, name, value=None): self._game(game); self.library.set_option(game, name, value)

    def do_reset_options(self, game):
        self._game(game); icon = self.library.options(game).get('icon')
        self.store.set('options', game, {'icon': icon} if icon else None)

    def do_choose_port(self, game, port):
        if port not in [p['name'] for p in self.library.ports(self._game(game))]: raise RequestError(f'{port}: no such port', 'no_port')
        self.store.set('port', game, port)

    def do_icon(self, game, out):
        png = self.library.icon(game)
        if png: Path(out).write_bytes(png)
        return bool(png)

    def do_find_pictures(self, title):
        try: found = artwork.find(title, artwork.read_key(self.key_file), self.journal.app.write)
        except artwork.KeyRejected as e: raise RequestError(str(e), 'key') from e
        except OSError as e: raise RequestError(str(e), 'offline') from e
        folder = Path(tempfile.mkdtemp(dir=self.pictures.name))

        def load(n, art):
            try: png, square = artwork.load(art)
            except (OSError, ValueError, SyntaxError) as e: self.journal.app.write(f'a picture of {art.store} failed: {e}'); return None
            path = folder / f'{n}.png'; path.write_bytes(png)
            return {'path': str(path), 'store': art.store, 'title': art.title, 'square': square}
        with ThreadPoolExecutor(4) as pool: return [p for p in pool.map(load, range(len(found)), found) if p]

    def do_set_icon(self, game, picture=None, part=None):
        """The square part [left, top, side] of a picture as the icon of the next port, kept in .gamedump/<game>/icons/; no picture: the game's own again"""
        d = self._game(game)
        if picture is None: self.library.set_option(game, 'icon', None); return
        from PIL import Image
        try:
            with Image.open(picture) as im:
                left, top, side = map(int, part)
                if side < 1 or left < 0 or top < 0 or left + side > im.width or top + side > im.height: raise ValueError(f'the part {part} is outside the picture')
                icon = im.convert('RGB').crop((left, top, left + side, top + side))
        except (OSError, ValueError, TypeError, SyntaxError) as e: raise RequestError(str(e), 'picture') from e
        if side > 1024: icon = icon.resize((1024, 1024), Image.LANCZOS)
        (d / 'icons').mkdir(exist_ok=True); out = d / 'icons' / f'icon_{time.strftime("%Y-%m-%d_%H-%M-%S")}.png'
        icon.save(out); self.library.set_option(game, 'icon', str(out))

    # ---- setup ----
    def do_config(self): return {'own': {k: v for k, v in config.load_own().items() if k in SETTINGS}, 'local': {k: v for k, v in config.load_local().items() if k in SETTINGS}}

    def do_set_config(self, name, value):
        if name not in SETTINGS: raise RequestError(f'{name}: no such setting')
        from subprocess import run
        r = run([sys.executable, '-m', 'porter', 'config', name, value], cwd=config.REPO, capture_output=True, text=True, env={**os.environ, **self.env})
        if r.returncode: raise RequestError(r.stderr.strip())
        self.answers.forget('doctor', 'devices')

    def do_check_setup(self): self.answers.forget('doctor')
    def do_tool_downloads(self): return self.ask('tools', '--json')
    def do_download_tools(self): self._start('', [Step('tools', ['tools', '--download', '--progress', 'json'])])
    def do_profiles(self): return [{k: r[k] for k in ('id', 'name', 'status', 'tested')} | {'switch2': is_switch2(r['id'])} for r in self.ask('profiles', '--json')]

    def do_set_key(self, key):
        key = key.strip()
        if key:
            try: artwork.check_key(key)
            except artwork.KeyRejected as e: raise RequestError(str(e), 'key') from e
            except OSError as e: raise RequestError(str(e), 'offline') from e
        artwork.save_key(self.key_file, key)

    # ---- logs ----
    def do_note(self, text): self.journal.app.write('app: ' + text)
    def do_logs(self, game): return [{'path': str(p), 'name': p.name, 'size': p.stat().st_size, 'time': p.stat().st_mtime} for p in self.journal.of(game)]

    def do_report(self, game='', serial=None):
        """All logs of a game, with those on the device, in one zip → its path"""
        with tempfile.TemporaryDirectory(prefix='nx2android-logs-') as t:
            logs, said = None, 'no device or no port'
            if game and serial and self.library.port(game):
                try: self.ask('logs', t, '--package', self._package(game), '--device', serial, '--json'); logs, said = t, 'fetched'
                except PorterError as e: said = str(e)
            about = describe_computer(self.answers.get(('doctor',), self._doctor, default=[]) or []) + f'\ngame: {game or "none"}\nlogs of the device: {said}'
            return str(self.journal.report(game, about, self.do_state(serial), logs))


def answer(backend, request):
    action, opts, t0 = str(request.get('action')), request.get('options') or {}, time.monotonic()
    try:
        fn = getattr(backend, 'do_' + action, None)
        if not fn: raise RequestError(f'unknown request {action}')
        out = {'result': fn(**opts)}
    except RequestError as e: out = {'error': str(e), 'reason': e.reason}
    except PorterError as e: out = {'error': plain(str(e)), 'reason': reason_of(str(e))}
    except Exception as e:   # the app gets an answer to every request
        backend.journal.app.write(traceback.format_exc()); out = {'error': f'{type(e).__name__}: {e}', 'reason': None}
    if action != 'note' and (action not in QUIET or 'error' in out):
        shown = '' if action == 'set_key' else json.dumps(opts, ensure_ascii=False)
        said = f'error ({out["reason"]}): {out["error"]}' if 'error' in out else json.dumps(out['result'], ensure_ascii=False)[:2000]
        backend.journal.app.write(f'{action} {shown} -> {said} ({time.monotonic() - t0:.2f} s)')
    return out


def serve(backend, source, out):
    """Until source ends, which it also does when the app crashes: then the job is cancelled"""
    lock = threading.Lock()

    def handle(request):
        line = json.dumps({'id': request.get('id'), **answer(backend, request)})
        with lock:
            try: out.write(line + '\n'); out.flush()
            except (OSError, ValueError): pass   # the app is gone

    for line in source:
        try: request = json.loads(line)
        except ValueError: continue
        if isinstance(request, dict): threading.Thread(target=handle, args=(request,), daemon=True).start()   # each on its own: a slow device must not stop the others
    backend.close()


def main():
    os.environ['PATH'] = os.pathsep.join([os.environ.get('PATH', ''), *MORE_PATH])
    signal.signal(signal.SIGINT, signal.default_int_handler)   # an ignored SIGINT would be inherited by every command, and a cancel would not reach them
    out, sys.stdout = sys.stdout, sys.stderr   # nothing but answers may reach stdout
    backend = Backend()
    threading.Thread(target=lambda: backend.journal.app.write('app starts\n' + describe_computer()), daemon=True).start()
    serve(backend, sys.stdin, out)
    return 0
