"""Exercise the same device session through manual commands and Recipe scans."""
import importlib.util
import math
import subprocess
import sys
import unittest
from pathlib import Path
from threading import Event

from measurement.method import plan, template
from drivers.station_bench import Bench
from measurement.station_devices import validate_profile
from test_instruments import SerialStub, synthetic_profile


class ManualQueue(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("measurement.manual_control"),
                             "手动操作和扫描队列缺少统一执行接口")
        from measurement import manual_control
        self.control = manual_control

    def test_parse_upstream_queue(self):
        path = Path(__file__).resolve().parents[1] / "queues" / "queue1.txt"
        items = self.control.parse_queue(path.read_text(encoding="utf-8"))
        self.assertEqual(len(items), 6)
        self.assertEqual(items[0], dict(op="MOVE", axis="wave", value=10))
        self.assertEqual(items[2], dict(op="RUN", axis="wave", start=0, stop=1, step=.1))
        self.assertEqual(items[4], dict(op="SAVENEXT", directory=r"C:\Users\Mit\Documents\MMCS_Data"))

    def test_queue_parser_has_no_driver_or_gui_imports(self):
        command = """import sys
sys.modules['PyQt5'] = sys.modules['serial'] = None
from measurement.manual_control import parse_queue
assert parse_queue('READ') == [{'op': 'READ'}]
"""
        result = subprocess.run([sys.executable, "-B", "-S", "-c", command],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_parse_rotations_read_wait_and_quoted_folder(self):
        text = ('\ufeff# 旧队列\n MOVE SRA -5\nWAIT 0.25\nREAD\nSAVENEXT "C:\\Test Folder"\n'
                'RUN DRA 4 2 .5\nRUN T2T 2 3 .5')
        self.assertEqual(self.control.parse_queue(text), [
            dict(op="MOVE", axis="sample", value=-5),
            dict(op="WAIT", seconds=.25),
            dict(op="READ"),
            dict(op="SAVENEXT", directory=r"C:\Test Folder"),
            dict(op="RUN", axis="detector", start=4, stop=2, step=.5),
            dict(op="RUN", axis="theta2theta", start=2, stop=3, step=.5),
        ])

    def test_reject_bad_syntax_with_line_number(self):
        for line in ["WAIT -1", "WAIT NaN", "MOVE MDA inf", "MOVE STA 4", "RUN SAA 1 2 3",
                     "RUN MDA 1 2", "RUN MDA 1 2 0", "READ 0", "HOME SRA", "SAVENEXT",
                     'SAVENEXT ""', 'SAVENEXT "bad path']:
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "第 3 行"):
                self.control.parse_queue("# header\nWAIT 0\n" + line)

    def test_reject_empty_queue_or_lost_save_instruction(self):
        for text in ["# empty", "SAVENEXT a\nMOVE DRA 0",
                     "SAVENEXT a\nSAVENEXT b\nRUN MDA 1 2 1"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.control.parse_queue(text)


class SimulatedQueue(unittest.TestCase):
    def setUp(self):
        from measurement import manual_control
        self.m = manual_control
        self.assertTrue(hasattr(self.m, "execute"), "缺少命令执行接口")
        self.event = Event()

    def execute(self, text, **settings):
        return self.m.execute(None, self.m.parse_queue(text), settings, self.event)

    def test_simulated_queue_carries_positions_and_saves_next_scan_only(self):
        start = dict(wave=190, sample=1, detector=15)
        events = list(self.execute("MOVE MDA 191\nSAVENEXT file here\nREAD\nWAIT 0\n"
                                   "RUN SRA .1 .3 .1\nRUN DRA 5 4 1", positions=start))
        self.assertEqual([e["kind"] for e in events],
                         ["move", "read", "wait", "begin", "point", "point", "point",
                          "end", "begin", "point", "point", "end"])
        self.assertEqual(events[0], dict(kind="move", axis="wave", value=191,
                                         positions=dict(start, wave=191)))
        self.assertEqual(events[2]["seconds"], 0)
        self.assertTrue(math.isfinite(events[1]["current"]))
        self.assertEqual([e["directory"] for e in events[3:]], ["file here"]*5 + [None]*4)
        pts = [e for e in events if e["kind"] == "point"]
        self.assertEqual([(e["index"], e["total"]) for e in pts],
                         [(1, 3), (2, 3), (3, 3), (1, 2), (2, 2)])
        self.assertEqual([e["x"] for e in pts], [.1, .2, .3, 5, 4])
        self.assertEqual(events[-1]["positions"], dict(wave=191, sample=.3, detector=4))
        self.assertEqual(start, dict(wave=190, sample=1, detector=15))

    def test_simulated_dual_angle_and_fixed_reads(self):
        events = list(self.execute("RUN T2T 8 10 1\nRUN MDA 123 123 3"))
        self.assertEqual([e.get("fixed") for e in events], [False]*5 + [True]*5)
        points = [e for e in events if e["kind"] == "point"]
        self.assertEqual([e["positions"]["sample"] for e in points[:3]], [8, 9, 10])
        self.assertEqual([e["positions"]["detector"] for e in points[:3]], [16, 18, 20])
        self.assertEqual([e["value"] for e in points[3:]], [123]*3)
        self.assertEqual([e["x"] for e in points[3:]], [0, 1, 2])
        self.assertTrue(all(math.isfinite(e["current"]) for e in points))

    def test_preflight_prevents_partial_execution(self):
        for tail in ("RUN MDA 130 131 .3", "RUN SRA 1 1 .25"):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                next(self.execute("MOVE MDA 120\n" + tail))

    def test_stop_wait_and_final_point_suppresses_remaining_events(self):
        for text, count in [("WAIT 100\nMOVE MDA 1", 1), ("RUN DRA 1 2 1", 3)]:
            self.event.clear()
            seq = self.execute(text)
            for _ in range(count):
                next(seq)
            self.event.set()
            with self.assertRaises(InterruptedError):
                next(seq)


class SharedBench(unittest.TestCase):
    def setUp(self):
        from measurement import manual_control
        self.m = manual_control
        self.assertTrue(hasattr(self.m, "validate_commands"), "缺少整组命令预检")
        self.p = synthetic_profile()
        self.event = Event()
        self.log = []
        self.serials = {n: SerialStub(n, self.log) for n in self.p["ports"]}
        self.connected = []
        self.r = dict(template(), avg=2, bands=[[130, 131, 1, "A"]])
        self.rows = plan(self.r)

    def connect(self):
        def factory(port, **options):
            self.connected.append(port)
            return self.serials[next(k for k, v in self.p["ports"].items() if v == port)]
        self.bench = Bench(self.p, self.event, serial_factory=factory)
        self.addCleanup(self.bench.close)
        self.bench.confirm_reference()
        self.bench.open()
        self.log.clear()
        return self.bench

    def execute(self, text):
        return self.m.execute(self.bench, self.m.parse_queue(text), self.r, self.event)

    def movements(self):
        return [(name, tx) for name, tx in self.log if tx.startswith((b"+", b"-"))]

    def test_offline_path_rejects_return_compensation_travel_and_duplicate_steps(self):
        self.p["axes"]["sample"]["backlash"] = 20
        for line in ["MOVE SRA -9.9", "MOVE MDA 0\nMOVE MDA 201", "RUN DRA 299 301 1",
                     "RUN T2T 150 151 1", "RUN MDA 131 131.01 .005",
                     "RUN DRA 179.995 180.005 .01"]:
            with self.subTest(line=line), self.assertRaises(ValueError):
                self.m.validate_commands(self.m.parse_queue(line), self.r, self.p)
        self.assertEqual(self.connected, [])

    def test_reject_substep_scan_even_when_rounding_crosses_one_motor_step(self):
        for line in ["RUN MDA 129.009 129.012 .003", "RUN DRA 180.009 180.012 .003",
                     "RUN T2T 1.009 1.012 .003"]:
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "步"):
                self.m.validate_commands(self.m.parse_queue(line), self.r, self.p)

    def test_reject_unusable_axis_calibration_before_open(self):
        for values in [dict(steps=1e-7), dict(maximum=1e15)]:
            self.p = synthetic_profile()
            self.p["axes"]["wave"].update(values)
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.connect()
        self.assertEqual(self.connected, [])

    def test_reject_modified_calibration_between_commands_before_io(self):
        bench = self.connect()
        queue = self.execute("WAIT 0\nMOVE SRA 1")
        next(queue)
        bench.profile["axes"]["sample"]["offset"] = 2
        with self.assertRaisesRegex(ValueError, "档案"):
            next(queue)
        self.assertEqual(self.log, [])
        self.assertFalse(bench.ready)

    def test_reject_corrupt_position_snapshot_before_any_command(self):
        bench = self.connect()
        for step in (True, None, 10**8):
            bench.pos["wave"] = step
            with self.subTest(step=step), self.assertRaisesRegex(ValueError, "位置"):
                self.m.validate_commands([dict(op="READ")], self.r, bench=bench)
        self.assertEqual(self.log, [])

    def test_direct_calls_must_not_bypass_queue_and_recipe_lock(self):
        bench = self.connect()
        for method, args in [(bench.prepare, (self.r,)), (bench.position, ({"wave": 130},)),
                            (bench.read_current, (self.r,))]:
            with self.subTest(method=method), self.assertRaisesRegex(ValueError, "任务"):
                method(*args)
        self.assertEqual(self.log, [])

    def test_cannot_close_ports_during_queue_or_resume_abandoned_scan(self):
        bench = self.connect()
        seq = self.execute("RUN MDA 130 131 1\nMOVE SRA 5")
        self.assertEqual(next(seq)["kind"], "begin")
        with self.assertRaisesRegex(ValueError, "任务"):
            bench.close()
        self.assertTrue(all(not serial.closed for serial in self.serials.values()))
        seq.close()
        self.assertFalse(bench.ready)
        self.assertFalse(bench.lock.locked())
        self.assertFalse(self.movements())

    def test_manual_and_recipe_use_current_steps_and_same_serial_connection(self):
        self.p["sign"] = -1
        bench = self.connect()
        self.assertEqual(self.m.positions(bench), self.p["initial"])
        self.assertIn("开环估算", self.m.position_summary(bench))
        move, read = list(self.execute("MOVE MDA 128\nREAD"))
        self.assertEqual(move["positions"]["wave"], 128)
        self.assertAlmostEqual(read["current"], -2.1)
        self.assertEqual(self.log.count(("meter", b"READ?")), 2)
        self.assertEqual(self.movements(), [("main", b"-100")])
        list(bench.scan(self.rows[0], self.r))
        self.assertEqual(self.movements()[-2:], [("main", b"+200"), ("main", b"+100")])
        events = list(self.execute("RUN MDA 131 130 .5"))
        self.assertEqual(self.movements()[-2:], [("main", b"-50"), ("main", b"-50")])
        self.assertEqual([e["x"] for e in events[1:-1]], [131, 130.5, 130])
        self.assertEqual(self.m.positions(bench), dict(wave=130, sample=2, detector=179))
        self.assertEqual(len(self.connected), 3)
        self.assertNotIn(("meter", b"*RST"), self.log)
        self.assertTrue(bench.ready)

    def test_preflight_uses_moved_position_without_io(self):
        self.p["axes"]["wave"]["max_move"] = 2
        bench = self.connect()
        list(self.execute("MOVE MDA 127"))
        self.log.clear()
        commands = self.m.parse_queue("MOVE MDA 130")
        self.m.validate_commands(commands, self.r, self.p)
        validate_profile(self.p, self.r, self.rows)
        with self.assertRaisesRegex(ValueError, "行程"):
            self.m.validate_commands(commands, self.r, bench=bench)
        with self.assertRaisesRegex(ValueError, "行程"):
            validate_profile(self.p, self.r, self.rows, bench=bench)
        self.assertEqual(self.log, [])

    def test_preflight_rejects_unsafe_tail_before_first_move(self):
        self.connect()
        with self.assertRaisesRegex(ValueError, "越界"):
            next(self.execute("MOVE MDA 128\nRUN T2T 150 151 1"))
        self.assertEqual(self.log, [])

    def test_preflight_rejects_bad_profile_settings_or_command(self):
        commands = self.m.parse_queue("MOVE MDA 100\nREAD")
        for values in [{}, dict(self.r, avg=True), dict(self.r, avg=0),
                       dict(self.r, instrument_avg=1), dict(self.r, delay=math.nan),
                       dict(self.r, settle=-1)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.m.validate_commands(commands, values, self.p)
        for p in [{}, dict(self.p, enabled=False), dict(self.p, valid_until="2000-01-01")]:
            with self.assertRaises(ValueError):
                self.m.validate_commands(commands, self.r, p)
        for command in [dict(op="MOVE", axis="sample", value=True), dict(op="HOME"),
                        dict(op="SAVENEXT", directory="demo"), dict(op="WAIT", seconds=-1)]:
            with self.assertRaises(ValueError):
                self.m.validate_commands([command], self.r, self.p)

    def test_theta_2theta_follows_profile_axis_order_and_no_extra_moves(self):
        self.connect()
        events = list(self.execute("RUN T2T 89 90 1"))
        self.assertEqual(self.movements(), [("rotation", b"-200"), ("rotation", b"+8900"),
                                            ("rotation", b"+200"), ("rotation", b"+100")])
        self.assertEqual(events[1]["positions"], dict(wave=129, sample=89, detector=178))
        self.assertEqual(events[-1]["positions"], dict(wave=129, sample=90, detector=180))
        self.assertEqual(self.log.count(("meter", b"READ?")), 4)

    def test_stop_motion_disarms_bench_and_position(self):
        bench = self.connect()
        self.serials["main"].hook = lambda tx: self.event.set() if tx.startswith(b"+") else None
        with self.assertRaises(InterruptedError):
            list(self.execute("MOVE MDA 130\nREAD"))
        self.assertEqual(self.log.count(("main", b"@")), 3)
        self.assertNotIn(("meter", b"READ?"), self.log)
        self.assertFalse(bench.ready)
        self.assertFalse(bench.lock.locked())
        self.assertIn("未确认", self.m.position_summary(bench))
        with self.assertRaises(ValueError):
            self.m.positions(bench)
        self.event.clear()
        with self.assertRaises(ValueError):
            list(self.execute("MOVE MDA 130"))

    def test_read_failure_never_finishes_a_scan_or_executes_next_action(self):
        bench = self.connect()
        self.serials["meter"].responses[b"READ?"] = [b"1e-12A,0,0\n", b""]
        seq = self.execute("RUN DRA 180 180 2\nMOVE SRA 1")
        self.assertEqual(next(seq)["kind"], "begin")
        with self.assertRaises(TimeoutError):
            next(seq)
        self.assertFalse(self.movements())
        self.assertFalse(bench.ready)

    def test_no_cast_to_simulation_or_separate_stop_event(self):
        bench = self.connect()
        with self.assertRaises(ValueError):
            list(self.m.execute(bench, [dict(op="READ")], self.r, Event()))
        bench.close()
        with self.assertRaises(ValueError):
            list(self.execute("READ"))
        self.assertEqual(self.log, [])

    def test_recipe_cannot_interleave_with_queue_even_when_waiting(self):
        bench = self.connect()
        seq = self.execute("WAIT 0\nREAD")
        self.assertEqual(next(seq)["kind"], "wait")
        with self.assertRaisesRegex(ValueError, "占用"):
            list(bench.scan(self.rows[0], self.r))
        self.assertTrue(bench.ready)
        self.assertEqual([e["kind"] for e in seq], ["read"])
        scan = bench.scan(self.rows[0], self.r)
        next(scan)
        with self.assertRaisesRegex(ValueError, "占用"):
            list(self.execute("MOVE DRA 1"))
        self.assertTrue(bench.ready)
        list(scan)
