"""Regression tests for Phase 2 serial framing, precision, and atomic I/O fixes."""
import errno
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from drivers.ki_picoammeter import parse_current
from drivers.station_bench import Bench
from measurement import method, records, reference, station_devices, uv_compare
from measurement.station import Station, station_status
from measurement.workflow import Workflow
from utilities import safe_serial
from utilities.scan_files import publish_csv
from test_instruments import SerialStub, synthetic_profile
from test_measurement_quality import trial


class Phase2SerialAndStation(TestCase):
    def test_safe_serial_default_timeout_and_baud_conflict_and_delimiter(self):
        class ReadUntilWire:
            def __init__(self, port, baudrate, timeout=None):
                self.port = port
                self.baudrate = baudrate
                self.timeout = timeout
                self.reset_calls = 0
                self.until_calls = []

            def reset_input_buffer(self):
                self.reset_calls += 1

            def write(self, data):
                return len(data)

            def read_until(self, expected=b"\n", size=None):
                self.until_calls.append(expected)
                return b" #\r\n" if expected == b"#\r\n" else b"1.0E-12A,1,0\n"

            def close(self):
                pass

        with patch.object(safe_serial, "safe_ports", {}), \
             patch("serial.Serial", ReadUntilWire):
            port = safe_serial.SafeSerial("COM55", 9600)
            self.addCleanup(port.close)
            self.assertIsNone(port._s.timeout)
            with self.assertRaisesRegex(ValueError, "9600"):
                safe_serial.SafeSerial("COM55", 19200)
            self.assertEqual(port.xfer([b" "]), b" #\r\n")
            self.assertEqual(port.query(b"READ?"), b"1.0E-12A,1,0\n")
            self.assertEqual(port._s.until_calls, [b"#\r\n", b"\n"])
            self.assertGreaterEqual(port._s.reset_calls, 2)
            port.close()
            with self.assertRaises(OSError):
                port.write(b" ")

    def test_station_status_shows_disconnected_after_clean_disconnect_and_ack(self):
        profile = synthetic_profile()
        log = []
        ports = {name: SerialStub(name, log) for name in profile["ports"]}
        station = Station(lambda p, e: Bench(p, e, serial_factory=lambda port, **kw:
                          next(ports[k] for k, v in p["ports"].items() if v == port)))
        station.connect(profile)
        station.disconnect()
        self.assertFalse(station.cancel.is_set())
        self.assertIn("已断开", station_status(station, False))

        station.locked = True
        station.cancel.set()
        station.acknowledge_stop()
        self.assertFalse(station.locked)
        self.assertFalse(station.cancel.is_set())
        self.assertIn("已断开", station_status(station, False))

    def test_parse_current_rejects_non_ascii_as_value_error(self):
        with self.assertRaises(ValueError):
            parse_current(b"\xff\xfeA,1,0\n")


class Phase2PrecisionAndParsing(TestCase):
    def test_decimal_max_move_does_not_reject_exact_boundary(self):
        profile = synthetic_profile()
        profile["axes"]["wave"]["max_move"] = 2.3
        profile["axes"]["wave"]["steps"] = 100
        # 2.3 * 100 == 230 exact in Decimal, but 229.99999999999997 in float.
        segs = list(station_devices._segments(profile["axes"]["wave"], 0, 2.3))
        self.assertEqual(segs, [(230, 230)])

    def test_reference_isclose_tolerates_tiny_zero_residual(self):
        ref = reference.Reference.dual(
            dict(x=[0.0, 1.0], y=[2.0, 2.0], axis="wave"),
            dict(x=[1e-16, 1.0], y=[1.0, 1.0], axis="wave"),
            0, 1,
        )
        scan = ref.scan()
        self.assertIsNone(scan.point(0, -1e-16, 4.0))
        det, x, val = scan.point(1, -1e-16, 2.0)
        self.assertEqual(det, 0)
        self.assertAlmostEqual(val, 1.0)

    def test_preflight_indices_slice_avoids_false_rejection_on_retest(self):
        profile = synthetic_profile()
        profile["axes"]["wave"]["max_move"] = 50
        profile["axes"]["wave"]["maximum"] = 400
        profile["initial"]["wave"] = 320
        recipe = dict(method.template(), bands=[[130, 131, 1, "A"], [300, 320, 10, "C"]],
                      angles=[15], settle=0, delay=0)
        rows = method.plan(recipe)
        bench = Bench(profile, Event(), serial_factory=lambda port, **kw: SerialStub("x", []))
        bench.confirm_reference()
        bench.open()
        self.addCleanup(bench.close)
        # Full plan fails because 320 -> 130 exceeds max_move=50.
        with self.assertRaises(ValueError):
            station_devices.validate_profile(profile, recipe, rows, bench=bench)
        # Retesting only a 300-320 nm row succeeds because |320 - 300| == 20 <= 50.
        idx = next(i for i, r in enumerate(rows) if r["start"] == 300)
        station_devices.validate_profile(profile, recipe, rows, bench=bench, indices=[idx])

    def test_uv_compare_handles_leading_blank_column_semicolon_and_fullwidth_footer(self):
        with TemporaryDirectory() as tmp:
            s = trial(Path(tmp))
            # Build a semicolon-delimited Cary file with leading empty column,
            # full-width repeated title, and numeric-looking footer metadata.
            sample = s.run["sample"]
            angle = int(s.run["recipe"]["angles"][0])
            csv_path = Path(tmp) / "uv.csv"
            lines = [
                f";{sample} S {angle}°;;{sample} P {angle}°;",
                ";Wavelength (nm);%R;Wavelength (nm);%R",
                ";130;50.0;130;50.0",
                ";131;51.0;131;51.0",
                f"{sample}　S　{angle}度",
                "Collection Time: 2026-12-17",
                "2026-12-17 10:00:00",
                ";metadata note",
            ]
            csv_path.write_text("\n".join(lines), encoding="utf-8")
            rows = uv_compare.compare_csv(s.run, s.series(), csv_path)
            self.assertTrue(rows)

    def test_publish_csv_cleans_part_on_collision_and_falls_back_when_link_unsupported(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "sample.csv"
            publish_csv(dest, "# h\n", [(1, 2)])
            with self.assertRaises(FileExistsError):
                publish_csv(dest, "# h\n", [(1, 2)], replace=False)
            self.assertEqual(list(Path(tmp).glob("*.part")), [])

            dest2 = Path(tmp) / "fallback.csv"
            with patch("os.link", side_effect=OSError(errno.EOPNOTSUPP, "no hard links")):
                publish_csv(dest2, "# h\n", [(3, 4)], replace=False)
            self.assertEqual(dest2.read_text(encoding="utf-8"), "# h\n3,4\n")
            self.assertEqual(list(Path(tmp).glob("*.part")), [])

    def test_reopen_checks_calibration_before_recover_mutates_run(self):
        with TemporaryDirectory() as tmp:
            lib = method.Library(Path(tmp))
            draft = lib.new()
            recipe = dict(method.template(), name="P2", bands=[[130, 131, 1, "A"]],
                          angles=[15], settle=0, delay=0)
            lib.pick(draft, lib.draft(recipe), True)
            profile = synthetic_profile()
            ports = {name: SerialStub(name, []) for name in profile["ports"]}
            station = Station(lambda p, e: Bench(p, e, serial_factory=lambda port, **kw:
                              next(ports[k] for k, v in p["ports"].items() if v == port)))
            station.connect(profile)
            self.addCleanup(station.disconnect)
            from test_wavelength import calibrate_fixture
            cal = calibrate_fixture(station, lib.root)
            draft.update(sample="A", operator="Z", size="1", machine=profile["machine"],
                         mode="LIVE", source="serial", profile=profile, wavelength_calibration=cal)
            run = lib.start(draft)
            run["state"] = "paused"
            run["attempts"].append(dict(id="a1", index=0, state="interrupted", path="a1.part"))
            path = lib.root / run["id"] / "run.json"
            method.save(path, run)
            before = path.read_bytes()

            station._calibration = dict(cal, correction=cal["correction"] + 0.5)
            station.bench.wave_shift = station._calibration["correction"]
            from measurement.operations import Operations
            flow = Workflow(lib, station, Operations(), simulated=False)
            with self.assertRaisesRegex(ValueError, "校准"):
                flow.reopen(path)
            self.assertEqual(path.read_bytes(), before)
