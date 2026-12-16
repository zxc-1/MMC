#
# @file scan_grid.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief
# @version See Git tags for version information.
# @date 2023.02.1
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

import math
from decimal import Decimal


def wavelengths(start, stop, step):
    """Generate only complete intervals. At a fixed position step counts reads."""
    if not all(math.isfinite(x) for x in (start, stop, step)) or step == 0:
        raise ValueError("Scan range must be finite and step cannot be zero.")
    first, last, delta = (Decimal(str(x)) for x in (start, stop, step))
    limit = 2_000_000
    if first == last:
        if not 1 <= delta <= limit or delta != int(delta):
            raise ValueError("A fixed position requires a positive integer sample count.")
        return [float(first)] * int(delta)
    if first > last:
        delta = -abs(delta)
    intervals = (last - first) / delta
    if not 1 <= intervals < limit or intervals != int(intervals):
        raise ValueError("Step must reach the endpoint in 1 to 1999999 intervals.")
    points = [float(first + i * delta) for i in range(int(intervals) + 1)]
    if points[-1] != stop or any(points[i] == points[i-1] for i in range(1, len(points))):
        raise ValueError("Scan steps cannot be represented at this precision.")
    return points
