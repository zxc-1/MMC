#
# @file log.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Thread-safe UTF-8 logger writing terminal diagnostics to stderr.
# @version See Git tags for version information.
# @date 2023.05.12
#
# @copyright Copyright (c) 2023
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#

import datetime
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

from utilities import version

__logfile = None
_lock = threading.RLock()

LOG_LEVEL_TERMINAL = 0
LOG_LEVEL_FILE = 0
MAX_DIR_SIZE = 1000
TRACE = True

DEBUG_LL = 0
TRACE_LL = 0
INFO_LL = 1
WARN_LL = 2
ERROR_LL = 3
FATAL_LL = 4


def _stderr_print(*parts):
    if sys.stderr is None:
        return
    try:
        print(*parts, file=sys.stderr, flush=True)
    except OSError:
        pass


def _find_log_cfg():
    candidates = [Path('log.cfg')]
    if getattr(sys, 'frozen', False):
        if hasattr(sys, '_MEIPASS'):
            candidates.append(Path(sys._MEIPASS) / 'log.cfg')
        candidates.append(Path(sys.executable).resolve().parent / 'log.cfg')
    candidates.append(Path(__file__).resolve().parents[1] / 'log.cfg')
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _parse_log_cfg(cfg_path: Path) -> bool:
    global LOG_LEVEL_TERMINAL, LOG_LEVEL_FILE, MAX_DIR_SIZE
    try:
        contents = cfg_path.read_text(encoding='utf-8-sig')
    except OSError as exc:
        _stderr_print('Failed to read log configuration file:', exc)
        return False
    parsed = {}
    for raw_line in contents.splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, val = line.split('=', 1)
        parsed[key.strip()] = val.strip()
    required = ('LOG_LEVEL_TERMINAL', 'LOG_LEVEL_FILE', 'MAX_DIR_SIZE')
    if not all(k in parsed for k in required):
        _stderr_print('Log configuration file format invalid.')
        return False
    try:
        term_ll = int(parsed['LOG_LEVEL_TERMINAL'])
        file_ll = int(parsed['LOG_LEVEL_FILE'])
        max_dir = int(parsed['MAX_DIR_SIZE'])
    except ValueError as exc:
        _stderr_print('Log configuration values invalid, keeping defaults:', exc)
        return False
    LOG_LEVEL_TERMINAL = term_ll
    LOG_LEVEL_FILE = file_ll
    MAX_DIR_SIZE = max(1, max_dir)
    return True


def _prune_old_logs(logdir: Path):
    if MAX_DIR_SIZE <= 0 or not logdir.is_dir():
        return
    try:
        entries = [p for p in logdir.iterdir() if p.is_file()]
    except OSError:
        return
    if len(entries) < MAX_DIR_SIZE:
        return
    entries.sort(key=lambda p: (p.stat().st_mtime if p.exists() else 0.0, p.name))
    to_remove = entries[:max(0, len(entries) - MAX_DIR_SIZE + 1)]
    for old_file in to_remove:
        try:
            old_file.unlink()
        except OSError:
            pass


def register(log_dir=None):
    global __logfile

    with _lock:
        if __logfile is not None:
            try:
                __logfile.close()
            except OSError:
                pass
            __logfile = None

        cfg_path = _find_log_cfg()
        log_file_found = _parse_log_cfg(cfg_path) if cfg_path is not None else False

        if log_dir is not None:
            candidates = [Path(log_dir)]
        else:
            fallback_base = Path(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir()) / 'MMC' / 'logs'
            temp_base = Path(tempfile.gettempdir()) / 'MMC' / 'logs'
            candidates = [Path('logs'), fallback_base, temp_base]

        logname = time.strftime('%Y%m%dT%H%M%S')
        last_error = None
        for candidate in candidates:
            try:
                candidate.mkdir(parents=True, exist_ok=True)
                _prune_old_logs(candidate)
                target = candidate / f'{logname}_{version.__version__}.txt'
                __logfile = open(target, 'a', encoding='utf-8', errors='replace')
                break
            except OSError as exc:
                last_error = exc
                __logfile = None

    if __logfile is None:
        error('Failed to open log file:', last_error)
        error('Logger failed to initialize. This will be reported.')
    else:
        info('Logger opened log file.')
        info('Logger initialized. Terminal log level: %d; File log level: %d.' % (
            LOG_LEVEL_TERMINAL, LOG_LEVEL_FILE))
        if log_file_found:
            info('Log configuration file found.')
        else:
            warn('No log configuration file found.')


def logging_to_file():
    return __logfile is not None


def debug(*arg, **end):
    if LOG_LEVEL_TERMINAL <= DEBUG_LL or LOG_LEVEL_FILE <= DEBUG_LL:
        _out('[DEBUG]', arg, DEBUG_LL)


def trace(*arg, **end):
    if TRACE:
        _out('[TRACE]', arg, TRACE_LL, _t=True)


def info(*arg, **end):
    if LOG_LEVEL_TERMINAL <= INFO_LL or LOG_LEVEL_FILE <= INFO_LL:
        _out('[INFO ]', arg, INFO_LL)


def warn(*arg, **end):
    if LOG_LEVEL_TERMINAL <= WARN_LL or LOG_LEVEL_FILE <= WARN_LL:
        _out('[WARN ]', arg, WARN_LL)


def error(*arg, **end):
    if LOG_LEVEL_TERMINAL <= ERROR_LL or LOG_LEVEL_FILE <= ERROR_LL:
        _out('[ERROR]', arg, ERROR_LL)


def fatal(*arg, **end):
    if LOG_LEVEL_TERMINAL <= FATAL_LL or LOG_LEVEL_FILE <= FATAL_LL:
        _out('[FATAL]', arg, FATAL_LL)


def _caller_summary(_t=False):
    frame = None
    cur = None
    try:
        frame = sys._getframe(3)
        fname = os.path.basename(frame.f_code.co_filename)
        flf = ('[%s:%d | %s]' % (fname, frame.f_lineno, frame.f_code.co_name)).ljust(50, ' ')
        if not _t:
            return flf, ''
        objs = []
        cur = frame
        while cur is not None:
            cname = os.path.basename(cur.f_code.co_filename)
            objs.append('[%s:%d | %s]' % (cname, cur.f_lineno, cur.f_code.co_name))
            cur = cur.f_back
        return flf, '->\n\t'.join(objs[::-1])
    except ValueError:
        return '[unknown:0 | unknown]'.ljust(50, ' '), ''
    finally:
        del cur
        del frame


def _out(_l, _m, _ll, _t=False):
    flf, cstack = _caller_summary(_t)
    msg = ' '.join(str(part) for part in _m)
    body = flf
    if cstack:
        body += ' ' + cstack
    if msg:
        body += ' ' + msg
    line = f'{_l} {body}\n'
    ts = datetime.datetime.now().time().strftime('%H:%M:%S.%f')

    with _lock:
        if __logfile is not None and LOG_LEVEL_FILE <= _ll:
            try:
                __logfile.write(f'{ts} {line}')
                __logfile.flush()
            except OSError:
                pass
        if LOG_LEVEL_TERMINAL <= _ll and sys.stderr is not None:
            try:
                sys.stderr.write(f'{ts} {line}')
                sys.stderr.flush()
            except OSError:
                pass


def finish():
    global __logfile
    if __logfile is not None:
        info('Program complete; logger closing log file.')
    with _lock:
        if __logfile is not None:
            try:
                __logfile.close()
            except OSError:
                pass
            __logfile = None
