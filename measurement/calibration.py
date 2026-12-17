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
from utilities.config import load_config, load_config_devman
from instruments.mcpherson import McPherson
from measurement.method import require


def steps_per_nm(model_index, grating_density, saved):
    require(isfinite(saved) and saved >= 0, "无效的主轴换算系数")
    if saved:
        return saved
    require(0 <= model_index < len(McPherson.MONO_MODELS), "未知单色仪型号")
    model = McPherson.MONO_MODELS[model_index]
    return McPherson.get_steps_per_nm(McPherson.MONO_STEPS_PER_REV[model], model, grating_density)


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
