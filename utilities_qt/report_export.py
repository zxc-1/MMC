"""Serialize workbook exports and dispatch completion on the Qt thread."""
from PyQt5.QtCore import QTimer

from measurement.method import require
from measurement.report_job import ReportJob


class ReportExport:
    def __init__(self, controls):
        self.controls = controls
        self.job = self.finished = None
        self.timer = QTimer(controls)
        self.timer.timeout.connect(self.poll)

    @property
    def busy(self):
        return self.job is not None

    def check(self, path=None):
        require(not self.job or (path is not None and self.job.path != path),
                "该测量正在导出 Excel，请等待导出完成")

    def start(self, path, session, comparison, finished):
        self.check()
        selected = [item["id"] for item in session.run["selected"]] if session else []
        job = ReportJob(self.controls.lib, path, selected, comparison)
        job.worker.start()
        self.job, self.finished = job, finished
        self.timer.start(35)

    def poll(self):
        job = self.job
        if not job or job.worker.is_alive():
            return
        job.worker.join()
        self.timer.stop()
        finished = self.finished
        self.job = self.finished = None
        job.sync(self.controls.session)
        self.controls.guard(lambda: self._deliver(job, finished))

    @staticmethod
    def _deliver(job, finished):
        finished(job)
        if job.error:
            raise job.error
