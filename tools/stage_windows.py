"""Stage a Windows test directory from the existing portable runtime and local wheels."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PYQT_VERSION = '5.15.11'
PYQT_WHEEL = f'PyQt5-{PYQT_VERSION}-cp38-abi3-win_amd64.whl'
PYQT_SHA256 = 'bdde598a3bb95022131a5c9ea62e0a96bd6fb28932cc1619fd7ba211531b7517'
PYQT_URL = ('https://files.pythonhosted.org/packages/56/d5/'
            '68eb9f3d19ce65df01b6c7b7a577ad3bbc9ab3a5dd3491a4756e71838ec9/' + PYQT_WHEEL)
WHEELS = {
    'pythonnet-3.0.5-py3-none-any.whl': 'f6702d694d5d5b163c9f3f5cc34e0bed8d6857150237fae411fefb883a656d20',
    'clr_loader-0.2.7.post0-py3-none-any.whl': 'e0b9fcc107d48347a4311a28ffe3ae78c4968edb216ffb6564cb03f7ace0bb47',
    'cffi-1.17.1-cp312-cp312-win_amd64.whl': '51392eae71afec0d0c8fb1a53b204dbb3bcabcb3c9b807eedf3e1e6ccf2de903',
    'pycparser-2.22-py3-none-any.whl': 'c3702b6d3dd8c7abc1afa565d7e63d53a1d0bd86cdc24edd75470f4de499cfcc',
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def replace_pyqt(runtime, wheel, metadata):
    """Refresh just the desktop bindings in the disposable runtime copy."""
    if digest(wheel) != PYQT_SHA256:
        raise ValueError(f'Invalid SHA-256 for {wheel.name}')
    bindings = {'PyQt5/QtCore.pyd', 'PyQt5/QtGui.pyd', 'PyQt5/QtWidgets.pyd', 'PyQt5/__init__.py'}
    with ZipFile(wheel) as archive:
        uic = runtime / 'PyQt5/uic'
        if uic.is_dir():
            shutil.rmtree(uic)
        for folder in runtime.glob('PyQt5-*.dist-info'):
            shutil.rmtree(folder)
        for entry in archive.namelist():
            if entry in bindings or entry.startswith(('PyQt5/uic/', f'PyQt5-{PYQT_VERSION}.dist-info/')):
                archive.extract(entry, runtime)
    metadata['PyQt5'].update(version=PYQT_VERSION, sha256=PYQT_SHA256, url=PYQT_URL)


def add_bridge(app, wheels):
    runtime = app / 'runtime'
    if not (runtime / 'python312.dll').is_file():
        raise ValueError('Expected Python 3.12 Windows x64')
    manifest = app / 'runtime.sha256'
    packages = app / 'runtime-packages.json'
    metadata = json.loads(packages.read_bytes())
    missing = {}
    for name, checksum in WHEELS.items():
        package, version, _ = name.split('-', 2)
        if package in metadata:
            info = metadata[package]
            if info.get('version') != version or info.get('sha256') != checksum:
                raise ValueError(f'Unexpected version or SHA-256 for {package}')
        elif digest(wheels / name) != checksum:
            raise ValueError(f'Invalid SHA-256 for {name}')
        else:
            missing[name] = checksum
    actual = {p.relative_to(app).as_posix(): digest(p) for p in runtime.rglob('*') if p.is_file()}
    expected = {}
    for line in manifest.read_text(encoding='ascii').splitlines():
        checksum, path = line.split('  ', 1)
        expected[path] = checksum
    if expected != actual:
        raise ValueError('Base runtime does not match its manifest')
    old_version = metadata['PyQt5']['version']
    replace_pyqt(runtime, wheels / PYQT_WHEEL, metadata)
    for name, checksum in missing.items():
        package, version, _ = name.split('-', 2)
        with ZipFile(wheels / name) as archive:
            for entry in archive.namelist():
                if (runtime / entry).is_file():
                    raise FileExistsError(entry)
                archive.extract(entry, runtime)
        if package in ('pythonnet', 'clr_loader'):
            license_path = f'licenses/{package}.txt'
            shutil.copyfile(ROOT / 'tools' / license_path, app / license_path)
        else:
            license_path = f'runtime/{package}-{version}.dist-info/LICENSE'
        metadata[package] = dict(version=version, sha256=checksum, license=license_path,
                                 url=f'https://pypi.org/project/{package}/{version}/')
    for package in metadata.values():
        if not (app / package['license']).stat().st_size:
            raise ValueError('Empty license file')
    for entry in ('clr.py', 'pythonnet/runtime/Python.Runtime.dll', 'clr_loader/ffi/dlls/amd64/ClrLoader.dll',
                  '_cffi_backend.cp312-win_amd64.pyd', 'pycparser/__init__.py'):
        if not (runtime / entry).stat().st_size:
            raise ValueError(f'Empty runtime component {entry}')
    manifest.write_text(''.join(f'{digest(p)}  {p.relative_to(app).as_posix()}\n'
                                for p in sorted(runtime.rglob('*')) if p.is_file()), encoding='ascii')
    packages.write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
    return old_version


def stage(base, wheels, destination, *, launcher=None):
    """Only copy the runtime, launcher and current source, never a user's settings."""
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as folder:
        bundle = Path(folder) / 'MMCS'
        app = bundle / 'app'
        app.mkdir(parents=True)
        binary = launcher or base / 'MMCS.exe'
        if launcher is None and not binary.is_file():
            binary = base / 'MMC.exe'
        shutil.copy2(binary, bundle / 'MMCS.exe')
        for name in ('runtime', 'licenses', 'launcher'):
            source = ROOT / 'tools/windows_launcher' if name == 'launcher' and launcher else base / 'app' / name
            shutil.copytree(source, app / name, ignore=shutil.ignore_patterns('__pycache__', '.DS_Store'))
        for name in ('runtime-packages.json', 'runtime.sha256', 'verify_runtime.py'):
            shutil.copy2(base / 'app' / name, app / name)
        previous = add_bridge(app, wheels)
        runtime_info = (base / 'app/Runtime.txt').read_text(encoding='utf-8').replace('MMC.exe', 'MMCS.exe')
        runtime_info = runtime_info.replace(f'PyQt5 {previous}', f'PyQt5 {PYQT_VERSION}')
        runtime_info = runtime_info.replace(f'/PyQt5/{previous}/', f'/PyQt5/{PYQT_VERSION}/')
        if 'KST · Python.NET' not in runtime_info:
            runtime_info += ('\nKST · Python.NET, clr-loader, cffi, pycparser. '
                             'See runtime-packages.json for licenses.\n')
        (app / 'Runtime.txt').write_text(runtime_info, encoding='utf-8')
        for name in ('README.md', 'COPYING', 'log.cfg', 'mmc.py', 'middleware.py'):
            shutil.copy2(ROOT / name, app / name)
        for name in ('drivers', 'measurement', 'utilities', 'utilities_qt'):
            (app / name).mkdir()
            for module in (ROOT / name).glob('*.py'):
                shutil.copy2(module, app / name / module.name)
        shutil.copy2(ROOT / 'measurement/example-machine.json', app / 'measurement')
        for name in ('documentation', 'fonts', 'res', 'ui', 'queues', 'instruments'):
            shutil.copytree(ROOT / name, app / name, ignore=shutil.ignore_patterns('__pycache__', '.DS_Store'))
        shutil.copy2(app / 'documentation/Recipe-Runs.md', app / '现场验收.md')
        bundle.rename(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('base', 'wheels', 'destination'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--launcher', type=Path, help='Rebuilt launcher from tools/windows_launcher')
    args = parser.parse_args()
    stage(args.base, args.wheels, args.destination, launcher=args.launcher)
