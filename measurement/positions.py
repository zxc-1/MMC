"""A poll only observes axes. Missing axes and read failures are distinct."""
from dataclasses import dataclass
from math import isfinite


AXIS_NAMES = ("main_drive_axis", "filter_wheel_axis", "sample_rotation_axis",
              "sample_angle_axis", "sample_translation_axis", "detector_rotation_axis")


@dataclass(frozen=True)
class Reading:
    position: float
    moving: bool
    homing: bool


@dataclass(frozen=True)
class Frame:
    axes: tuple
    errors: tuple

    @property
    def idle(self):
        return not any(self.errors) and not any(
            axis and (axis.moving or axis.homing) for axis in self.axes)


def poll(axes):
    readings, errors = [], []
    for name, axis in zip(AXIS_NAMES, axes):
        reading, error = None, None
        if axis is not None:
            try:
                moving = axis.is_moving()
                homing = axis.is_homing()
                position = axis.get_position()
                if not isfinite(position):
                    raise ValueError("Invalid position")
                reading = Reading(position, moving, homing)
            except Exception as exc:
                error = f"{name} · {exc}"
        readings.append(reading)
        errors.append(error)
    return Frame(tuple(readings), tuple(errors))
