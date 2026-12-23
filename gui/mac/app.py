# Compiles mac-app/*.swift into dist/nx2android.app with the command line tools alone (no Xcode project) and opens it. The app is for this computer: it holds the
# paths of this checkout and its Python in Info.plist, and is signed ad hoc.
import hashlib, platform, plistlib, shutil, subprocess, sys, tempfile
from pathlib import Path

from porter import __version__
from porter.paths import REPO

OLDEST = '14.0'
SOURCE = REPO / 'mac-app'
ICON = REPO / 'gui/icon.png'
# macOS asks once before the app, or porter started by it, may read these folders, and shows this text
FOLDERS = [f'NS{x}UsageDescription' for x in ('DownloadsFolder', 'DesktopFolder', 'DocumentsFolder', 'RemovableVolumes', 'NetworkVolumes')]
USAGE = {'en': 'nx2android reads your prod.keys, your game files and your mods there.', 'de': 'nx2android liest dort deine prod.keys, deine Spieldateien und deine Mods.'}


class AppError(Exception):
    pass


def _run(cmd):
    try: subprocess.run([str(c) for c in cmd], check=True)
    except (OSError, subprocess.CalledProcessError) as e: raise AppError(f'cannot compile the app: {e}') from e


def digest(files, *more):
    """What the app was made from: it is compiled again only when this changes"""
    h = hashlib.sha256('\0'.join(more).encode())
    for f in files: h.update(f.name.encode() + b'\0' + f.read_bytes())
    return h.hexdigest()


def info(key, bundle_id='org.nx2android.mac', name='nx2android', **more):
    return {'CFBundleName': name, 'CFBundleIdentifier': bundle_id, 'CFBundleExecutable': 'nx2android', 'CFBundleIconFile': 'AppIcon', 'CFBundlePackageType': 'APPL',
            'CFBundleShortVersionString': __version__, 'CFBundleDevelopmentRegion': 'en', 'CFBundleLocalizations': ['en', 'de'], 'LSMinimumSystemVersion': OLDEST,
            'LSApplicationCategoryType': 'public.app-category.developer-tools', 'NSHighResolutionCapable': True,
            **dict.fromkeys(FOLDERS, USAGE['en']),
            'Nx2aRoot': str(REPO), 'Nx2aPython': sys.executable, 'Nx2aSources': key, **more}


def is_current(bundle, key):
    try: return plistlib.loads((bundle / 'Contents/Info.plist').read_bytes()).get('Nx2aSources') == key
    except (OSError, plistlib.InvalidFileException): return False


def write_icon(picture, out):
    with tempfile.TemporaryDirectory(suffix='.iconset') as d:
        for size in (16, 32, 128, 256, 512):
            for scale, name in ((1, f'icon_{size}x{size}.png'), (2, f'icon_{size}x{size}@2x.png')):
                try: subprocess.run(['sips', '-z', str(size * scale), str(size * scale), str(picture), '--out', f'{d}/{name}'], check=True, capture_output=True)
                except (OSError, subprocess.CalledProcessError) as e: raise AppError(f'cannot make the icon: {e}') from e
        _run(['iconutil', '-c', 'icns', d, '-o', out])


def build(folder=REPO / 'dist', test=None):
    """The app in folder, compiled unless it is current. test: a copy with its own bundle ID and mac-app/test/, which takes its commands from the folder test"""
    if sys.platform != 'darwin': raise AppError('the Mac app exists only for macOS; elsewhere: python -m gui')
    if not shutil.which('swiftc'): raise AppError('the Swift compiler is missing, run: xcode-select --install')
    swift = sorted(SOURCE.glob('*.swift')) + (sorted((SOURCE / 'test').glob('*.swift')) if test else [])
    folder.mkdir(parents=True, exist_ok=True)
    bundle, key = folder / 'nx2android.app', digest([*swift, ICON, Path(__file__)], str(REPO), sys.executable, __version__, str(test))
    if is_current(bundle, key): return bundle
    print('compiling nx2android.app, this takes about a minute', flush=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix='.nx2android-app-') as d:
        new = Path(d) / 'nx2android.app'
        for n in ('MacOS', 'Resources'): (new / 'Contents' / n).mkdir(parents=True)
        _run(['swiftc', '-O', '-swift-version', '5', '-parse-as-library', '-target', f'{platform.machine()}-apple-macosx{OLDEST}', *(['-D', 'TESTCOPY'] if test else []),
              '-o', new / 'Contents/MacOS/nx2android', *swift])
        write_icon(ICON, new / 'Contents/Resources/AppIcon.icns')
        more = dict(bundle_id='org.nx2android.mac.test', name='nx2android test', Nx2aTestFolder=str(test)) if test else {}
        (new / 'Contents/Info.plist').write_bytes(plistlib.dumps(info(key, **more)))
        for language, usage in USAGE.items():
            strings = new / f'Contents/Resources/{language}.lproj/InfoPlist.strings'; strings.parent.mkdir()
            strings.write_text(''.join(f'{x} = "{usage}";\n' for x in FOLDERS), encoding='utf-8')
        _run(['codesign', '--force', '--sign', '-', new])
        if bundle.exists(): shutil.rmtree(bundle)
        new.rename(bundle)
    return bundle


def main(open_it=True, test_copy=None):
    if test_copy:
        folder = Path(test_copy).resolve(); print(build(folder, test=folder)); return
    bundle = build()
    if open_it: _run(['open', bundle])
    print(f'{bundle}\nNext time a double click on it is enough.')
