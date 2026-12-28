# Switch 2 games (title IDs 04…). They need another graphics interface (NVN2), other shader code (Ampere) and newer services than Switch games, so they have an engine of
# their own in switch2/, with a porter of its own that shares no code with this one. This module hands a Switch 2 game over to it: `porter port` prepares what both sides
# share (the configuration, the tools, the DLC given as NSPs beside the container) and runs switch2/run.py with matching arguments. Its output is passed through as it is.
import json, os, subprocess, sys

from porter import config, dumps, nup, paths, toolchain
from porter.upstream import BuildError, PROG, nsp, say

ENGINE = paths.NXNATIVE.parent / 'switch2'
# options of `porter port` the Switch 2 engine does not have: {the option: its field of pipeline.Options}
MISSING = {'--program': 'program', '--mod': 'mods', '--aspect': 'aspect', '--pipelines': 'pipelines', '--stack-headroom': 'stack_headroom'}


def is_title(tid):   # a title ID as a number or text
    try: return (tid if isinstance(tid, int) else int(tid or '0', 16)) >> 56 == 4
    except ValueError: return False


def environment(cfg=None, tools=None):
    """The child's environment: the same user folder (settings, signing key) and, in NX2A_CONFIG, the settings and tools this porter would use (porter.local.json included)"""
    cfg = config.load() if cfg is None else cfg
    tools = tools or {'ndk': toolchain.find_ndk(cfg)[0], 'dotnet': toolchain.find_dotnet(cfg), 'adb': toolchain.find_adb(cfg)}
    given = {k: str(v) for k, v in {**{k: cfg.get(k) for k in ('language', 'device')}, **{k: tools.get(k) for k in ('ndk', 'dotnet', 'adb')}}.items() if v}
    return dict(os.environ, NX2A_HOME=str(paths.user_dir()), NX2A_CONFIG=json.dumps(given), PYTHONUTF8='1', PYTHONIOENCODING='utf-8')


def command(*args):
    if not (ENGINE / 'run.py').is_file(): raise BuildError(f'the Switch 2 engine is missing: {ENGINE}')
    return [sys.executable, str(ENGINE / 'run.py'), *map(str, args)]


def run(*args, env=None):
    """porter's arguments run by the Switch 2 porter in this console → its exit code. Ctrl-C reaches it too (one process group): it ends its stage itself, and this waits for it"""
    argv = command(*args); sys.stdout.flush()
    p = subprocess.Popen(argv, env=env or environment())
    while True:
        try: return p.wait()
        except KeyboardInterrupt: continue


def ask(*args):
    """The JSON a command of the Switch 2 porter prints (its exit code says only whether the game is supported)"""
    r = subprocess.run(command(*args, '--json'), env=environment(), capture_output=True, text=True, encoding='utf-8', errors='replace')
    try: out = json.loads(r.stdout)
    except ValueError: raise BuildError(((r.stderr or r.stdout).strip().splitlines() or ['no answer'])[-1]) from None
    if isinstance(out, dict) and out.get('error'): raise BuildError(out['error'])
    return out


def container(app, fam):
    if not fam.get('nup'): raise BuildError(f'{app:016X} is a Switch 2 game: porter reads those from a NUP container (.nup), not from NSP / XCI dumps')
    return fam['nup']


def beside(fam): return [(t, p) for t, _, p in fam['dlc'] if p != fam['nup']]   # the DLC NSPs next to the container


def inspect(app, fam):
    """pipeline.inspect's answer for a Switch 2 game: the Switch 2 porter's, with the DLC NSPs beside the container"""
    box = container(app, fam); info = ask('inspect', box); more = beside(fam)
    info.update(base=box.name, console='switch2', dlc=info['dlc'] + [{'title_id': f'{t:016X}', 'file': p.name} for t, p in more],
                compressed=[p.name for _, p in more if dumps.compressed(p)])
    return info


def extract_dlc(port, app, fam):
    """The DLC NSPs beside the container → <build folder>/dlc/<index>/ (--aoc-dir), None without any; kept while they are unchanged"""
    more = sorted(beside(fam))
    if not more: return None
    port.work = port.o.folder / f'{app:016X}_build'; port.logs = port.work / 'logs'; port.logs.mkdir(parents=True, exist_ok=True)
    dst, tmp, kf = port.work / 'dlc', port.work / 'dlc.partial', port.work / 'dlc.key'
    key = nsp.fingerprint([(t, p.name, p.stat().st_size, p.stat().st_mtime_ns) for t, p in more])
    if dst.is_dir() and nsp.reused(kf, key) is not None: say(f'{len(more)} DLC beside the container: reused (inputs unchanged)'); return dst
    nsp.rmtree(tmp); nsp.rmtree(kf); PROG.plan(2)
    try:
        m = port.unpack([p for _, p in more])
        PROG.stage('build nx_extract'); nx = nsp.build_nx_extract(paths.NXNATIVE, port.work, port.logs, port.env); PROG.end()
        PROG.stage('extract DLC')
        for t, p in more:
            i = t - app - 0x1000; say(f'DLC index {i}: {p.name}')
            nsp.run([nx, port.o.keys, '--aoc', m[p], tmp / str(i), f'{t:x}'], port.logs / f'aoc_{i}.log', env=port.env)
        nsp.swap_in(tmp, dst); kf.write_text(f'{key}\n{len(more)} DLC\n'); PROG.end(f'{len(more)} DLC')
    finally: port.drop_unpacked()
    return dst


def port_args(port, box, dlc):
    """The Switch 2 porter's arguments for a port whose options pipeline.Port has checked and completed from the configuration"""
    o = port.o
    have = [flag for flag, field in MISSING.items() if getattr(o, field)]
    if not o.prepare_shaders: have.append('--no-prepare-shaders')
    if have: raise BuildError(f'{", ".join(have)}: not there for a Switch 2 game')
    out = ['port', box, '-o', o.out, '--jobs', o.jobs, '--progress', PROG.mode]
    for flag, v in (('-p', o.version), ('-l', o.language), ('--app-name', o.app_name), ('--icon', o.icon), ('--device', o.device), ('--package', o.package), ('--shared-font', o.shared_font),
                    ('--vulkan-driver', o.vulkan_driver), ('--aoc-dir', dlc), ('--romfs-at', o.romfs_at), ('--settings', ' '.join(f'{k}={v}' for k, v in port.cfg_settings.items())),
                    ('--vercode-offset', o.vercode_offset), ('--alias-headroom', o.alias_headroom)):
        if v not in (None, '') and not (flag == '--vercode-offset' and v == 0): out += [flag, v]
    for flag, v in (('--install', o.install), ('--replace-signer', o.replace_signer), ('--debug', o.debug), ('--experimental', o.experimental), ('--native-keyboard', o.native_keyboard),
                    ('--external-display', o.external_display), ('--fps60', o.fps60), ('--touch', o.touch), ('--no-menu-button', o.no_menu_button), ('--mt-replay', o.mt_replay),
                    ('--romfs-push', o.romfs_push)):
        if v: out.append(flag)
    return out


def port(p, app, fam):
    """The whole port of a Switch 2 game. The Switch 2 porter reports its stages, errors and result itself: a failure ends this process with its exit code"""
    box = container(app, fam); port_args(p, box, None)   # an option it lacks fails now, not after the DLC
    say(f'{app:016X} is a Switch 2 game: ported with the Switch 2 engine')
    code = run(*port_args(p, box, extract_dlc(p, app, fam)), env=environment(p.cfg, p.tools))
    if code: raise SystemExit(code)


def install(a, data, apk, cfg):
    """`porter install` of a Switch 2 game's port → the exit code"""
    if a.romfs_at == 'sd': raise BuildError('--romfs-at sd: not there for a Switch 2 game')
    where = [] if a.romfs_at in (None, 'no-sd') else ['--romfs-at', a.romfs_at]   # no-sd: undo an earlier sd, which there never was
    device = a.device or cfg.get('device')
    return run('install', data, '--apk', apk, '--progress', PROG.mode, *(['--device', device] if device else []), *where,
               *(['--replace-signer'] if a.replace_signer else []), *(['--romfs-push'] if a.romfs_push else []), env=environment(cfg))


def rebuild(a, package, cfg):
    """`porter driver` / `porter host` of a Switch 2 game's app on the device → the exit code"""
    from porter.driver import library
    what = ['host', '--jobs', a.jobs] if a.cmd == 'host' else ['driver', '--system' if a.system else library(a.library)[0]]
    device = a.device or cfg.get('device')
    return run(*what, '--package', package, *(['--device', device] if device else []), *(['--json'] if a.json else []), env=environment(cfg))
