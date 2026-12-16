"""Data and selection of a detector or result set, independent of its Qt table."""
from measurement.trace_buffer import TraceBuffer


class TraceStore:
    def __init__(self):
        self.keys = []
        self.records = {}
        self.metadata = {}
        self._buffers = {}
        self.selected = ()

    def begin(self, key, metadata, x=None, y=None, *, complete=False):
        buffer = TraceBuffer(x, y)
        if key not in self.records:
            self.keys.append(key)
        self.focus(None)
        self.selected = ()
        self._buffers[key] = buffer
        self.metadata[key] = dict(metadata)
        xs, ys = buffer.columns
        self.records[key] = dict(id=key[0], name="", plotted=True, x=xs, y=ys,
                                 complete=complete, saved=False)

    def append(self, key, x, y):
        row = self.records[key]
        row["x"], row["y"] = self._buffers[key].append(x, y)

    def finish(self, key):
        self.records[key]["complete"] = True

    def mark_saved(self, key):
        self.records[key]["saved"] = True

    def ready(self, key):
        return key in self.records and self.records[key]["complete"]

    def select(self, rows):
        self.selected = tuple(self.keys[i] for i in sorted(rows) if 0 <= i < len(self.keys))

    @property
    def exportable(self):
        return bool(self.selected) and all(map(self.ready, self.selected))

    def export(self, key):
        if not self.ready(key):
            return None, None
        return self.records[key], self.metadata[key]

    def focus(self, key):
        for current, record in self.records.items():
            record["plotted"] = current == key

    def visible(self, key, enabled):
        self.records[key]["plotted"] = enabled

    def curves(self):
        return [(r["x"], r["y"], r["name"] or f"Scan #{key[0]+1}", key)
                for key, r in self.records.items() if r["plotted"] and len(r["x"])]

    def remove(self, key):
        self.selected = tuple(current for current in self.selected if current != key)
        self.keys.remove(key)
        del self.records[key], self._buffers[key], self.metadata[key]
