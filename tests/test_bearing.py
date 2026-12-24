import math
import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

from engine.assets import AssetFiles
from engine.bearing import pose, model_for, FRAMES, PITCH, RADIUS


class BearingTests(unittest.TestCase):
    def test_assembly(self):
        gaps = [pose(i)[4] for i in range(FRAMES)]
        self.assertEqual(gaps, sorted(gaps,reverse=True))
        self.assertEqual(gaps[89],0)
        self.assertGreater(gaps[0],2)
        with self.assertRaises(ValueError):
            pose(FRAMES)

    def test_continuity(self):
        self.assertEqual([pose(i)[0] for i in (89,90)], [0,1])
        for f in range(1,FRAMES):
            a,b = pose(f-1),pose(f)
            self.assertLess(abs(a[1]-b[1]),.02)
            self.assertAlmostEqual(b[6]*2*PITCH,b[5]*(PITCH-RADIUS))
            self.assertLessEqual(abs(b[5]-a[5]),math.pi/20)

    def test_reuse_and_validation(self):
        with tempfile.TemporaryDirectory() as root:
            manager = Mock(files=AssetFiles(root))
            manager.register.return_value = (True, {"asset":{"id":2},"version":{"id":9,"version":1}})
            manager.validate.return_value = {"valid":True}
            with patch("engine.bearing.blender",side_effect=lambda _,p:p.write_bytes(b"test")) as build:
                self.assertEqual(model_for(manager),model_for(manager))
                build.assert_called_once()
                manager.validate.return_value = {"valid":False}
                with self.assertRaises(ValueError):
                    model_for(manager)
