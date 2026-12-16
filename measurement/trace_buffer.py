"""Grow paired numeric columns without copying the full scan for each point."""
import numpy as np


class TraceBuffer:
    def __init__(self, x=None, y=None):
        self.size = 0
        self._values = np.empty((2, 0), dtype=float)
        if x is not None or y is not None:
            self.append(x, y)

    @property
    def columns(self):
        return self._values[0, :self.size], self._values[1, :self.size]

    def append(self, x, y):
        if x is None or y is None:
            raise ValueError("扫描数据必须同时包含横坐标和读数")
        xs, ys = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        if xs.ndim > 1 or ys.ndim > 1 or xs.size != ys.size:
            raise ValueError("扫描数据必须为等长的一维数组")
        end = self.size + xs.size
        capacity = self._values.shape[1]
        if end > capacity:
            values = np.empty((2, max(end, 2 * capacity, 64)), dtype=float)
            values[:, :self.size] = self._values[:, :self.size]
            self._values = values
        self._values[0, self.size:end] = xs
        self._values[1, self.size:end] = ys
        self.size = end
        return self.columns
