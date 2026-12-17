"""Shared lifetime of the original McPherson controller polling threads."""
import re
from threading import Event, Thread, current_thread

HANDSHAKE_RE = re.compile(rb"^ (?:v\d+\.\d+\r\n)?#\r\n$")


class StatusMonitor:
    def _handshake(self, delay):
        reply = self.s.xfer([b' '], custom_delay=delay)
        if not reply:
            raise TimeoutError("Response timed out.")
        if not HANDSHAKE_RE.match(reply):
            raise RuntimeError("Invalid response.")

    def _start_monitor(self):
        self._shutdown = Event()
        self.movement_status_tid = Thread(target=self.movement_status_thread, daemon=True)
        self.movement_status_tid.start()

    def _stop_monitor(self):
        worker = getattr(self, "movement_status_tid", None)
        if worker is not None:
            shutdown = getattr(self, "_shutdown", None)
            if shutdown is not None:
                shutdown.set()
            if worker is not current_thread():
                worker.join(timeout=5)
                if worker.is_alive():
                    raise TimeoutError("Controller status monitor did not stop")

    def close(self):
        stop_error = None
        try:
            self._stop_monitor()
        except Exception as exc:
            stop_error = exc
        finally:
            port = getattr(self, "s", None)
            if port is not None:
                try:
                    port.close()
                finally:
                    self.s = None
        if stop_error is not None:
            raise stop_error
