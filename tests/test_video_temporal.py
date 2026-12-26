import unittest
from unittest.mock import patch

import cv2
import numpy as np

from backend.video_temporal import (
    _sample_timestamps,
    inspect_video_temporal_changes,
)


class FakeCapture:
    def __init__(self, frames, fps):
        self.frames = frames
        self.fps = fps
        self.index = 0
        self.last_read_index = 0
        self.released = False

    def isOpened(self):
        return True

    def get(self, prop):
        if prop == cv2.CAP_PROP_FPS:
            return self.fps
        if prop == cv2.CAP_PROP_FRAME_COUNT:
            return len(self.frames)
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            return self.frames[0].shape[1]
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            return self.frames[0].shape[0]
        if prop == cv2.CAP_PROP_POS_MSEC:
            return self.last_read_index / self.fps * 1000
        return 0

    def set(self, prop, value):
        if prop == cv2.CAP_PROP_POS_FRAMES:
            self.index = int(value)
            return True
        return False

    def read(self):
        if 0 <= self.index < len(self.frames):
            self.last_read_index = self.index
            frame = self.frames[self.index].copy()
            self.index += 1
            return True, frame
        return False, None

    def release(self):
        self.released = True


class VideoTemporalTests(unittest.TestCase):
    def test_sample_schedule_uses_exact_requested_interval(self):
        self.assertEqual(_sample_timestamps(11.2, 5.0), [0.0, 5.0, 10.0])
        self.assertEqual(_sample_timestamps(5.0, 1.0), [0, 1, 2, 3, 4])

    def test_invalid_video_and_roi_fail_closed(self):
        self.assertFalse(inspect_video_temporal_changes(b"", {}).get("available"))
        frames = [np.zeros((80, 120, 3), dtype=np.uint8) for _ in range(20)]
        fake = FakeCapture(frames, 4.0)
        with patch("cv2.VideoCapture", return_value=fake):
            result = inspect_video_temporal_changes(
                b"video", {"x": 100, "y": 0, "width": 40, "height": 40},
                rotation="none",
            )
        self.assertFalse(result["available"])
        self.assertIn("extends beyond", result["reason"])
        self.assertTrue(fake.released)

    def test_reports_visual_activity_without_claiming_candles_or_ohlc(self):
        frames = []
        for index in range(20):
            frame = np.zeros((80, 120, 3), dtype=np.uint8)
            if index >= 8:
                frame[20:60, 30:90] = 255
            frames.append(frame)
        fake = FakeCapture(frames, 4.0)
        with patch("cv2.VideoCapture", return_value=fake):
            result = inspect_video_temporal_changes(
                b"video", {"x": 10, "y": 10, "width": 100, "height": 60},
                candle_interval_seconds=5,
                sample_interval_seconds=1,
                rotation="none",
            )
        self.assertTrue(result["available"], result["reason"])
        self.assertEqual(result["sampling"]["sample_count"], 5)
        self.assertEqual(len(result["windows"]), 1)
        self.assertGreater(result["windows"][0]["max_changed_pixel_fraction"], 0)
        self.assertFalse(result["candle_interval_confirmed"])
        self.assertFalse(result["ohlc_available"])
        self.assertFalse(result["signal_available"])
        self.assertTrue(fake.released)


    def test_samples_report_decoder_timestamps_and_camera_motion_metrics(self):
        frames = []
        for index in range(20):
            frame = np.zeros((80, 120, 3), dtype=np.uint8)
            cv2.rectangle(frame, (20 + index, 20), (70 + index, 60), (255, 255, 255), -1)
            frames.append(frame)
        fake = FakeCapture(frames, 4.0)
        with patch("cv2.VideoCapture", return_value=fake):
            result = inspect_video_temporal_changes(
                b"video", {"x": 10, "y": 10, "width": 100, "height": 60},
                candle_interval_seconds=5,
                sample_interval_seconds=1,
            )
        self.assertTrue(result["available"], result["reason"])
        self.assertEqual(result["samples"][1]["timestamp_source"], "decoder_position")
        self.assertAlmostEqual(result["samples"][1]["time_seconds"], 1.0)
        self.assertIn("camera_motion_compensated", result["samples"][1])
        self.assertIn("motion_compensated_changed_pixel_fraction", result["samples"][1])
        self.assertIn("failed_sample_count", result["sampling"])
        self.assertIn("mean_motion_compensated_changed_pixel_fraction", result["windows"][0])
        self.assertFalse(result["ohlc_available"])
        self.assertFalse(result["signal_available"])

    def test_invalid_timing_options_fail_closed(self):
        self.assertFalse(inspect_video_temporal_changes(
            b"video", {"x": 0, "y": 0, "width": 40, "height": 40},
            candle_interval_seconds=True,
        )["available"])
        self.assertFalse(inspect_video_temporal_changes(
            b"video", {"x": 0, "y": 0, "width": 40, "height": 40},
            rotation=[],
        )["available"])

    def test_rotated_roi_is_checked_against_oriented_dimensions(self):
        frames = [np.zeros((80, 120, 3), dtype=np.uint8) for _ in range(20)]
        fake = FakeCapture(frames, 4.0)
        with patch("cv2.VideoCapture", return_value=fake):
            result = inspect_video_temporal_changes(
                b"video", {"x": 10, "y": 10, "width": 60, "height": 100},
                rotation="ccw90",
            )
        self.assertTrue(result["available"], result["reason"])
        self.assertEqual(result["video"]["oriented_width"], 80)
        self.assertEqual(result["video"]["oriented_height"], 120)


if __name__ == "__main__":
    unittest.main()
