import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from analyze_temporal_sequence import REGIONS, load_sequence


class TemporalSequenceTests(unittest.TestCase):
    def write_motion(self, directory, moving):
        sequence = directory / "sequence-temporal-motion"
        sequence.mkdir()
        with (sequence / "frames.csv").open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(("frame", "elapsed_ns", "x", "y", "z", "yaw", "pitch"))
            for index in range(120):
                progress = min(index / 30, 1) if moving else 0
                writer.writerow((index, index * 50_000_000, 3.2 * progress, 0, 1.6 * progress, 20 * progress, 0))
                Image.new("RGB", (4, 4), (10, 10, 10)).save(sequence / f"{index:03}.png")

    def test_continuous_motion_requires_a_trajectory(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self.write_motion(directory, moving=False)
            with self.assertRaisesRegex(ValueError, "Incomplete continuous motion"):
                load_sequence(directory, "motion")

    def test_motion_endpoint_and_capture_cadence(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self.write_motion(directory, moving=True)
            with patch.dict(REGIONS, {"motion": (0, 0, 4, 4)}), patch("analyze_temporal_sequence.FRAME_SIZE", (4, 4)):
                report, anchor, deviation = load_sequence(directory, "motion")
            self.assertEqual(report["first_matched_frame"], 30)
            self.assertEqual(report["distinct_player_poses"], 31)
            self.assertEqual(report["capture_interval_median_ms"], 50)
            self.assertEqual(float(anchor.mean()), 10)
            self.assertEqual(float(deviation.max()), 0)

    def test_settling_is_measured_only_after_camera_arrives(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            sequence = directory / "sequence-temporal-thin"
            sequence.mkdir()
            with (sequence / "frames.csv").open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(("frame", "elapsed_ns", "x", "y", "z", "yaw", "pitch"))
                for index in range(60):
                    writer.writerow((index, index * 16_000_000, int(index >= 5), 0, 0, 0, 0))
                    color = 20 if 5 <= index < 9 else 10
                    Image.new("RGB", (4, 4), (color, color, color)).save(sequence / f"{index:03}.png")
            with patch.dict(REGIONS, {"thin": (0, 0, 4, 4)}), patch("analyze_temporal_sequence.FRAME_SIZE", (4, 4)):
                report, anchor, deviation = load_sequence(directory, "thin")
            self.assertEqual(report["first_matched_frame"], 5)
            self.assertEqual(report["settled_after_frames"], 4)
            self.assertEqual(report["settled_after_ms"], 64)
            self.assertEqual(float(anchor.mean()), 10)
            (sequence / "059.png").unlink()
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                load_sequence(directory, "thin")

    def test_render_camera_arrival_overrides_player_arrival(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self.write_motion(directory, moving=True)
            path = directory / "sequence-temporal-motion/frames.csv"
            with path.open(encoding="utf-8", newline="") as source:
                rows = list(csv.reader(source))
            rows[0] += [f"camera_{field}" for field in ("x", "y", "z", "yaw", "pitch")]
            for index, row in enumerate(rows[1:]):
                progress = min(index / 40, 1)
                row += [3.2 * progress, 1.62, 1.6 * progress, 20 * progress, 0]
            with path.open("w", encoding="utf-8", newline="") as output:
                csv.writer(output).writerows(rows)
            with patch.dict(REGIONS, {"motion": (0, 0, 4, 4)}), patch("analyze_temporal_sequence.FRAME_SIZE", (4, 4)):
                report, _, _ = load_sequence(directory, "motion")
            self.assertEqual(report["first_matched_frame"], 40)
            self.assertEqual(report["camera_source"], "render_camera")


if __name__ == "__main__":
    unittest.main()
