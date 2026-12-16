"""One owner for all resources acquired during a device-manager connection."""
from copy import deepcopy
from threading import Event

from measurement.method import require


class AxisDisplay:
    """Read cached positions only. The Bench worker owns every serial exchange."""
    def __init__(self, bench, key):
        self.bench = bench
        self.key = key

    def short_name(self):
        return {"wave": "MP789", "sample": "MP792 Sample", "detector": "MP792 Detector"}[self.key]

    def port_name(self):
        return self.bench.profile["ports"]["main" if self.key == "wave" else "rotation"]

    def get_steps_per_value(self):
        return self.bench.profile["axes"][self.key]["steps"]


class DeviceConnection:
    def __init__(self, dummy, detectors, controllers, station, profile, *, drivers, automatic=False):
        require(not automatic or (profile and not dummy), "自动连接必须使用已核验机台")
        require(not (profile and dummy), "模拟模式不能打开机台端口")
        self.drivers = drivers
        self.dummy = dummy
        self.detector_specs = tuple(detectors)
        self.controller_specs = tuple(controllers)
        self.station = station
        self.profile = deepcopy(profile)
        self.cancelled = Event()
        self.detectors = []
        self.axes = [None]
        self._resources = []
        self._connected = False

    def cancel(self):
        self.cancelled.set()
        if self.profile is not None:
            self.station.request_cancel("connect")

    def _check(self):
        if self.cancelled.is_set():
            raise InterruptedError("已取消连接")

    def open(self, verify, status, progress):
        require(not self._connected and not self._resources, "设备仍在使用")
        try:
            self._check()
            if self.profile is None:
                self._open_drivers(status, progress)
            else:
                status("正在检查已核验机台的三个端口…")
                self.station.open_claimed(self.profile, verify=verify)
                self._resources.append(self.station.disconnect)
                bench = self.station.bench
                self.detectors.append(bench.detector)
                self.axes.extend(AxisDisplay(bench, key) for key in ("wave", "sample", "detector"))
            self._check()
            self._connected = True
        except Exception:
            if self.profile is not None and self.station.owner == "connect":
                self.station.release("connect")
            self.close()
            raise

    def _open_drivers(self, status, progress):
        specs = self.detector_specs + self.controller_specs
        seen = set()
        for index, (model, port) in enumerate(specs):
            self._check()
            status(f"Connecting {model} on {port}…")
            if index < len(self.detector_specs):
                if self.dummy:
                    detector = self.drivers.Detector(True, model, port)
                else:
                    detector = self.drivers.Detector(False, model, port, cancelled=self.cancelled)
                self.detectors.append(detector)
                self._track(detector.pa, seen)
            else:
                axes = self.drivers.new_motion_controller(self.dummy, model, port)
                for axis in axes or ():
                    if axis:
                        self._track(axis._motor_ctrl, seen)
                require(axes and all(axes), f"No axes detected on {port}")
                self.axes.extend(axes)
            progress(round(10000 * (index + 1) / len(specs)))

    def _track(self, driver, seen):
        if driver is None or id(driver) in seen:
            return
        seen.add(id(driver))
        close = getattr(driver, "close", None)
        if close is None and getattr(driver, "s", None) is not None:
            close = driver.s.close
        if close:
            self._resources.append(close)

    def close(self):
        failed = []
        errors = []
        for close in reversed(self._resources):
            try:
                close()
            except Exception as exc:
                failed.append(close)
                errors.append(str(exc))
        self._resources = list(reversed(failed))
        if errors:
            raise RuntimeError("断开设备失败 · " + " / ".join(errors))
        self._connected = False
        self.detectors.clear()
        self.axes[:] = [None]


class ConnectionLifecycle:
    """A connection stays reserved until its result is accepted or discarded."""
    def __init__(self, station, operations, control):
        self.control = control
        self.station, self.operations = station, operations
        self.device = self._claim = None
        self.connecting = self.connected = False

    @property
    def pending(self):
        return self.device if self.connecting else None

    def prepare(self, device):
        if self.device or self.connecting:
            raise RuntimeError("请先释放上次连接")
        claim = self.operations.claim("connect")
        try:
            if device.profile is not None:
                self.station.claim("connect")
        except Exception:
            claim.release()
            raise
        self.device, self._claim = device, claim
        self.connecting = True

    def _finish(self):
        self.connecting = False
        if self._claim is not None:
            self._claim.release()
            self._claim = None

    def accept(self, device):
        if not self.connecting or device is not self.device:
            return False
        try:
            if device.cancelled.is_set():
                device.close()
                self.device = None
                return False
            self.connected = True
            return True
        finally:
            self._finish()

    def failed(self, device=None):
        if device is not None and device is not self.pending:
            return False
        # DeviceConnection.open attempts cleanup. Retain it for a retry on close failure.
        if self.connecting:
            try:
                if self.station.owner == "connect":
                    self.station.release("connect")
            finally:
                self._finish()
            return True
        return False

    def disconnect(self):
        if self.connecting or self.operations.busy:
            raise RuntimeError("设备使用中，不能断开")
        self.control.unbind()
        self.connected = False
        if self.device is not None:
            self.device.close()
            self.device = None
