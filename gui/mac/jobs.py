# One job at a time: porter commands run one after the other in the background, their output read as progress (porter --progress json: one event per line) and
# kept for the window. Cancelling ends everything a command started.
import contextlib, json, os, re, signal, subprocess, sys, threading, time
from dataclasses import dataclass, field

from porter.paths import REPO

KEPT = 20000   # lines of a job's output

# Which explanation the app shows for an error of porter (mac-app/Texts.swift explanation), the first that matches
REASONS = (
    ('signature', r'with another signing key'),
    ('downgrade', r'with a higher versionCode'),
    ('device_storage', r'the device has [\d.]+ GB free|INSUFFICIENT_STORAGE|\'s volume has [\d.]+ GB free'),
    ('textures', r'needs BC-compressed textures'),
    ('no_logs', r'has no logs on the device yet'),
    ('old_app', r'ported before (the save manager|saves were)|no profile_h in|port the game again'),
    ('no_save', r'^no save|no save (folder|to export)'),
    ('unauthorized', r'device unauthorized'),
    ('device', r'no device connected|is not connected|device offline|did not come back|device .* not found|several devices connected|is not installed on the device'),
    ('keys', r'no prod\.keys|prod\.keys has no|prod\.keys: |no such file: \S*prod\.keys|no master_key_00'),
    ('tools', r'missing requirements|adb not found|no Android NDK|dotnet not found|is missing modules'),
    ('storage', r'not enough disk space|No space left on device|GB free on the volume|GB on the volume of'),
    ('several_games', r'more than one game in the folder'),
    ('no_base', r'no base game( NSP|:)'),
    ('needs_nup', r'reads those from a NUP container'),
    ('no_title', r'no NSP with a readable title ID'),
    ('unsupported', r'--experimental tries it anyway|no game profile for|not ported to Android yet'),
    ('damaged', r'damaged|cut-short|neither an NSP|SHA-256 is not its name|NCZ'),
    ('mod', r'^--mod|^mod .*none of its code patches|not an IPS patch|not a \.pchtxt'),
    ('driver', r'--vulkan-driver'),
    ('picture', r'--icon'),
    ('exists', r'is already there: choose another folder'),
)


def reason_of(text):
    return next((name for name, rx in REASONS if re.search(rx, text, re.M)), None)


def plain(line):   # porter's messages carry the time and a mark for errors
    return re.sub(r'^\[\d\d:\d\d:\d\d\] ', '', line).removeprefix('[RED] ').strip()


def error_of(lines):
    """The line that says why a command failed: its last [RED] one, else the last that is no part of a traceback's frames"""
    red = [ln for ln in lines if re.match(r'(\[\d\d:\d\d:\d\d\] )?\[RED\] ', ln)]
    said = [ln for ln in lines if ln.strip() and not ln.startswith((' ', 'Traceback'))]
    return plain((red or said or [''])[-1])


@dataclass
class Step:
    kind: str
    args: object          # porter's arguments, or a function that gives them when the step starts (an install needs the port's result)
    result: dict = None   # porter's result event
    config: dict = None   # of a port: the settings and the dumps it was made with
    dumps: list = None

    def command(self): return [sys.executable, '-m', 'porter', *map(str, self.args() if callable(self.args) else self.args)]


@dataclass
class Job:
    game: str
    steps: list
    current: int = 0
    status: str = 'running'   # running, done, failed, cancelled
    stages: list = field(default_factory=list)   # of the current step: {k, n, name, step, state, summary, seconds}
    progress: dict = field(default_factory=dict)   # the running stage's last count: frac, done, total, unit, eta, note
    error: str = ''
    reason: str = None
    started: float = field(default_factory=time.monotonic)
    step_started: float = field(default_factory=time.monotonic)
    ended: float = None
    lines: list = field(default_factory=list)
    dropped: int = 0

    def say(self, line):
        self.lines.append(line)
        if len(self.lines) > KEPT: self.dropped += len(self.lines) - KEPT; del self.lines[:-KEPT]

    def read(self, raw):
        """Take over one line of a command's output → the lines to log"""
        try: ev = json.loads(raw) if raw.startswith('{') else None
        except ValueError: ev = None
        kind = ev.get('ev') if isinstance(ev, dict) else None
        if kind is None: out = [raw]
        elif kind == 'say': out = str(ev.get('msg', '')).split('\n')
        elif kind == 'stage':
            self.stages.append({'k': ev.get('k', 0), 'n': ev.get('n', 0), 'name': ev.get('name', ''), 'step': ev.get('step') or '', 'state': 'running', 'summary': '', 'at': time.monotonic()})
            self.progress = {}; out = [f'[{ev.get("k")}/{ev.get("n")}] {ev.get("name")}' + (f' · {ev["step"]}' if ev.get('step') else '')]
        elif kind in ('step', 'progress'):
            if self.stages: self.stages[-1]['step'] = ev.get('step') or ''
            self.progress = {k: ev[k] for k in ('frac', 'done', 'total', 'unit', 'eta', 'note') if ev.get(k) is not None}
            out = [f'    {ev.get("step")}'] if kind == 'step' and ev.get('step') else []
        elif kind == 'stage_end':
            ok = ev.get('ok', True)
            if self.stages: self.stages[-1].update(state='done' if ok else 'failed', summary=ev.get('summary') or '', seconds=ev.get('elapsed') or 0)
            self.progress = {}; out = [f'    {"done" if ok else "failed"} in {ev.get("elapsed", 0):.1f} s' + (f': {ev["summary"]}' if ev.get('summary') else '')]
        else:
            if kind == 'result': self.steps[self.current].result = ev
            out = []
        for ln in out: self.say(ln)
        return out

    def as_dict(self):
        now = self.ended or time.monotonic()
        stages = [{**{k: v for k, v in s.items() if k != 'at'}, 'seconds': s['seconds'] if 'seconds' in s else now - s['at']} for s in list(self.stages)]
        return {'game': self.game, 'steps': [s.kind for s in self.steps], 'current': self.current, 'status': self.status, 'stages': stages, 'progress': dict(self.progress),
                'error': self.error, 'reason': self.reason, 'stepSeconds': now - self.step_started, 'seconds': now - self.started}


class Busy(Exception):
    pass


class Runner:
    """on_start(job, step, command), on_line(line), on_end(job, step, seconds, code) and on_finish(job) are called from the job's thread"""

    def __init__(self, on_start=lambda *a: None, on_line=lambda *a: None, on_end=lambda *a: None, on_finish=lambda *a: None, env=None):
        self.on_start, self.on_line, self.on_end, self.on_finish, self.env = on_start, on_line, on_end, on_finish, env or {}
        self.job, self.process, self.cancelled, self.lock = None, None, False, threading.Lock()

    @property
    def running(self): return self.job is not None and self.job.status == 'running'

    def start(self, game, steps, before=lambda job: None):
        with self.lock:
            if self.running: raise Busy
            self.job, self.process, self.cancelled = Job(game, steps), None, False
            threading.Thread(target=self._run, args=(self.job, before), daemon=True).start()
            return self.job

    def _run(self, job, before):
        status = 'failed'
        try:
            before(job)
            for i, step in enumerate(job.steps):
                job.current, job.stages, job.progress, job.step_started = i, [], {}, time.monotonic()
                first = job.dropped + len(job.lines)
                command = step.command(); self.on_start(job, step, command)
                code = self._step(job, command)
                self.on_end(job, step, time.monotonic() - job.step_started, code)
                if code != 0:
                    lines = job.lines[max(first - job.dropped, 0):]
                    job.error = error_of(lines); job.reason = reason_of(job.error) or reason_of('\n'.join(lines[-40:]))
                    return
            status = 'done'
        except Exception as e:   # the window must see an end, whatever went wrong
            job.error = f'{type(e).__name__}: {e}'
        finally:
            job.ended = time.monotonic()
            try: self.on_finish(job, 'cancelled' if self.cancelled and status != 'done' else status)
            finally: job.status = 'cancelled' if self.cancelled and status != 'done' else status

    def _step(self, job, command):   # the exit code; None when the job was cancelled before
        with self.lock:
            if self.cancelled: return None
            # a session of its own, so that a cancel reaches everything the command starts (dotnet, clang, adb's client; never the adb server, which has its own)
            p = self.process = subprocess.Popen(command, cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                                                env={**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONUTF8': '1', **self.env}, text=True, encoding='utf-8', errors='replace')
        with p.stdout:
            for line in p.stdout:
                for ln in job.read(line.rstrip()): self.on_line(ln)
        return p.wait()

    def cancel(self):
        with self.lock:
            if not self.running or self.cancelled: return
            self.cancelled, p = True, self.process
        if p and p.poll() is None: threading.Thread(target=_end, args=(p,), daemon=True).start()

    def stop(self):   # cancel, and wait for the end
        self.cancel(); end = time.monotonic() + 10
        while self.running and time.monotonic() < end: time.sleep(0.05)


def _end(p):
    for sig, wait in ((signal.SIGINT, 5), (signal.SIGTERM, 3), (signal.SIGKILL, 0)):   # the first lets porter end its stage and remove what is incomplete
        with contextlib.suppress(ProcessLookupError, PermissionError): os.killpg(p.pid, sig)
        end = time.monotonic() + wait
        while time.monotonic() < end:
            p.poll()
            try: os.killpg(p.pid, 0)
            except (ProcessLookupError, PermissionError): return   # macOS refuses a zombie's group with EPERM
            time.sleep(0.05)
