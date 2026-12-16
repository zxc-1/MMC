"""Navigation and plot ownership, independent of controls and canvas contents."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Readout:
    title: str = ""
    count: int = 0
    last: float = 0.0
    unit: str = ""


class WorkspaceState:
    def __init__(self):
        self.page = 0
        self.table = 0
        self.recipe = False
        self.borrower = None
        self.run_points = ()
        self.readout = Readout()

    @staticmethod
    def allowed(index, *, busy, run):
        return (index in range(4) and not busy and
                (run is None or (run in ("review", "archived") and index in (0, 2))))

    def navigate(self, index, *, busy, run):
        if not self.allowed(index, busy=busy, run=run):
            return False
        self.page = index
        return True

    def set_table(self, index):
        if not self.recipe and index >= 0:
            if self.table != index:
                self.readout = Readout()
            self.table = index

    def set_recipe(self, active):
        self.recipe = active

    def can_plot(self, table):
        return self.page == 0 and self.borrower is None and not self.recipe and self.table == table

    def borrow(self, owner):
        if self.borrower is not None:
            raise RuntimeError("图表正在使用")
        self.borrower = owner

    def release(self, owner):
        if self.borrower != owner:
            raise RuntimeError("图表归还方不匹配")
        self.borrower = None
