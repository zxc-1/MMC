"""Translate the original INI fields at the boundary of the desktop application."""
from utilities import config

FIELDS = {
    "mes_sign": "measurementSign",
    "autosave_data_bool": "autosaveData",
    "data_save_directory": "dataSaveDirectory",
    "model_index": "modelIndex",
    "grating_density": "gratingDensity",
    "zero_ofst": "zeroOffset",
    "max_pos": "maxPosition",
    "min_pos": "minPosition",
    "main_axis_index": "mainAxisIndex",
    "filter_axis_index": "filterAxisIndex",
    "rsamp_axis_index": "rsampAxisIndex",
    "asamp_axis_index": "asampAxisIndex",
    "tsamp_axis_index": "tsampAxisIndex",
    "detector_axis_index": "detectorAxisIndex",
    "main_axis_dev_name": "mainAxisName",
    "filter_axis_dev_name": "filterAxisName",
    "rsamp_axis_dev_name": "rsampAxisName",
    "asamp_axis_dev_name": "asampAxisName",
    "tsamp_axis_dev_name": "tsampAxisName",
    "detector_axis_dev_name": "detectorAxisName",
    "num_axes_at_time_of_save": "numAxes",
    "fw_max_pos": "fwMax",
    "fw_min_pos": "fwMin",
    "smr_max_pos": "smrMax",
    "smr_min_pos": "smrMin",
    "sma_max_pos": "smaMax",
    "sma_min_pos": "smaMin",
    "smt_max_pos": "smtMax",
    "smt_min_pos": "smtMin",
    "dr_max_pos": "drMax",
    "dr_min_pos": "drMin",
    "fw_offset": "fwOffset",
    "st_offset": "stOffset",
    "sr_offset": "srOffset",
    "sa_offset": "saOffset",
    "dr_offset": "drOffset",
    "md_sp": "mdSp",
    "fw_sp": "fwSp",
    "sr_sp": "srSp",
    "sa_sp": "saSp",
    "st_sp": "stSp",
    "dr_sp": "drSp",
    "move_mults": "moveMults",
    "home_mults": "homeMults",
}

CALIBRATION = (
    ("main_drive_axis", "zero_ofst", "md_sp"),
    ("filter_wheel_axis", "fw_offset", "fw_sp"),
    ("sample_rotation_axis", "sr_offset", "sr_sp"),
    ("sample_angle_axis", "sa_offset", "sa_sp"),
    ("sample_translation_axis", "st_offset", "st_sp"),
    ("detector_rotation_axis", "dr_offset", "dr_sp"),
)


LIMITS = (
    ("main_drive_axis", "max_pos", "min_pos"),
    ("filter_wheel_axis", "fw_max_pos", "fw_min_pos"),
    ("sample_rotation_axis", "smr_max_pos", "smr_min_pos"),
    ("sample_angle_axis", "sma_max_pos", "sma_min_pos"),
    ("sample_translation_axis", "smt_max_pos", "smt_min_pos"),
    ("detector_rotation_axis", "dr_max_pos", "dr_min_pos"),
)


def restore(host, snapshot):
    values = {name: snapshot[field] for name, field in FIELDS.items()}
    host.instrument_offset = snapshot["zeroOffset"]
    host.simulation_offset = snapshot.get("simulationOffset")
    for name, value in values.items():
        setattr(host, name, value)
    if hasattr(host, "axis_bindings"):
        host.axis_bindings.restore()
        apply_calibration(host)
        if hasattr(host, "autosave_data") and hasattr(host.autosave_data, "setChecked"):
            host.autosave_data.setChecked(bool(host.autosave_data_bool))
        if hasattr(host, "invert_mes") and hasattr(host.invert_mes, "setChecked"):
            host.invert_mes.setChecked(host.mes_sign == -1)
        if hasattr(host, "update_movement_limits_gui"):
            host.update_movement_limits_gui()


def apply_calibration(host):
    # Legacy files without a separate simulator value keep their explicit calibration.
    if host.dummy and host.simulation_offset is not None:
        host.zero_ofst = host.simulation_offset
    for (name, offset, steps), (_, max_attr, min_attr) in zip(CALIBRATION, LIMITS):
        axis = getattr(host.motion_controllers, name)
        if axis is not None:
            axis.set_offset(getattr(host, offset))
            axis.set_steps_per_value(getattr(host, steps))
            upper, lower = getattr(host, max_attr), getattr(host, min_attr)
            if upper > lower and hasattr(axis, "set_limits"):
                axis.set_limits(upper, lower)
    devices = [d for d in host.mtn_ctrls if d is not None]
    host.movement_mults_load_success = False
    if len(devices) != len(host.move_mults) or len(devices) != len(host.home_mults):
        return
    for device, move, home in zip(devices, host.move_mults, host.home_mults):
        device.set_home_speed_mult(home)
        device.set_move_speed_mult(move)
    host.movement_mults_load_success = True


def save(host, path):
    values = {name: getattr(host, name) for name in FIELDS}
    values["simulation_offset"] = host.simulation_offset
    if host.dummy:
        values["simulation_offset"] = host.zero_ofst
        values["zero_ofst"] = host.instrument_offset
    values["num_axes"] = len(host.mtn_ctrls)
    del values["num_axes_at_time_of_save"]
    values["current_grating_density"] = values.pop("grating_density")
    values["autosave_data"] = values.pop("autosave_data_bool")
    for name, _, steps in CALIBRATION:
        axis = getattr(host.motion_controllers, name)
        if axis is not None:
            values[steps] = axis.get_steps_per_value()
    for kind in ("move", "home"):
        controls = getattr(host.machine_conf_win, kind + "_speeds", None)
        loaded = values.pop(kind + "_mults")
        values[f"list_of_{kind}_mults"] = loaded if controls is None else [c.value() for c in controls]
    config.save_config(path, **values)
