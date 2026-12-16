"""Automatic reconnect contract with simulated ports only."""
from time import monotonic
from unittest.mock import patch

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtTest import QTest
from utilities_qt.start_confirmation import StartConfirmation
from drivers.station_bench import Bench
from measurement.method import save, load
from qt_fixture import WindowCase
from test_instruments import SerialStub, synthetic_profile


class Startup(WindowCase):
    def setUp(self):
        super().setUp()
        self.w=self.window
        self.p=synthetic_profile()
        self.ports=[]
        self.log=[]
        def port(name, **kwargs):
            key=next(k for k,v in self.p["ports"].items() if v==name)
            stub=SerialStub(key,self.log)
            self.ports.append(stub)
            return stub
        self.w.station.factory=lambda p,c:Bench(p,c,port)
        self.addCleanup(self.w.station.disconnect)
        with patch("middleware.find_all_ports",return_value=["COM97 serial","COM98 serial","COM99 serial"]):
            self.w.devman_list_devices()
        self.path=self.root/"startup-station.json"

    def start(self, reply):
        save(self.path,self.p)
        def confirm(*args):
            self.assertEqual(len(self.ports),3)
            self.assertFalse(self.w.main_gui_booted)
            self.assertFalse(self.w.station.bench.ready)
            self.assertEqual(self.w.station.bench.pos,{})
            with self.assertRaises(ValueError):
                with self.w.station.bench.operation():
                    self.fail("unverified axes")
            return reply
        with patch.object(StartConfirmation,"exec",side_effect=confirm) as ask:
            self.w.profiles.startup()
            self.wait_for(lambda:not self.w.connecting_devices)
            self.assertEqual(ask.call_count,1)

    def test_probe_then_activate_without_motion(self):
        self.start(StartConfirmation.Accepted)
        self.assertTrue(self.w.main_gui_booted)
        self.assertTrue(self.w.station.bench.ready)
        self.assertEqual(self.w.station.bench.pos,{"sample":0,"wave":12900,"detector":0})
        self.assertEqual(len(self.ports),3)
        self.assertLessEqual({cmd for _,cmd in self.log},{b"*IDN?",b" ",b"^",b"]",b"A16",b"A24"})
        self.assertEqual(load(self.path),self.p)

    def test_decline_closes_ports_without_arming(self):
        self.start(StartConfirmation.Rejected)
        self.assertFalse(self.w.main_gui_booted)
        self.assertIsNone(self.w.station.bench)
        self.assertIsNone(self.w.station.owner)
        self.assertTrue(all(p.closed for p in self.ports))
        self.assertTrue(self.w.dmw.isVisible())
        self.assertFalse(self.w.station.marker.exists())
        self.w.profiles.forget()
        self.assertFalse(self.path.exists())

    def test_missing_invalid_and_locked_never_open(self):
        p=self.w.profiles
        p.startup()
        save(self.path,dict(self.p,valid_until="2000-01-01"))
        p.startup()
        self.assertIn("到期",p.caption.text())
        save(self.path,dict(self.p,ports=dict(self.p["ports"],meter="COM77")))
        p.startup()
        self.assertIn("COM77",p.caption.text())
        save(self.path,self.p)
        self.w.station.locked=True
        p.startup()
        self.assertIn("停机",p.caption.text())
        self.assertFalse(self.ports)
        self.assertFalse(self.w.connecting_devices)

    def test_disable_reconnect_keeps_manual_connection_on_verified_profile(self):
        self.start(StartConfirmation.Rejected)
        self.w.profiles.forget()
        self.assertEqual(self.w.profiles.selected,self.p)
        self.assertFalse(self.path.exists())
        with patch("middleware.new_motion_controller") as legacy, \
                patch.object(StartConfirmation,"exec",return_value=StartConfirmation.Accepted):
            self.w.dmw.acc_button.click()
            self.wait_for(lambda:self.w.main_gui_booted)
            legacy.assert_not_called()
        self.assertTrue(self.w.station.bench.ready)
        self.assertFalse(self.path.exists())

    def test_default_answer_never_activates_axes(self):
        save(self.path, self.p)
        seen = []
        deadline = monotonic() + 4

        def check():
            dialog = self.app.activeModalWidget()
            if dialog is None:
                return
            # A modal window can be visible one event before keyboard activation.
            # Bound the wait so a broken focus handoff fails instead of hanging exec().
            if self.app.activeWindow() is not dialog:
                if monotonic() >= deadline:
                    timer.stop()
                    dialog.close()
                return
            timer.stop()
            if not isinstance(dialog, StartConfirmation):
                dialog.close()
                return
            QTest.keyClick(dialog, Qt.Key_Return)
            seen.append((dialog.isVisible(), dialog.cancel.hasFocus(),
                         self.w.station.bench.ready, len(self.ports)))
            dialog.close()
        timer = QTimer()
        timer.timeout.connect(check)
        timer.start(1)
        try:
            self.w.profiles.startup()
            self.wait_for(lambda: not self.w.connecting_devices)
        finally:
            timer.stop()
        self.assertEqual(seen, [(True, True, False, 3)])
        self.assertIsNone(self.w.station.bench)
        self.assertTrue(all(p.closed for p in self.ports))
        self.assertFalse(self.w.main_gui_booted)
        self.assertTrue(self.w.dmw.isVisible())

    def test_profile_saved_only_after_successful_connection(self):
        self.w.profiles.select(self.p)
        self.assertFalse(self.path.exists())
        with patch.object(StartConfirmation,"exec",return_value=StartConfirmation.Accepted):
            self.w.dmw.acc_button.click()
            self.wait_for(lambda:self.w.main_gui_booted)
        self.assertEqual(load(self.path),self.p)

    def test_meter_mismatch_does_not_fall_back(self):
        save(self.path,dict(self.p,meter_serial="OTHER"))
        with patch("middleware.new_motion_controller") as legacy:
            self.w.profiles.startup()
            self.wait_for(lambda:not self.w.connecting_devices)
            self.assertFalse(self.w.main_gui_booted)
            self.assertEqual(len(self.ports),1)
            self.assertTrue(self.ports[0].closed)
            self.assertTrue(self.errors)
            legacy.assert_not_called()

    def test_status_change_during_dialog_prevents_activation(self):
        save(self.path,self.p)
        def reply(*args):
            self.ports[1].responses[b"]"] = b"] 8\r\n#\r\n"
            return StartConfirmation.Accepted
        with patch.object(StartConfirmation,"exec",side_effect=reply):
            self.w.profiles.startup()
            self.wait_for(lambda:not self.w.connecting_devices)
            self.wait_for(lambda:bool(self.errors))
        self.assertIn("限位",str(self.errors))
        self.assertIsNone(self.w.station.bench)
        self.assertTrue(self.w.station.locked)
        self.assertTrue(all(p.closed for p in self.ports))
        self.assertFalse(self.w.main_gui_booted)

    def test_activation_requires_explicit_acknowledgement(self):
        b = self.w.station.factory(self.p,self.w.station.cancel)
        self.addCleanup(b.close)
        b.probe()
        self.assertFalse(b.ready)
        self.assertFalse(b.pos)
        with self.assertRaisesRegex(ValueError,"起点"):
            b.activate()

    def test_no_automatic_reconnect_when_user_closed_device_manager(self):
        save(self.path,self.p)
        self.w.dmw.hide()
        self.w.profiles.startup()
        self.assertFalse(self.w.connecting_devices)
        self.assertFalse(self.ports)
