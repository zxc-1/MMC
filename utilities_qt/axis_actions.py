"""One manual motion policy for every original Move and Home control."""

from utilities_qt.scan import manual_request

TARGETS = {"mda": "pos_set_spinbox", "sra": "sample_rotate_spin",
           "saa": "sample_angle_spin", "sta": "sample_trans_spin", "dra": "detector_rotate_spin"}


def indicator(host, key, active):
    name = f"mgw_{key}_load_spinner"
    flag = "anim_" + name + "_running"
    if getattr(host, flag) == active:
        return
    movie = getattr(host, "anim_" + name)
    if active:
        movie.start()
    else:
        movie.stop()
    getattr(host, key + "_load_spinner").setVisible(active)
    setattr(host, flag, active)


def warning(host, message):
    if message:
        host.scan_status_update("CHECK POSITION")
        if host.runtime.motion.guard is None:
            host.QMessageBoxCritical("运动中断", message)


def move(host, key):
    if host.operations.motion_blocked or host.operations.busy or host.manual_busy():
        return
    target = getattr(host, TARGETS[key]).value()
    try:
        active = host.runtime.control.move(key, target, manual_request(host, move=True))
        for code in active:
            indicator(host, code, True)
        host.disable_movement_sensitive_buttons(True)
    except Exception as exc:
        host.QMessageBoxCritical("Move Failure", str(exc))


def request_home(host, selected=None):
    if host.operations.motion_blocked or host.operations.busy or host.manual_busy():
        return
    try:
        active = host.runtime.control.home(selected)
        for code in active:
            indicator(host, code, True)
        host.scan_status_update("HOMING")
        host.disable_movement_sensitive_buttons(True)
    except Exception as exc:
        host.QMessageBoxWarning("Homing Failed", str(exc))
