import unittest
import importlib.util
from tempfile import TemporaryDirectory
from pathlib import Path


class TestMethod(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('measurement.method'), '缺少配方与 Run 模块')
        from measurement import method as m
        self.m = m
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.r = m.template()
        self.lib = m.Library(self.root)

    def test_pick_for_each(self):
        a = self.lib.new()
        self.assertIsNone(a['recipe'])
        a.update(sample="A", operator="Z", size="2 inch")
        with self.assertRaisesRegex(ValueError, "选择"):
            self.lib.start(a)
        self.lib.pick(a, 0)
        run = self.lib.start(a)
        self.assertNotEqual(self.lib.new()['id'], run['id'])
        self.assertIsNone(self.lib.new()['recipe'])
        self.assertEqual(len(run['plan']),18)
        with self.assertRaises(ValueError):
            self.lib.start(a)

    def test_version(self):
        d = self.lib.new()
        self.lib.pick(d, 0)
        n = self.lib.draft(self.r)
        self.assertEqual(n,1)
        self.assertEqual(self.lib.items[n]['recipe']['version'], 2)
        with self.assertRaises(ValueError):
            self.lib.pick(self.lib.new(), n)
        with self.assertRaises(ValueError):
            self.lib.publish(n)
        self.assertEqual(d['recipe']['version'],1)
        self.lib.retire(0)
        with self.assertRaises(ValueError):
            self.lib.start(dict(d,sample="A",size="2 inch",operator="林"))
        self.assertEqual(self.m.Library(self.root).items[0]['status'],'retired')

    def test_plan(self):
        rows=self.m.plan(self.r)
        self.assertEqual(sum(i['count'] for i in rows),1338)
        self.assertEqual([x['role'] for x in rows[:3]],list("ZFB"))
        self.r.update(repeats=2,angles=[15,30],order=['role','angle','band','pol'])
        p=self.m.plan(self.r)
        self.assertEqual(len(p),72)
        self.assertEqual(p[1]['pol'],'P')
        self.assertEqual(p[-1]['repeat'],2)

    def test_validation(self):
        for k,v in [('bands', [[130,220,0,'a']]),('angles',[2,2]),('avg',-1),
                    ('pols',['S','S']),('roles',['Z','F']),('name','  '),
                    ('bands',[[130,220,4,'a']]), ('delay',float('inf'))]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                self.m.plan(dict(self.r,**{k:v}))
