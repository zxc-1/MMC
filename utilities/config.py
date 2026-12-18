#
# @file config.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Atomic UTF-8 INI configuration persistence without interpolation pitfalls.
# @version See Git tags for version information.
# @date 2022.08.22
#
# @copyright Copyright (c) 2022
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#

from __future__ import annotations

import configparser as confp
import datetime as dt
import math
import os
import tempfile

from utilities import log


def _is_writable_dir(directory: str) -> bool:
    if not directory or not os.path.isdir(directory):
        return False
    fd = None
    probe_path = None
    try:
        fd, probe_path = tempfile.mkstemp(prefix='.mmc_probe_', dir=directory)
        return True
    except OSError:
        return False
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if probe_path and os.path.exists(probe_path):
            try:
                os.unlink(probe_path)
            except OSError:
                pass


def resolve_settings_dir(preferred: str, fallback: str | None = None) -> str:
    if _is_writable_dir(preferred):
        return preferred
    candidates = []
    if fallback:
        candidates.append(fallback)
    local_app = os.environ.get('LOCALAPPDATA')
    if local_app:
        candidates.append(os.path.join(local_app, 'MMC'))
    candidates.append(os.path.join(os.path.expanduser('~'), '.config', 'MMC'))
    candidates.append(os.path.join(tempfile.gettempdir(), 'MMC-settings'))
    for candidate in candidates:
        try:
            os.makedirs(candidate, exist_ok=True)
            if _is_writable_dir(candidate):
                return candidate
        except OSError:
            continue
    return preferred


def _write_ini_atomic(parser: confp.ConfigParser, path: str) -> None:
    target = os.path.abspath(path)
    parent = os.path.dirname(target) or '.'
    os.makedirs(parent, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            'w', encoding='utf-8', dir=parent, prefix='.mmc_cfg_', suffix='.tmp', delete=False
        ) as tmp:
            tmp_path = tmp.name
            parser.write(tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def _read_ini_parser(path: str) -> confp.ConfigParser:
    with open(path, 'rb') as stream:
        raw = stream.read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('gb18030')
    parser = confp.ConfigParser(interpolation=None)
    parser.read_string(text, source=path)
    return parser


def _default_data_save_dir() -> str:
    data_save_dir = os.path.join(
        os.path.expanduser('~/Documents'),
        'mcpherson_mmc',
        dt.datetime.now().strftime('%Y%m%d'),
    ) + '/'
    try:
        os.makedirs(data_save_dir, exist_ok=True)
        return data_save_dir
    except OSError:
        return './data/'


def save_config_devman(
    path,
    dev_list_hash='0',
    num_detectors=1,
    num_motion_controllers=1,
    detector_spinbox_indices=None,
    motion_controller_spinbox_indices=None,
    detector_model_indices=None,
    motion_controller_model_indices=None,
):
    detector_spinbox_indices = list(detector_spinbox_indices) if detector_spinbox_indices else [0]
    motion_controller_spinbox_indices = list(motion_controller_spinbox_indices) if motion_controller_spinbox_indices else [0]
    detector_model_indices = list(detector_model_indices) if detector_model_indices else [0]
    motion_controller_model_indices = list(motion_controller_model_indices) if motion_controller_model_indices else [0]

    if (len(detector_spinbox_indices) != num_detectors) and not (len(detector_spinbox_indices) == 1 and num_detectors == 0):
        log.warn("Number of detectors does not match number of detector indices (%d != %d)." % (
            len(detector_spinbox_indices), num_detectors))
        return None

    if (len(motion_controller_spinbox_indices) != num_motion_controllers) and not (len(motion_controller_spinbox_indices) == 1 and num_motion_controllers == 0):
        log.warn("Number of motion controllers does not match number of motion controller indices (%d != %d)." % (
            len(motion_controller_spinbox_indices), num_motion_controllers))
        return None

    if (len(detector_model_indices) != num_detectors) and not (len(detector_model_indices) == 1 and num_detectors == 0):
        log.warn("Number of detectors does not match number of detector model indices (%d != %d)." % (
            len(detector_model_indices), num_detectors))
        return None

    if (len(motion_controller_model_indices) != num_motion_controllers) and not (len(motion_controller_model_indices) == 1 and num_motion_controllers == 0):
        log.warn("Number of motion controllers does not match number of motion controller model indices (%d != %d)." % (
            len(motion_controller_model_indices), num_motion_controllers))
        return None

    save_cfg = confp.ConfigParser(interpolation=None)
    d = ' '
    save_cfg['DEVICE MANAGER'] = {
        'devListHash': str(dev_list_hash),
        'numDetectors': str(num_detectors),
        'numMotionControllers': str(num_motion_controllers),
        'detectorIndices': d.join(str(e) for e in detector_spinbox_indices),
        'controllerIndices': d.join(str(e) for e in motion_controller_spinbox_indices),
        'detectorModelIndices': d.join(str(e) for e in detector_model_indices),
        'controllerModelIndices': d.join(str(e) for e in motion_controller_model_indices),
    }
    _write_ini_atomic(save_cfg, path)
    return True


def load_config_devman(path: str) -> dict | None:
    try:
        if not os.path.exists(path):
            return reset_config_devman(path)

        config = _read_ini_parser(path)
        section = config['DEVICE MANAGER']
        ret_dict = {
            "devListHash": section['devListHash'],
            "numDetectors": int(section['numDetectors']),
            "numMotionControllers": int(section['numMotionControllers']),
            "detectorIndices": list(map(int, section['detectorIndices'].split())),
            "controllerIndices": list(map(int, section['controllerIndices'].split())),
            "detectorModelIndices": list(map(int, section['detectorModelIndices'].split())),
            "controllerModelIndices": list(map(int, section['controllerModelIndices'].split())),
        }

        if not (ret_dict['detectorIndices'] and ret_dict['controllerIndices']
                and ret_dict['detectorModelIndices'] and ret_dict['controllerModelIndices']):
            raise ValueError("One or more device manager index lists is empty.")

        if (len(ret_dict['detectorIndices']) != ret_dict['numDetectors']) and not (len(ret_dict['detectorIndices']) == 1 and ret_dict['numDetectors'] == 0):
            log.warn("Number of detectors does not match number of detector indices.")
            return None

        if (len(ret_dict['controllerIndices']) != ret_dict['numMotionControllers']) and not (len(ret_dict['controllerIndices']) == 1 and ret_dict['numMotionControllers'] == 0):
            log.warn("Number of motion controllers does not match number of motion controller indices.")
            return None

        if (len(ret_dict['detectorModelIndices']) != ret_dict['numDetectors']) and not (len(ret_dict['detectorModelIndices']) == 1 and ret_dict['numDetectors'] == 0):
            log.warn("Number of detectors does not match number of detector model indices.")
            return None

        if (len(ret_dict['controllerModelIndices']) != ret_dict['numMotionControllers']) and not (len(ret_dict['controllerModelIndices']) == 1 and ret_dict['numMotionControllers'] == 0):
            log.warn("Number of motion controllers does not match number of motion controller model indices.")
            return None

        log.debug(ret_dict)
        return ret_dict
    except Exception as e:
        raise ValueError(f"Invalid device manager configuration {path}: {e}") from e


def reset_config_devman(path: str) -> dict:
    log.warn("Resetting configuration file...")
    save_config_devman(path, '0')
    return {
        "devListHash": "0",
        "numDetectors": 1,
        "numMotionControllers": 1,
        "detectorIndices": [0],
        "controllerIndices": [0],
        "detectorModelIndices": [0],
        "controllerModelIndices": [0],
    }


def reset_config(path: str):
    log.warn("Resetting configuration file...")
    data_save_dir = _default_data_save_dir()
    ini_path = path if path.lower().endswith('.ini') else os.path.join(path, 'config.ini')
    if os.path.isfile(ini_path):
        os.remove(ini_path)
    save_config(ini_path, data_save_directory=data_save_dir)
    if not os.path.isfile(ini_path):
        log.error('Configuration file failed to be created:', ini_path)


def save_config(
    path: str,
    mes_sign: int = 1,
    autosave_data: bool = True,
    data_save_directory: str = './data/',
    model_index: int = 0,
    current_grating_density: float = 1200.0,
    zero_ofst: float = 1,
    max_pos: float = 600.0,
    min_pos: float = -40.0,
    main_axis_index: int = 1,
    filter_axis_index: int = 0,
    rsamp_axis_index: int = 0,
    asamp_axis_index: int = 0,
    tsamp_axis_index: int = 0,
    detector_axis_index: int = 0,
    main_axis_dev_name: str = 'Loaded Config Name Empty',
    filter_axis_dev_name: str = 'Loaded Config Name Empty',
    rsamp_axis_dev_name: str = 'Loaded Config Name Empty',
    asamp_axis_dev_name: str = 'Loaded Config Name Empty',
    tsamp_axis_dev_name: str = 'Loaded Config Name Empty',
    detector_axis_dev_name: str = 'Loaded Config Name Empty',
    num_axes: int = 0,
    fw_max_pos: float = 9999.0,
    fw_min_pos: float = -9999.0,
    smr_max_pos: float = 9999.0,
    smr_min_pos: float = -9999.0,
    sma_max_pos: float = 9999.0,
    sma_min_pos: float = -9999.0,
    smt_max_pos: float = 9999.0,
    smt_min_pos: float = -9999.0,
    dr_max_pos: float = 9999.0,
    dr_min_pos: float = -9999.0,
    fw_offset: float = 0.0,
    st_offset: float = 0.0,
    sr_offset: float = 0.0,
    sa_offset: float = 0.0,
    dr_offset: float = 0.0,
    md_sp: float = 0.0,
    fw_sp: float = 0.0,
    sr_sp: float = 0.0,
    sa_sp: float = 0.0,
    st_sp: float = 0.0,
    dr_sp: float = 0.0,
    list_of_move_mults: list | None = None,
    list_of_home_mults: list | None = None,
    *,
    simulation_offset=None,
) -> bool:
    if list_of_move_mults is None:
        list_of_move_mults = []
    if list_of_home_mults is None:
        list_of_home_mults = []

    log.debug(
        path, mes_sign, autosave_data, data_save_directory, model_index,
        current_grating_density, zero_ofst, max_pos, min_pos, main_axis_index,
        filter_axis_index, rsamp_axis_index, asamp_axis_index, tsamp_axis_index,
        detector_axis_index, main_axis_dev_name, filter_axis_dev_name,
        rsamp_axis_dev_name, asamp_axis_dev_name, tsamp_axis_dev_name,
        detector_axis_dev_name, num_axes, fw_max_pos, fw_min_pos, smr_max_pos,
        smr_min_pos, sma_max_pos, sma_min_pos, smt_max_pos, smt_min_pos,
        dr_max_pos, dr_min_pos, fw_offset, st_offset, sr_offset, sa_offset,
        dr_offset, md_sp, fw_sp, sr_sp, sa_sp, st_sp, dr_sp,
    )

    save_cfg = confp.ConfigParser(interpolation=None)
    autosave_data_str = 'True' if autosave_data else 'False'

    save_cfg['INTERFACE'] = {
        'measurementSign': str(mes_sign),
        'autosaveData': autosave_data_str,
        'dataSaveDirectory': str(data_save_directory),
    }
    save_cfg['INSTRUMENT'] = {
        'modelIndex': str(model_index),
        'gratingDensity': str(current_grating_density),
        'zeroOffset': str(zero_ofst),
        'maxPosition': str(max_pos),
        'minPosition': str(min_pos),
    }
    if simulation_offset is not None:
        save_cfg['INSTRUMENT']['simulationOffset'] = str(simulation_offset)
    save_cfg['CONNECTIONS'] = {
        'mainAxisIndex': str(main_axis_index),
        'filterAxisIndex': str(filter_axis_index),
        'rsampAxisIndex': str(rsamp_axis_index),
        'asampAxisIndex': str(asamp_axis_index),
        'tsampAxisIndex': str(tsamp_axis_index),
        'detectorAxisIndex': str(detector_axis_index),
        'mainAxisName': str(main_axis_dev_name),
        'filterAxisName': str(filter_axis_dev_name),
        'rsampAxisName': str(rsamp_axis_dev_name),
        'asampAxisName': str(asamp_axis_dev_name),
        'tsampAxisName': str(tsamp_axis_dev_name),
        'detectorAxisName': str(detector_axis_dev_name),
        'numAxes': str(num_axes),
    }
    save_cfg['AXIS LIMITS'] = {
        'fwMax': str(fw_max_pos),
        'fwMin': str(fw_min_pos),
        'smrMax': str(smr_max_pos),
        'smrMin': str(smr_min_pos),
        'smaMax': str(sma_max_pos),
        'smaMin': str(sma_min_pos),
        'smtMax': str(smt_max_pos),
        'smtMin': str(smt_min_pos),
        'drMax': str(dr_max_pos),
        'drMin': str(dr_min_pos),
    }
    save_cfg['OFFSETS'] = {
        'fwOffset': str(fw_offset),
        'stOffset': str(st_offset),
        'srOffset': str(sr_offset),
        'saOffset': str(sa_offset),
        'drOffset': str(dr_offset),
    }
    log.debug('drOffset:', dr_offset)
    save_cfg['STEP CONVERSIONS'] = {
        'mdSp': str(md_sp),
        'fwSp': str(fw_sp),
        'srSp': str(sr_sp),
        'saSp': str(sa_sp),
        'stSp': str(st_sp),
        'drSp': str(dr_sp),
    }
    save_cfg['MOVE MULTIPLIERS'] = {'moveMults': ' '.join(str(e) for e in list_of_move_mults)}
    save_cfg['HOME MULTIPLIERS'] = {'homeMults': ' '.join(str(e) for e in list_of_home_mults)}

    _write_ini_atomic(save_cfg, path)
    return True


def _finite_float(raw, default: float, label: str = "") -> float:
    try:
        val = float(raw)
        if math.isfinite(val):
            return val
    except Exception as exc:
        if label:
            log.error(f"Invalid {label}: {exc}")
        return default
    if label:
        log.error(f"Non-finite {label}: {raw!r}")
    return default


def load_config(path: str, is_import: bool = False) -> dict:
    log.info('Beginning load for %s.' % (path,))

    if not is_import:
        ini_path = path if path.lower().endswith('.ini') else os.path.join(path, 'config.ini')
    else:
        ini_path = path

    if not os.path.exists(ini_path):
        if is_import:
            log.error("File doesn't exist.")
            raise RuntimeError("File doesn't exist.")
        log.warn("No config.ini file found, creating one...")
        data_save_dir = _default_data_save_dir()
        save_config(ini_path, data_save_directory=data_save_dir, simulation_offset=0.0)

    if not os.path.exists(ini_path):
        raise FileNotFoundError(ini_path)

    config = _read_ini_parser(ini_path)
    log.debug(config)

    if 'INSTRUMENT' not in config:
        raise ValueError(f"Missing INSTRUMENT section in {ini_path}")

    current_grating_density = 1200.0
    zero_ofst = 1.0
    mes_sign = 1
    model_index = 0
    autosave_data = True
    data_save_directory = './data/'

    current_grating_density = _finite_float(config['INSTRUMENT'].get('gratingDensity', 1200.0), 1200.0, 'grating density')
    if current_grating_density < 0:
        log.error('Invalid grating density %f' % (current_grating_density,))
        current_grating_density = 0.0

    zero_ofst = _finite_float(config['INSTRUMENT'].get('zeroOffset', 1.0), 1.0, 'zero offset')
    max_pos = _finite_float(config['INSTRUMENT']['maxPosition'], 600.0, 'maxPosition')
    min_pos = _finite_float(config['INSTRUMENT']['minPosition'], -40.0, 'minPosition')
    if min_pos >= max_pos:
        max_pos, min_pos = 600.0, -40.0

    try:
        mes_sign = int(config['INTERFACE']['measurementSign'])
    except Exception as e:
        log.error('Invalid measurement sign, %s' % (e,))
        mes_sign = 1
    if mes_sign != 1 and mes_sign != -1:
        log.error('Invalid measurement sign, %s' % (mes_sign,))
        mes_sign = 1

    from instruments.mcpherson import McPherson
    try:
        model_index = int(config['INSTRUMENT']['modelIndex'])
    except Exception as e:
        log.error('Invalid model index, %s' % (e,))
        model_index = 0
    if model_index < 0 or model_index >= len(McPherson.MONO_MODELS):
        log.error('Invalid model index, %s' % (model_index,))
        model_index = 0

    try:
        autosave_data = str(config['INTERFACE']['autosaveData']).strip().lower() in ('true', '1', 'yes')
    except Exception as e:
        log.error('Invalid auto-save data boolean, %s' % (e,))

    try:
        data_save_directory = config['INTERFACE']['dataSaveDirectory']
    except Exception as e:
        log.error('Invalid directory, %s' % (e,))

    main_axis_index = int(config['CONNECTIONS']['mainAxisIndex'])
    filter_axis_index = int(config['CONNECTIONS']['filterAxisIndex'])
    rsamp_axis_index = int(config['CONNECTIONS']['rsampAxisIndex'])
    asamp_axis_index = int(config['CONNECTIONS']['asampAxisIndex'])
    tsamp_axis_index = int(config['CONNECTIONS']['tsampAxisIndex'])
    detector_axis_index = int(config['CONNECTIONS']['detectorAxisIndex'])

    main_axis_dev_name = str(config['CONNECTIONS']['mainAxisName'])
    filter_axis_dev_name = str(config['CONNECTIONS']['filterAxisName'])
    rsamp_axis_dev_name = str(config['CONNECTIONS']['rsampAxisName'])
    asamp_axis_dev_name = str(config['CONNECTIONS']['asampAxisName'])
    tsamp_axis_dev_name = str(config['CONNECTIONS']['tsampAxisName'])
    detector_axis_dev_name = str(config['CONNECTIONS']['detectorAxisName'])

    num_axes = int(config['CONNECTIONS']['numAxes'])

    fw_max_pos = _finite_float(config['AXIS LIMITS']['fwMax'], 9999.0, 'fwMax')
    fw_min_pos = _finite_float(config['AXIS LIMITS']['fwMin'], -9999.0, 'fwMin')
    smr_max_pos = _finite_float(config['AXIS LIMITS']['smrMax'], 9999.0, 'smrMax')
    smr_min_pos = _finite_float(config['AXIS LIMITS']['smrMin'], -9999.0, 'smrMin')
    sma_max_pos = _finite_float(config['AXIS LIMITS']['smaMax'], 9999.0, 'smaMax')
    sma_min_pos = _finite_float(config['AXIS LIMITS']['smaMin'], -9999.0, 'smaMin')
    smt_max_pos = _finite_float(config['AXIS LIMITS']['smtMax'], 9999.0, 'smtMax')
    smt_min_pos = _finite_float(config['AXIS LIMITS']['smtMin'], -9999.0, 'smtMin')
    dr_max_pos = _finite_float(config['AXIS LIMITS']['drMax'], 9999.0, 'drMax')
    dr_min_pos = _finite_float(config['AXIS LIMITS']['drMin'], -9999.0, 'drMin')

    fw_offset = _finite_float(config['OFFSETS']['fwOffset'], 0.0, 'fwOffset')
    st_offset = _finite_float(config['OFFSETS']['stOffset'], 0.0, 'stOffset')
    sr_offset = _finite_float(config['OFFSETS']['srOffset'], 0.0, 'srOffset')
    sa_offset = _finite_float(config['OFFSETS']['saOffset'], 0.0, 'saOffset')
    dr_offset = _finite_float(config['OFFSETS']['drOffset'], 0.0, 'drOffset')
    log.debug('dr_offset:', dr_offset)

    md_sp = max(0.0, _finite_float(config['STEP CONVERSIONS']['mdSp'], 0.0, 'mdSp'))
    fw_sp = max(0.0, _finite_float(config['STEP CONVERSIONS']['fwSp'], 0.0, 'fwSp'))
    sr_sp = max(0.0, _finite_float(config['STEP CONVERSIONS']['srSp'], 0.0, 'srSp'))
    sa_sp = max(0.0, _finite_float(config['STEP CONVERSIONS']['saSp'], 0.0, 'saSp'))
    st_sp = max(0.0, _finite_float(config['STEP CONVERSIONS']['stSp'], 0.0, 'stSp'))
    dr_sp = max(0.0, _finite_float(config['STEP CONVERSIONS']['drSp'], 0.0, 'drSp'))

    home_mults = [_finite_float(v, 1.0, 'homeMult') for v in config['HOME MULTIPLIERS']['homeMults'].split()]
    move_mults = [_finite_float(v, 1.0, 'moveMult') for v in config['MOVE MULTIPLIERS']['moveMults'].split()]

    try:
        simulation_offset = config.getfloat("INSTRUMENT", "simulationOffset", fallback=None)
        if simulation_offset is not None and not math.isfinite(simulation_offset):
            simulation_offset = None
    except ValueError:
        simulation_offset = None

    ret_dict = {
        "measurementSign": mes_sign,
        "autosaveData": autosave_data,
        "dataSaveDirectory": data_save_directory,
        "modelIndex": model_index,
        "gratingDensity": current_grating_density,
        "zeroOffset": zero_ofst,
        "simulationOffset": simulation_offset,
        "maxPosition": max_pos,
        "minPosition": min_pos,
        'mainAxisIndex': main_axis_index,
        'filterAxisIndex': filter_axis_index,
        'rsampAxisIndex': rsamp_axis_index,
        'asampAxisIndex': asamp_axis_index,
        'tsampAxisIndex': tsamp_axis_index,
        'detectorAxisIndex': detector_axis_index,
        'mainAxisName': main_axis_dev_name,
        'filterAxisName': filter_axis_dev_name,
        'rsampAxisName': rsamp_axis_dev_name,
        'asampAxisName': asamp_axis_dev_name,
        'tsampAxisName': tsamp_axis_dev_name,
        'detectorAxisName': detector_axis_dev_name,
        'numAxes': num_axes,
        'fwMax': fw_max_pos,
        'fwMin': fw_min_pos,
        'smrMax': smr_max_pos,
        'smrMin': smr_min_pos,
        'smaMax': sma_max_pos,
        'smaMin': sma_min_pos,
        'smtMax': smt_max_pos,
        'smtMin': smt_min_pos,
        'drMax': dr_max_pos,
        'drMin': dr_min_pos,
        'fwOffset': fw_offset,
        'stOffset': st_offset,
        'srOffset': sr_offset,
        'saOffset': sa_offset,
        'drOffset': dr_offset,
        'mdSp': md_sp,
        'fwSp': fw_sp,
        'srSp': sr_sp,
        'saSp': sa_sp,
        'stSp': st_sp,
        'drSp': dr_sp,
        'homeMults': home_mults,
        'moveMults': move_mults,
    }

    log.debug(ret_dict)
    return ret_dict
