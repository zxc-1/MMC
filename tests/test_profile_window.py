from unittest.mock import patch
from qt_fixture import WindowCase
from test_instruments import synthetic_profile, SerialStub


class ProfileWindow(WindowCase):
    def setUp(self):
        super().setUp()
        self.profile = synthetic_profile()
        self.profile["axes"]["wave"].update(maximum=360,max_move=360,timeout=6)
        self.ports = []
        self.log = []
        from drivers.station_bench import Bench
        def port(name, **kwargs):
            key = next(k for k,v in self.profile['ports'].items() if v==name)
            p=SerialStub(key,self.log)
            self.ports.append(p)
            return p
        self.window.station.factory=lambda p,c: Bench(p,c,serial_factory=port)
        self.addCleanup(self.window.station.disconnect)
        with patch('middleware.find_all_ports',return_value=['COM97 serial','COM98 serial','COM99 serial']):
            self.window.devman_list_devices()
            self.window.profiles.select(self.profile)
        self.assertEqual(self.ports,[])

    def connect(self):
        w=self.window
        from utilities_qt.start_confirmation import StartConfirmation
        with patch.object(StartConfirmation, 'exec', return_value=StartConfirmation.Accepted):
            w.dmw.acc_button.click()
            self.wait_for(lambda:w.main_gui_booted)
        self.assertFalse(self.errors)
        self.assertIs(w.detectors[0],w.station.bench.detector)
        self.assertEqual(len(self.ports),3)
        self.assertEqual(w.motion_controllers.main_drive_axis.get_steps_per_value(),100)
        self.assertEqual(w.detector_axis.currentIndex(),3)
        return w

    def test_port_change_cannot_fall_back_to_other_drivers(self):
        w=self.window
        w.controller_rows.ports[0].setCurrentIndex(2)
        with patch('middleware.new_motion_controller') as connect:
            w.dmw.acc_button.click()
            self.assertTrue(self.errors)
            self.assertFalse(w.connecting_devices)
            connect.assert_not_called()
        self.assertFalse(self.ports)

    def test_profile_axis_refresh_never_reenables_home(self):
        w = self.connect()
        w.main_drive_axis.setCurrentIndex(0)
        self.assertEqual(w.main_drive_axis.currentIndex(), 1)
        self.assertFalse(w.home_button.isEnabled())
        w.detector_axis.setCurrentIndex(0)
        self.assertFalse(w.detector_rotate_home_button.isEnabled())

    def test_original_move_scan_and_recipe_share_ports(self):
        from measurement.method import template
        w=self.connect()
        w.pos_set_spinbox.setValue(130)
        w.move_pos_button.click()
        self.wait_for(lambda:not w.manual_busy())
        self.assertEqual(w.station.bench.pos['wave'],13000)
        w.start_set_spinbox.setValue(130)
        w.end_set_spinbox.setValue(132)
        w.step_set_spinbox.setValue(1)
        w.begin_scan_button.click()
        self.wait_for(lambda:not w.manual_busy())
        self.assertEqual(self.errors,[])
        self.assertEqual(w.global_scan_id,1)
        self.assertEqual(len(w.table_list[0].store.records[0,0]["x"]),3)
        w.recipe_action.trigger()
        r=w.recipe
        from test_wavelength import calibrate_fixture
        calibrate_fixture(w.station,r.lib.root)
        i=r.lib.draft(dict(template(),name="QA",bands=[[130,131,1,"A"]],settle=0,delay=0))
        r.lib.items[i]['status']='published'
        r.reload()
        r.sample.setText('TEST')
        r.operator.setText('X')
        r.sizebox.setText('1')
        self.assertEqual(r.mode.currentIndex(),1)
        r.pick.setCurrentIndex(1)
        with patch('utilities_qt.recipe_ui.ask',return_value=True):
            r.launch()
            self.assertIs(r.session.device,w.station.bench)
            r.proceed()
            self.wait_for(lambda:r.session.run["cursor"]==1)
        self.assertEqual(w.currpos_nm.text(),'131.0000')
        self.assertEqual(len(self.ports),3)
        self.assertIn(('meter',b'READ?'),self.log)
        w.master_stop_button.click()
        self.assertTrue(all(p.closed for p in self.ports))
        self.assertEqual(w.currpos_nm.text(),"—")
        self.assertTrue(w.station.locked)

    def test_invalid_position_table_cannot_be_enabled_by_refresh(self):
        from measurement.method import template
        w=self.connect()
        w.recipe_action.trigger()
        r=w.recipe
        i=r.lib.draft(dict(template(),name="QA",angles=[26.0],bands=[[130,131,1,"A"]]))
        r.lib.items[i]["status"]="published"
        r.reload()
        r.sample.setText("A")
        r.operator.setText("test")
        r.sizebox.setText("1")
        r.pick.setCurrentIndex(1)
        self.assertIn("位置表",r.summary.text())
        r.ready()
        self.assertFalse(r.start.isEnabled())

    def test_original_stop_cancels_profile_queue(self):
        w=self.connect()
        w.scan_queue=['WAIT 10','MOVE MDA 140']
        w.begin_queue()
        self.assertTrue(w.manual_busy())
        w.master_stop_button.click()
        self.wait_for(lambda:not w.manual_busy())
        self.assertFalse(any(v.startswith(b'+') for k,v in self.log if k=='main'))
        self.assertTrue(w.station.locked)
        self.assertFalse(w.begin_scan_button.isEnabled())
        self.assertTrue(w.recipe.history_button.isEnabled())
        self.assertFalse(w.recipe.start.isEnabled())

    def test_unresponsive_window_disarms_verified_queue(self):
        w = self.connect()
        w.scan_queue = ["WAIT 0.2", "MOVE MDA 140"]
        w.begin_queue()
        worker = w.station_controls.jobs.thread
        worker.join(4)
        try:
            self.assertFalse(worker.is_alive())
            self.assertFalse(any(v.startswith(b"+") for k, v in self.log if k == "main"))
            self.assertTrue(w.station.locked)
            self.assertTrue(all(port.closed for port in self.ports))
        finally:
            self.wait_for(lambda: not w.manual_busy())
        self.assertIn("无响应", str(self.errors))
        self.assertFalse(w.begin_scan_button.isEnabled())

    def test_verified_move_stops_on_the_port_owner_and_keeps_driver_failure(self):
        from threading import get_ident
        w = self.connect()
        port = next(p for p in self.ports if p.name == "main")
        threads = []

        def hold(cmd):
            threads.append(get_ident())
            if cmd.startswith(b"+"):
                port.responses[b"^"] = b"^ 1\r\n#\r\n"
            if cmd == b"@":
                port.responses[b"^"] = b""

        port.hook = hold
        w.scan_queue = ["MOVE MDA 140", "MOVE MDA 141"]
        w.begin_queue()
        worker = w.station_controls.jobs.thread
        try:
            worker.join(3.5)
            self.assertFalse(worker.is_alive())
            self.assertTrue(w.station.locked)
            self.assertTrue(all(port.closed for port in self.ports))
            self.assertEqual(set(threads), {worker.ident})
            self.assertIn(("main", b"@"), self.log)
            self.assertEqual(sum(k == "main" and v.startswith(b"+") for k,v in self.log), 1)
        finally:
            w.station.cancel.set()
            self.wait_for(lambda: not w.manual_busy())
        self.assertIn("无响应", str(self.errors))
        self.assertIn("停止未确认", str(self.errors))

    def test_station_queue_preflight_never_expands_grids_in_the_ui(self):
        import measurement.manual_control as control
        from threading import get_ident
        w = self.connect()
        w.scan_queue = ["RUN MDA 130 131 1"]
        grid = control.wavelengths
        threads = []

        def expand(*args):
            threads.append(get_ident())
            return grid(*args)

        with patch.object(control, "wavelengths", side_effect=expand):
            w.begin_queue()
            self.wait_for(lambda: not w.manual_busy())
        self.assertFalse(self.errors)
        self.assertTrue(threads)
        self.assertNotIn(get_ident(), threads)
        self.assertEqual(w.global_scan_id, 1)

    def test_invalid_station_program_releases_owner_without_disarming_idle_axes(self):
        w = self.connect()
        self.log.clear()
        w.scan_queue = ["MOVE MDA 132", "RUN MDA 130 131 .3"]
        w.begin_queue()
        self.wait_for(lambda: not w.manual_busy())
        self.assertTrue(self.errors)
        self.assertFalse(self.log)
        self.assertFalse(w.station.locked)
        self.assertTrue(w.station.bench.ready)
        self.assertIsNone(w.station.owner)

    def test_serial_recipe_timeout_ignores_late_end_and_does_not_advance(self):
        from measurement.method import template
        w = self.connect()
        w.recipe_action.trigger()
        r = w.recipe
        from test_wavelength import calibrate_fixture
        calibrate_fixture(w.station,r.lib.root)
        i = r.lib.draft(dict(template(), name="QA", bands=[[130,131,1,"A"]], settle=0, delay=0))
        r.lib.items[i]["status"] = "published"
        r.reload()
        r.sample.setText("TEST")
        r.operator.setText("X")
        r.sizebox.setText("1")
        r.pick.setCurrentIndex(1)
        with patch("utilities_qt.recipe_ui.ask", return_value=True):
            r.launch()
        session = r.session
        try:
            r.proceed()
            session.worker.join(3)
            self.assertTrue(w.station.cancel.wait(3))
            self.wait_for(lambda: session.state == "locked")
            self.assertEqual(session.run["cursor"], 0)
            self.assertFalse(any(session.run["selected"]))
            self.assertEqual(session.run["attempts"][0]["state"], "interrupted")
            self.assertIn("无响应", session.run["attempts"][0]["reason"])
            self.assertTrue(w.station.locked)
        finally:
            if session.state not in ("locked", "stopped"):
                session.stop()
                if session.worker:
                    session.worker.join(3)
                session.tick(10)
            session.disconnect()

    def test_parallel_requires_fresh_profile_checks(self):
        from utilities_qt.profile_ui import ProfileDialog
        d = ProfileDialog(self.window, self.profile)
        self.assertFalse(d.parallel.isChecked())
        d.parallel.click()
        self.assertFalse(d.enabled.isChecked())
        self.assertFalse(any(c.isChecked() for c in d.checks.values()))
        for c in d.checks.values():
            c.setChecked(True)
        d.enabled.setChecked(True)
        self.assertTrue(d.values()["parallel_axes"])

    def test_park_cancel_does_not_disconnect(self):
        from PyQt5.QtGui import QCloseEvent
        from PyQt5.QtCore import QTimer
        w = self.connect()
        event = QCloseEvent()
        QTimer.singleShot(25, lambda: self.app.activeModalWidget() and self.app.activeModalWidget().reject())
        w.closeEvent(event)
        self.assertFalse(event.isAccepted())
        self.assertTrue(w.station.bench.ready)
        self.assertFalse(any(c.startswith((b"+", b"-")) for _,c in self.log))

    def test_park_outside_profile_does_not_lose_inputs(self):
        from PyQt5.QtGui import QCloseEvent
        from PyQt5.QtCore import QTimer
        self.profile["axes"]["wave"]["minimum"] = 119
        with patch('middleware.find_all_ports',return_value=['COM97 serial','COM98 serial','COM99 serial']):
            self.window.devman_list_devices()
            self.window.profiles.select(self.profile)
        w = self.connect()
        w.recipe.sample.setText("QA-14")
        event = QCloseEvent()
        QTimer.singleShot(25, lambda: self.app.activeModalWidget().park.click())
        w.closeEvent(event)
        self.assertFalse(event.isAccepted())
        self.assertTrue(w.station.bench.ready)
        self.assertEqual(w.recipe.sample.text(), "QA-14")
        self.assertTrue(self.errors)
        self.assertFalse(any(c.startswith((b"+",b"-")) for _,c in self.log))

    def test_park_then_disconnect_on_idle(self):
        from PyQt5.QtGui import QCloseEvent
        from PyQt5.QtCore import QTimer
        w = self.connect()
        event = QCloseEvent()
        QTimer.singleShot(25, lambda: self.app.activeModalWidget() and self.app.activeModalWidget().park.click())
        w.closeEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertIn(("main", b"-12900"), self.log)
        self.assertTrue(all(p.closed for p in self.ports))
        self.assertIsNone(w.station.owner)
        self.assertFalse(self.errors)

    def test_park_stop_does_not_exit(self):
        from PyQt5.QtGui import QCloseEvent
        from PyQt5.QtCore import QTimer
        w = self.connect()
        event = QCloseEvent()
        def stop():
            d = self.app.activeModalWidget()
            if d:
                d.park.click()
                QTimer.singleShot(30, d.reject)
        QTimer.singleShot(25, stop)
        w.closeEvent(event)
        self.assertFalse(event.isAccepted())
        self.assertTrue(w.station.locked)
        self.assertIsNone(w.station.owner)
        self.assertIsNone(w.station.bench)
        self.assertFalse(w.operations.busy)

    def test_master_stop_interrupts_wavelength_task_and_keeps_run_blocked(self):
        w = self.connect()
        w.workspace.show_page(3)
        page = w.workspace.extra[3]
        with patch("PyQt5.QtWidgets.QMessageBox.information") as info:
            page.calibrate_button.click()
            self.assertTrue(w.manual_busy())
            w.master_stop_button.click()
            try:
                self.assertTrue(w.station.cancel.is_set())
            finally:
                page.wave.cancel()
                self.wait_for(lambda:not w.manual_busy())
            self.assertIsNone(w.station.calibration)
            self.assertFalse(w.recipe.workflow.available(True))
            info.assert_not_called()

    def test_dmw_compare_ini_can_close_readonly_or_prefill_profile_dialog(self):
        from instruments.mcpherson import McPherson
        from utilities import config
        from utilities_qt.profile_ui import PARAMS, ProfileDialog

        w = self.window
        w.profiles.clear()
        ini_path = self.root / "station_ref.ini"
        config.save_config(
            str(ini_path),
            mes_sign=-1,
            model_index=McPherson.MONO_MODELS.index("248"),
            md_sp=4200.0,
            zero_ofst=1.75,
        )

        captured = {}
        orig_init = ProfileDialog.__init__

        def spy_init(dlg, *args, **kwargs):
            orig_init(dlg, *args, **kwargs)
            captured["dlg"] = dlg

        def fake_exec():
            dlg = captured["dlg"]
            captured["sign"] = dlg.fields["sign"].text()
            captured["steps"] = dlg.axis.item(PARAMS.index("steps"), 0).text()
            captured["offset"] = dlg.axis.item(PARAMS.index("offset"), 0).text()
            captured["enabled"] = dlg.enabled.isChecked()
            return 0

        with patch("utilities_qt.station_controls.QFileDialog.getOpenFileName", return_value=(str(ini_path), "")), \
             patch("utilities_qt.station_controls._prompt_ini_action", return_value=False):
            w.dmw._ini_btn.click()
        self.assertEqual(self.errors, [])
        self.assertIsNone(w.profiles.selected)
        self.assertEqual(captured, {})

        with patch("utilities_qt.station_controls.QFileDialog.getOpenFileName", return_value=(str(ini_path), "")), \
             patch("utilities_qt.station_controls._prompt_ini_action", return_value=True), \
             patch.object(ProfileDialog, "__init__", spy_init), \
             patch.object(ProfileDialog, "exec", side_effect=fake_exec):
            w.dmw._ini_btn.click()
        self.assertEqual(self.errors, [])
        self.assertEqual(
            {k: v for k, v in captured.items() if k != "dlg"},
            {"sign": "-1", "steps": "4200", "offset": "1.75", "enabled": False},
        )
        self.assertIsNone(w.profiles.selected)
