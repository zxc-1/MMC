"""A detector-only background move must not imply a manual sample change."""
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from measurement.method import Library, template
from measurement.runner import Session
from measurement.station import Station
from drivers.station_bench import Bench
from test_instruments import SerialStub, synthetic_profile


class Background(unittest.TestCase):
    def start(self, serial=False, **settings):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        lib=Library(Path(tmp.name))
        draft=lib.new()
        recipe=dict(template(),name="QA",bands=[[130,131,1,"A"]],settle=0,delay=0)
        recipe.update(settings)
        lib.pick(draft,lib.draft(recipe),True)
        draft.update(sample="A",operator="Z",size="2 inch")
        if serial:
            profile=synthetic_profile()
            if serial != "mismatch":
                profile["positions"][0]["B"][0]=profile["positions"][0]["F"][0]
            self.commands=[]
            def factory(p,cancel):
                def port(name,**kwargs):
                    key=next(k for k,v in p["ports"].items() if v==name)
                    return SerialStub(key,self.commands)
                return Bench(p,cancel,serial_factory=port)
            station=Station(factory)
            station.connect(profile)
            self.addCleanup(station.disconnect)
            from test_wavelength import calibrate_fixture
            calibrate_fixture(station, lib.root)
            draft.update(machine=profile["machine"],mode="LIVE",source="serial",profile=profile)
        s=Session(lib,lib.start(draft))
        if serial:
            s.use_station(station)
        self.addCleanup(self.terminate,s)
        s.begin()
        return s

    def terminate(self,s):
        if s.state not in ("locked","stopped","archived","review","stopping"):
            s.stop()
        if s.worker:
            s.worker.join(3)
        if s.state=="stopping":
            s.tick(20)
        s.disconnect()

    def step(self,s):
        index=s.run["cursor"]
        deadline=time.monotonic()+4
        while s.run["cursor"]==index and s.state=="scanning" and time.monotonic()<deadline:
            s.tick(500)
            time.sleep(.002)
        self.assertIsNotNone(s.run["selected"][index])

    def test_timeout_during_final_flush_retains_interrupted_file_and_blocks_background(self):
        from measurement.watchdog import Heartbeat
        from unittest.mock import patch
        s = self.start(serial=True)
        now = [0.]
        s.heartbeat = Heartbeat(clock=lambda: now[0])
        s.confirm()
        self.step(s)
        self.assertEqual(s.state, "confirm")
        now[0] += 60  # A manual change has no acquisition deadline.
        s.heartbeat.beat()
        self.assertFalse(s.cancel.is_set())
        s.confirm()
        s.worker.join(3)
        self.assertFalse(s.worker.is_alive())

        def stall(fd):
            now[0] += 3

        with patch("measurement.runner.os.fsync", side_effect=stall):
            s.tick(500)
        s.tick(500)
        self.assertEqual(s.state, "locked")
        self.assertEqual(s.run["cursor"], 1)
        self.assertIsNone(s.run["selected"][1])
        self.assertEqual(len(s.run["attempts"]), 2)
        attempt = s.run["attempts"][-1]
        self.assertEqual(attempt["state"], "interrupted")
        self.assertTrue((s.folder / attempt["path"]).exists())
        self.assertTrue(attempt["path"].endswith(".part"))

    def test_serial_detector_only_starts_without_an_operator_event(self):
        s=self.start(serial=True)
        s.confirm()
        self.step(s)
        self.assertEqual(s.state,"confirm")
        s.confirm()
        self.step(s)
        self.assertEqual(s.row["role"],"B")
        self.assertEqual(s.state,"scanning")
        self.assertFalse(any(e["step"]==3 and e["state"]=="confirm" for e in s.run["events"]))
        self.step(s)
        self.assertEqual(s.state,"confirm")
        self.assertEqual(s.row["role"],"Z")
        self.assertEqual(s.device.pos["sample"],300)
        self.assertEqual(s.device.pos["detector"],-600)
        self.assertIn("偏振",s.prompt)
        self.assertIn("直通",s.prompt)
        self.assertIn("自动",next(e["message"] for e in s.run["events"] if e["step"]==3 and e["state"]=="scanning"))

    def test_different_sample_position_still_waits(self):
        s=self.start(serial="mismatch")
        for _ in range(2):
            s.confirm()
            self.step(s)
        self.assertEqual(s.row["role"],"B")
        self.assertEqual(s.state,"confirm")
        self.assertEqual(s.device.pos["sample"],300)
        s.confirm()
        self.step(s)
        self.assertEqual(s.before["role"],"B")
        self.assertIn("直通",s.prompt)

    def test_background_does_not_change_the_last_manual_placement(self):
        s=self.start(roles=["Z","B","F"])
        s.confirm()
        self.step(s)
        self.assertEqual(s.state,"scanning")
        self.step(s)
        self.assertEqual(s.state,"confirm")
        self.assertEqual(s.before["role"],"Z")
        self.assertIn("样品",s.prompt)

    def test_pause_before_background_never_auto_resumes(self):
        s=self.start()
        s.confirm()
        self.step(s)
        s.confirm()
        s.pause()
        self.step(s)
        self.assertEqual(s.row["role"],"B")
        self.assertEqual(s.state,"paused")
        self.assertEqual(len(s.run["attempts"]),2)
        s.resume()
        self.assertEqual(s.state,"confirm")
        self.assertIn("滤片",s.prompt)

    def test_filter_still_requires_confirmation_between_backgrounds(self):
        s=self.start(order=["angle","pol","role","band"],
                     bands=[[219,220,1,"A"],[220,221,1,"B"]])
        for i in range(5):
            if s.state=="confirm":
                s.confirm()
            self.step(s)
        self.assertEqual(s.row["role"],"B")
        self.assertEqual(s.state,"confirm")
        self.assertIn("滤片",s.prompt)
