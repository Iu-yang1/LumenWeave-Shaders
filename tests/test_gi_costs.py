import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from analyze_gi_costs import summarize


class GiCostTests(unittest.TestCase):
    def fixture(self, directory):
        (directory / "shaderpacks").mkdir()
        (directory / "shaderpacks/LumenWeave-Shaders-P5-Preview.zip").write_bytes(b"fixture")
        (directory / "options.txt").write_text("soundCategory_master:0.0\n", encoding="utf-8")
        report = {"cases": {}, "readbacks": []}
        for index, suffix in enumerate(("ref_a", "test_a", "test_b", "ref_b")):
            label = f"cost_hit_shading_{suffix}"
            mode = 0 if suffix.startswith("ref") else 11
            report["cases"][label] = {
                "settings": [
                    "GEOMETRY_TAAU_SCALE=100", "SCENE_TAAU_SCALE=100",
                    f"LW_DEFERRED_DIAGNOSTIC={mode}",
                ],
                "seconds": 15,
                "gpu_summary": {"frames": 240},
                "gpu_exclusive_ms": {"trace": 1.5 if mode == 0 else 1.0},
            }
            report["readbacks"].append(
                f"readback benchmark-{label} framebuffer=1920x1080 GL error=0"
            )
            (directory / f"timing-{label}.json").write_text(
                json.dumps({"frame_start": f"2026-11-29T16:0{index}:00+08:00"}),
                encoding="utf-8",
            )
        return report

    def test_abba_preserves_individual_marginal_cost(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            report = self.fixture(directory)
            with patch("analyze_gi_costs.analyze", return_value=report):
                result = summarize(directory, hashlib.sha256(b"fixture").hexdigest(), ["hit_shading"])
            self.assertEqual(result["pairs"]["hit_shading"]["stages"]["trace"]["marginal_gpu_ms"], 0.5)

    def test_rejects_lower_resolution_and_other_option_changes(self):
        for override in ("GEOMETRY_TAAU_SCALE=85", "SHADOW_FILTER_TAPS=4"):
            with self.subTest(override=override), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                report = self.fixture(directory)
                for suffix in ("test_a", "test_b"):
                    report["cases"][f"cost_hit_shading_{suffix}"]["settings"].append(override)
                with patch("analyze_gi_costs.analyze", return_value=report), self.assertRaises(ValueError):
                    summarize(directory, hashlib.sha256(b"fixture").hexdigest(), ["hit_shading"])

    def test_rejects_incomplete_native_readback(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            report = self.fixture(directory)
            report["readbacks"].pop()
            with patch("analyze_gi_costs.analyze", return_value=report), self.assertRaisesRegex(ValueError, "readback"):
                summarize(directory, hashlib.sha256(b"fixture").hexdigest(), ["hit_shading"])


if __name__ == "__main__":
    unittest.main()
