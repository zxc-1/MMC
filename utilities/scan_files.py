"""Publish a complete MMC detector file from the same filesystem."""
import errno
import os
from pathlib import Path
from uuid import uuid4


def _publish_exclusive(tmp: Path, dest: Path):
    if os.name == "nt":
        os.rename(tmp, dest)
        return
    try:
        os.link(tmp, dest)
    except OSError as exc:
        if exc.errno in (errno.EPERM, errno.EOPNOTSUPP, errno.EXDEV, errno.ENOTSUP):
            fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
            try:
                with os.fdopen(fd, "wb") as out, tmp.open("rb") as src:
                    out.write(src.read())
                    out.flush()
                    os.fsync(out.fileno())
            except Exception:
                try:
                    dest.unlink(missing_ok=True)
                except OSError:
                    pass
                raise
            tmp.unlink(missing_ok=True)
            return
        raise
    try:
        tmp.unlink()
    except OSError:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def publish_csv(dest, header, points, *, replace=False):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.name}.{uuid4().hex}.part")
    try:
        with tmp.open("x", encoding="utf-8", newline="") as stream:
            stream.write(header)
            for x, y in points:
                stream.write(f"{x},{y}\n")
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(tmp, dest)
        else:
            _publish_exclusive(tmp, dest)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
