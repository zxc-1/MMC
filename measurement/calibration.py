#
# @file calibration.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief The MMC GUI and program.
# @version See Git tags for version information.
# @date 2022.08.03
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
#

"""Read-only instrument settings from MMC 0.9.7. Never enable motion from an INI."""
from math import isfinite
import re
from utilities.config import load_config, load_config_devman
from instruments.mcpherson import McPherson
from measurement.method import require

_PLACEHOLDER_LIMIT = 9999.0


def steps_per_nm(model_index, grating_density, saved):
    require(isfinite(saved) and saved >= 0, "无效的主轴换算系数")
    if saved:
        return saved
    require(0 <= model_index < len(McPherson.MONO_MODELS), "未知单色仪型号")
    model = McPherson.MONO_MODELS[model_index]
    return McPherson.get_steps_per_nm(McPherson.MONO_STEPS_PER_REV[model], model, grating_density)


def _mp792_axis(assigned_index, dev_name):
    if not isinstance(assigned_index, int) or assigned_index <= 0:
        return None
    match = re.fullmatch(r"MP792_([0-3])", str(dev_name).strip())
    return int(match.group(1)) if match else None


def _has_real_limits(lo, hi):
    return isfinite(lo) and isfinite(hi) and lo < hi and lo > -_PLACEHOLDER_LIMIT and hi < _PLACEHOLDER_LIMIT


def draft_from_ini(path):
    """Extract unambiguous draft fields from a legacy INI without enabling motion or checks."""
    try:
        data = load_config(str(path), True)
        try:
            estimate = steps_per_nm(data["modelIndex"], data["gratingDensity"], 0)
        except Exception:
            estimate = None
        saved_md = data["mdSp"]
        require(isfinite(saved_md) and saved_md >= 0, "无效的主轴换算系数")
    except Exception as exc:
        raise ValueError(f"无法读取原配置，已保留文件 {path} · {exc}") from exc

    warnings = []
    wave = {"offset": data["zeroOffset"]}
    if _has_real_limits(data["minPosition"], data["maxPosition"]):
        wave["minimum"] = data["minPosition"]
        wave["maximum"] = data["maxPosition"]

    if saved_md > 0 and estimate is not None:
        rel_diff = abs(saved_md - estimate) / max(abs(saved_md), abs(estimate))
        if rel_diff > 1e-3:
            warnings.append(
                f"主轴步数存在差异（原配置 {saved_md:.12g} vs 型号估算 {estimate:.12g} 步/nm），已留空请核实"
            )
        else:
            wave["steps"] = saved_md
    elif saved_md > 0:
        wave["steps"] = saved_md
    elif estimate is not None and estimate > 0:
        wave["steps"] = estimate
        warnings.append(f"原配置未存 mdSp，主轴步数按型号估算填入 {estimate:.12g} 步/nm，请核实")
    else:
        warnings.append("原配置缺少主轴步数，请手动填写")

    s_idx = _mp792_axis(data["rsampAxisIndex"], data["rsampAxisName"])
    d_idx = _mp792_axis(data["detectorAxisIndex"], data["detectorAxisName"])
    if s_idx is not None and s_idx == d_idx:
        s_idx = d_idx = None
        warnings.append("原配置中样品轴与探测器轴指向同一 MP 792 轴号，物理索引已留空请核对")

    sample = {}
    s_lim = _has_real_limits(data["smrMin"], data["smrMax"])
    if s_idx is not None:
        sample["axis"] = s_idx
    if data["srSp"] > 0:
        sample["steps"] = data["srSp"]
    if s_lim:
        sample["minimum"] = data["smrMin"]
        sample["maximum"] = data["smrMax"]
    if s_idx is not None or data["srSp"] > 0 or data["srOffset"] != 0 or s_lim:
        sample["offset"] = data["srOffset"]

    detector = {}
    d_lim = _has_real_limits(data["drMin"], data["drMax"])
    if d_idx is not None:
        detector["axis"] = d_idx
    if data["drSp"] > 0:
        detector["steps"] = data["drSp"]
    if d_lim:
        detector["minimum"] = data["drMin"]
        detector["maximum"] = data["drMax"]
    if d_idx is not None or data["drSp"] > 0 or data["drOffset"] != 0 or d_lim:
        detector["offset"] = data["drOffset"]

    if (sample and not s_lim) or (detector and not d_lim):
        warnings.append("未填入默认 ±9999 占位限位，请按实际行程补齐")

    return {
        "sign": data["measurementSign"],
        "axes": {"wave": wave, "sample": sample, "detector": detector},
        "warnings": warnings,
    }


def read_instrument(path):
    try:
        data = load_config(str(path), True)
        try:
            estimate = steps_per_nm(data["modelIndex"], data["gratingDensity"], 0)
        except Exception:
            estimate = None
        saved = steps_per_nm(data["modelIndex"], data["gratingDensity"], data["mdSp"])
    except Exception as exc:
        raise RuntimeError(f"无法读取原配置，已保留文件 {path} · {exc}") from exc
    est_text = f"{estimate:.12g} 步/nm" if estimate is not None else "未知（该型号无几何估算）"
    return (f"历史配置   {path.name}\n主轴 {saved:.12g} 步/nm"
            f"   ·   {'来自原配置' if data['mdSp'] else '原配置缺失，仅有估算'}\n"
            f"型号估算 {est_text}   ·   光栅 {data['gratingDensity']:g}\n"
            f"原点偏移 {data['zeroOffset']:g} nm   ·   范围 {data['minPosition']:g} 至 {data['maxPosition']:g} nm\n"
            f"样品轴 {data['srSp']:g} 步/°   ·   探测器轴 {data['drSp']:g} 步/°\n"
            "只读核对。请以现场校准凭证为准，未将数值写入机台。")
