"""Original MMC CSV format, shared by both acquisition paths and explicit exports."""
import math
import os
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from utilities import version
from measurement.calibration_trace import csv_line
from utilities.scan_files import publish_csv


def filename(metadata, detector):
    return f"{metadata['tstamp']:%Y%m%d%H%M%S}_det-{detector}_{metadata['scan_id']}.csv"


def coordinates(axis, fixed):
    unit = {"wave": "nm", "translation": "mm"}.get(axis, "deg")
    return dict(x_unit="index" if fixed else unit, position_unit=unit,
                theta2theta=axis == "theta2theta")


def _scale(metadata):
    unit = metadata.get("position_unit", metadata.get("x_unit", "nm"))
    text = f"# Steps/{unit}: {metadata['steps_per_value']:f}\n"
    if unit == "nm":
        offset = metadata.get("lam_0", metadata.get("zero_ofst", 0))
        text += f"# mm/nm: {metadata['mm_per_nm']:e}; lambda_0 (nm): {offset:.4f}\n"
    return text


def header(metadata, detector, simulated):
    unit = metadata.get("x_unit", "nm")
    return (("# SIM · offline simulation\n" if simulated else "") +
            f"# DATA RECORDED IN SOFTWARE VERSION: {version.__short_name__}v{version.__version__}\n"
            f"# {metadata['tstamp']:%Y-%m-%d %H:%M:%S} det#{detector}\n"
            + _scale(metadata) + csv_line(metadata.get("wavelength_calibration")) +
            f"# Position ({unit}),Signal (native units)\n")


def validate_trace(xs, ys):
    if (not len(xs) or len(xs) != len(ys) or not all(map(math.isfinite, xs))
            or not all(map(math.isfinite, ys))):
        raise ValueError("Incomplete scan or invalid detector reading")


def export_trace(destination, metadata, detector, xs, ys, *, simulated=False, replace=False):
    validate_trace(xs, ys)
    publish_csv(destination, header(metadata, detector, simulated), zip(xs, ys), replace=replace)


def publish_new(source, target):
    """Publish without replacing any pre-existing acquisition."""
    if os.name == "nt":
        source.rename(target)
    else:
        os.link(source, target)
        try:
            source.unlink()
        except OSError:
            target.unlink()
            raise


class ScanOutput:
    """One scan, all detectors. Keep partial evidence on failure or cancellation."""
    def __init__(self):
        self._stack = ExitStack()
        self._staged = []
        self._raw = {}
        self._detector = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._stack.close()

    def _open(self, dest, text):
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            raise FileExistsError(f"Scan already exists: {dest}")
        temp = dest.with_name(dest.name + "." + uuid4().hex + ".part")
        stream = self._stack.enter_context(temp.open("x", encoding="utf-8", newline=""))
        self._staged.append((temp, dest, stream))
        stream.write(text)
        return stream

    def prepare(self, metadata, detectors, settings, folder):
        stamp = metadata["tstamp"]
        destination = folder or settings.directory
        for index, detector in detectors:
            if destination is not None:
                self._detector[index] = self._open(
                    Path(destination) / filename(metadata, index),
                    header(metadata, index, settings.simulated))
            if settings.directory is not None:
                base = f"{stamp:%Y%m%d%H%M%S}_{detector.short_name()}_{index}"
                dest = Path(settings.directory) / (base + "_data.csv")
                if dest.exists():
                    dest = dest.with_name(base + "_" + uuid4().hex + "_data.csv")
                unit = metadata.get("position_unit", "nm")
                columns = f"Position ({unit}),Mechanical position ({unit}),Signal"
                if metadata.get("theta2theta"):
                    columns = "Sample theta (deg),Detector angle (deg),Signal"
                self._raw[index] = self._open(dest, (
                    f"# DATA RECORDED IN SOFTWARE VERSION: {version.__short_name__}v{version.__version__}\n"
                    + ("# SIM · offline simulation\n" if settings.simulated else "")
                    + f"# {stamp:%Y-%m-%d %H:%M:%S}\n" + _scale(metadata) + f"# {columns}\n"))

    def point(self, index, position, offset, x, signal, detector_angle=None):
        if index in self._raw:
            # MotionController.get_position() has already subtracted this axis offset.
            second = position + offset if detector_angle is None else detector_angle
            self._raw[index].write(f"{position},{second},{signal:e}\n")
        if index in self._detector:
            self._detector[index].write(f"{float(x)},{float(signal)}\n")

    def commit(self, check):
        for _, _, stream in self._staged:
            check()
            stream.flush()
            os.fsync(stream.fileno())
        self._stack.close()
        published = []
        try:
            for temp, dest, _ in self._staged:
                check()
                publish_new(temp, dest)
                published.append((temp, dest))
            check()
        except Exception as cause:
            errors = []
            for temp, dest in reversed(published):
                try:
                    dest.rename(temp)
                except OSError as error:
                    errors.append(str(error))
            if errors:
                raise OSError("无法撤回本次未完成的文件 · " + " / ".join(errors)) from cause
            raise
