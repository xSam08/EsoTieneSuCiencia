import hashlib
import math
import unittest

from engine.motion import Camera, FPS, camera_at, TOTAL_FRAMES, frame_image, gear_angles, gear_outline, locate, tooth


class MotionTests(unittest.TestCase):
    def test_timeline(self):
        self.assertEqual(TOTAL_FRAMES, 12*FPS)
        self.assertEqual(locate(0), (0, 0))
        self.assertEqual(locate(4*FPS), (2, 0))
        self.assertEqual(locate(8*FPS), (4, 0))
        with self.assertRaises(ValueError):
            locate(TOTAL_FRAMES)
        with self.assertRaises(ValueError):
            locate(-1)

    def test_gear_geometry_and_ratio(self):
        self.assertEqual(len(gear_outline(12, 60, 0)), 252)
        self.assertEqual(len(gear_outline(24, 120, 0)), 504)
        a0, b0 = gear_angles(10)
        a, b = gear_angles(12)
        self.assertAlmostEqual(a-a0, 2*math.tau)
        self.assertAlmostEqual(b-b0, -math.tau)
        with self.assertRaises(ValueError):
            gear_outline(0, 60, 0)

    def test_camera(self):
        self.assertEqual(Camera().point(123, 456), (123, 456))
        self.assertEqual(Camera(270, 480, 2).point(280, 490), (290, 500))

    def test_frame_determinism_and_motion(self):
        def digest(f):
            return hashlib.sha256(frame_image(f, 270, 480).tobytes()).hexdigest()
        self.assertEqual(digest(20), digest(20))
        self.assertNotEqual(digest(20), digest(21))
        self.assertNotEqual(digest(20), digest(150))
        self.assertEqual(frame_image(TOTAL_FRAMES-1).size, (1080, 1920))
        with self.assertRaises(ValueError):
            frame_image(0, 500, 500)

    def test_camera_tracks_one_tooth(self):
        for frame in range(6*FPS, 8*FPS+1):
            t = frame/FPS
            camera = camera_at(t)
            self.assertGreater(camera.zoom, 6)
            self.assertAlmostEqual(math.dist(camera.point(*tooth(gear_angles(t)[0])),
                                             (270, 480)), 0)

    def test_full_bleed(self):
        for y in (0, 790):
            def band(f):
                return frame_image(f, 540, 960).crop((0, y, 540, y+170)).tobytes()
            self.assertNotEqual(band(0), band(45))

    def test_continuous_mesh(self):
        a0, b0 = gear_angles(0)
        for frame in range(TOTAL_FRAMES):
            a, b = gear_angles(frame/FPS)
            self.assertAlmostEqual((a-a0)+2*(b-b0), 0)

    def test_pullbacks(self):
        self.assertGreater(camera_at(2).zoom, camera_at(4).zoom)
        self.assertGreater(camera_at(8).zoom, camera_at(10).zoom)
        self.assertAlmostEqual(camera_at(10).zoom, camera_at(12).zoom)
