"""Publish a complete MMC detector file from the same filesystem."""
import os
from pathlib import Path
from uuid import uuid4


def publish_csv(dest, header, points, *, replace=False):
    dest = Path(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    tmp = dest.with_suffix("." + uuid4().hex + ".part")
    with tmp.open("x",encoding="utf-8",newline="") as stream:
        stream.write(header)
        for x,y in points:
            stream.write(f"{x},{y}\n")
        stream.flush()
        os.fsync(stream.fileno())
    if not replace and dest.exists():
        raise FileExistsError(str(dest))
    tmp.replace(dest)
