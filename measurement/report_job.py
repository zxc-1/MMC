"""Export a verified record on an independent worker, with no UI references."""
from threading import Thread

from measurement.records import open_record, export_session, export_import
from measurement.method import require


class ReportJob:
    def __init__(self, library, path, selected, comparison):
        self.path = path
        self.session = self.error = self.saved = None
        self.worker = Thread(target=self._publish, name="MMC-Excel",
                             args=(library, tuple(selected), comparison))

    def _publish(self, library, selected, comparison):
        try:
            if self.path.name == "import.json":
                self.saved = export_import(self.path, comparison)
                return
            self.session = open_record(library, self.path)
            ids = tuple(a["id"] for a in self.session.run["selected"])
            require(ids == selected, "选择的采集记录已变化，请刷新后再导出")
            self.saved = export_session(self.session, comparison)
        except Exception as exc:
            self.error = exc

    def sync(self, target):
        """Only the index and audit events belong to the export transaction."""
        if self.session and target and target.folder == self.path.parent:
            for key in ("reports", "events"):
                target.run[key] = self.session.run[key]
