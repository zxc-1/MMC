"""Shared lifetime of the original McPherson controller polling threads."""
from threading import Event, Thread


class StatusMonitor:
    def _handshake(self, delay):
        reply = self.s.xfer([b' '], custom_delay=delay)
        if not reply:
            raise TimeoutError("Response timed out.")
        if reply not in (b" v2.55\r\n#\r\n", b" #\r\n"):
            raise RuntimeError("Invalid response.")

    def _start_monitor(self):
        self._shutdown = Event()
        self.movement_status_tid = Thread(target=self.movement_status_thread)
        self.movement_status_tid.start()

    def _stop_monitor(self):
        worker = getattr(self, "movement_status_tid", None)
        if worker is not None:
            self._shutdown.set()
            worker.join(timeout=5)
            if worker.is_alive():
                raise TimeoutError("Controller status monitor did not stop")

    def close(self):
        self._stop_monitor()
        if getattr(self, "s", None) is not None:
            self.s.close()
            self.s = None
