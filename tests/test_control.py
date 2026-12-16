import unittest
import test_run
from measurement.method import load
from unittest.mock import patch

class Control(unittest.TestCase):
    setUp=test_run.TestRun.setUp
    advance=test_run.TestRun.advance
    finish=test_run.TestRun.finish

    def setUp(self):
        test_run.TestRun.setUp(self)
        self.assertTrue(hasattr(self.s,'stop'),"缺少中止状态")
        self.s.begin()

    def test_pause(self):
        s=self.s
        s.confirm()
        s.pause()
        s.tick(500)
        self.assertEqual(s.state,'paused')
        for i in range(5):s.tick(80)
        self.assertEqual(len(s.run['attempts']),1)
        s.resume()
        self.assertEqual(s.state,'confirm')
        s.stop()
        self.assertEqual(s.state,'stopped')
        with self.assertRaises(ValueError):s.confirm()

    def test_stop(self):
        s=self.s
        s.confirm()
        s.tick(5)
        s.stop()
        s.tick(200)
        self.assertEqual(s.state,'stopped')
        self.assertEqual(len(s.run['attempts']),1)
        self.assertIsNone(s.run['selected'][0])
        with self.assertRaises(ValueError):s.resume()
        self.assertTrue(next(s.folder.glob('*.part')).is_file())

    def test_recover(self):
        s=self.s
        s.confirm()
        s.tick(3)
        s.file.close()
        s=self.Session(self.lib,load(s.folder/'run.json'))
        s.recover()
        self.assertEqual(s.state,'fault')
        self.assertEqual(s.run['attempts'][0]['state'],'interrupted')
        s.resume()
        s.confirm()
        s.tick(200)
        self.assertEqual(s.run['cursor'],1)

    def test_disk_error(self):
        s=self.s
        s.confirm()
        with patch('measurement.runner.os.fsync',side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                s.tick(500)
        self.assertEqual(s.state,"fault")
        self.assertIsNone(s.run['selected'][0])
        s.tick(500)
        self.assertEqual(len(s.run['attempts']),1)

    def test_retest(self):
        s=self.s
        self.finish()
        a=s.run["selected"][3]
        with self.assertRaises(ValueError):s.retest(3,"")
        s.retest(3,"复核")
        s.confirm()
        s.tick(500)
        self.assertEqual(len(s.run["attempts"]),19)
        self.assertNotEqual(s.run["selected"][3]['id'],a['id'])
        s.select(a['id'],"核对原始值")
        self.assertEqual(s.run["selected"][3]['id'],a['id'])

    def test_atomic_commit_on_metadata_failure(self):
        self.s.confirm()
        from measurement.method import save
        def reject(path,record):
            if record["state"]=="saved":
                raise OSError("storage failure")
            save(path,record)
        with patch('measurement.runner.save',side_effect=reject),self.assertRaises(OSError):
            self.s.tick(1000)
        self.assertEqual(self.s.state,'fault')
        self.assertIsNone(self.s.run["selected"][0])
        self.assertEqual(self.s.run["attempts"][0]["state"],"interrupted")
        self.s.resume()
        self.assertEqual(self.s.run["cursor"],0)

    def test_reject_unlisted_selection(self):
        self.finish()
        self.s.run['selected'][0]['id']='unknown'
        with self.assertRaises(ValueError):
            self.s.series()

    def test_late_event_ignored(self):
        s=self.s
        s.confirm()
        self.addCleanup(s.stop)
        s.source='serial'
        s.inbox.put(('old-attempt','point',(130,2.3)))
        s.inbox.put((s.active['id'],'point',(130,5.6)))
        s.advance(2)
        self.assertEqual(s.points,[(130,5.6)])
