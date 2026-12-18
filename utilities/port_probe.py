"""Run Windows device enumeration without loading native drivers into the GUI."""
import json
from pathlib import Path
import subprocess
import sys

PROBE_TIMEOUT_SECONDS = 8


def query(kind):
    executable = Path(sys.executable)
    if executable.name.lower() == 'pythonw.exe':
        console = executable.with_name('python.exe')
        if console.exists():
            executable = console
    command = ([sys.executable, '--port-probe', kind] if getattr(sys, 'frozen', False) else
               [str(executable), '-u', '-B', '-X', 'utf8', '-X', 'faulthandler',
                str(Path(__file__).resolve()), kind])
    probe_cwd = (
        Path(sys.executable).resolve().parent
        if getattr(sys, 'frozen', False)
        else Path(__file__).resolve().parents[1]
    )
    try:
        result = subprocess.run(
            command,
            cwd=probe_cwd if probe_cwd.is_dir() else None, capture_output=True,
            timeout=PROBE_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as error:
        raise OSError(f'{kind} 设备查询超时（{PROBE_TIMEOUT_SECONDS} 秒）') from error
    details = result.stderr.decode('utf-8', errors='replace').strip()
    if details and sys.stderr is not None:
        print(details, file=sys.stderr, flush=True)
    if result.returncode:
        reason = f' · {details.splitlines()[-1]}' if details else ''
        raise OSError(f'{kind} 设备查询异常退出 0x{result.returncode & 0xffffffff:08X}{reason}')
    try:
        ports = json.loads(result.stdout)
    except ValueError as error:
        raise OSError(f'{kind} 设备查询返回无效数据') from error
    if not isinstance(ports, list) or not all(isinstance(p, str) and p.strip() for p in ports):
        raise OSError(f'{kind} 设备查询返回无效端口列表')
    return ports


def main(kind=None):
    # The packaged interpreter uses an isolated ._pth; keep imports rooted in app.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from utilities import ports_finder
    kind = kind or sys.argv[1]
    if kind == 'COM':
        ports = ports_finder._com_ports()
    elif kind == 'SERIAL':
        ports = ports_finder._serial_ports()
    elif kind == 'KST':
        ports = ports_finder._apt_ports()
    else:
        raise ValueError(f'Unknown device probe: {kind}')
    print(json.dumps(ports, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    main()
