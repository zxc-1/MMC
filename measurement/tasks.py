"""Worker boundary. Only immutable snapshots and progress events cross into Qt."""
from contextlib import closing, nullcontext
from copy import deepcopy
from queue import Queue, Empty
from threading import Thread
from measurement.manual_log import ScanLog
from measurement.method import require
from measurement.faults import record_failure


class ManualTask:
    """Ownership spans backend execution and delivery of the final data events."""
    def __init__(self, operations, queued):
        self.operations = operations
        self.claim = operations.claim("queue" if queued else "manual") if operations else None
        self.reported = False

    def timeout(self, job):
        guard = job.guard
        if not guard or not guard.expired or self.reported or not guard.try_close():
            return None
        if job.stop_requested or not job.settings.simulated:
            self.operations.motion_blocked = True
        self.reported = True
        return guard.message

    def finish(self, job=None):
        if job and job.guard and not job.guard.try_close():
            return False
        if self.claim:
            self.claim.release()
            self.claim = None
        return True


class StationTasks:
    def __init__(self, station, root, *, heartbeat=None, operations=None):
        self.operations = operations
        self.task = None
        self.heartbeat = heartbeat
        self.station, self.root = station, root
        self.thread = None
        self.queue = Queue()
        self.error = None

    def _start(self, action, *args):
        require(self.thread is None, "任务尚未结束")
        self.error = None
        operation = self.station.owner
        profile = args[0] if operation == "connect" else self.station.profile
        def work():
            try:
                action(*args)
            except Exception as exc:
                self.error = exc
                if operation != "connect" or not self.station.marker:
                    try:
                        record_failure(self.root, self.station, operation, profile, exc)
                    except RuntimeError as failure:
                        self.error = failure
        self.thread = Thread(target=work, name='MMC-station')
        try:
            self.thread.start()
        except Exception:
            self.thread = None
            raise

    def connect(self, profile):
        require(self.thread is None, "请等待上次操作退出")
        self.station.claim('connect')
        try:
            self._start(self.station.open_claimed, profile)
        except Exception:
            self.station.release('connect')
            raise

    def park(self):
        self._exclusive("park", self.station.park_claimed, self.heartbeat)

    def calibrate(self, *, simulated, operator):
        self.result = None
        def perform():
            self.result = self.station.calibrate_claimed(
                self.root, simulated=simulated, heartbeat=self.heartbeat,
                operator=operator, emit=self.queue.put)
        self._exclusive("calibrate", perform)

    def _exclusive(self, owner, action, *args):
        require(self.thread is None, "请等待上次操作退出")
        self.task = ManualTask(self.operations, False)
        try:
            self.owner = owner
            self.ticket = self.station.claim(owner)
            try:
                self._start(action, *args)
            except Exception:
                self.station.release(owner)
                raise
        except Exception:
            self.task.finish()
            self.task = None
            raise

    def manual(self, commands, settings, *, output=None, first_id=0, queued=False):
        require(self.thread is None, "请等待上次操作退出")
        self.task = ManualTask(self.operations, queued)
        try:
            self.owner = 'manual'
            self.ticket = self.station.claim(self.owner)
        except Exception:
            self.task.finish()
            self.task = None
            raise
        guard = None
        try:
            if self.heartbeat:
                guard = self.heartbeat.arm(self.station.cancel)
            self._start(self._manual, deepcopy(commands), deepcopy(settings), output, first_id, guard)
        except Exception:
            if guard:
                guard.close()
            try:
                self.station.release('manual')
            finally:
                self.task.finish()
                self.task = None
            raise

    def _manual(self, commands, settings, output, first_id, guard):
        s=self.station
        try:
            from measurement.manual_control import execute, validate_commands
            # Check the whole plan before opening an operation or creating any log.
            # The port revalidates current step counts under its exclusive lock.
            validate_commands(commands, settings, bench=s.bench, cancel=s.cancel)
            with ScanLog(self.root, s.profile if s.bench else None, settings, commands,
                         output=output, first_id=first_id, calibration=s.calibration) as log:
                events = execute(s.bench, commands, settings, s.cancel, guard=guard)
                with guard or nullcontext(), closing(events) as stream:
                    for event in stream:
                        log.accept(event)
                        if not s.bench:
                            s.sim_position=event['positions']
                        if event["kind"] == "end":
                            event = dict(event, wavelength_calibration=log.record["wavelength_calibration"])
                        self.queue.put(event)
        finally:
            if guard:
                guard.close()
            s.release('manual')

    def cancel(self):
        if self.task is not None:
            return self.station.request_cancel(self.owner, self.ticket)
        return False

    def poll(self, receive):
        if self.thread is None:
            return False
        finished = not self.thread.is_alive()
        for _ in range(4096):
            try:
                event=self.queue.get_nowait()
            except Empty:
                if finished:
                    self.thread.join()
                    self.thread=None
                    if self.task:
                        self.task.finish()
                        self.task = None
                    return True
                break
            receive(event)
        return False
