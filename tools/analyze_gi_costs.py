"""Verify native-1080p ABBA diagnostics and report marginal GI stage costs."""

import argparse
import hashlib
import json
import statistics
from datetime import datetime
from pathlib import Path

from analyze_resource_reuse import analyze

PAIRS = {
    "traversal": (11, 15),
    "hit_shading": (0, 11),
    "hit_shadow": (0, 12),
    "hit_voxel": (0, 13),
    "hit_wet": (0, 14),
    "composition": (0, 4),
    "receiver_shadow": (0, 2),
    "receiver_voxel": (0, 3),
}


def settings(lines):
    return dict(
        line.split("=", 1) for line in lines if "=" in line and not line.startswith("#")
    )


def summarize(directory, digest, selected):
    installed = directory / "shaderpacks/LumenWeave-Shaders-P5-Preview.zip"
    if hashlib.sha256(installed.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Wrong candidate: {directory}")
    if (
        "soundCategory_master:0.0"
        not in (directory / "options.txt").read_text(encoding="utf-8").splitlines()
    ):
        raise ValueError(f"Master audio is not zero: {directory}")
    measured = analyze(directory, "capture-cost_*.csv")
    pairs = {}
    for name in selected:
        labels = [
            f"cost_{name}_{suffix}" for suffix in ("ref_a", "test_a", "test_b", "ref_b")
        ]
        windows = [measured["cases"][label] for label in labels]
        configurations = [settings(window["settings"]) for window in windows]
        if (
            configurations[0] != configurations[3]
            or configurations[1] != configurations[2]
        ):
            raise ValueError(f"ABBA settings drift: {name}")
        for index, configuration in enumerate(configurations):
            mode = PAIRS[name][0 if index in (0, 3) else 1]
            if configuration.get("LW_DEFERRED_DIAGNOSTIC") != str(mode):
                raise ValueError(f"Wrong diagnostic: {name}/{index}")
            if any(
                configuration.get(key) != "100"
                for key in ("GEOMETRY_TAAU_SCALE", "SCENE_TAAU_SCALE")
            ):
                raise ValueError(f"Non-native render: {name}/{index}")
        changed = {
            key
            for key in configurations[0].keys() | configurations[1].keys()
            if configurations[0].get(key) != configurations[1].get(key)
        }
        if changed != {"LW_DEFERRED_DIAGNOSTIC"}:
            raise ValueError(f"Unpaired settings: {name}: {changed}")
        timings = [
            json.loads((directory / f"timing-{label}.json").read_text(encoding="utf-8"))
            for label in labels
        ]
        starts = [datetime.fromisoformat(timing["frame_start"]) for timing in timings]
        if starts != sorted(starts) or len(set(starts)) != 4:
            raise ValueError(f"Capture order is not ABBA: {name}")
        for label, window in zip(labels, windows):
            readback = next(
                (
                    line
                    for line in measured["readbacks"]
                    if f"readback benchmark-{label} " in line
                ),
                "",
            )
            if "framebuffer=1920x1080 " not in readback or "GL error=0" not in readback:
                raise ValueError(f"Missing native GL readback: {label}")
            if (
                window["seconds"] < 14
                or window.get("gpu_summary", {}).get("frames") != 240
            ):
                raise ValueError(f"Incomplete timing: {label}")
        stage_names = set.intersection(
            *(set(window["gpu_exclusive_ms"]) for window in windows)
        )
        stages = {}
        for stage in sorted(stage_names):
            reference = [windows[index]["gpu_exclusive_ms"][stage] for index in (0, 3)]
            candidate = [windows[index]["gpu_exclusive_ms"][stage] for index in (1, 2)]
            stages[stage] = {
                "reference_gpu_ms": reference,
                "test_gpu_ms": candidate,
                "marginal_gpu_ms": statistics.mean(reference)
                - statistics.mean(candidate),
            }
        pairs[name] = {
            "diagnostic_modes": PAIRS[name],
            "labels": labels,
            "stages": stages,
        }
    return {
        "candidate_sha256": digest,
        "mods": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((directory / "mods").glob("*.jar"))
        },
        "resource_packs": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((directory / "resourcepacks").glob("*.zip"))
        },
        "scope": "Diagnostic ABBA differences alter shading and compiler decisions. Marginal costs overlap and must not be added or reported as equal-quality gains. CPU wall times include driver and profiling overhead. Frame and GPU captures are separate.",
        "pairs": pairs,
        "measurements": measured,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--pairs", choices=tuple(PAIRS), nargs="+", default=list(PAIRS))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    digest = hashlib.sha256(args.pack.read_bytes()).hexdigest()
    result = summarize(args.directory, digest, args.pairs)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
