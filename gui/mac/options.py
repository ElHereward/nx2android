# The options of a port as the window has them, and porter's arguments for them. Only what the user chose for a game is kept and passed; everything else is left to
# porter, whose defaults come from config.json and porter.local.json (porter/config.py), so a changed default reaches every game without a choice of its own.
from porter import config

PAUSE = ('labels', 'rumble', 'overlay', 'fps', 'docked', 'power_output', 'power_buffers', 'power_waits')   # the pause menu's first-launch settings the window offers (porter port --settings)
TEXTS = {'language': '--language', 'driver': '--vulkan-driver', 'icon': '--icon', 'appName': '--app-name', 'package': '--package', 'version': '--version', 'aspect': '--aspect',
         'sharedFont': '--shared-font'}
SWITCHES = {'fps60': '--fps60', 'touch': '--touch', 'mtReplay': '--mt-replay', 'debug': '--debug'}
NUMBERS = {'program': '--program', 'vercode': '--vercode-offset', 'aliasHeadroom': '--alias-headroom', 'stackHeadroom': '--stack-headroom'}
LEVEL = 'fps_level'   # how much the performance overlay shows, 1 to 5 (overlay_layout.h FPSO_*): a pause menu setting with a number
NOT_SWITCH2 = ('program', 'mods', 'aspect', 'stackHeadroom', 'prepareShaders')   # what porter refuses for a Switch 2 game (porter/switch2.py): not shown, and not passed
INSTALL_ONLY = ('romfsAt', 'romfsPush')   # they do not change the port
KINDS = {**dict.fromkeys((*TEXTS, 'romfsAt'), str), **dict.fromkeys((*SWITCHES, *PAUSE, 'menuButton', 'prepareShaders', 'romfsPush', 'experimental'), bool), **dict.fromkeys((*NUMBERS, LEVEL), int), 'mods': list}


def checked(name, value):
    """value as the option's type; None (the default again) for None, an empty text or an empty list. ValueError for another option or type"""
    kind = KINDS.get(name)
    if kind is None: raise ValueError(f'no such option: {name}')
    if value is None: return None
    if type(value) is not kind or kind is list and not all(isinstance(v, str) for v in value): raise ValueError(f'{name}: not a {kind.__name__}: {value!r}')
    if kind is str: value = value.strip()
    return None if value == '' or value == [] else value


def defaults(cfg):
    try: rows = config.settings_rows(cfg)
    except ValueError: rows = {}
    return {'language': cfg.get('language', ''), 'driver': cfg.get('vulkan_driver', ''), 'menuButton': cfg.get('menu_button', '').lower() != 'off', 'prepareShaders': True,
            **{k: rows[k] == '1' for k in PAUSE if rows.get(k) in ('0', '1')}, **({LEVEL: int(rows[LEVEL])} if rows.get(LEVEL, '') in tuple('12345') else {})}


def port_args(chosen, cfg, switch2=False):
    if switch2: chosen = {k: v for k, v in chosen.items() if k not in NOT_SWITCH2}
    out = []
    for k, flag in TEXTS.items():
        if chosen.get(k): out += [flag, chosen[k]]
    for k, flag in SWITCHES.items():
        if chosen.get(k): out.append(flag)
    for k, flag in NUMBERS.items():
        if chosen.get(k) is not None: out += [flag, str(chosen[k])]
    if chosen.get('menuButton') is not None: out.append('--menu-button' if chosen['menuButton'] else '--no-menu-button')
    if chosen.get('prepareShaders') is False: out.append('--no-prepare-shaders')   # (on without a word: porter does it for every game whose files pair the shaders)
    for m in chosen.get('mods') or []: out += ['--mod', m]
    pause = {k: str(int(chosen[k])) for k in (*PAUSE, LEVEL) if chosen.get(k) is not None}
    if pause: out += ['--settings', ' '.join(f'{k}={v}' for k, v in {**config.settings_rows(cfg), **pause}.items())]   # --settings takes the place of all the configured ones
    return out


def install_args(chosen, switch2=False):
    if switch2 and chosen.get('romfsAt') == 'sd': return []   # its porter has no place on the SD card
    return (['--romfs-at', chosen['romfsAt']] if chosen.get('romfsAt') else []) + (['--romfs-push'] if chosen.get('romfsPush') and chosen.get('romfsAt') else [])


def fingerprint(chosen, cfg, switch2=False):   # what a build was made with: another one now means the port is outdated
    return [port_args(chosen, cfg, switch2), {k: cfg.get(k, '') for k in ('language', 'vulkan_driver', 'menu_button', 'settings')}]
