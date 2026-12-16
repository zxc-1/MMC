"""A confirmed optical step is one RUN on the same engine as a manual scan."""
import math
from contextlib import nullcontext

from measurement.commands import Command
from measurement.engine import ScanEngine
from measurement.method import require


def simulated(row, nm):
    z = 160 + 27*math.sin(nm/41.5) + row["band"]*10
    b = 0.2 + 0.05*math.sin(nm/7)
    r = 0.66 + math.sin(nm/26)*0.09 + (1 if row["pol"]=="S" else -1)*row["angle"]/500
    return {"Z":z, "F":b+(z-b)*r, "B":b}[row["role"]]


class OpticalStep:
    def __init__(self, row):
        self.row = row

    def points(self, cancel):
        args = tuple(self.row[k] for k in ("start", "stop", "step"))
        program = (Command(1, "RUN", "wave", args),)
        yield from ScanEngine(self, cancel).execute(program)

    def preflight(self, commands, check):
        require(len(commands) == 1 and commands[0].op == "RUN" and commands[0].axis == "wave",
                "光路确认只对当前扫描有效")

    def begin(self, command, total):
        require(total == self.row["count"], "扫描点数与配方不一致")

    def commit(self, command):
        # Session verifies and publishes the attempt after all points arrive.
        return None

    def read(self):
        raise ValueError("配方不允许单次独立读数")

    def waiting(self, seconds):
        raise ValueError("配方不允许插入队列等待")


class RecipePort(OpticalStep):
    def __init__(self, row, recipe, bench):
        super().__init__(row)
        self.recipe = recipe
        self.bench = bench

    def operation(self):
        return self.bench.operation()

    def begin(self, command, total):
        super().begin(command, total)
        self.bench.prepare_row(self.row, self.recipe)

    def move(self, command, value):
        self.bench.position({"wave": value})

    def sample(self, command, index, value):
        return value, self.bench.read_current(self.recipe)


class SimulatedPort(OpticalStep):
    def operation(self):
        return nullcontext()

    def move(self, command, value):
        return None

    def sample(self, command, index, value):
        return value, simulated(self.row, value)


def simulate_scan(row, cancel):
    return SimulatedPort(row).points(cancel)
