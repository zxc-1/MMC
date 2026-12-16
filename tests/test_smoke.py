import unittest
from pathlib import Path

class SelfTest(unittest.TestCase):
    def test_entry(self):
        import mmc
        self.assertEqual(mmc.self_test(),0)
