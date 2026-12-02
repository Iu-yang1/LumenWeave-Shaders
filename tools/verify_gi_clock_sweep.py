"""Validate continuous GI history during low frame rates and stall recovery."""

import argparse
import hashlib
import json
import statistics
from pathlib import Path


def validate_sweep(directory, half):
    results = {}
    for fps in (8, 10, 15, 30, 60):
        records = [
            json.loads(line)
            for line in (directory / f"gi-clock-fps-{fps}.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        if len(records) != 16:
            raise ValueError(f"Missing clock samples at {fps} FPS")
        if any(
            row["GLerror"] != 0 or row["half"] != half or not row["fresh"]
            for row in records
        ):
            raise ValueError(f"Continuous history rejected at {fps} FPS")
        elapsed = statistics.median(row["frameTime"] for row in records)
        if abs(elapsed - 1 / fps) > 0.015:
            raise ValueError(f"Requested frame pacing was not observed at {fps} FPS")
        results[str(fps)] = {"frames": len(records), "median_frame_time": elapsed}
    records = [
        json.loads(line)
        for line in (directory / "gi-clock-stall.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    if len(records) != 20 or any(
        row["GLerror"] != 0 or row["half"] != half for row in records
    ):
        raise ValueError("Incomplete stall capture")
    stalled = [index for index, row in enumerate(records) if row["frameTime"] > 0.5]
    if len(stalled) != 1 or records[stalled[0]]["fresh"]:
        raise ValueError("Long frame was not rejected exactly once")
    if (
        not all(row["fresh"] for row in records[stalled[0] + 1 :])
        or stalled[0] >= len(records) - 2
    ):
        raise ValueError("History did not recover after the stall")
    return {
        "pacing": results,
        "stall_frame": stalled[0],
        "recovery_frames": len(records) - stalled[0] - 1,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--full", type=Path, action="append", required=True)
    parser.add_argument("--half", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    digest = hashlib.sha256(args.pack.read_bytes()).hexdigest()
    results = []
    for half, directories in ((False, args.full), (True, args.half)):
        for directory in directories:
            installed = directory / "shaderpacks/LumenWeave-Shaders-P5-Preview.zip"
            if hashlib.sha256(installed.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Installed candidate changed in {directory}")
            if (
                "soundCategory_master:0.0"
                not in (directory / "options.txt")
                .read_text(encoding="utf-8")
                .splitlines()
            ):
                raise ValueError(f"Nonzero master audio in {directory}")
            results.append(
                {
                    "directory": str(directory),
                    "half": half,
                    **validate_sweep(directory, half),
                }
            )
    args.output.write_text(
        json.dumps({"candidate_sha256": digest, "sweeps": results}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(args.output)


if __name__ == "__main__":
    main()
