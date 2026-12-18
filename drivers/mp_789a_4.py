#
# @file mp_789a_4.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Driver for the McPherson Model 789A-4 Scan Controller.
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

# import serial
from __future__ import annotations
import math
import re
from drivers.status_monitor import StatusMonitor
import time
from utilities import ports_finder
from utilities import safe_serial
from threading import Lock
from utilities import log

from .stagedevice import StageDevice

class MP_789A_4(StatusMonitor, StageDevice):
    WR_DLY = 0.05
    HSM = 4
    MAX_VEL = 60000
    DEF_VEL = 60000
    MIN_VEL = 1
    HOME_TIMEOUT = 300.0
    MOVE_TIMEOUT = 300.0

    LIMIT_MOVING = 0x02
    LIMIT_HOME = 0x20
    LIMIT_UPPER = 0x40
    LIMIT_LOWER = 0x80
    LIMIT_DISCONNECTED = LIMIT_UPPER | LIMIT_LOWER

    def backend(self)->str:
        return 'MP_789A_4'

    def __init__(self, port):
        """ MP_789A_4 constructor.

        Args:
            port (_type_): The port on which to attempt a connection.

        Raises:
            RuntimeError: Raised if `port` is NoneType.
            RuntimeError: Raised if `port` is not found in the list of available ports; may already be in use.
            RuntimeError: Raised if the serial ID request response times out.
            RuntimeError: Raised if the serial ID request response is invalid. 
            RuntimeError: Raised is the SafeSerial object is NoneType.
        """

        # Default values for the class.
        self.s_name = 'MP789'
        self.l_name = 'McPherson 789A-4'
        self._homing = False
        self._moving = False
        self._poll_armed = False
        self.moving_poll_mutex = Lock()
        self._state_lock = Lock()
        self._monitor_error = None
        self._backlash_lock = False
        self.stop_queued = 0
        self._position = 0

        self._home_speed_mult = 1
        self._move_speed_mult = 1

        log.info('Attempting to connect to McPherson Model 789A-4 Scan Controller on port %s.'%(port))

        # Check if we were given a port.
        if port is None:
            log.error('Port is none type.')
            raise RuntimeError('Port is none type.')
        
        # Check if the port is available.
        ser_ports = ports_finder.find_serial_ports()
        if port not in ser_ports:
            log.error('Port not valid. Is another program using the port?')
            raise RuntimeError('Port not valid. Is another program using the port?')

        # Get a SafeSerial connection on the port and begin communication.
        self.s = safe_serial.SafeSerial(port, 9600, timeout=0.3)

        # self.s.write(b' ')
        # time.sleep(MP_789A_4.WR_DLY)
        # rx = self.s.read(128)#.decode('utf-8').rstrip()

        try:
            self._handshake(0.1)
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
            raise RuntimeError(f'MP 789A-4 status monitor stopped: {err}' if err else 'MP 789A-4 status monitor stopped')

    @staticmethod
    def parse_limit_status(raw) -> int:
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode('ascii', errors='strict')
        if not isinstance(raw, str):
            raise RuntimeError(f'Invalid limit status response: {raw!r}')
        cleaned = raw.strip().removesuffix('#').strip().removeprefix(']').strip()
        if not re.fullmatch(r'\d+', cleaned):
            raise RuntimeError(f'Invalid limit status response: {raw!r}')
        return int(cleaned)

    def movement_status_thread(self):
        # This thread runs in the background.
        # It will be the only thing which calls the internal _is_moving() function.
        # The middleware calls the external is_moving() function.
        # This way we can ensure that the device is only queried for movement status when it is safe to do so.

        while not self._shutdown.wait(0.25):
            try:
                axis_moving = self._moving and getattr(self, '_poll_armed', True)

                if axis_moving:
                    if self._backlash_lock:
                        log.debug('Backlash lock is active, polling movement status.')

                    log.debug('Checking movement status of axis.')
                    self._moving = self._is_moving()
                    log.debug(f'Axis is moving? {self._moving}.')
            except Exception as exc:
                self._monitor_error = exc
                log.error('MP 789A-4 movement_status_thread error:', exc)
                break

    def set_stage(self, stage):
        pass

    def get_stage(self):
        return None

    def home(self)->bool:
        """ Homes the 789A-4.

        Raises:
            RuntimeError: Raised if the device hits an edge limit-switch before a home switch; may not have a home switch.
            RuntimeError: Raised when the device attempts to home from a location which it is unable to home from.

        Returns:
            bool: Success (True) or failure (False).
        """
        with self._get_state_lock():
            if self._homing or self._moving or self._backlash_lock:
                raise RuntimeError('MP 789A-4 busy')
            self._homing = True
            self.stop_queued = 0

        home_circuit_enabled = False
        deadline = time.monotonic() + self.HOME_TIMEOUT
        try:
            # Halt the device before beginning the homing process.
            self.s.xfer([b'@'])
            time.sleep(MP_789A_4.WR_DLY)

            # Set the movement speed for homing.
            self._enact_speed_factor(self._home_speed_mult)

            log.info('Beginning home.')

            # Enable the 789A-4's homing circuit.
            self.s.xfer([b'A8'])
            home_circuit_enabled = True

            # Check limit switch status.
            rx_raw = self.s.xfer([b']'])
            log.debug('RECEIVED (raw):', rx_raw)
            status = self.parse_limit_status(rx_raw)
            if (status & self.LIMIT_DISCONNECTED) == self.LIMIT_DISCONNECTED:
                raise RuntimeError('Limit switch disconnected (status 192).')

            # Carries out the 789A-4 homing algorithm as described in the relevant manual.
            if (status & self.LIMIT_HOME) or (status & self.LIMIT_LOWER):
                log.info('Home switch blocked.')
                self.s.xfer([b'M+23000'])

                while True:
                    if self.stop_queued:
                        raise InterruptedError('MP 789A-4 stopped')
                    if time.monotonic() >= deadline:
                        self.s.xfer([b'@'])
                        raise TimeoutError('MP 789A-4 homing timed out')
                    status = self.parse_limit_status(self.s.xfer([b']']))
                    if (status & self.LIMIT_DISCONNECTED) == self.LIMIT_DISCONNECTED:
                        self.s.xfer([b'@'])
                        raise RuntimeError('Limit switch disconnected during homing.')
                    if status & self.LIMIT_UPPER:
                        self.s.xfer([b'@'])
                        log.error('Hit edge limit switch when homing. Does this device have a home sensor?')
                        raise RuntimeError('Hit edge limit switch when homing. Does this device have a home sensor?')
                    if (status & (self.LIMIT_HOME | self.LIMIT_UPPER | self.LIMIT_LOWER)) == 0:
                        break
                    time.sleep(MP_789A_4.WR_DLY * 7)
            elif (status & (self.LIMIT_HOME | self.LIMIT_LOWER)) == 0:
                if status & self.LIMIT_MOVING:
                    log.warn('Device is moving. Will attempt to home anyway.')
                log.info('Home switch not blocked.')
                self.s.xfer([b'M-23000'])
                time.sleep(MP_789A_4.WR_DLY)

                while True:
                    if self.stop_queued:
                        raise InterruptedError('MP 789A-4 stopped')
                    if time.monotonic() >= deadline:
                        self.s.xfer([b'@'])
                        raise TimeoutError('MP 789A-4 homing timed out')
                    status = self.parse_limit_status(self.s.xfer([b']']))
                    if (status & self.LIMIT_DISCONNECTED) == self.LIMIT_DISCONNECTED:
                        self.s.xfer([b'@'])
                        raise RuntimeError('Limit switch disconnected during homing.')
                    if status & self.LIMIT_HOME:
                        break
                    if status & self.LIMIT_LOWER:
                        self.s.xfer([b'@'])
                        log.error('Hit edge limit switches twice when homing. Does this device have a home sensor?')
                        raise RuntimeError('Hit edge limit switches twice when homing. Does this device have a home sensor?')
                    time.sleep(MP_789A_4.WR_DLY * 7)
            else:
                log.error('Unknown position to home from.', status)
                raise RuntimeError('Unknown position to home from (%s).' % (status,))

            # Soft stop when homing flag is located.
            self.s.xfer([b'@'])
            time.sleep(2)
            if self.stop_queued:
                raise InterruptedError('MP 789A-4 stopped')
            # Back into home switch 2 motor revolutions.
            self.s.xfer([b'-72000'])
            time.sleep(2)
            if self.stop_queued:
                raise InterruptedError('MP 789A-4 stopped')
            # Enable 'high accuracy' circuit.
            self.s.xfer([b'A24'])
            # Find edge of home flag at 1000 steps/sec.
            self.s.xfer([b'F1000,0'])

            while True:
                if self.stop_queued:
                    raise InterruptedError('MP 789A-4 stopped')
                if time.monotonic() >= deadline:
                    self.s.xfer([b'@'])
                    raise TimeoutError('MP 789A-4 homing timed out')
                status = self.parse_limit_status(self.s.xfer([b']']))
                if (status & self.LIMIT_DISCONNECTED) == self.LIMIT_DISCONNECTED:
                    self.s.xfer([b'@'])
                    raise RuntimeError('Limit switch disconnected during fine homing.')
                if (status & self.LIMIT_MOVING) == 0:
                    break
                time.sleep(2)

            # Disable home circuit.
            self.s.xfer([b'A0'])
            home_circuit_enabled = False
            time.sleep(MP_789A_4.WR_DLY)

            self._moving = True  # assume moving until we confirm not
            self.s.xfer([b'@'])
            time.sleep(MP_789A_4.WR_DLY * 10)
            stop_waits = 0
            settle_deadline = time.monotonic() + 30.0

            while self._moving:
                self._check_monitor_alive()
                if self.stop_queued:
                    raise InterruptedError('MP 789A-4 stopped')
                if time.monotonic() >= settle_deadline:
                    self.s.xfer([b'@'])
                    raise TimeoutError('MP 789A-4 failed to stop after homing')
                if stop_waits > 3:
                    stop_waits = 0
                    log.warn('Re-commanding that device ceases movement.')
                    self.s.xfer([b'@'])
                stop_waits += 1
                log.warn('Waiting for device to cease movement.')
                time.sleep(MP_789A_4.WR_DLY * 10)

            self._position = 0
            return True
        finally:
            if home_circuit_enabled:
                try:
                    self.s.xfer([b'A0'])
                except Exception:
                    pass
            try:
                self._enact_speed_factor(self._move_speed_mult)
            except Exception:
                pass
            self._moving = False
            self._homing = False

    def get_position(self):
        """ Returns the current position of the 789A-4.

        Returns:
            _type_: The position.
        """

        log.debug('func: get_position')
        return self._position
    
    def stop(self):
        """ Triple-redundant serial stop command.
        """

        self.stop_queued = 1

        self.s.xfer([b'@'])
        # self.s.write(b'@')
        log.info('Stopping.')
        time.sleep(MP_789A_4.WR_DLY)

        self.s.xfer([b'@'])
        # self.s.write(b'@')
        log.info('Stopping.')
        time.sleep(MP_789A_4.WR_DLY)

        self.s.xfer([b'@'])
        # self.s.write(b'@')
        log.info('Stopping.')
        time.sleep(MP_789A_4.WR_DLY)

        self._moving = False
        self._homing = False

    def is_moving(self):
        """_summary_

        Returns:
            _type_: Is moving (True) or is not moving (False).
        """

        log.debug('func: is_moving')

        if self._backlash_lock:
            log.info('is_moving is returning true because the Backlash lock is active.')
            return True
        elif self._homing:
            return True
        else:
            return self._moving

        # # If the `_backlash_lock` flag is set then the 789A-4 is already performing a move command.
        # # If the `_backlash_lock` flag is set then the 789A-4 is already performing a move command.
        # # if self._backlash_lock:
        # #     log.warn('BACKLASH LOCK is set. Device is moving.')
        # #     return True

        # # Acquire the mutex and begin inquiring as to the moving status (double-redundant).
        # self.moving_poll_mutex.acquire()
        # log.debug('ACQUIRED MOVING POLL MUTEX')
        # status = self.s.xfer([b'^']).decode('utf-8').rstrip()
        # # self.s.write(b'^')
        # # time.sleep(MP_789A_4.WR_DLY)
        # # status = self.s.read(128).decode('utf-8').rstrip()
        # time.sleep(MP_789A_4.WR_DLY)
        # status2 = self.s.xfer([b'^']).decode('utf-8').rstrip()
        # # self.s.write(b'^')
        # # time.sleep(MP_789A_4.WR_DLY)
        # # status2 = self.s.read(128).decode('utf-8').rstrip()
        # time.sleep(MP_789A_4.WR_DLY)
        # self.moving_poll_mutex.release()

        # # Check the returned status to determine movement status.
        # if ('0' in status and '0' in status2) and ('+' not in status and '+' not in status2 and '-' not in status and '-' not in status2):
        #     log.info('MOVING STATUS >>>%s<<< >>>%s<<<; INDICATES STOPPED.'%(status, status2))
        #     self._moving = False
        #     return False
        # else:
        #     log.info('MOVING STATUS: >>>%s<<<; INDICATES MOVING.'%(status))
        #     self._moving = True
        #     return True

    # Internal-calling only.
    def _is_moving(self):
        self.moving_poll_mutex.acquire()
        try:
            log.debug('ACQUIRED MOVING POLL MUTEX')
            raw = self.s.xfer([b'^'])
            if not raw:
                raise TimeoutError('MP 789A-4 movement status query timed out')
            status = raw.decode('ascii', errors='replace').rstrip() if isinstance(raw, (bytes, bytearray)) else str(raw).rstrip()
            log.debug('789 _status:', status)
            time.sleep(MP_789A_4.WR_DLY)

            moving = not self.status_idle(status)
        finally:
            self.moving_poll_mutex.release()

        self._moving = moving
        return moving

    def is_homing(self):
        """ Return homing status.

        Returns:
            _type_: Homing (True) or not homing (False).
        """

        log.debug('func: is_homing')
        return self._homing

    # Moves to a position, in steps, based on the software's understanding of where it last was.
    @staticmethod
    def status_idle(raw):
        if isinstance(raw,bytes):
            raw = raw.decode("ascii")
        return raw.strip().removesuffix('#').strip().removeprefix('^').strip() == '0'

    @staticmethod
    def relative_command(steps):
        if type(steps) is not int or not 0 < abs(steps) < 2**31:
            raise ValueError("Invalid motor steps")
        return b'%+d' % steps

    @staticmethod
    def move_checked(link, key, delta, settings):
        if not link._idle(key):
            raise RuntimeError(f"{key} busy")
        link._clear(key)
        link._command(key, b"V%d" % settings["velocity"])
        deadline = time.monotonic() + settings["timeout"]
        try:
            link._command(key, MP_789A_4.relative_command(delta))
            settled = 0
            while settled < 2:
                link._wait(.05)
                settled = settled + 1 if link._idle(key) else 0
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"{key} movement timed out")
            link._clear(key)
        except Exception:
            link._halt(key)
            raise

    def move_to(self, position: int, backlash: int):
        """ Moves to a position based on the software's understanding of where the 789A-4 last was.
            Position information is not tracked by the 789A-4.

        Args:
            position (int): The position in steps.
            backlash (int): The amount of backlash correction to perform in steps.
        """
        with self._get_state_lock():
            if self._homing or self._moving or self._backlash_lock:
                raise RuntimeError('MP 789A-4 busy')
            self._moving = True
            self._poll_armed = False
            self.stop_queued = 0

        try:
            # Set the movement speed for moving.
            self._enact_speed_factor(self._move_speed_mult)

            log.debug('func: move_to')
            steps = position - self._position

            if (steps < 0) and (backlash > 0):
                self._backlash_lock = True
                try:
                    if self.stop_queued == 0:
                        log.debug('MOVE-DEBUG: Performing overshot manuever.')
                        self.move_relative(steps - backlash, backlash_bypass=True)

                    if self.stop_queued == 0:
                        log.debug('MOVE-DEBUG: Performing backlash correction.')
                        self.move_relative(backlash, backlash_bypass=True)
                except Exception as e:
                    log.error('Error during backlash correction:', e)
                    raise
                finally:
                    self._backlash_lock = False
            else:
                log.debug('MOVE-DEBUG: Performing simple no-backlash move.')
                self.move_relative(steps)
        finally:
            self.stop_queued = 0
            self._backlash_lock = False
            self._poll_armed = False
            self._moving = False

        # # Backlash correction only necessary if (1) requested and (2) moving in the negative direction.
        # log.warn('BACKLASH: %d'%(backlash))
        # log.warn('BACKLASH: %d'%(backlash))
        # log.warn('BACKLASH: %d'%(backlash))
        # if (steps < 0) and (backlash > 0):
        #     # Acquire `_backlash_lock` (should probably be a mutex lock, not a flag). Prevents movement before backlash.
        #     self._backlash_lock = True
            
        #     # Check if we have a queued stop command prior to moving.
        #     if self.stop_queued == 0:
        #         self.move_relative(steps - backlash)
            
        #     # Check if we have a queued stop command prior to performing backlash correction.
        #     if self.stop_queued == 0:
        #         self.move_relative(backlash)
            
        #     # Release lock.
        #     self._backlash_lock = False
        # else:
        #     # Simple move.
        #     self.move_relative(steps)

        # # Clear all queued stops since move/stop has been processed.
        # self.stop_queued = 0

    def move_relative(self, steps: int, backlash_bypass=False):
        """ Private function for use by `move_to()`. Moves a relative number of steps.

        Args:
            steps (int): Number of steps to move.
        """

        log.debug('func: move_relative')
        log.info('Being told to move %d steps.'%(steps))

        if steps == 0:
            self._poll_armed = False
            self._moving = False
            return

        cmd = self.relative_command(steps)
        self._poll_armed = False

        # Set the movement speed for moving.
        self._enact_speed_factor(self._move_speed_mult)

        # Query limit switch status via strict bitmask parsing.
        rx_raw = self.s.xfer([b']'])
        status = self.parse_limit_status(rx_raw)
        if (status & self.LIMIT_DISCONNECTED) == self.LIMIT_DISCONNECTED:
            self._moving = False
            raise RuntimeError('Limit switch disconnected (status 192).')

        if steps > 0:
            if status & self.LIMIT_UPPER:
                self._moving = False
                log.warn('Upper limit switch hit. Cannot move further in this direction.')
                raise RuntimeError('Upper limit switch hit. Cannot move further in this direction.')
        else:
            if status & self.LIMIT_LOWER:
                self._moving = False
                log.warn('Lower limit switch hit. Cannot move further in this direction.')
                raise RuntimeError('Lower limit switch hit. Cannot move further in this direction.')

        log.info('Moving...')
        log.debug([cmd])
        self._moving = True
        self._poll_armed = True
        try:
            ack = self.s.xfer([cmd])
            if not ack:
                raise TimeoutError('MP 789A-4 move command timed out')
            time.sleep(MP_789A_4.WR_DLY)

            deadline = time.monotonic() + self.MOVE_TIMEOUT
            while self._moving if backlash_bypass else self.is_moving():
                self._check_monitor_alive()
                if self.stop_queued:
                    break
                if time.monotonic() >= deadline:
                    try:
                        self.s.xfer([b'@'])
                    except Exception:
                        pass
                    raise TimeoutError('MP 789A-4 movement timed out')
                log.debug('BLOCKING until movement is completed.')
                time.sleep(0.05)

            log.debug('FINISHED BLOCKING because moving is', self._moving)
            time.sleep(MP_789A_4.WR_DLY)

            if self.stop_queued:
                raise InterruptedError('MP 789A-4 stopped')

            post_status = self.parse_limit_status(self.s.xfer([b']']))
            if (post_status & self.LIMIT_DISCONNECTED) == self.LIMIT_DISCONNECTED:
                raise RuntimeError('Limit switch disconnected during move.')
            if steps > 0 and (post_status & self.LIMIT_UPPER):
                raise RuntimeError('Upper limit switch hit during move.')
            if steps < 0 and (post_status & self.LIMIT_LOWER):
                raise RuntimeError('Lower limit switch hit during move.')

            self._position += steps
        finally:
            self._poll_armed = False
            self._moving = False

    def set_home_speed_mult(self, speed):
        log.info(f'Setting home speed multiplier to {speed}.')
        self._home_speed_mult = speed

    def set_move_speed_mult(self, speed):
        log.info(f'Setting move speed multiplier to {speed}.')
        self._move_speed_mult = speed

        self._enact_speed_factor(self._move_speed_mult)

    def _enact_speed_factor(self, speed_factor):
        if not math.isfinite(speed_factor):
            raise ValueError(f'Invalid speed factor: {speed_factor}')
        vel_int = int(speed_factor * MP_789A_4.MAX_VEL)

        log.debug('_enact_speed_factor: (pre)', vel_int)

        if vel_int > MP_789A_4.MAX_VEL:
            vel_int = MP_789A_4.MAX_VEL
        elif vel_int < MP_789A_4.MIN_VEL:
            vel_int = MP_789A_4.MIN_VEL

        msg = f'V{str(vel_int)}'
        self.s.xfer([msg.encode('utf-8')])

        log.debug('_enact_speed_factor: (post)', vel_int)

    def _reset_speed_factor(self):
        msg = f'V{str(MP_789A_4.DEF_VEL)}'
        rx = self.s.xfer([msg.encode('utf-8')]).decode('utf-8')

    def short_name(self):
        """ Returns the short name of the device.

        Returns:
            str: The short name.
        """

        log.debug('func: short_name')
        return self.s_name

    def long_name(self):
        """ Returns the full name of the device.

        Returns:
            str: The full name.
        """

        log.debug('func: long_name')
        return self.l_name
    
    def open(self):
        pass

class MP_789A_4_DUMMY(StageDevice):
    def backend(self)->str:
        return 'MP_789A_4'
    
    def __init__(self, port):
        self.s_name = 'MP789_DUMMY'
        self.l_name = 'McPherson 789A-4 (DUMMY)'

        log.info('Attempting to connect to McPherson Model 789A-4 Scan Controller on port %s.'%(port))

        if port is not None:     
            log.info('McPherson model 789A-4 (DUMMY) Scan Controller generated.')
        
        self._home_speed_mult = 1
        self._move_speed_mult = 1

        self._position = 0
        self._moving = False
        self._homing = False
        self.home()
        time.sleep(MP_789A_4.WR_DLY * 5)

    def home(self)->bool:
        self._homing = True
        log.debug('func: home')
        log.info('Beginning home.')
        log.info('Finished homing.')
        success = True

        if success:
            self._position = 0

        self._homing = False
        return success

    def get_position(self):
        log.debug('func: get_position')
        return self._position
    
    # Triple-redundant serial stop command.
    def stop(self):
        # self.s.write(b'@\r')
        log.info('Stopping.')
        time.sleep(MP_789A_4.WR_DLY)

        # self.s.write(b'@\r')
        log.info('Stopping.')
        time.sleep(MP_789A_4.WR_DLY)

        # self.s.write(b'@\r')
        log.info('Stopping.')
        time.sleep(MP_789A_4.WR_DLY)

    def is_moving(self):
        log.debug('func: is_moving')
        return self._moving
    
    def is_homing(self):
        log.debug('func: is_homing')
        return self._homing

    # Moves to a position, in steps, based on the software's understanding of where it last was.
    def move_to(self, position: int, backlash: int):
        log.debug('func: move_to')
        steps = position - self._position

        # Stops the moving updater from starting more than once. <-- Huh?

        if (steps < 0) and (backlash > 0):
            self.move_relative(steps - backlash)
            self.move_relative(backlash)
        else:
            self.move_relative(steps)

    def move_relative(self, steps: int):
        log.debug('func: move_relative')
        log.debug(b'+%d\r', steps)
        self._position += steps

        i=0
        # moving = True
        while i<15:
            log.debug('BLOCKING')
            time.sleep(MP_789A_4.WR_DLY)
            if not self.is_moving():
                log.info('Found to be NOT MOVING.',i)
                i+=1
            else:
                log.info('Found to be MOVING',i)
                i=0
        log.debug('FINISHED BLOCKING because moving is', i)
        time.sleep(MP_789A_4.WR_DLY)

    def set_home_speed_mult(self, speed):
        log.info(f'Setting home speed multiplier to {speed}.')
        self._home_speed_mult = speed

    def set_move_speed_mult(self, speed):
        log.info(f'Setting move speed multiplier to {speed}.')
        self._move_speed_mult = speed

    def short_name(self):
        log.debug('func: short_name')
        return self.s_name

    def long_name(self):
        log.debug('func: long_name')
        return self.l_name

    def open(self):
        pass

    def close(self):
        pass

    def set_stage(self, stage):
        pass

    def get_stage(self):
        return None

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
