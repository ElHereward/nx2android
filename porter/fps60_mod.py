# 60 fps for a game that moves its world by a fixed step per frame (docs/ARCHITECTURE.md, 60 fps by a speed mod): a game profile's fps60_mod.tsv names a mod that
# rescales the game's speeds, and the port puts it into the data pack as fps60/, which the host uses when the player chooses 60 fps in the pause menu
# (nxnative/dm/host/hle_fps60_mod.c). The mod is someone's work under its own license, so the repository holds only where it is and the hashes of the files the profile was
# tested with: it is fetched for the player's own port and kept in the build folder. fps60_mod.tsv, tab-separated:
#   credit    who made it, its address and its license: said at the port
#   url       what the paths below follow, at a fixed revision
#   main      <build ID> <path> <sha256>                       code patch (.ips / .pchtxt) for main of that build
#   romfs     <file in the RomFS> <path> <sha256>              a data file as it is
#   romfs_ips <file in the RomFS> <path> <sha256> <sha256 of the game's file> <sha256 of the result>     an .ips for the player's own copy of the file
#   env       KEY=VALUE                                        a switch for 60 fps only
# The code patch is applied by the host to the rewritten main in memory, so both rates run from one copy of the code. A patch can therefore not touch an instruction
# the rewriter moved or replaced (mods/main.sites.tsv), nor bring one it would have to rewrite: build() refuses such a mod.
import hashlib, re, struct, urllib.request
from pathlib import Path

from porter import mods
from porter.paths import DM
from porter.upstream import settings_registry

FOLDER = 'fps60'          # in the data pack and in the app's files folder
FILE = 'fps60_mod.tsv'
COLUMNS = {'credit': 2, 'url': 2, 'main': 4, 'romfs': 4, 'romfs_ips': 6, 'env': 2}
ROW_BYTES = 64            # hle_fps60_mod.c ROW_BYTES


class Unusable(Exception): pass


class Mod:
    def __init__(self, path):
        self.credit = self.url = ''; self.main, self.romfs, self.env = {}, [], []
        for n, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
            if not line or line.startswith('#'): continue
            c = line.split('\t')
            if len(c) != COLUMNS.get(c[0]): raise ValueError(f'{path}:{n}: not a row of {FILE}: {line!r}')
            if c[0] in ('credit', 'url'): setattr(self, c[0], c[1])
            elif c[0] == 'main': self.main[c[1].lower()] = (c[2], c[3])
            elif c[0] == 'env': self.env.append(c[1])
            else: self.romfs.append((c[1], c[2], c[3], c[4] if len(c) > 4 else None, c[5] if len(c) > 5 else None))
        if not (self.credit and self.url and self.main and self.romfs): raise ValueError(f'{path}: credit, url, main and at least one RomFS file are needed')
        if bad := settings_registry.check_env(self.env, ('profile',), f'{path}: '): raise ValueError('; '.join(bad))


def of(title_id):   # the profile's Mod, None when it has none
    p = DM / 'games' / title_id.upper() / FILE
    return Mod(p) if p.is_file() else None


def download(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'nx2android'}), timeout=timeout) as r: return r.read(16 << 20)


def fetch(mod, path, sha, cache, get=download):
    """The mod's file at path, from cache or its address; only with the hash the profile names"""
    f = Path(cache) / sha
    if f.is_file() and hashlib.sha256(d := f.read_bytes()).hexdigest() == sha: return d
    try: d = get(mod.url + path.replace(' ', '%20'))
    except OSError as e: raise Unusable(f'{path} could not be fetched ({e})') from e
    if hashlib.sha256(d).hexdigest() != sha: raise Unusable(f'{path} is not the file the profile was tested with')
    f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(d); return d


def moved_code(sites):
    """[(start, end)] of the instructions the rewriter took out of their place, from mods/main.sites.tsv (patch_nso.py): a single one, or a window up to its end"""
    out = []
    for line in sites.splitlines():
        c = line.split('\t')
        if len(c) < 2 or line.startswith('#'): continue
        a = int(c[0], 16); out.append((a, int(c[2], 16) if c[1] == 'W' else a + 4))
    return sorted(out)


REWRITTEN = re.compile(r'\b[wx]18\b|tpidr|cntpct|cntvct|cntfrq|^(svc|hvc|smc|dc|ic|brk)\b')   # what patch_nso.py has to rewrite: x18, the thread registers, timers, traps


def code_rows(image, text_end, sites, writes):
    """main.tsv for the writes [(offset, bytes)] in the rewritten image; Unusable when one of them is code the rewriter handles"""
    from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM); moved = moved_code(sites); rows, k, last = [], 0, 0
    for off, new in sorted(writes):
        end = off + len(new)
        if off < last: raise Unusable(f'two patches at {off:#x}')
        if end > len(image): raise Unusable(f'a patch at {off:#x}, outside main')
        last = end
        while k < len(moved) and moved[k][1] <= off: k += 1
        if k < len(moved) and moved[k][0] < end: raise Unusable(f'a patch at {off:#x}, over an instruction the rewriter replaced')
        if off < text_end:
            if off % 4 or len(new) % 4: raise Unusable(f'a patch at {off:#x} that is no whole instruction')
            for i in range(0, len(new), 4):
                for x in md.disasm(new[i:i + 4], off + i):
                    if REWRITTEN.search(f'{x.mnemonic} {x.op_str}'): raise Unusable(f'a patch at {off + i:#x} the rewriter would have to rewrite: {x.mnemonic} {x.op_str}')
        for i in range(0, len(new), ROW_BYTES):
            b = new[i:i + ROW_BYTES]; rows.append(f'{off + i:#x}\t{image[off + i:off + i + len(b)].hex()}\t{b.hex()}\n')
    return f'# ROWS {len(rows)}\n' + ''.join(rows)


def text_end(fixups):   # main's code ends here (mods/main.fixups.tsv)
    m = re.search(r'^# TEXT_END\t(0x[0-9a-f]+)$', fixups, re.M)
    if not m: raise Unusable('main.fixups.tsv has no TEXT_END')
    return int(m[1], 16)


def build(mod, patched, game_file, out, cache, get=download):
    """Write the mod to the folder out. patched: the folder of the rewritten modules (main.patched.bin, .sites.tsv, .fixups.tsv); game_file(path): the bytes of the game's own
    RomFS file. Raises Unusable when it does not fit this port. → the number of code writes"""
    patched = Path(patched); fix = (patched / 'main.fixups.tsv').read_text(encoding='utf-8')
    if re.search(r'^# IMAGE_SIZE\t', fix, re.M): raise Unusable('main is rewritten with its patch area in front, which this does not support')
    m = re.search(r'^# BUILD_ID\t([0-9a-f]+)$', fix, re.M); bid = m[1] if m else ''
    if bid not in mod.main: raise Unusable(f'no patch for main build {bid[:16].upper()}')
    path, sha = mod.main[bid]; data = fetch(mod, path, sha, cache, get)
    writes = mods.parse_ips(data, path) if path.endswith('.ips') else mods.parse_pchtxt(data.decode('utf-8-sig'), path)[1]
    files = {'main.tsv': code_rows((patched / 'main.patched.bin').read_bytes(), text_end(fix), (patched / 'main.sites.tsv').read_text(encoding='utf-8'), writes).encode()}
    for name, path, sha, was, now in mod.romfs:
        data = fetch(mod, path, sha, cache, get)
        if was:
            own = bytearray(game_file(name))
            if hashlib.sha256(own).hexdigest() != was: raise Unusable(f'{name} is not the game\'s own file of this version')
            for off, new in mods.parse_ips(data, path, header=0):
                if off + len(new) > len(own): raise Unusable(f'{path} writes past the end of {name}')
                own[off:off + len(new)] = new
            data = bytes(own)
            if hashlib.sha256(data).hexdigest() != now: raise Unusable(f'{name} came out other than expected')
        files['romfs/' + name] = data
    files['env.txt'] = ''.join(e + '\n' for e in mod.env).encode()
    for name, data in files.items():
        f = Path(out) / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)
    return len(writes)


def env(files_folder):   # the data pack's rows: the pause menu's choice, 30 until the player takes 60
    return ['DM_FPS_CHOICE=1', 'DM_FPS_TARGET=30', f'DM_FPS60_MOD={files_folder}/{FOLDER}']
