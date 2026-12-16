"""The build must refuse a stale runtime or mismatched Python bridge."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase


class Packaging(TestCase):
    def test_bad_bridge_digest_cannot_change_runtime(self):
        from tools.stage_windows import add_bridge, WHEELS
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            runtime = app / 'runtime'
            runtime.mkdir()
            (runtime / 'python312.dll').write_bytes(b'fixture')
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
