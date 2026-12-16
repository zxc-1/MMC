"""Use the same command language and execution boundaries on both sets of devices."""
from tempfile import TemporaryDirectory
from threading import Event, TIMEOUT_MAX
from unittest import TestCase

from measurement import acquisition, manual_control
from offline_axis import Axis


class UnifiedCommands(TestCase):
    def test_both_paths_reject_bad_tail_before_first_motion(self):
        for tail in ('SAVENEXT "missing quote\nRUN MDA 1 2 1',
                     "WAIT " + str(TIMEOUT_MAX + 10), "RUN MDA 0 1 .3"):
            with self.subTest(tail=tail):
                axis = Axis()
                job = acquisition.Acquisition(acquisition.Equipment(axis, None, None, None, (Axis(),)),
                                              acquisition.Settings(0, hold=0), acquisition.Events())
                with TemporaryDirectory() as root:
                    text = "MOVE MDA 3\n" + tail.replace("missing quote", root + "/missing")
                    with self.assertRaises(ValueError):
                        job.queue(text.splitlines())
                    self.assertFalse(axis.moves)
                    with self.assertRaises(ValueError):
                        list(manual_control.execute(None, manual_control.parse_queue(text), {}, Event()))

    def test_bom_and_mixed_case_have_same_meaning(self):
        text = "\ufeff# job\nmove mda 0\nWait 0\nrun MdA 4 5 1"
        points = []
        axis = Axis()
        job = acquisition.Acquisition(acquisition.Equipment(axis, None, None, None, (Axis(),)),
                                      acquisition.Settings(0, hold=0),
                                      acquisition.Events(point=lambda *args: points.append(args[-2])))
        events = list(manual_control.execute(None, manual_control.parse_queue(text), {}, Event()))
        try:
            job.queue(text.splitlines())
        except ValueError as error:
            self.fail(str(error))
        self.assertEqual(points, [ev["x"] for ev in events if ev["kind"] == "point"])
        self.assertEqual(axis.moves[0], 0.)

    def test_empty_program_is_never_successful(self):
        for parse, arg in ((acquisition.parse_queue, ["# none"]), (manual_control.parse_queue, "# none")):
            with self.subTest(parse=parse), self.assertRaises(ValueError):
                parse(arg)

    def test_recipe_protocol_and_manual_scan_use_one_point_scheduler(self):
        from drivers.station_bench import Bench
        from measurement.method import plan, template
        from test_instruments import SerialStub, synthetic_profile
        from unittest.mock import patch
        from measurement import engine
        profile, cancel = synthetic_profile(), Event()
        def serial(name, **options):
            return SerialStub(name, [])
        bench = Bench(profile, cancel, serial_factory=serial)
        self.addCleanup(bench.close)
        bench.confirm_reference()
        bench.open()
        recipe = dict(template(), bands=[[130,131,1,"A"]], settle=0, delay=0)
        with patch.object(engine, "scan_points", wraps=engine.scan_points) as scheduler:
            list(bench.scan(plan(recipe)[0], recipe))
            list(manual_control.execute(bench, manual_control.parse_queue("RUN MDA 131 130 1"),
                                        recipe, cancel))
            axis = Axis()
            job = acquisition.Acquisition(acquisition.Equipment(axis, None, None, None, (Axis(),)),
                                          acquisition.Settings(0, hold=0), acquisition.Events())
            job.queue(["RUN MDA 1 2 1"])
            self.assertEqual(scheduler.call_count, 3)

    def test_recipe_and_simulation_share_program_preflight_and_cancellation(self):
        from measurement.engine import ScanEngine
        from measurement.method import plan, template
        from test_instruments import SerialStub, synthetic_profile
        from drivers.station_bench import Bench
        from measurement import runner
        from unittest.mock import patch
        cancel = Event()
        log = []
        bench = Bench(synthetic_profile(), cancel, serial_factory=lambda name, **opts: SerialStub(name, log))
        self.addCleanup(bench.close)
        bench.confirm_reference()
        bench.open()
        log.clear()
        recipe = dict(template(), bands=[[130, 131, 1, "A"]], settle=0, delay=0)
        row = plan(recipe)[0]
        with patch.object(ScanEngine, "execute", side_effect=InterruptedError("stopped before program")):
            with self.assertRaisesRegex(InterruptedError, "stopped before program"):
                list(bench.scan(row, recipe))
            self.assertFalse(log)
            with self.assertRaisesRegex(InterruptedError, "stopped before program"):
                list(runner.simulate_scan(row, cancel))

    def test_repetitions_keep_one_job_and_do_not_need_gui_callbacks(self):
        axis, committed = Axis(), []
        job = acquisition.Acquisition(acquisition.Equipment(axis, None, None, None, (Axis(),)),
                                      acquisition.Settings(27, hold=0),
                                      acquisition.Events(commit=lambda *event: committed.append(event[1])))
        self.assertTrue(hasattr(job, "series"), "重复扫描由 Qt 定时器发起")
        job.series(acquisition.ScanAxis.MAIN, None, (3, 4, 1), repeats=2)
        self.assertEqual(committed, [27, 28, 29])
        self.assertEqual(axis.moves.count(4), 3)

    def test_stop_during_exposure_does_not_start_another_or_leave_success_true(self):
        job = acquisition.Acquisition(acquisition.Equipment(Axis(), None, None, None, (Axis(),)),
                                      acquisition.Settings(0, hold=0),
                                      acquisition.Events(commit=lambda *args: job.cancel()))
        with self.assertRaises(acquisition.Cancelled):
            job.series(acquisition.ScanAxis.MAIN, None, (1, 2, 1), repeats=4)
        self.assertEqual(job.number, 1)
        self.assertFalse(job.success)

    def test_external_port_runs_without_a_window_and_preflights_the_entire_program(self):
        from measurement import acquisition as core
        self.assertTrue(hasattr(core, "ScanEngine"), "缺少可注入设备的公共执行引擎")
        from measurement.commands import compile_queue
        from contextlib import nullcontext
        log = []

        class Port:
            def operation(self):
                return nullcontext()

            def preflight(self, commands, check):
                log.append(("validated", len(commands)))

            def begin(self, command, total):
                log.append(("start", total, command.directory))

            def move(self, command, value):
                log.append(("position", value))

            def sample(self, command, index, value):
                return (index, value)

            def commit(self, command):
                log.append(("saved", command.axis))

        port = Port()
        cancel = Event()
        program = compile_queue(["MOVE MDA 4", "SAVENEXT a", "RUN MDA 2 1 1"])
        engine = core.ScanEngine(port, cancel)
        events = list(engine.execute(program))
        self.assertEqual(log, [("validated", 2), ("position", 4.), ("start", 2, "a"),
                               ("position", 2.), ("position", 1.), ("saved", "wave")])
        self.assertEqual(events, [(1, 2.), (2, 1.)])
        log.clear()
        iterator = engine.execute(program)
        self.assertEqual(next(iterator), (1, 2.))
        cancel.set()
        with self.assertRaises(InterruptedError):
            next(iterator)
        self.assertNotIn(("saved", "wave"), log)
