import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from measurement.method import Library, load


class TestRun(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('measurement.runner'), '缺少逐步采集执行器')
        from measurement.runner import Session
        self.Session=Session
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib=Library(Path(tmp.name))
        d=self.lib.new()
        self.lib.pick(d,0)
        self.run1=self.lib.start(dict(d,sample="A",operator="Z",size="2 inch"))
        self.s=Session(self.lib, self.run1)

    def advance(self):
        if self.s.state=='confirm':
            self.s.confirm()
        self.s.tick(5000)

    def finish(self):
        for i in range(60):
            if self.s.state=='review':
                return
            self.advance()
        self.fail(self.s.state)

    def test_run(self):
        s=self.s
        s.begin()
        self.assertEqual(s.state,'confirm')
        self.assertIn('滤光片 1',s.prompt)
        s.tick(9)
        self.assertEqual(s.points,[])
        s.confirm()
        s.tick(5)
        self.assertIn('已确认',s.run['events'][-1]['message'])
        self.assertEqual(len(s.points),5)
        self.finish()
        self.assertEqual(len(s.series()),18)
        self.assertEqual(sum(map(len,s.series())),1338)
        self.assertEqual(load(s.folder/'run.json')['state'],'review')
        self.assertEqual(s.series()[0][0][0],130)
        s.archive()
        self.assertEqual(s.state,'archived')

    def test_damaged(self):
        self.s.begin()
        self.finish()
        file=self.s.folder/self.s.run['selected'][0]['path']
        file.write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError,'校验'):
            self.s.series()
        with self.assertRaises(ValueError):
            self.s.archive()

    def test_publish_after_trial(self):
        r=dict(self.run1['recipe'],name="新配方")
        i=self.lib.draft(r)
        d=self.lib.new()
        self.lib.pick(d,i,True)
        self.s=self.Session(self.lib,self.lib.start(dict(d,sample="A",operator="Z",size="2 inch")))
        self.s.begin()
        self.finish()
        self.s.archive()
        self.lib.publish(i)
        self.assertTrue(self.lib.items[i]['tested'])
