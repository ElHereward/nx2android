# The logs of the Mac app: one per start, one per job, and the error report that packs them. Everything goes through clean() when it is written and again when it is
# packed: no key, no title key, no home folder.
import json, platform, re, subprocess, threading, zipfile
from datetime import datetime
from pathlib import Path

from porter import __version__, config
from porter.paths import REPO

KEPT, IN_REPORT, LARGEST = 60, 8, 8 << 20   # logs kept; jobs of the game in a report; bytes of one file there (its end, where the error is)


class Cleaner:
    """Takes secrets and the home folder out of a text. secrets() gives the values that must never be seen"""

    def __init__(self, secrets=lambda: []):
        self.secrets, self.stamp, self.keys = secrets, None, frozenset()

    def prod_keys(self):
        p = Path(config.load().get('keys') or '/nonexistent')
        try: stamp = (str(p), p.stat().st_mtime_ns)
        except OSError: return self.keys
        if stamp != self.stamp:
            found = re.findall(r'^[^=,\n]+[=,]\s*([0-9A-Fa-f]{16,})\s*$', p.read_text(errors='replace'), re.M)
            self.keys, self.stamp = frozenset(k.lower() for k in found if len(set(k)) > 2), stamp
        return self.keys

    def __call__(self, text):
        for s in self.secrets():
            if s: text = text.replace(s, '<key>')
        if re.search(r'[0-9A-Fa-f]{32}', text):
            keys = self.prod_keys()
            text = re.sub(r'\b([0-9A-Fa-f]{32})(\s*[=,:]\s*)[0-9A-Fa-f]{32}\b', r'\1\2<title key>', text)   # a rights ID and its title key
            text = re.sub(r'[0-9A-Fa-f]{32,}', lambda m: '<key>' if m.group(0).lower() in keys else m.group(0), text)
        return text.replace(str(Path.home()), '~')


class Log:
    def __init__(self, path, clean): self.path, self.clean, self.lock = path, clean, threading.Lock(); path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, text):
        now = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        with self.lock, self.path.open('a', encoding='utf-8') as f:
            for ln in self.clean(text).split('\n'): f.write(f'{now}  {ln}\n')


def first_line(*cmd):
    try: r = subprocess.run(list(map(str, cmd)), capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.TimeoutExpired): return 'missing'
    return next((ln.strip() for ln in (r.stdout + r.stderr).splitlines() if ln.strip()), 'no answer')


def describe_computer(setup=None):
    try: changed = subprocess.run(['git', '-C', str(REPO), 'status', '--short'], capture_output=True, text=True, timeout=15).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired): changed = []
    rows = [('nx2android', f'{__version__}, {first_line("git", "-C", REPO, "log", "-1", "--format=%h %cs %s")}, branch {first_line("git", "-C", REPO, "branch", "--show-current")}'),
            ('changed files', ', '.join(ln[3:] for ln in changed) or 'none'), ('system', f'{platform.platform()}, {platform.machine()}'), ('Swift', first_line('swiftc', '--version')),
            *((r['name'], r['detail'] + ('' if r['ok'] else '  (NOT OK)')) for r in setup or [])]
    return '\n'.join(f'{k}: {v}' for k, v in rows)


class Journal:
    def __init__(self, root, clean):
        self.logs, self.reports, self.clean, self.job = root / 'logs', root / 'reports', clean, None
        self.app = Log(self.logs / f'app_{datetime.now():%Y-%m-%d_%H-%M-%S}.log', clean)
        for old in sorted(self.logs.glob('*.log'), key=lambda p: p.stat().st_mtime)[:-KEPT]: old.unlink(missing_ok=True)

    def job_starts(self, job, about):
        name = re.sub(r'[^\w .-]', '_', job.game) or 'setup'
        self.job = Log(self.logs / f'job_{name}_{datetime.now():%Y-%m-%d_%H-%M-%S}_{"+".join(s.kind for s in job.steps)}.log', self.clean)
        self.app.write(f'job starts, see {self.job.path.name}'); self.job.write(f'date: {datetime.now():%Y-%m-%d %H:%M:%S}\n{about}')

    def step_starts(self, job, step, command): self.job.write(f'\n===== {step.kind}\n$ ' + ' '.join(f'"{a}"' if ' ' in a or not a else a for a in command))
    def line(self, text): self.job.write(text)
    def step_ended(self, job, step, seconds, code): self.job.write(f'===== {step.kind} ended after {seconds:.1f} s with exit code {code}')

    def job_ended(self, job, status):
        text = f'job {status}' + (f' in {job.steps[job.current].kind} ({job.reason}): {job.error}' if job.error else '')
        self.job.write(text); self.app.write(text)

    def of(self, game):   # the logs of a game's jobs, the newest first
        name = re.sub(r'[^\w .-]', '_', game) or 'setup'
        return sorted((p for p in self.logs.glob('job_*.log') if re.fullmatch(re.escape(f'job_{name}_') + r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_[a-z+]+\.log', p.name)), key=lambda p: p.stat().st_mtime, reverse=True)

    def report(self, game, about, state, device_logs):
        """One zip with the logs that matter for a game. device_logs: a folder of the app's own (porter logs), or None. Text files only: no game file, save or shader"""
        self.reports.mkdir(parents=True, exist_ok=True)
        out = self.reports / f'nx2android_{re.sub(r"[^A-Za-z0-9]+", "-", game).strip("-") or "setup"}_{datetime.now():%Y-%m-%d_%H-%M-%S}.zip'
        files = [('app', p) for p in self.of(game)[:IN_REPORT] + sorted(self.logs.glob('app_*.log'), key=lambda p: p.stat().st_mtime)[-3:]]
        if device_logs: files += [('device', p) for p in sorted(Path(device_logs).iterdir()) if p.suffix in ('.txt', '.json')]
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('summary.txt', self.clean(f'date: {datetime.now():%Y-%m-%d %H:%M:%S}\n{about}\n\n' + json.dumps(state, indent=1, ensure_ascii=False)))
            for folder, p in files:
                with p.open('rb') as f:
                    f.seek(max(p.stat().st_size - LARGEST, 0)); z.writestr(f'{folder}/{p.name}', self.clean(f.read().decode('utf-8', 'replace')))
        return out
