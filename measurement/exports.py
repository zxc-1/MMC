"""CSV snapshots never share mutable traces or widgets with the writer."""
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from threading import Thread

from measurement.scan_output import export_trace, filename, validate_trace


@dataclass(frozen=True)
class CsvRequest:
    path: Path
    detector: int
    metadata: dict
    xs: tuple
    ys: tuple
    simulated: bool
    replace: bool

    @classmethod
    def snapshot(cls, dest, detector, metadata, record, simulated, *, replace):
        xs, ys = tuple(record["x"]), tuple(record["y"])
        validate_trace(xs, ys)
        return cls(Path(dest), detector, deepcopy(metadata), xs, ys, simulated, replace)

    def write(self):
        export_trace(self.path, self.metadata, self.detector, self.xs, self.ys,
                     simulated=self.simulated, replace=self.replace)


def save_once(record, metadata, detector, scan_id, directory, simulated):
    """Synchronous API for existing scripted, non-interactive one-shot callers."""
    if not record or not metadata:
        raise ValueError("Missing scan data or metadata")
    if scan_id is not None and metadata["scan_id"] != scan_id:
        raise ValueError("Scan number mismatch")
    target = Path(directory or ".") / filename(metadata, detector)
    request = CsvRequest.snapshot(target, detector, metadata, record, simulated, replace=False)
    if directory is None:
        return False
    request.write()
    return True


class CsvExports:
    """One serial batch. Closing is allowed after delivery, including errors."""
    def __init__(self):
        self._worker = None

    @property
    def busy(self):
        return self._worker is not None

    def submit(self, requests):
        if self.busy:
            raise RuntimeError("请等待 CSV 保存完成")
        batch = tuple(requests)
        if not batch:
            return
        if len({item.path.resolve() for item in batch}) != len(batch):
            raise ValueError("请为每条记录选择不同的文件名")
        self._saved, self._error = 0, None
        self._worker = Thread(target=self._write, args=(batch,), name="MMC-csv")
        try:
            self._worker.start()
        except Exception:
            self._worker = None
            raise

    def _write(self, batch):
        for request in batch:
            try:
                request.write()
            except Exception as error:
                self._error = f"{request.path} · {error}"
                break
            self._saved += 1

    def poll(self):
        if not self.busy or self._worker.is_alive():
            return None
        self._worker.join()
        self._worker = None
        return self._saved, self._error
