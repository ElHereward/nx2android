# What a person needs of a device to say why a game does not run there (python -m porter devices --details, python -m porter logs): what the device is, and the
# app's own logs. Read only: nothing on the device is started, stopped or changed.
import re, shlex
from pathlib import Path

from porter import datapack
from porter.adb import AdbError
from porter.upstream import BuildError, say

# the text files the app and the installer keep in the app's files folder: this start's log and the one before, the switches, the settings, what the pack is, the
# last answer of the save manager, a compute shader that took the driver down. No game file, save or shader
FILES = ('log.txt', 'log.prev.txt', 'env.txt', 'settings.txt', datapack.MANIFEST, 'vk_compute_crashed.txt', 'saves/result.txt')
PROPS = {'manufacturer': 'ro.product.manufacturer', 'model': 'ro.product.model', 'device': 'ro.product.device', 'soc': 'ro.soc.model',
         'android': 'ro.build.version.release', 'sdk': 'ro.build.version.sdk', 'build': 'ro.build.display.id', 'abis': 'ro.product.cpu.abilist'}


def details(adb):
    """The device adb is bound to: PROPS (abis as a list), its GPU, and the free bytes of its shared storage (None when unknown)"""
    have = dict(re.findall(r'^\[(.+?)\]: \[(.*?)\]\s*$', adb.shell('getprop'), re.M))
    out = {k: have.get(p, '') for k, p in PROPS.items()}
    return {**out, 'abis': [a for a in out['abis'].split(',') if a], 'gpu': adb.gpu(), 'free': adb.free_bytes()}


def app_crashes(text, package):
    """The crash reports of package in `logcat -v threadtime -b crash`. The buffer holds every app's: one report has one writer, so the lines of each process ID that
    name the package stay together and the others go"""
    groups = {}
    for ln in text.splitlines():
        if m := re.match(r'\d\d-\d\d \d\d:\d\d:\d\d\.\d+\s+(\d+)\s', ln): groups.setdefault(m.group(1), []).append(ln)
    named = re.compile(re.escape(package) + r'(?![\w.])')
    return ''.join(ln + '\n' for g in groups.values() if any(named.search(x) for x in g) for ln in g)


def fetch(adb, package, dest):
    """The logs of package into the folder dest (files there of the same names are replaced) → [name]. BuildError when the device has none"""
    root, dest, got = datapack.files_folder(package), Path(dest), []
    there = adb.shell('cd ' + shlex.quote(root) + ' 2>/dev/null && for f in ' + ' '.join(map(shlex.quote, FILES)) + '; do [ -f "$f" ] && echo "$f"; done; true').splitlines()
    for rel in FILES:
        if rel not in there: continue
        dest.mkdir(parents=True, exist_ok=True); name = rel.replace('/', '-')
        adb.run('pull', f'{root}/{rel}', dest / name); got.append(name)
    try: crashes = app_crashes(adb.shell('logcat -d -v threadtime -b crash 2>/dev/null; true', check=False), package)
    except AdbError: crashes = ''
    if crashes: dest.mkdir(parents=True, exist_ok=True); (dest / 'crash.txt').write_text(crashes, encoding='utf-8'); got.append('crash.txt')
    if not got: raise BuildError(f'{package} has no logs on the device yet: start the game there once')
    say(f'{len(got)} files of {package} → {dest}: {", ".join(got)}')
    return got
