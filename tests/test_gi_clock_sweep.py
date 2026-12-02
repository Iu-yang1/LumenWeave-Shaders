import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from verify_gi_clock_sweep import validate_sweep


class GiClockSweepTests(unittest.TestCase):
    def create_records(self, directory):
        for fps in (8, 10, 15, 30, 60):
            rows = [{"frameTime": 1 / fps, "fresh": True, "half": False, "GLerror": 0}] * 16
            (directory / f"gi-clock-fps-{fps}.jsonl").write_text(
                "\n".join(map(json.dumps, rows)), encoding="utf-8"
            )
        rows = [{"frameTime": 1 / 60, "fresh": True, "half": False, "GLerror": 0} for index in range(20)]
        rows[2].update(frameTime=0.8, fresh=False)
        (directory / "gi-clock-stall.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    def test_stall_rejection_and_recovery_are_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self.create_records(directory)
            self.assertEqual(validate_sweep(directory, False)["recovery_frames"], 17)
            path = directory / "gi-clock-stall.jsonl"
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            rows[3]["fresh"] = False
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "recover"):
                validate_sweep(directory, False)

    def test_wrong_pacing_and_history_owner_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self.create_records(directory)
            with self.assertRaisesRegex(ValueError, "Continuous history"):
                validate_sweep(directory, True)
            path = directory / "gi-clock-fps-8.jsonl"
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            for row in rows:
                row["frameTime"] = 1 / 60
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pacing"):
                validate_sweep(directory, False)


if __name__ == "__main__":
    unittest.main()
