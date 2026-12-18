"""Shared axis assignments for the two original Designer forms."""
from functools import partial

from utilities import log


# INI key, controller attribute, title, action widgets in the main window.
AXES = (
    ("main", "main_drive", "Main Drive", ("move_pos_button", "home_button", "begin_scan_button", "begin_scan_top")),
    ("filter", "filter_wheel", "Filter Wheel", ("filter_wheel_move_pos_button", "filter_wheel_home_button")),
    ("rsamp", "sample_rotation", "Sample Rotation", ("sample_rotate_move_button", "sample_rotate_home_button")),
    ("asamp", "sample_angle", "Sample Angle", ("sample_angle_move_button", "sample_angle_home_button")),
    ("tsamp", "sample_translation", "Sample Translation", ("sample_trans_move_button", "sample_trans_home_button")),
    ("detector", "detector_rotation", "Detector Rotation", ("detector_rotate_move_button", "detector_rotate_home_button", "begin_scan_button_4")),
)


def initial_indices(host):
    if host.station.bench:
        return [1, 0, 2, 0, 0, 3]
    devices = host.mtn_ctrls
    indices = [getattr(host, key + "_axis_index") for key, *_ in AXES]
    assigned = [index for index in indices if index]
    valid = (len(devices) == host.num_axes_at_time_of_save and
             len(assigned) == len(set(assigned)) and
             all(0 <= i < len(devices) and
                 (i == 0 or devices[i].short_name() == getattr(host, key + "_axis_dev_name"))
                 for (key, *_), i in zip(AXES, indices)))
    if valid:
        return indices
    log.info("Controller selection changed. Using default axis assignments.")
    return [1 if len(devices) > 1 else 0, 0, 0, 0, 0, 0]


class AxisBindings:
    def __init__(self, host, show_filter):
        self.host = host
        self.show_filter = show_filter
        self.indices = initial_indices(host)
        self.combos = [[] for axis in AXES]
        self.options = [f"{d.port_name()}: {d.short_name()}" for d in host.mtn_ctrls[1:]]
        self._attach("mgw")
        for number in (24, 22, 15, 18, 21, 25):
            getattr(host, "label_" + str(number)).hide()
        self.apply()

    def attach_config(self):
        self._attach("mcw")

    def restore(self):
        self.indices = initial_indices(self.host)
        self.apply()

    def _attach(self, form):
        for slot, (_, attr, title, _) in enumerate(AXES):
            main = ("main_drive_axis", "filter_wheel_axis", "sample_rot_axis",
                    "sample_angle_axis", "sample_trans_axis", "detector_axis")
            combo = (getattr(self.host, main[slot]) if form == "mgw" else
                     getattr(self.host.machine_conf_win, attr + "_axis_combo"))
            if form == "mgw":
                combo.hide()
            combo.addItem("未分配")
            combo.addItems(self.options)
            combo.setCurrentIndex(self.indices[slot])
            self.combos[slot].append(combo)
            combo.currentIndexChanged.connect(partial(self._changed, slot))

    def _changed(self, slot, index):
        if self.host.station_controls or self.host.manual_busy() or (
                self.host.recipe and self.host.recipe.session is not None):
            self._sync_combo(slot)
            return
        if index and index in self.indices and index != self.indices[slot]:
            self.host.QMessageBoxWarning("Invalid Configuration", "该控制器轴已分配，请先解除原有分配。")
        elif not self.host.station.bench and 0 <= index < len(self.host.mtn_ctrls):
            self.indices[slot] = index
        self._sync(slot)

    def _sync_combo(self, slot):
        index = self.indices[slot]
        for combo in self.combos[slot]:
            previous = combo.blockSignals(True)
            try:
                combo.setCurrentIndex(index)
            finally:
                combo.blockSignals(previous)

    def _sync(self, slot):
        self._sync_combo(slot)
        index = self.indices[slot]
        key, attr, _, _ = AXES[slot]
        device = self.host.mtn_ctrls[index]
        setattr(self.host, key + "_axis_index", index)
        setattr(self.host, key + "_axis_dev_name", device.short_name() if device else "Loaded Config Name Empty")
        setattr(self.host.motion_controllers, attr + "_axis", device)
        self.host.update_position_displays_thread.configure(self.host.motion_controllers)
        self._enable(slot, False)
        frame = getattr(self.host, f"pframe_{slot+1}")
        if getattr(self.host, "workspace", None) is not None:
            frame.hide()
        else:
            frame.setVisible(bool(index) and (key != "filter" or self.show_filter))

    def apply(self):
        for slot in range(len(AXES)):
            self._sync(slot)

    def _enable(self, slot, blocked):
        enabled = bool(self.indices[slot]) and not blocked and not self.host.operations.motion_blocked
        for button in AXES[slot][3]:
            getattr(self.host, button).setEnabled(enabled)

    def refresh_actions(self, blocked):
        for slot in range(len(AXES)):
            self._enable(slot, blocked)
