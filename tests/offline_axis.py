"""Minimal in-memory position and current source for acquisition tests."""


class Axis:
    def __init__(self):
        self.moves = []

    def move_to(self, x, block):
        self.moves.append(x)

    def get_position(self):
        return self.moves[-1]

    def get_steps_per_value(self):
        return 42

    def short_name(self):
        return "dummy"

    def detect(self):
        return 1.0
