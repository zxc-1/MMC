"""Local station failures outside a Run. Always preserve the device error."""
from pathlib import Path
from uuid import uuid4

from measurement.method import now, save


def record_failure(root, station, operation, profile, error):
    if root is None:
        return  # Headless callers can opt out of persistent storage.
    folder = Path(root) / "diagnostics"
    try:
        folder.mkdir(exist_ok=True, parents=True)
        save(folder / (uuid4().hex + ".json"),
             dict(time=now(), machine=(profile or {}).get("machine", "SIM"),
                  operation=operation, exception=type(error).__name__,
                  reason=str(error), stop_requested=station.cancel.is_set(),
                  locked=station.locked))
    except OSError as failure:
        raise RuntimeError(f"{error} · 设备诊断写入失败 {failure}") from error
