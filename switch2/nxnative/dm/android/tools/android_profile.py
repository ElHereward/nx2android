#!/usr/bin/env python3
# A game profile's Android keys: dm/games/<id>/android.tsv (key <TAB> value, # comments), beside the profile's game.tsv. A profile without one has not been ported to Android.
# Keys (docs/ARCHITECTURE.md "Game profiles on Android"):
#   status       playable | wip (plays, but parts are missing: docs/PORT_STATUS.md says which) | boots | experimental
#   tested       <version> <device>: what the status was checked on
#   package      the app's package name (default org.nx2a.t<title ID in lowercase>: a package name's parts start with a letter)
#   orientation  landscape (default) | any
#   shaders      seen: only the shaders of the profile's shader_seen.tsv (what play has asked for) and those captured on the device, for a game with far more than it draws with
#   requires     device features, separated by spaces: bcn (BC texture compression)
#   sysdata      system data titles the game reads from the console's firmware, 16-digit hex title IDs separated by spaces (0100000000000802: MiiModel, the Mii heads Mario Kart 8 Deluxe builds);
#                porter extracts each from the player's firmware dump (--firmware) into the data pack, and the host mounts it in place of its stand-in
#   setting      <name>=<value>, one row each: the pause menu's defaults on first launch (rumble, docked, fps)
#   env          <KEY>=<VALUE>, one row each: host switches the game needs on Android (the data pack's env.txt)
# Usage: android_profile.py list;
#   android_profile.py <id> [<key>] (the profile's keys, or one key's value)
# From Python: import android_profile; p = android_profile.load(<id>) (None without android.tsv); p.status, p.package, p.settings, p.env
import os, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANDROID = HERE.parent
sys.path.insert(0, str(ANDROID.parent / 'games'))
import game   # noqa: E402  (the profile folders, DM_GAMES_DIR included)

STATUS = ('playable', 'wip', 'boots', 'experimental')
SETTINGS = {'rumble': ('0', '1'), 'docked': ('0', '1'), 'fps': ('0', '1'),   # the pause menu's settings (front_android.c settings_load)
            'sr': ('0', '1'), 'sharpness': ('0', '25', '50', '75', '100'),                         # Super resolution and its Sharpness, percent
            'fps_target': ('30', '60'),                                                            # the pause menu's Frame rate, where the profile has DM_FPS_CHOICE=1
            'render_scale': ('100', '85', '75', '67', '60', '50', '45', '40')}                                    # 3D resolution, percent (overlay_layout.h OV_RES_PCT)
REQUIRES = ('bcn',)
SINGLE = ('status', 'tested', 'package', 'orientation', 'requires', 'sysdata', 'shaders')
REPEAT = ('setting', 'env')


class ProfileError(Exception):
    pass


class AndroidProfile:
    def __init__(self, g):
        self.game, self.id, self.path = g, g.id, g.dir / 'android.tsv'
        self.rows = []
        for n, line in enumerate(self.path.read_text(encoding='utf-8').splitlines(), 1):
            if not line.strip() or line.lstrip().startswith('#'): continue
            k, _, v = line.partition('\t'); k, v = k.strip(), v.strip()
            if k not in SINGLE + REPEAT: raise ProfileError(f'{self.path}:{n}: unknown key {k!r} (keys: {", ".join(SINGLE + REPEAT)})')
            if k in SINGLE and any(r[0] == k for r in self.rows): raise ProfileError(f'{self.path}:{n}: {k} given twice')
            self.rows.append((k, v))
        self.check()

    def get(self, key, default=''):
        return next((v for k, v in self.rows if k == key), default)

    def values(self, key):
        return [v for k, v in self.rows if k == key]

    @property
    def name(self): return self.game.get('name', self.id)
    @property
    def status(self): return self.get('status', 'experimental')
    @property
    def tested(self): return self.get('tested')
    @property
    def package(self): return self.get('package') or f'org.nx2a.t{self.id.lower()}'
    @property
    def landscape(self): return self.get('orientation', 'landscape') == 'landscape'
    @property
    def requires(self): return self.get('requires').split()
    @property
    def sysdata(self): return [int(t, 16) for t in self.get('sysdata').split()]   # title IDs

    @property
    def settings(self):   # {'rumble': '1', ...}: the defaults the data pack's settings.txt starts with
        return dict(v.split('=', 1) for v in self.values('setting'))

    @property
    def env(self):   # ['KEY=VALUE', ...]
        return self.values('env')

    def check(self):
        bad = []
        if self.status not in STATUS: bad.append(f'status {self.status!r}: one of {", ".join(STATUS)}')
        if not re.fullmatch(r'[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+', self.package): bad.append(f'package {self.package!r} is not a package name')
        if self.get('shaders', 'seen') != 'seen': bad.append(f'shaders {self.get("shaders")!r}: only seen')
        elif self.get('shaders') and not (self.game.dir / 'shader_seen.tsv').is_file(): bad.append('shaders seen: the profile has no shader_seen.tsv')
        if self.get('orientation', 'landscape') not in ('landscape', 'any'): bad.append('orientation: landscape or any')
        bad += [f'requires {r!r}: one of {", ".join(REQUIRES)}' for r in self.requires if r not in REQUIRES]
        bad += [f'sysdata {t!r}: a 16-digit hex title ID' for t in self.get('sysdata').split() if not re.fullmatch(r'[0-9A-Fa-f]{16}', t)]
        for v in self.values('setting'):
            k, eq, val = v.partition('=')
            if not eq or k not in SETTINGS or val not in SETTINGS[k]: bad.append(f'setting {v!r}: ' + ', '.join(f'{n}={"|".join(vs)}' for n, vs in SETTINGS.items()))
        bad += [f'env {v!r}: KEY=VALUE' for v in self.values('env') if not re.fullmatch(r'[A-Z_][A-Z0-9_]*=.*', v)]
        if bad: raise ProfileError(f'{self.path}: ' + '; '.join(bad))


def load(gid):
    """The Android profile of a game profile (a title ID or a folder), None when the game has no android.tsv"""
    g = game.load(gid)
    return AndroidProfile(g) if (g.dir / 'android.tsv').is_file() else None


def all_profiles():   # every game profile, with its Android profile or None
    return [(g, AndroidProfile(g) if (g.dir / 'android.tsv').is_file() else None) for g in game.all_games()]


if __name__ == '__main__':
    a = sys.argv[1:]
    try:
        if a == ['list']:
            for g, p in all_profiles():
                if p: print(f'{g.id}\t{p.status}\t{p.package}\t{g.get("name", "")}')
        elif len(a) in (1, 2):
            p = load(a[0])
            if not p: sys.exit(f'{a[0]} has no android.tsv: not ported to Android')
            if len(a) == 2: print(getattr(p, a[1]) if a[1] in ('status', 'package', 'tested') else ' '.join(p.values(a[1])))
            else:
                for k, v in p.rows: print(f'{k}\t{v}')
        else:
            sys.exit('usage: android_profile.py list | <id> [<key>]')
    except ProfileError as e:
        sys.exit(f'[RED] {e}')
