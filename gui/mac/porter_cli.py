# One `python -m porter … --json` for the backend, and the last answers of questions that the window asks again and again.
import json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

from porter.paths import REPO


asking = set()   # what runs now. A question can wait for the user: macOS asks once before a program that the app starts may read ~/Downloads


class PorterError(Exception):
    pass


def stop_asking():
    for p in list(asking): p.kill()


def ask(args, env=None, timeout=120):
    """The JSON document porter prints. A document {"error": …} and a run without one are a PorterError"""
    try:
        p = subprocess.Popen([sys.executable, '-m', 'porter', *map(str, args)], cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                             errors='replace', env={**os.environ, 'PYTHONUTF8': '1', **(env or {})})
    except OSError as e: raise PorterError(f'porter {args[0]}: {e}') from e
    asking.add(p)
    try: stdout, stderr = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as e:
        p.kill(); p.communicate()
        raise PorterError(f'porter {args[0]}: {e}') from e
    finally: asking.discard(p)
    try: out = json.loads(stdout)
    except ValueError: raise PorterError((stderr.strip() or stdout.strip() or f'porter {args[0]} ended with code {p.returncode}').splitlines()[-1]) from None
    if isinstance(out, dict) and out.get('error'): raise PorterError(str(out['error']))
    return out


class Answers:
    """get() gives the last answer at once and asks again in the background when it is older than max_age: a slow program never holds up the window"""

    def __init__(self, workers=3):
        self.pool, self.lock, self.values, self.asked = ThreadPoolExecutor(workers), threading.Lock(), {}, set()

    def get(self, key, fn, max_age=None, default=None):
        with self.lock:
            have = self.values.get(key)
            if key not in self.asked and (have is None or max_age is not None and time.monotonic() - have[0] > max_age):
                self.asked.add(key)
                try: self.pool.submit(self._ask, key, fn)
                except RuntimeError: self.asked.discard(key)   # the backend is ending
            return have[1] if have else default

    def _ask(self, key, fn):
        try: v = fn()
        except Exception as e: v = e   # the caller sees why, and it is asked again later
        with self.lock: self.values[key] = time.monotonic(), v; self.asked.discard(key)

    def known(self, key): return key in self.values

    def forget(self, *kinds):   # keys are (kind, …)
        with self.lock:
            for k in [k for k in self.values if k[0] in kinds]: self.values[k] = -1e9, self.values[k][1]   # the old answer stays until the new one is there

    def close(self): self.pool.shutdown(wait=False, cancel_futures=True)
