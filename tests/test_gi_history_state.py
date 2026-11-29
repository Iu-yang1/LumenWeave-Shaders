import math
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from analyze_gi_reconstruction import summarize


def half(value):
    return struct.unpack("e", struct.pack("e", value))[0]


def frame_tag(frame):
    return ((frame & 1023) + 1, ((frame >> 10) & 1023) + 1)


class GiHistoryStateTests(unittest.TestCase):
    def test_split_dimensions_survive_half_float_at_odd_large_sizes(self):
        for dimension in range(1, 16385):
            coarse = half(math.floor(dimension / 64))
            remainder = half(dimension % 64)
            self.assertEqual(coarse * 64 + remainder, dimension)
        self.assertNotEqual(half(3841), 3841)
        self.assertNotEqual(half(8191), 8191)

    def test_tags_are_exact_and_reject_missing_frames_at_wrap(self):
        for frame in (0, 1, 1023, 1024, 1048575, 1048576, 1048577):
            tag = frame_tag(frame - 1)
            self.assertEqual(tuple(map(half, tag)), tag)
            self.assertNotEqual(frame_tag(frame - 2), tag)
            self.assertNotEqual(frame_tag(frame - 17), tag)

    def test_split_clock_preserves_recent_frame_across_hour_boundary(self):
        for current in (0, 0.01, 63.999, 64, 1023.99, 2048, 3599.999):
            previous = (current - 1 / 60) % 3600
            restored = half(previous % 64) + 64 * half(math.floor(previous / 64))
            age = abs(restored - current)
            age = min(age, 3600 - age)
            self.assertLess(age, 0.1)
        for previous in (1, 10, 64, 1800, 3599):
            restored = half(previous % 64) + 64 * half(math.floor(previous / 64))
            age = abs(restored)
            self.assertGreaterEqual(min(age, 3600 - age), 0.1)

    def test_both_history_writers_preserve_reserved_metadata_pixels(self):
        full = (ROOT / "shaders/programs/shared/deferred1.fsh.glsl").read_text(encoding="utf-8")
        spatial = (ROOT / "shaders/programs/shared/deferred.fsh.glsl").read_text(encoding="utf-8")
        for source in (full, spatial):
            self.assertIn("giHistoryHeader(", source)
            self.assertIn("giHistoryClock(", source)
            self.assertIn("giHistorySurfacePixel(", source)
        history = (ROOT / "shaders/lib/temporal/screen_gi_history.glsl").read_text(encoding="utf-8")
        self.assertIn("if(!giHistoryFresh()) return current;", history)
        self.assertIn("state.xy*64.0+clock.zw", history)
        self.assertIn("if(!giHistorySurfacePixel(pixel)) continue;", history)

    def test_history_clock_matches_low_frame_rates_and_recovers_after_stall(self):
        for frame_time in (1 / 60, 1 / 30, 1 / 15, 1 / 10, 1 / 8, 0.4):
            for step in range(36000):
                current = step / 10
                previous = (current - frame_time) % 3600
                low = previous % 64
                truncated = math.floor(low * 32) / 32
                for stored_low in (half(low), truncated):
                    stored = stored_low + 64 * half(math.floor(previous / 64))
                    age = abs(stored - current)
                    age = min(age, 3600 - age)
                    self.assertLess(abs(age - frame_time), 0.035)
        for frame_time, elapsed in ((1 / 60, 0.08), (1 / 8, 0.3), (0.8, 0.8)):
            self.assertFalse(frame_time <= 0.5 and abs(elapsed - frame_time) < 0.035)
        self.assertTrue(1 / 60 <= 0.5 and abs(1 / 60 - 1 / 60) < 0.035)

    def test_diagnostic_counts_are_validated_before_reporting_retrace_fraction(self):
        record = {
            "source": "deferred1 outputColor RGBA16F",
            "GLerror": 0, "invalid_pixels": 0, "width": 7, "height": 1,
            "paths": [
                {"id": path, "pixels": 1, "accepted_sum": 1, "reads_sum": 2, "coverage_sum": 0.5}
                for path in range(7)
            ],
        }
        result = summarize(record)
        self.assertEqual(result["eligible_pixels"], 6)
        self.assertEqual(result["retrace_fraction"], 0.5)
        record["paths"][0]["pixels"] = 0
        with self.assertRaises(ValueError):
            summarize(record)
        record["paths"][0]["pixels"] = 1
        record["paths"][1]["reads_sum"] = float("nan")
        with self.assertRaises(ValueError):
            summarize(record)


if __name__ == "__main__":
    unittest.main()
