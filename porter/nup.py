# NUP containers (.nup: a base game, updates and DLC in one file, each an exefs/ and romfs/ tree whose files are plain or one zstd frame each, with a SHA-256 per file; format version 1):
# read and extracted into the layout nx_extract writes, <version>/{ExeFS,RomFS}, control.nacp and icon.jpg, so every later stage is the same. Its files are not encrypted: no keys are read.
# A container may hold no base game: a base record without files (Pokemon Pokopia's v655360) or none at all. The update must then be the whole game.
import hashlib, mmap, struct
from pathlib import Path, PurePosixPath

from porter.dumps import zstd_mod
from porter.upstream import BuildError

EXT = '.nup'
SUPER = struct.Struct('<4sHHQQ32sQQII16s32s')   # magic + version, header size, -, TOC offset, size, SHA-256, start of the file data, file size, packages, flags, UUID, -
TOC = struct.Struct('<4sIQQQQQ')                # magic, packages, folders, files, name pool offset, size, -
PKG = struct.Struct('<QIIIIBBHIQI20x')          # title ID, root folder, exefs, romfs, version, kind, flags, -, -, meta offset, size
DIR = struct.Struct('<IIIIQ')                   # name offset, length, first child slot, children, -
FILE = struct.Struct('<IIQQQ32sBBH12x')         # name offset, length, size, data offset, stored size, SHA-256, codec, flags, -
NONE = 0xFFFFFFFF
BASE, UPDATE, DLC = 0, 1, 2
RAW, ZSTD = 0, 1
NACP, ICON, ICONS = 2, 3, 10                    # meta records
CHUNK = 4 << 20


def is_nup(p): return Path(p).suffix.lower() == EXT


def find(folder):
    """The folder's container, None without one; two stop the port (one game per folder)"""
    have = sorted(p for p in Path(folder).iterdir() if is_nup(p) and p.is_file() and not p.name.startswith('.') and p.stat().st_size)
    if len(have) > 1: raise BuildError(f'more than one NUP in the folder, keep one per folder: {", ".join(p.name for p in have)}')
    return have[0] if have else None


class Package:
    def __init__(self, rec):
        self.title, self.root, self.exefs, self.romfs, self.version, self.kind, self.flags, _, _, self.meta_off, self.meta_size = rec


class Nup:
    """An open container. Its table of contents is checked against its SHA-256 and every record's bounds; a file's content against its SHA-256 as it is read"""

    def __init__(self, path):
        self.path = Path(path)
        with open(self.path, 'rb') as f:
            try: self.mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            except ValueError: self.bad('an empty file')
        try: self._open()
        except struct.error: self.close(); self.bad('its table of contents is cut short')
        except BaseException: self.close(); raise

    def __enter__(self): return self
    def __exit__(self, *a): self.close()
    def close(self): self.mm.close()
    def bad(self, why): raise BuildError(f'{self.path.name}: {why}') from None

    def _open(self):
        if len(self.mm) < SUPER.size or self.mm[:3] != b'NUP': self.bad('not a NUP container')
        magic, head, _, at, size, sha, self.data, total, count, flags, _, _ = SUPER.unpack_from(self.mm)
        if magic[3] != 1: self.bad(f'NUP format version {magic[3]}, porter reads version 1')
        if flags: self.bad(f'NUP flags {flags:#x} porter does not know')
        if total != len(self.mm): self.bad(f'{len(self.mm):,} bytes, its header says {total:,}: a copy or download cut short')
        if at < SUPER.size or at + size > total: self.bad('its table of contents is out of bounds')
        t = self.mm[at:at + size]
        if hashlib.sha256(t).digest() != sha: self.bad('its table of contents does not match its SHA-256: a damaged file')
        magic, npkg, ndir, nfile, pool, npool, _ = TOC.unpack_from(t)
        slots = TOC.size + npkg * PKG.size + ndir * DIR.size + nfile * FILE.size
        if magic != b'TOC\1' or npkg != count or not npkg or not slots <= pool <= pool + npool <= size: self.bad('a malformed table of contents')
        names = t[pool:pool + npool]
        def name(off, n):
            if off + n > npool: self.bad('a name out of bounds')
            return names[off:off + n].decode('utf-8', 'surrogateescape')
        p = TOC.size
        self.packages = [Package(PKG.unpack_from(t, p + i * PKG.size)) for i in range(npkg)]; p += npkg * PKG.size
        self.dirs = [(name(o, n), first, kids) for o, n, first, kids, _ in (DIR.unpack_from(t, p + i * DIR.size) for i in range(ndir))]; p += ndir * DIR.size
        self.files = []
        for i in range(nfile):
            o, n, fsize, off, stored, fsha, codec, _, _ = FILE.unpack_from(t, p + i * FILE.size); f = name(o, n)
            if codec not in (RAW, ZSTD): self.bad(f'{f}: codec {codec}, porter reads plain and zstd files')
            if fsize and (off < self.data or off + stored > total or codec == RAW and stored != fsize): self.bad(f'{f}: out of bounds')
            self.files.append((f, fsize, off, stored, fsha, codec))
        self.slots = struct.unpack_from(f'<{(pool - slots) // 4}I', t, slots)
        for k in self.packages:
            if k.root >= ndir or any(d != NONE and d >= ndir for d in (k.exefs, k.romfs)) or k.meta_off + k.meta_size > total: self.bad('a package out of bounds')

    def tree(self, d, at='', depth=0):
        """[(path, file index)] under folder d. A name that is not one plain path component is refused: it becomes a path on this PC"""
        if depth > 64: self.bad('folders nested too deep')
        out, (_, first, kids) = [], self.dirs[d]
        if first + kids > len(self.slots): self.bad('a folder out of bounds')
        for s in self.slots[first:first + kids]:
            if s >= len(self.dirs) + len(self.files): self.bad('a folder entry out of bounds')
            isdir = s < len(self.dirs); n = self.dirs[s][0] if isdir else self.files[s - len(self.dirs)][0]
            if n in ('', '.', '..') or '/' in n or '\\' in n or '\0' in n: self.bad(f'an invalid name: {n!r}')
            if isdir: out += self.tree(s, f'{at}{n}/', depth + 1)
            elif n != '.listing': out.append((at + n, s - len(self.dirs)))   # .listing: a dump tool's own file
        return out

    def size(self, d): return 0 if d == NONE else sum(self.files[i][1] for _, i in self.tree(d))

    def write(self, i, out, done=lambda n: None):
        name, size, off, stored, sha, codec = self.files[i]
        h, n = hashlib.sha256(), 0
        z = zstd_mod().ZstdDecompressor() if codec == ZSTD and size else None
        for p in range(off, off + stored, CHUNK):
            b = self.mm[p:min(p + CHUNK, off + stored)]
            while True:
                more = False
                if z:   # never more than the file's own size at once: a damaged or hostile frame may claim any amount
                    try: b = z.decompress(b, max_length=min(CHUNK, size - n + 1)); more = not z.needs_input and not z.eof
                    except (zstd_mod().ZstdError, EOFError) as e: self.bad(f'{name} does not decompress ({e}): a damaged file')
                n += len(b)
                if n > size: self.bad(f'{name} is longer than its record says: a damaged file')
                h.update(b); out.write(b); done(len(b))
                if not more: break
                b = b''
        if n != size or h.digest() != sha: self.bad(f'{name} does not match its size or SHA-256: a damaged file')

    def meta(self, k):
        out, p, end = {}, k.meta_off, k.meta_off + k.meta_size
        while p + 8 <= end:
            kind, _, n = struct.unpack_from('<HHI', self.mm, p); p += 8
            if p + n > end: self.bad('a meta record out of bounds')
            out.setdefault(kind, self.mm[p:p + n]); p += n
        return out

    # ---- what it holds ----
    def app(self):
        """The game's title ID, from its packages' own (an update's may be the program's …000 or …800)"""
        ids = {k.title & ~0xFFF for k in self.packages if k.kind in (BASE, UPDATE)}
        if len(ids) != 1: self.bad('holds more than one game' if ids else 'holds no game, only DLC')
        return ids.pop()

    def base(self): return next((k for k in self.packages if k.kind == BASE and k.exefs != NONE and self.size(k.exefs)), None)

    def versions(self):
        """{version: package}: v0 only when the base game's files are there"""
        out = {f'v{k.version}': k for k in self.packages if k.kind == UPDATE}
        if b := self.base(): out['v0'] = b
        if not out: self.bad('holds no game files')
        return out

    def dlc(self):
        app = self.app(); out = {k.title: k for k in self.packages if k.kind == DLC}
        for t, k in out.items():
            if not 0 < t - app - 0x1000 <= 2000 or k.romfs == NONE: self.bad(f'{t:016X} is not a DLC of {app:016X} with a RomFS')
        return out

    # ---- extraction ----
    def parts(self, ver):
        """(ExeFS folder, RomFS folder) of a version; an update without one of them has the base game's"""
        k, b = self.versions()[ver], self.base()
        exe = k.exefs if k.exefs != NONE else b.exefs if b else NONE
        rom = k.romfs if k.romfs != NONE else b.romfs if b else NONE
        if exe == NONE or rom == NONE: self.bad(f'{ver} has no {"ExeFS" if exe == NONE else "RomFS"}, and the container holds no base game')
        return exe, rom

    def extract_tree(self, d, dst, done=lambda n: None):
        """Folder d → dst; returns (files, bytes)"""
        n = 0; files = self.tree(d)
        for rel, i in files:
            p = Path(dst, *PurePosixPath(rel).parts); p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, 'wb') as f: self.write(i, f, done)
            n += self.files[i][1]
        return len(files), n

    def control(self, ver, dst):
        """control.nacp and icon.jpg, where the container has them: the version's own, else those of another package of the game"""
        k = self.versions()[ver]; meta = {}
        for q in (k, *(q for q in self.packages if q.kind in (BASE, UPDATE) and q is not k)):
            for t, b in self.meta(q).items(): meta.setdefault(t, b)
        if meta.get(NACP): Path(dst, 'control.nacp').write_bytes(meta[NACP])
        if icon := meta.get(ICON) or first_icon(meta.get(ICONS, b'')): Path(dst, 'icon.jpg').write_bytes(icon)

    def extract(self, ver, dst, done=lambda n: None):
        exe, rom = self.parts(ver); dst = Path(dst); dst.mkdir(parents=True, exist_ok=True)
        a = self.extract_tree(exe, dst / 'ExeFS', done); b = self.extract_tree(rom, dst / 'RomFS', done)
        self.control(ver, dst)
        return a[0] + b[0], a[1] + b[1]


def first_icon(b):
    """The icon of a localized icons record (language tag length, tag, size, picture, …): the English one, else the first"""
    have, p = {}, 0
    while p < len(b):
        n = b[p]; tag = b[p + 1:p + 1 + n].decode('utf-8', 'replace').lower(); p += 1 + n
        if p + 4 > len(b): break
        size = struct.unpack_from('<I', b, p)[0]; have.setdefault(tag, b[p + 4:p + 4 + size]); p += 4 + size
    return have.get('en-us') or next((v for t, v in have.items() if t.startswith('en')), None) or next(iter(have.values()), None)
