# -*- mode: python ; coding: utf-8 -*-


block_cipher = None


a = Analysis(
    ['mmc.py'],
    pathex=['./', './ui'],
    binaries=[],
    datas=[('ui', 'ui'), ('res', 'res'), ('fonts', 'fonts'),
           ('measurement/example-machine.json', 'measurement'),
           ('documentation/Architecture.md', 'documentation'),
           ('documentation/Recipe-Runs.md', 'documentation'),
           ('documentation/Windows.md', 'documentation'),
           ('documentation/manual.pdf', 'documentation'),
           ('queues', 'queues'), ('log.cfg', '.'), ('COPYING', '.')],
    # execute pyinstaller mmc.spec to compile exe directly 
    # if pyinstaller --onefile --windowed mmc.py is used, it is going to overwrite the spec file
    # and create a malfunctioning exe that does not include the ui file
    hiddenimports=[
        'drivers.sr_810', 'drivers.sr_860', 'drivers.tl_kst101', 'drivers.thorlabs_net',
        'utilities.port_probe', 'serial.tools.list_ports', 'matplotlib.backends.backend_qt5agg',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='MMCS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)