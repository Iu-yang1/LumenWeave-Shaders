"""Summarize raw deferred1 reconstruction diagnostics from isolated game captures."""

import argparse
import hashlib
import json
import math
from pathlib import Path

PATHS = (
    "not_reconstructed",
    "coherent_primary",
    "filtered_primary",
    "extended_support",
    "reduced_retrace",
    "full_retrace",
    "blended_retrace",
)


def summarize(record):
    if record["source"] != "deferred1 outputColor RGBA16F":
        raise ValueError("Expected a raw deferred1 attachment readback")
    if record["GLerror"] != 0 or record["invalid_pixels"] != 0:
        raise ValueError("Invalid GPU readback")
    width, height = record["width"], record["height"]
    if type(width) is not int or type(height) is not int or min(width, height) <= 0:
        raise ValueError("Invalid raster size")
    rows = record["paths"]
    if len(rows) != len(PATHS) or {row["id"] for row in rows} != set(range(len(PATHS))):
        raise ValueError("Missing or duplicate reconstruction paths")
    if any(type(row["pixels"]) is not int or row["pixels"] < 0 for row in rows):
        raise ValueError("Invalid pixel counts")
    if sum(row["pixels"] for row in rows) != width * height:
        raise ValueError("Path counts do not cover the raster")
    result = {}
    for row in rows:
        count = row["pixels"]
        accepted, reads, coverage = (
            row[key] for key in ("accepted_sum", "reads_sum", "coverage_sum")
        )
        if not all(math.isfinite(value) for value in (accepted, reads, coverage)):
            raise ValueError("Non-finite reconstruction counters")
        if not (
            0 <= accepted <= 4 * count
            and accepted <= reads <= 8 * count
            and 0 <= coverage <= 1.001 * count
        ):
            raise ValueError("Reconstruction counters exceed their bounds")
        result[PATHS[row["id"]]] = {
            "pixels": count,
            "mean_accepted": accepted / count if count else 0,
            "mean_donor_reads": reads / count if count else 0,
            "mean_coverage": coverage / count if count else 0,
        }
    eligible = width * height - result["not_reconstructed"]["pixels"]
    retraced = sum(result[name]["pixels"] for name in PATHS[4:])
    return {
        "width": width,
        "height": height,
        "eligible_pixels": eligible,
        "retrace_fraction": retraced / eligible if eligible else 0,
        "paths": result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instances", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    captures = []
    for instance in args.instances:
        pack = instance / "shaderpacks/LumenWeave-Shaders-P5-Preview.zip"
        digest = hashlib.sha256(pack.read_bytes()).hexdigest()
        expected = (
            (instance / "shader-pack-sha256.txt")
            .read_text(encoding="utf-8")
            .split()[0]
            .lower()
        )
        if digest != expected:
            raise ValueError(f"Installed candidate changed in {instance}")
        options = (
            instance / "shaderpacks/LumenWeave-Shaders-P5-Preview.zip.txt"
        ).read_text(encoding="utf-8")
        if "LW_DEFERRED_DIAGNOSTIC=10" not in options.splitlines():
            raise ValueError(f"GI path diagnostic is not enabled in {instance}")
        files = sorted(instance.glob("gi-paths-*.json"))
        if not files:
            raise ValueError(f"Missing raw diagnostic captures in {instance}")
        for path in files:
            captures.append(
                {
                    "instance": str(instance),
                    "capture": path.name,
                    "shader_sha256": digest,
                    **summarize(json.loads(path.read_text(encoding="utf-8"))),
                }
            )
    report = {
        "scope": "Raw reconstruction branch counts and donor reads, collected with diagnostic mode 10.",
        "captures": captures,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
