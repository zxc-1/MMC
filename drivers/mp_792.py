#
# @file mp_792.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Driver for the McPherson Series 792 multi-axis Motor Controller.
# @version See Git tags for version information.
# @date 2022.11.04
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
from drivers.status_monitor import StatusMonitor
from threading import Lock
import serial
import time
from utilities import ports_finder
from utilities import safe_serial
from utilities import log

from drivers.mp_789a_4 import MP_789A_4
from drivers.mp_789a_4 import MP_789A_4_DUMMY

class MP_792(StatusMonitor):
    AXES = [b'A0', b'A8', b'A16', b'A24']
    WR_DLY = 0.05

    MAX_VEL = 60000
    DEF_VEL = 60000
    MIN_VEL = 1
    HOME_TIMEOUT = 300.0
    MOVE_TIMEOUT = 300.0

    def backend(self) -> str:
        return 'MP_792'

    def __init__(self, port: serial.Serial, axes: int = 4):
        """ MP_792 constructor.

        Args:
            port (serial.Serial): The port on which to attempt a connection.
            axes (int, optional): The number of active axes on the 792. Defaults to 4.
        """
        if type(axes) is not int or not 1 <= axes <= len(self.AXES):
            raise ValueError(f'Invalid MP 792 axis count: {axes}')

        self._home_speed_mult_l = [1] * axes
        self._move_speed_mult_l = [1] * axes
        self.num_axes = axes
        self.s_name = 'MP792'
        self.l_name = 'McPherson 792'
        self.axis_alive = [False] * axes
        self._is_homing = [False] * axes
        self._is_moving_l = [False] * axes
        self._poll_armed_l = [False] * axes
        self.current_axis = 0
        self._backlash_lock_l = [False] * axes
        self.stop_queued_l = [0] * axes
        self._state_lock = Lock()
        self._monitor_error = None

        if port is None:
            log.error('Port is none type.')
            raise RuntimeError('Port is none type.')

        log.info('Attempting to connect to McPherson 792 on port %s.'%(port))

        self._position = [0] * axes

        ser_ports = ports_finder.find_serial_ports()
        if port not in ser_ports:
            log.error('Port not valid. Is another program using the port?')
            log.error('%s\nnot found in\n%s'%(port, ser_ports))
            raise RuntimeError('Port not valid. Is another program using the port?')

        self.s = safe_serial.SafeSerial(port, 9600, timeout=0.5)
        try:
            self._handshake(MP_792.WR_DLY)
            self._detect_axes()
            self._start_monitor()
        except Exception:
            self.close()
            raise

    def _get_state_lock(self):
        lock = getattr(self, '_state_lock', None)
        if lock is None:
            lock = Lock()
            self._state_lock = lock
        return lock

    def _check_monitor_alive(self):
        worker = getattr(self, 'movement_status_tid', None)
        if worker is not None and not worker.is_alive():
            err = getattr(self, '_monitor_error', None)
            raise RuntimeError(f'MP 792 status monitor stopped: {err}' if err else 'MP 792 status monitor stopped')

    def _detect_axes(self):
        for index in (i for i in (2, 0, 3, 1) if i < self.num_axes):
            status = self.s.xfer([self.AXES[index], b']'], custom_delay=self.WR_DLY)
            if not status:
                raise TimeoutError(f"No response from MP 792 axis {index}")
            if isinstance(status, (bytes, bytearray)) and status.strip() == b'#':
                self.axis_alive[index] = True
            else:
                code = MP_789A_4.parse_limit_status(status)
                self.axis_alive[index] = (code & MP_789A_4.LIMIT_DISCONNECTED) != MP_789A_4.LIMIT_DISCONNECTED
        if not any(self.axis_alive):
            raise RuntimeError("No active axes on MP 792")

    def movement_status_thread(self):
        # This thread runs in the background.
        # It will be the only thing which calls the internal _is_moving() function.
        # The middleware calls the external is_moving() function.
        # This way we can ensure that the device is only queried for movement status when it is safe to do so.

        while not self._shutdown.wait(0.25):
            try:
                alive_axes_indices = [i for i, v in enumerate(self.axis_alive) if v]
                if not alive_axes_indices:
                    log.error('No axes are alive.')
                    continue

                with self._get_state_lock():
                    armed = getattr(self, '_poll_armed_l', [True] * len(self._is_moving_l))
                    moving_indices = [i for i in alive_axes_indices if self._is_moving_l[i] and armed[i]]

                if len(moving_indices) > 1:
                    log.error('Multiple axes are moving.')
                    log.error('Cancelling all movement.')
                    for i in alive_axes_indices:
                        self.stop(i)
                    continue

                if len(moving_indices) == 1:
                    moving_axis_index = moving_indices[0]
                    if self._backlash_lock_l[moving_axis_index]:
                        log.debug('Backlash lock is active, polling movement status.')

                    log.debug(f'Checking movement status of axis {moving_axis_index}.')
                    self._is_moving_l[moving_axis_index] = self._is_moving(moving_axis_index)
                    log.debug(f'Axis {moving_axis_index} is moving? {self._is_moving_l[moving_axis_index]}.')
            except Exception as exc:
                self._monitor_error = exc
                log.error('MP 792 movement_status_thread error:', exc)
                break

    def set_axis_cmd(self, axis: int):
        return self.select_command(axis)

    def home(self, axis: int)->bool:
        with self._get_state_lock():
            if any(self._is_homing) or any(self._is_moving_l) or any(self._backlash_lock_l):
                log.warn(f'Device is busy: an axis is already homing ({self._is_homing}) or moving ({self._is_moving_l}) or locked for backlash ({self._backlash_lock_l}).')
                return False
            self._is_homing[axis] = True
            self._is_moving_l[axis] = True
            if hasattr(self, '_poll_armed_l'):
                self._poll_armed_l[axis] = False
            self.stop_queued_l[axis] = 0

        deadline = time.monotonic() + self.HOME_TIMEOUT
        try:
            self._enact_speed_factor(self._home_speed_mult_l[axis], axis)
            log.info('Beginning home for 792 axis %d.'%(axis))

            base_spd = 5000 if axis == 2 else 10000
            mult = self._home_speed_mult_l[axis]
            if not math.isfinite(mult):
                raise ValueError(f'Invalid home speed multiplier: {mult}')
            spd = max(MP_792.MIN_VEL, min(MP_792.MAX_VEL, int(base_spd * mult)))
            home_cmd = f'M-{spd}'.encode('ascii')
            log.debug(f'Speed is now {spd} and the command is {home_cmd}.')

            self._is_moving_l[axis] = True
            if hasattr(self, '_poll_armed_l'):
                self._poll_armed_l[axis] = True
            ack = self.s.xfer([self.set_axis_cmd(axis), home_cmd], custom_delay=MP_792.WR_DLY)
            if not ack:
                raise TimeoutError(f'MP 792 axis {axis} home command timed out')

            start_time = time.monotonic()
            while True:
                self._check_monitor_alive()
                if self.stop_queued_l[axis]:
                    raise InterruptedError('MP 792 stopped')
                if time.monotonic() >= deadline:
                    self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)
                    raise TimeoutError(f'MP 792 axis {axis} homing timed out')

                log.info('Time spent homing:', time.monotonic() - start_time)
                time.sleep(0.5)
                moving = any(self._is_moving_l)

                limstat_raw = self.s.xfer([self.set_axis_cmd(axis), b']'], custom_delay=MP_792.WR_DLY)
                status = MP_789A_4.parse_limit_status(limstat_raw)
                if (status & MP_789A_4.LIMIT_DISCONNECTED) == MP_789A_4.LIMIT_DISCONNECTED:
                    self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)
                    raise RuntimeError(f'MP 792 axis {axis} limit switch disconnected (status 192).')

                if not moving and (status & MP_789A_4.LIMIT_LOWER):
                    log.info('Moving has completed - homing successful.')
                    break
                if not moving and not (status & MP_789A_4.LIMIT_LOWER):
                    log.warn('Moving has completed - homing failed.')
                    self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)
                    return False

                time.sleep(MP_792.WR_DLY * 5)

            settle_deadline = time.monotonic() + 30.0
            if self._is_moving(axis):
                log.warn('Post-home movement detected. Entering movement remediation.')
                self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)
                time.sleep(MP_792.WR_DLY * 10)
            stop_waits = 0
            while self._is_moving(axis):
                if self.stop_queued_l[axis]:
                    raise InterruptedError('MP 792 stopped')
                if time.monotonic() >= settle_deadline:
                    self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)
                    raise TimeoutError(f'MP 792 axis {axis} failed to stop after homing')
                if stop_waits > 3:
                    stop_waits = 0
                    log.warn('Re-commanding that device ceases movement.')
                    self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)
                stop_waits += 1
                log.warn('Waiting for device to cease movement.')
                time.sleep(MP_792.WR_DLY * 10)

            self._position[axis] = 0
            return True
        finally:
            try:
                self._enact_speed_factor(self._move_speed_mult_l[axis], axis)
            except Exception:
                pass
            if hasattr(self, '_poll_armed_l'):
                self._poll_armed_l[axis] = False
            self._is_moving_l[axis] = False
            self._is_homing[axis] = False

    def get_position(self, axis: int):
        return self._position[axis]

    # Triple-redundant serial stop command.
    # TODO: Needs to stop all axes simultaneously since the 'switch' inside will mess up whats doing what.
    def stop(self, axis: int):
        self.stop_queued_l[axis] = 1

        self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)

        log.info('Stopping.')
        time.sleep(MP_792.WR_DLY)

        self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)

        log.info('Stopping.')
        time.sleep(MP_792.WR_DLY)

        self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)

        log.info('Stopping.')
        time.sleep(MP_792.WR_DLY)

        self._is_moving_l[axis] = False
        self._is_homing[axis] = False

    # Publicly callable is_moving() function.
    def is_moving(self, axis: int):
        if self._backlash_lock_l[axis]:
            log.info('is_moving is returning true because the Backlash lock is active.')
            return True
        elif self._is_homing[axis]:
            return True
        else:
            return self._is_moving_l[axis]

    # Internal-calling only.
    def _is_moving(self, axis: int):

        sum_moving = sum(self._is_moving_l)
        sum_homing = sum(self._is_homing)

        if sum_moving > 1:
            log.fatal(f'Multiple axes are moving: {self._is_moving_l}.')
            raise RuntimeError('Multiple axes are moving.')
        
        if sum_homing > 1:
            log.fatal(f'Multiple axes are homing: {self._is_homing}.')
            raise RuntimeError('Multiple axes are homing.')

        # We want to deny access to the device if 
        # - a different axis is moving.
        # - this axis is mid-backlash.
        # It doesn't matter if this axis is listed as moving or not.
        # This will prevent switching to another axis mid-move.

        _is_moving_others = [v for i, v in enumerate(self._is_moving_l) if not i == axis]
        _is_homing_others = [v for i, v in enumerate(self._is_homing) if not i == axis]
        _backlash_lock_others = [v for i, v in enumerate(self._backlash_lock_l) if not i == axis]
        # This function, the INTERNAL movement query, needs to return truly whether its moving or not. I dont care about backlash locks. We can check for that ourselves. The EXTERNAL movement function is more of an "is busy", and should return true if backlashing.

        if any(_is_moving_others) or any(_is_homing_others) or any(_backlash_lock_others):
            log.info(f'Device is busy: another axis besides #{axis} is already homing ({self._is_homing}) or moving ({self._is_moving_l}) or locked for backlash ({self._backlash_lock_l}).')
            log.info(f'Returning the previous movement status of this axis (axis {axis}).')
            return self._is_moving_l[axis]
        
        # # Check that the axis we are trying to operate on is the axis that is already busy. If so let it through.
        # if (any(self._is_homing) or any(self._is_moving_l) or any(self._backlash_lock_l)) and not (self._is_homing[axis] or self._is_moving_l[axis] or self._backlash_lock_l[axis]):
        #     log.info(f'Device is busy: another axis is already homing ({self._is_homing}) or moving ({self._is_moving_l}) or locked for backlash ({self._backlash_lock_l}).')
        #     return True
        
        raw = self.s.xfer([self.set_axis_cmd(axis), b'^'], custom_delay=MP_792.WR_DLY)
        if not raw:
            raise TimeoutError(f'MP 792 axis {axis} movement status query timed out')
        status = raw.decode('ascii', errors='replace').rstrip() if isinstance(raw, (bytes, bytearray)) else str(raw).rstrip()

        log.debug('792 _status:', status)
        time.sleep(MP_792.WR_DLY)

        if MP_789A_4.status_idle(status):
            self._is_moving_l[axis] = False
            log.debug("Returning from _is_moving")
            log.info('792 Axis %d IS NOT moving because status1: %s'%(axis, status))
            return False
        else:
            self._is_moving_l[axis] = True
            log.debug("Returning from _is_moving")
            log.info('792 Axis %d IS YES moving because status1: %s'%(axis, status))
            return True
        
    def is_homing(self, axis: int):
        return self._is_homing[axis]

    # Moves to a position, in steps, based on the software's understanding of where it last was.
    @classmethod
    def select_command(cls, index):
        if type(index) is not int or not 0 <= index < len(cls.AXES):
            raise ValueError("invalid MP 792 axis")
        return cls.AXES[index]

    @classmethod
    def move_checked(cls, link, key, delta, settings):
        cls.select_command(settings["axis"])
        MP_789A_4.move_checked(link, key, delta, settings)

    def move_to(self, position: int, axis: int, backlash: int):
        # If anything is moving or homing, prevent a move.
        with self._get_state_lock():
            if any(self._is_homing) or any(self._is_moving_l) or any(self._backlash_lock_l):
                raise RuntimeError('MP 792 busy')
            self.stop_queued_l[axis] = 0
            steps = position - self._position[axis]
            use_backlash = (steps < 0) and (backlash > 0)
            if use_backlash:
                self._backlash_lock_l[axis] = True

        try:
            self._enact_speed_factor(self._move_speed_mult_l[axis], axis)
            log.debug('MOVE-DEBUG: Performing a move with backlash value: ', backlash)

            if use_backlash:
                if self.stop_queued_l[axis] == 0:
                    log.debug('MOVE-DEBUG: Performing overshoot manuever.')
                    self.move_relative(steps - backlash, axis, backlash_bypass=True)

                if self.stop_queued_l[axis] == 0:
                    log.debug('MOVE-DEBUG: Performing backlash correction.')
                    self.move_relative(backlash, axis, backlash_bypass=True)

                log.debug('MOVE-DEBUG: Move complete.')
            else:
                log.debug('MOVE-DEBUG: Performing backlash-free move.')
                self.move_relative(steps, axis)
        finally:
            self._backlash_lock_l[axis] = False
            self._is_moving_l[axis] = False
            self.stop_queued_l[axis] = 0

    def move_relative(self, steps: int, axis: int, backlash_bypass: bool = False):
        with self._get_state_lock():
            if any(self._is_homing) or any(self._is_moving_l) or (any(self._backlash_lock_l) and not backlash_bypass):
                raise RuntimeError('MP 792 busy')
            if steps == 0:
                log.info('Not moving (0 steps).')
                return
            self._is_moving_l[axis] = True
            if hasattr(self, '_poll_armed_l'):
                self._poll_armed_l[axis] = False

        try:
            cmd = MP_789A_4.relative_command(steps)
            self._enact_speed_factor(self._move_speed_mult_l[axis], axis)
            log.info('Being told to move %d steps.'%(steps))

            lim_pre = self.s.xfer([self.set_axis_cmd(axis), b']'], custom_delay=MP_792.WR_DLY)
            if not lim_pre:
                raise TimeoutError(f'MP 792 axis {axis} limit query timed out')
            if isinstance(lim_pre, (bytes, bytearray, str)):
                status = MP_789A_4.parse_limit_status(lim_pre)
                if (status & MP_789A_4.LIMIT_DISCONNECTED) == MP_789A_4.LIMIT_DISCONNECTED:
                    raise RuntimeError(f'MP 792 axis {axis} limit switch disconnected (status 192).')
                if steps > 0 and (status & MP_789A_4.LIMIT_UPPER):
                    raise RuntimeError(f'MP 792 axis {axis} upper limit switch hit.')
                if steps < 0 and (status & MP_789A_4.LIMIT_LOWER):
                    raise RuntimeError(f'MP 792 axis {axis} lower limit switch hit.')

            log.info('Moving...')
            log.debug(cmd)
            if hasattr(self, '_poll_armed_l'):
                self._poll_armed_l[axis] = True
            ack = self.s.xfer([self.set_axis_cmd(axis), cmd], custom_delay=MP_792.WR_DLY)
            if not ack:
                raise TimeoutError(f'MP 792 axis {axis} move command timed out')
            time.sleep(MP_792.WR_DLY)

            deadline = time.monotonic() + self.MOVE_TIMEOUT
            while self._is_moving_l[axis]:
                self._check_monitor_alive()
                if self.stop_queued_l[axis]:
                    break
                if time.monotonic() >= deadline:
                    try:
                        self.s.xfer([self.set_axis_cmd(axis), b'@'], custom_delay=MP_792.WR_DLY)
                    except Exception:
                        pass
                    raise TimeoutError(f'MP 792 axis {axis} movement timed out')
                log.debug('BLOCKING until movement is completed.')
                time.sleep(0.05)
            log.debug('FINISHED BLOCKING because moving is', self._is_moving_l)
            time.sleep(MP_792.WR_DLY)

            if self.stop_queued_l[axis]:
                raise InterruptedError('MP 792 stopped')

            lim_post = self.s.xfer([self.set_axis_cmd(axis), b']'], custom_delay=MP_792.WR_DLY)
            if not lim_post:
                raise TimeoutError(f'MP 792 axis {axis} post-move limit query timed out')
            if isinstance(lim_post, (bytes, bytearray, str)):
                post_status = MP_789A_4.parse_limit_status(lim_post)
                if (post_status & MP_789A_4.LIMIT_DISCONNECTED) == MP_789A_4.LIMIT_DISCONNECTED:
                    raise RuntimeError(f'MP 792 axis {axis} limit switch disconnected during move.')
                if steps > 0 and (post_status & MP_789A_4.LIMIT_UPPER):
                    raise RuntimeError(f'MP 792 axis {axis} upper limit switch hit during move.')
                if steps < 0 and (post_status & MP_789A_4.LIMIT_LOWER):
                    raise RuntimeError(f'MP 792 axis {axis} lower limit switch hit during move.')

            self._position[axis] += steps
        finally:
            if hasattr(self, '_poll_armed_l'):
                self._poll_armed_l[axis] = False
            self._is_moving_l[axis] = False

    def set_home_speed_mult(self, speed, axis: int):
        log.debug(f'Setting home speed multiplier for axis {axis} to {speed}.')
        self._home_speed_mult_l[axis] = speed

    def set_move_speed_mult(self, speed, axis: int):
        log.info(f'Setting move speed multiplier for axis {axis} to {speed}.')
        self._move_speed_mult_l[axis] = speed

        self._enact_speed_factor(self._move_speed_mult_l[axis], axis)

    def _enact_speed_factor(self, speed_factor, axis: int):
        if not math.isfinite(speed_factor):
            raise ValueError(f'Invalid speed factor: {speed_factor}')
        log.debug(f'792 axis {axis} speed factor: {speed_factor}')

        vel_int = int(speed_factor * MP_792.MAX_VEL)

        log.debug('_enact_speed_factor: (pre)', vel_int)

        if vel_int > MP_792.MAX_VEL:
            vel_int = MP_792.MAX_VEL
        elif vel_int < MP_792.MIN_VEL:
            vel_int = MP_792.MIN_VEL

        msg = f'V{str(vel_int)}'
        self.s.xfer([self.set_axis_cmd(axis), msg.encode('utf-8')], custom_delay=MP_792.WR_DLY)

        log.debug('_enact_speed_factor: (post)', vel_int)

    def _reset_speed_factor(self, speed_factor, axis: int):
        msg = f'V{str(MP_792.DEF_VEL)}'
        self.s.xfer([self.set_axis_cmd(axis), msg.encode('utf-8')], custom_delay=MP_792.WR_DLY)

    def short_name(self):
        return self.s_name

    def long_name(self):
        return self.l_name

class MP_792_DUMMY:
    AXES = [b'A0', b'A8', b'A16', b'A24']
    WR_DLY = MP_792.WR_DLY

    def backend(self) -> str:
        return 'MP_792'

    def close(self):
        pass

    def __init__(self, port: serial.Serial, axes: int = 4):
        if type(axes) is not int or not 1 <= axes <= len(self.AXES):
            raise ValueError(f'Invalid MP 792 axis count: {axes}')
        self.num_axes = axes
        self.s_name = 'MP792'
        self.l_name = 'McPherson 792'
        self.axis_alive = [False] * axes
        self._is_homing = [False] * axes
        self._is_moving_l = [False] * axes
        self.current_axis = 0
        self._home_speed_mult_l = [1] * axes
        self._move_speed_mult_l = [1] * axes

        if port is None:
            log.error('Port is none type.')
            raise RuntimeError('Port is none type.')

        log.info('Attempting to connect to McPherson 792 on port %s.'%(port))

        self._position = [0] * axes

        log.info('Checking axes...')
        for i in range(axes):
            log.debug('WR:', MP_792.AXES[i] + b'\r')
            time.sleep(MP_792.WR_DLY)

            log.debug('WR:', b']\r')
            
            time.sleep(MP_792.WR_DLY * 15)
            
            log.debug('RD:', 'Dummy - Axes Always Alive')
            time.sleep(MP_792.WR_DLY)


            log.debug('Axis %d is alive.'%(i))
            self.axis_alive[i] = True

            self.home(i)

        time.sleep(MP_792.WR_DLY * 50)

        log.info('McPherson 792 initialization complete.')

    def set_axis(self, axis: int):
        if axis != self.current_axis:
            log.debug('WR:', MP_792.AXES[axis] + b'\r')
            self.current_axis = axis
            time.sleep(MP_792.WR_DLY)

    def home(self, axis: int)->bool:
        # self.set_axis(axis)

        log.info('Beginning home for 792 axis %d.'%(axis))
        self._is_homing[axis] = True

        log.debug('WR:', b'M-10000\r')
        time.sleep(MP_792.WR_DLY * 5)

        start_time = time.time()
        retries = 3
        success = True
        
        # The standard is for the device drivers to read 0 when homed if the controller does not itself provide a value.
        # It is up to the middleware to handle zero- and home-offsets.
        self._position[axis] = 0
        self._is_homing[axis] = False
        return True

    def get_position(self, axis: int):
        return self._position[axis]
    
    # Triple-redundant serial stop command.
    def stop(self, axis: int):
        log.info('Stopping.')
        time.sleep(MP_792_DUMMY.WR_DLY)

        log.info('Stopping.')
        time.sleep(MP_792_DUMMY.WR_DLY)

        log.info('Stopping.')
        time.sleep(MP_792_DUMMY.WR_DLY)

        self._is_moving_l[axis] = False
        self._is_homing[axis] = False

        

    def _is_moving(self, axis: int):
        # self.set_axis(axis)

        self._is_moving_l[axis] = False
        return False

    def is_moving(self, axis: int):
        return self._is_moving_l[axis]

    def is_homing(self, axis: int):
        return self._is_homing[axis]

    # Moves to a position, in steps, based on the software's understanding of where it last was.
    def move_to(self, position: int, axis: int, backlash: int):
        # self.set_axis(axis)

        # Set the movement speed for moving.
        self._enact_speed_factor(self._move_speed_mult_l[axis], axis)

        steps = position - self._position[axis]

        if (steps < 0) and (backlash > 0):
            self.move_relative(steps - backlash, axis)
            self.move_relative(backlash, axis)
        else:
            self.move_relative(steps, axis)

    def move_relative(self, steps: int, axis: int):
        # self.set_axis(axis)

        # Set the movement speed for moving.
        self._enact_speed_factor(self._move_speed_mult_l[axis], axis)

        self._position[axis] += steps

        while self._is_moving(axis):
            log.debug('BLOCKING')
            time.sleep(MP_792.WR_DLY * 5)
        log.debug('FINISHED BLOCKING')

    def set_home_speed_mult(self, speed, axis: int):
        log.info(f'Setting home speed multiplier for axis {axis} to {speed}.')
        self._home_speed_mult_l[axis] = speed

    def set_move_speed_mult(self, speed, axis: int):
        log.info(f'Setting move speed multiplier for axis {axis} to {speed}.')
        self._move_speed_mult_l[axis] = speed

    def _enact_speed_factor(self, speed_factor, axis: int):
        log.debug(f'792 dummy axis {axis} speed factor: {speed_factor}')

        vel_int = int(speed_factor * MP_792.MAX_VEL)

        log.debug('_enact_speed_factor: (pre)', vel_int)

        if vel_int > MP_792.MAX_VEL:
            vel_int = MP_792.MAX_VEL
        elif vel_int < MP_792.MIN_VEL:
            vel_int = MP_792.MIN_VEL

        msg = f'V{str(vel_int)}'
        # rx = self.s.xfer([self.set_axis_cmd(axis), msg.encode('utf-8')], custom_delay=MP_792.WR_DLY).decode('utf-8')

        log.debug('_enact_speed_factor: (post)', vel_int)

    def _reset_speed_factor(self, speed_factor, axis: int):
        msg = f'V{str(MP_792.DEF_VEL)}'
        # rx = self.s.xfer([self.set_axis_cmd(axis), msg.encode('utf-8')], custom_delay=MP_792.WR_DLY).decode('utf-8')

    def short_name(self):
        return self.s_name

    def long_name(self):
        return self.l_name

""" 
McPherson Model 789A-4 Scan Controller Command Set

ASCII       Value   Desc.
-----------------------------------------------
[SPACE]     0x20    Init   
[CR]        0x0D    Carriage Return
@                   Soft Stop
A0                  Set Home Switch OFF
A8                  Set Home Switch ON
A24                 Enable Homing Circuit
^C          0x03    Reset
C1                  Clear
F1000,0             Find Home
G                   Run Internal Program
I                   Starting Velocity
K                   Ramp Slope
P                   Enter & Exit Program Mode
S                   Save
V                   Scanning Velocity
X                   Examine Parameters
]                   Read Limit Switch Status
+                   Index Scan In Up Direction
-                   Index Scan In Down Direction
^                   Read Moving Status
"""
