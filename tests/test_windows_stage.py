"""The build must refuse a stale runtime or mismatched Python bridge."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from tools import stage_windows as build


class Packaging(TestCase):
    def test_bad_bridge_digest_cannot_change_runtime(self):
        from tools.stage_windows import add_bridge, WHEELS
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            runtime = app / 'runtime'
            runtime.mkdir()
            (runtime / 'python312.dll').write_bytes(b'fixture')
            (app / 'runtime-packages.json').write_text('{}')
            for name in WHEELS:
                (app / name).write_bytes(b'incorrect wheel')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                add_bridge(app, app)
            self.assertEqual([p.name for p in runtime.iterdir()], ['python312.dll'])

    def test_bridge_rejects_old_python_abi(self):
        from tools.stage_windows import add_bridge
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / 'runtime').mkdir()
            (app / 'runtime' / 'python39.dll').touch()
            with self.assertRaisesRegex(ValueError, '3.12'):
                add_bridge(app, app)


class PortableRuntime(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = self.root / 'base/app'
        self.wheels = self.root / 'wheels'
        self.wheels.mkdir()
        self.out = self.root / 'new'
        self.app.mkdir(parents=True)
        (self.app.parent / 'MMCS.exe').write_bytes(b'launcher')
        (self.app / 'launcher').mkdir()
        (self.app / 'licenses').mkdir()
        (self.app / 'licenses/GPL-3.0.txt').write_text('GPL')
        (self.app / 'Runtime.txt').write_text('PyQt5 5.15.9\nhttps://pypi.org/project/PyQt5/5.15.9/#files')
        (self.app / 'verify_runtime.py').touch()
        self.metadata = {'PyQt5': dict(version='5.15.9', license='licenses/GPL-3.0.txt')}
        self.components = ['clr.py', 'pythonnet/runtime/Python.Runtime.dll',
                           'clr_loader/ffi/dlls/amd64/ClrLoader.dll',
                           '_cffi_backend.cp312-win_amd64.pyd', 'pycparser/__init__.py']
        self.bindings = ['PyQt5/'+p for p in ('QtCore.pyd', 'QtGui.pyd', 'QtWidgets.pyd',
                                              '__init__.py', 'uic/__init__.py')]
        self.kept = ['PyQt5/sip.cp312-win_amd64.pyd', 'PyQt5/Qt5/bin/Qt5Core.dll']
        self.runtime = self.app / 'runtime'
        for name in self.bindings + self.kept + ['python312.dll', 'PyQt5/uic/obsolete.py',
                                                'PyQt5-5.15.9.dist-info/METADATA']:
            self.write_base(name)
        self.qt = self.wheels / 'PyQt5-5.15.11-cp38-abi3-win_amd64.whl'
        with ZipFile(self.qt, 'w') as z:
            for name in self.bindings+['PyQt5-5.15.11.dist-info/METADATA', 'PyQt5/QtNetwork.pyd']:
                z.writestr(name, b'new')
        digest = patch.object(build, 'PYQT_SHA256', build.digest(self.qt))
        digest.start()
        self.addCleanup(digest.stop)

    def write_base(self, name):
        path = self.runtime / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b'base')

    def bridge(self):
        for component in self.components:
            self.write_base(component)
        for name, checksum in build.WHEELS.items():
            key, version, _ = name.split('-', 2)
            self.metadata[key] = dict(version=version, sha256=checksum, license='licenses/GPL-3.0.txt')

    def stage(self, **options):
        (self.app / 'runtime-packages.json').write_text(json.dumps(self.metadata))
        (self.app / 'runtime.sha256').write_text(''.join(
            f'{build.digest(p)}  {p.relative_to(self.app).as_posix()}\n'
            for p in self.runtime.rglob('*') if p.is_file()))
        build.stage(self.app.parent, self.wheels, self.out, **options)

    def test_rebuilt_launcher_and_matching_source_are_staged_together(self):
        self.bridge()
        launcher=self.root/'rebuilt.exe'
        launcher.write_bytes(b'new launcher')
        self.stage(launcher=launcher)
        self.assertEqual((self.out/'MMCS.exe').read_bytes(),b'new launcher')
        self.assertEqual((self.out/'app/launcher/main.c').read_bytes(),
                         (build.ROOT/'tools/windows_launcher/main.c').read_bytes())
        self.assertEqual((self.app.parent/'MMCS.exe').read_bytes(),b'launcher')

    def test_existing_bridge_is_reused_and_only_staged_bindings_change(self):
        self.bridge()
        self.stage()
        app = self.out / 'app'
        runtime = app / 'runtime'
        for name in self.bindings + ['PyQt5-5.15.11.dist-info/METADATA']:
            self.assertEqual((runtime / name).read_bytes(), b'new')
        for name in self.components + self.kept:
            self.assertEqual((runtime / name).read_bytes(), b'base')
        for name in ['PyQt5/uic/obsolete.py', 'PyQt5-5.15.9.dist-info/METADATA']:
            self.assertTrue((self.runtime / name).is_file())
            self.assertFalse((runtime / name).exists())
        self.assertFalse((runtime / 'PyQt5/QtNetwork.pyd').exists())
        qt = json.loads((app / 'runtime-packages.json').read_bytes())['PyQt5']
        self.assertEqual((qt['version'], qt['sha256']), ('5.15.11', build.digest(self.qt)))
        self.assertNotIn('5.15.9', (app / 'Runtime.txt').read_text(encoding='utf-8'))
        self.assertEqual({f'{build.digest(p)}  {p.relative_to(app).as_posix()}'
                          for p in runtime.rglob('*') if p.is_file()},
                         set((app / 'runtime.sha256').read_text().splitlines()))

    def test_incompatible_bridge_metadata_blocks_output(self):
        self.bridge()
        self.metadata['pythonnet']['version'] = '3.0.0'
        with self.assertRaisesRegex(ValueError, 'pythonnet'):
            self.stage()
        self.assertFalse(self.out.exists())

    def test_missing_bridge_is_added_from_verified_wheels(self):
        patches = {}
        components = {'pythonnet': self.components[:2], 'clr_loader': self.components[2:3],
                      'cffi': self.components[3:4], 'pycparser': self.components[4:]}
        for name in build.WHEELS:
            package, version, _ = name.split('-', 2)
            path = self.wheels / name
            with ZipFile(path, 'w') as archive:
                for entry in components[package]:
                    archive.writestr(entry, b'component')
                archive.writestr(f'{package}-{version}.dist-info/LICENSE', b'license')
            patches[name] = build.digest(path)
        with patch.dict(build.WHEELS, patches):
            self.stage()
        for name in self.components:
            self.assertEqual((self.out / 'app/runtime' / name).read_bytes(), b'component')

    def test_bad_pyqt_wheel_blocks_output(self):
        self.bridge()
        self.qt.write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.stage()
        self.assertFalse(self.out.exists())
