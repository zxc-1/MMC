"""Background ownership of an active recipe. Polling only copies completed snapshots."""
from copy import deepcopy
from threading import Condition, Event, Thread
from time import monotonic

from measurement.method import require


class RunTask:
    """One execution spans a confirmed step and any automatic background steps.

    Between steps the caller owns the session. During acquisition only the
    worker accesses the session and files. UI actions set cancellation events.
    """
    def __init__(self, session):
        self._session = session
        session.autonomous = True
        self.worker = None
        self._running = False
        self._ended = False
        self._condition = Condition()
        self._wake = Event()
        self._frame = None
        self._error = None
        self._fast_forward = None
        self.source = session.source
        self.folder = session.folder
        self.lib = session.lib

    def __getattr__(self, name):
        # Synchronous commands (archive, retest, read, etc.) require ownership.
        if self._running:
            raise RuntimeError(f"采集尚未退出，不能访问 {name}")
        return getattr(self._session, name)

    @property
    def run(self):
        return self._record if self._running else self._session.run

    @property
    def state(self):
        return self.run["state"]

    @property
    def row(self):
        return self.run["plan"][self.run["cursor"]]

    @property
    def points(self):
        return self._points if self._running else self._session.points

    @property
    def before(self):
        return self._before if self._running else self._session.before

    @property
    def pausing(self):
        return self._pause.is_set() if self._running else self._session.pausing

    @property
    def automatic_background(self):
        return self._automatic if self._running else self._session.automatic_background

    def confirm(self):
        require(not self._running, "采集正在运行")
        s = self._session
        if self.source == "file":
            return s.confirm()
        s.accept_switch()
        self._cancel, self._pause = s.cancel, s.pause_requested
        self._record = deepcopy(s.run)
        self._before = deepcopy(s.before)
        self._points, self._automatic = [], s.automatic_background
        self._running = True
        self._ended = False
        self._fast_forward = self._frame = self._error = None
        self._wake.clear()
        self.worker = Thread(target=self._work, name="MMC-recipe")
        try:
            self.worker.start()
        except Exception as exc:
            self._running = False
            s.abort("fault", str(exc))
            raise

    def _publish(self, changed):
        s = self._session
        record = deepcopy(s.run) if changed else None
        points = list(s.points)
        with self._condition:
            if not changed and self._frame:
                record = self._frame[0]
            self._frame = (record, points, s.automatic_background)
            self._condition.notify_all()

    def _work(self):
        s = self._session
        published = None
        try:
            s._start_scan()
            while s.state in ("scanning", "stopping"):
                previous = s.run["cursor"]
                if s.state == "scanning" and self._cancel.is_set():
                    s.stop()
                else:
                    fast = self.source == "sim" and self._fast_forward == previous
                    s.tick(2048 if fast else 12 if self.source == "sim" else 256)
                if s.state in ("scanning", "stopping"):
                    changed = previous != s.run["cursor"]
                    version = (s.run["cursor"], len(s.points), s.state)
                    if version != published:
                        self._publish(changed or published is None or s.state == "stopping")
                        published = version
                    if self.source == "sim" and self._fast_forward == s.run["cursor"]:
                        continue
                    self._wake.wait(.05 if self.source == "sim" else .01)
                    self._wake.clear()
        except Exception as exc:
            self._error = exc
            # A protocol failure must not leave an orphaned port owner.
            if s.state == "stopping":
                if s.worker:
                    s.worker.join()
                try:
                    s.tick(0)
                except Exception as closing:
                    self._error = RuntimeError(f"{exc} · {closing}")
        finally:
            # Cross the ownership boundary exactly once. Stop can arrive after
            # commit but before the UI has consumed the completed record.
            with self._condition:
                self._ended = True
                stop = self._cancel.is_set()
                self._condition.notify_all()
            if stop:
                self._finish_stop()

    def _finish_stop(self):
        s = self._session
        if s.state == "review":
            if s.source == "serial":
                s.disconnect()
            else:
                s.cancel.clear()
            return
        if s.state not in ("stopped", "locked", "stopping", "archived", "fault"):
            try:
                s.stop()
            except Exception as exc:
                self._error = exc

    def _late_stop(self, previous):
        previous.join()
        self._finish_stop()

    def poll(self):
        """Non-blocking, no commands and no filesystem access."""
        if not self._running:
            return None
        before = self.state, self.run["cursor"]
        if not self.worker.is_alive():
            self.worker.join()
            self._running = False
            self._frame = None
            if self._error is not None:
                error, self._error = self._error, None
                raise error
        else:
            with self._condition:
                frame, self._frame = self._frame, None
            if frame is None:
                return None
            record, self._points, self._automatic = frame
            if record and self.state != "stopping":
                self._record = record
        return before != (self.state, self.run["cursor"])

    def tick(self, count):
        """Blocking simulation stepping for scripted callers. Desktop timers use poll."""
        if self.source != "sim" or not self._running:
            return self.poll()
        cursor = self.run["cursor"]
        target = len(self.points) + count
        if target >= self.row["count"]:
            self._fast_forward = cursor
            self._wake.set()
        until = monotonic() + 5
        while self._running and self.run["cursor"] == cursor and len(self.points) < target:
            if monotonic() >= until:
                raise TimeoutError("模拟采集未完成")
            with self._condition:
                if self._frame is None and self.worker.is_alive():
                    self._condition.wait(.01)
            self.poll()

    def pause(self):
        if not self._running:
            return self._session.pause()
        with self._condition:
            if self._ended:
                if not self._cancel.is_set() and self._session.state == "confirm":
                    self._session.pause()
                    self._record = deepcopy(self._session.run)
                return
            self._pause.set()

    def stop(self):
        if not self._running:
            return self._session.stop()
        with self._condition:
            # A completed run or retest already in review belongs to review even
            # before the next Qt poll. Do not set the shared station cancellation event.
            if self._ended and self._session.state == "review":
                return
            if self._cancel.is_set():
                return
            self._record["state"] = "stopping"
            if self._record.get("events"):
                self._record["events"].append(dict(self._record["events"][-1], message="停止中，正在结束采集"))
            self._cancel.set()
            if self._ended:
                self.worker = Thread(target=self._late_stop, args=(self.worker,), name="MMC-stop")
                self.worker.start()
            self._wake.set()
