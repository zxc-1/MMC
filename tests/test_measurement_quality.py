"""Regression cases for optical quality, recipe input, and interrupted writes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from measurement.method import Library, load, plan, template
from measurement.record_recipe import read_recipe
from measurement.reporting import export_run, results
from measurement.runner import Session
from measurement.wavelength import GRID, peak


def trial(root, bands=None):
    lib = Library(root)
    idx = lib.draft(dict(template(), bands=bands or [[130, 131, 1, '滤光片 1']]))
    fields = lib.new()
    lib.pick(fields, idx, True)
    session = Session(lib, lib.start(dict(fields, sample='A', size='1', operator='QA')))
    session.begin()
    while session.state in ('confirm', 'scanning'):
        if session.state == 'confirm':
            session.confirm()
        session.tick(50)
    return session


class Quality(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_no_single_bin_reference(self):
        for a in (0, .01):
            with self.subTest(a=a), self.assertRaises(ValueError):
                peak([(x, 100 if x == 160.8 else 1+a*i) for i, x in enumerate(GRID)])

    def test_filters_cannot_bypass_split(self):
        for name in ('滤光片1', '滤片 A', '1', '滤光片 1 '):
            with self.subTest(name=name), self.assertRaises(ValueError):
                plan(dict(template(), bands=[[130, 300, 1, name]]))

    def test_filter_alias_is_normalized_and_checked(self):
        for name in ('滤光片1', '1', '滤片 1'):
            self.assertEqual(plan(dict(template(), bands=[[130, 220, 1, name]]))[0]['filter'], '滤光片 1')
        with self.assertRaises(ValueError):
            plan(dict(template(), bands=[[220, 230, 1, '滤光片1']]))

    def read(self, prefix='', mark=''):
        text = (Path(__file__).resolve().parents[1]/'documentation/demo-scan.txtc').read_text(encoding='utf-8-sig')
        path = self.root/'input.txtc'
        path.write_text(prefix+text.replace('140-160 nm', '140-160 nm '+mark), encoding='utf8')
        return read_recipe(path)['bands']

    def test_invalid_step_unit(self):
        for mark in ('步长 0.2 mm', 'step 0.2 nmXYZ', '步长 0.2.3', 'step 1e-3 nm'):
            with self.subTest(mark=mark), self.assertRaisesRegex(ValueError, '第.*行'):
                self.read(mark=mark)

    def test_global_step_and_line_override(self):
        self.assertTrue(all(b[2] == .2 for b in self.read('# 步长 0.2 nm\n')))
        self.assertEqual(self.read('# step 0.5 nm\n', '步长 0.2 nm')[0][2], .2)
        with self.assertRaisesRegex(ValueError, '第.*行'):
            self.read('# step 0.2 mm\n')
        with self.assertRaisesRegex(ValueError, '第.*行'):
            self.read('# step 0.2 nm\n# 步长 1 nm\n')

    def test_archive_recovered_after_write_failure(self):
        s = trial(self.root)
        with patch.object(s.lib, '_commit', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                s.archive()
        fresh = Library(self.root)
        self.assertEqual(fresh.items[s.run['idx']].get('tested'), s.run['id'])
        self.assertEqual(load(s.folder/'run.json')['state'], 'archived')
        self.assertEqual(fresh.items, Library(self.root).items)

    def test_near_dark_is_invalid_in_both_previews(self):
        s = trial(self.root)
        raw = s.series()
        for step, curve in zip(s.run['plan'], raw):
            if step['pol'] == 'S':
                curve[0] = (130, {'B': 1, 'Z': 1.000001, 'F': 1.01}[step['role']])
        row = results(s.run, raw)[0]
        self.assertIsNone(row[4])
        self.assertIsNone(row[6])
        self.assertIsNotNone(row[5])
        with ZipFile(export_run(s.folder, s.run, raw)) as book:
            sheet = book.read('xl/worksheets/sheet1.xml').decode()
            self.assertIn('信号不足', sheet)
            self.assertIn('ABS(', sheet)
            self.assertIn('1.000001', sheet)

    def test_boundary_shows_both_filter_results(self):
        s = trial(self.root, [[219,220,1,'滤光片 1'], [220,300,1,'滤光片 2'], [300,301,1,'滤光片 3']])
        raw = s.series()
        for step, curve in zip(s.run['plan'], raw):
            for i, (nm, value) in enumerate(curve):
                if nm in (220, 300):
                    curve[i] = (nm, {'B': 0, 'Z': 100, 'F': 40 if step['band']==1 else 55}[step['role']])
        with ZipFile(export_run(s.folder, s.run, raw)) as book:
            sheet = book.read('xl/worksheets/sheet1.xml').decode()
            for x in (220, 300):
                self.assertTrue(f'{x} nm 交界' in sheet)
            self.assertIn('15.00', sheet)
            self.assertIn('复核', sheet)

    def test_existing_run_reopens_with_old_plan_layout(self):
        from measurement.method import save
        from measurement.records import open_record
        s = trial(self.root)
        for row in s.run['plan']:
            row.pop('filter_id', None)
        path = s.folder/'run.json'
        save(path, s.run)
        self.assertEqual(open_record(s.lib, path).series(), s.series())

    def test_calibration_details_in_excel_and_manual_csv(self):
        from measurement.manual_log import ScanLog
        s = trial(self.root)
        cal = dict(id='fixture-cal-001', base_offset=2, correction=.2, completed='2026-12-16T08:00:00',
                   peaks=[161,160.8])
        s.run['calibrations'] = {cal['id']:cal}
        for a in s.run['selected']+s.run['attempts']:
            a['calibration_id'] = cal['id']
        with ZipFile(export_run(s.folder, s.run, s.series())) as book:
            sheet = book.read('xl/worksheets/sheet1.xml').decode()
            for token in ('fixture-cal-001', '160.8', '2026-12-16T08:00:00', '+0.2', '2.2'):
                self.assertTrue(token in sheet, token)
        profile = dict(axes=dict(wave=dict(steps=100, offset=2)))
        with ScanLog(self.root, profile, {}, [], calibration=cal, output=self.root) as log:
            log.accept(dict(kind='begin', axis='wave', total=1))
            log.accept(dict(kind='point', x=130, current=1, index=1))
            log.accept(dict(kind='end', axis='wave', total=1, positions={}))
        for path in (log.dest, Path(log.record['scans'][0]['autosave'])):
            body = path.read_text(encoding='utf-8-sig')
            for token in ('fixture-cal-001', '2026-12-16T08:00:00', '+0.2', '2.2'):
                self.assertIn(token, body)

    def test_stop_and_recovery_record_where_acquisition_stopped(self):
        s = trial(self.root)
        s.retest(1, 'check')
        s.confirm()
        s.tick(1)
        s.abort('fault', 'connection lost')
        event = load(s.folder/'run.json')['events'][-1]
        self.assertIn('connection lost', event['message'])
        self.assertEqual(event.get('points'), 1)
        self.assertEqual(event.get('resume_step'), 2)
        self.assertEqual(event.get('last_nm'), 130)

    def test_unknown_filter_number_and_ambiguous_alias_are_rejected(self):
        for label in ('滤光片4', '滤光片 ２', 'filter 3', '4', 'unknown'):
            with self.subTest(label=label), self.assertRaises(ValueError):
                plan(dict(template(), bands=[[130, 220, 1, label]]))

    def test_damaged_trial_does_not_block_other_recipes_or_publish_itself(self):
        s = trial(self.root)
        with patch.object(s.lib, '_commit', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                s.archive()
        (s.folder/s.run['selected'][0]['path']).write_text('broken')
        try:
            fresh = Library(self.root)
        except ValueError as exc:
            self.fail(f'one bad recovery must not block startup: {exc}')
        self.assertFalse(fresh.items[s.run['idx']].get('tested'))
        self.assertIn(s.run['id'], ' '.join(fresh.recovery_errors))

    def test_running_ui_uses_same_progress_as_core(self):
        from measurement import workflow
        s = trial(self.root)
        s.retest(0, 'repeat')
        s.confirm()
        s.tick(1)
        self.addCleanup(s.stop)
        self.assertTrue(hasattr(workflow, 'progress'))
        self.assertEqual(workflow.progress(s), (11, 12, 1))

    def test_history_index_searches_batch_and_preserves_broken_record(self):
        from measurement import records
        s = trial(self.root)
        s.run['batch'] = 'Trial-ZETA'
        s.set_state('review', 'review')
        broken = self.root/'damaged'
        broken.mkdir()
        (broken/'run.json').write_text('!')
        self.assertTrue(hasattr(records, 'history_entries'))
        entries = list(records.history_entries(self.root))
        self.assertEqual(len(entries), 2)
        self.assertTrue(any(fields[4] == "损坏" for _,fields,_ in entries))
        self.assertEqual([p for p,_,_ in records.history_entries(self.root, 'zeta')],
                         [s.folder/'run.json'])

    def test_impulse_on_a_sloping_background_is_not_a_line(self):
        values = [(x, 100 if x == 160.8 else 30-(x-160.8)**2) for x in GRID]
        with self.assertRaises(ValueError):
            peak(values)

    def test_noisy_plateau_must_not_calibrate(self):
        values = [(x, 15 if x == 160.8 else (3 if i%2 else 9)) for i,x in enumerate(GRID)]
        with self.assertRaises(ValueError):
            peak(values)
