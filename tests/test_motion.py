import hashlib
import math
import unittest

from engine.motion import Camera, FPS, camera_at, TOTAL_FRAMES, frame_image, gear_angles, gear_outline, locate


class MotionTests(unittest.TestCase):
    def test_timeline(self):
        self.assertEqual(TOTAL_FRAMES, 12*FPS)
        self.assertEqual(locate(0), (0, 0))
        self.assertEqual(locate(4*FPS), (1, 0))
        self.assertEqual(locate(8*FPS), (2, 0))
        with self.assertRaises(ValueError):
            locate(TOTAL_FRAMES)
        with self.assertRaises(ValueError):
            locate(-1)

    def test_gear_geometry_and_ratio(self):
        self.assertEqual(len(gear_outline(12, 60, 0)), 72)
        self.assertEqual(len(gear_outline(24, 120, 0)), 144)
        a0, b0 = gear_angles(0)
        a, b = gear_angles(4)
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

    def test_camera_follows_contact_then_pans(self):
        self.assertEqual(camera_at(0), camera_at(12))
        self.assertGreaterEqual(camera_at(3).zoom, 2)
        self.assertAlmostEqual(camera_at(3).point(235, 447)[0], 270)
        self.assertGreater(camera_at(7.5).x - camera_at(5).x, 150)
        for frame in range(1, TOTAL_FRAMES):
            previous = camera_at((frame-1)/FPS).point(235, 447)
            current = camera_at(frame/FPS).point(235, 447)
            self.assertLess(math.dist(previous, current), 9)

    def test_camera_keeps_labels_fixed(self):
        def overlay(frame):
            return frame_image(frame, 540, 960).crop((0, 590, 540, 790)).tobytes()
        self.assertEqual(overlay(0), overlay(90))
        self.assertEqual(overlay(150), overlay(225))
