"""Summarize nested asynchronous GPU timestamp captures without double counting."""

import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * fraction) - 1)]


def summarize(path):
    stages = defaultdict(list)
    totals = {}
    exclusive = defaultdict(float)
    cpu_stages = defaultdict(list)
    cpu_totals = {}
    cpu_exclusive = defaultdict(float)
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        cpu_columns = {"cpu_ms", "self_cpu_ms"} & set(reader.fieldnames or ())
        if cpu_columns and len(cpu_columns) != 2:
            raise ValueError("Incomplete CPU timestamp columns")
        for row in reader:
            frame = int(row["frame"])
            duration = float(row["gpu_ms"])
            own = float(row["self_gpu_ms"])
            if (
                not math.isfinite(duration)
                or not math.isfinite(own)
                or duration < 0
                or own < -0.00001
            ):
                raise ValueError("Invalid GPU timestamp interval")
            name = row["pass"]
            if not name.startswith("__frame__"):
                raise ValueError("Missing GPU frame scope")
            if name == "__frame__":
                if frame in totals or duration <= 0:
                    raise ValueError("Duplicate or empty GPU frame")
                totals[frame] = duration
            stages[name].append((duration, own))
            exclusive[frame] += own
            if cpu_columns:
                cpu = float(row["cpu_ms"])
                cpu_own = float(row["self_cpu_ms"])
                if (
                    not math.isfinite(cpu)
                    or not math.isfinite(cpu_own)
                    or cpu < 0
                    or cpu_own < -0.00001
                ):
                    raise ValueError("Invalid CPU timestamp interval")
                if name == "__frame__":
                    cpu_totals[frame] = cpu
                cpu_stages[name].append((cpu, cpu_own))
                cpu_exclusive[frame] += cpu_own
    if not totals or set(totals) != set(exclusive):
        raise ValueError("Missing measured GPU totals")
    for frame, duration in totals.items():
        if abs(exclusive[frame] - duration) > max(0.0001, duration * 0.0001):
            raise ValueError("GPU scope accounting does not match the frame total")
        if cpu_columns and abs(cpu_exclusive[frame] - cpu_totals[frame]) > max(
            0.0001, cpu_totals[frame] * 0.0001
        ):
            raise ValueError("CPU scope accounting does not match the frame total")
    values = list(totals.values())
    ranked = [
        dict(
            stage=name,
            samples=len(samples),
            mean_ms=statistics.mean(value[0] for value in samples),
            mean_self_ms=statistics.mean(value[1] for value in samples),
            p95_ms=percentile([value[0] for value in samples], 0.95),
        )
        for name, samples in stages.items()
    ]
    if cpu_columns:
        for stage in ranked:
            samples = cpu_stages[stage["stage"]]
            stage["mean_cpu_ms"] = statistics.mean(value[0] for value in samples)
            stage["mean_self_cpu_ms"] = statistics.mean(value[1] for value in samples)
    return dict(
        capture=str(path),
        frames=len(values),
        mean_gpu_ms=statistics.mean(values),
        median_gpu_ms=statistics.median(values),
        p95_gpu_ms=percentile(values, 0.95),
        p99_gpu_ms=percentile(values, 0.99),
        gpu_p95_within_240fps_budget=percentile(values, 0.95) <= 1000 / 240,
        mean_cpu_ms=statistics.mean(cpu_totals.values()) if cpu_columns else None,
        stages=sorted(ranked, key=lambda row: row["mean_self_ms"], reverse=True),
        scope="Iris level render, excluding presentation; frame intervals require a separate capture. CPU wall time includes driver and timestamp instrumentation, not isolated submission work.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    arguments = parser.parse_args()
    print(json.dumps(summarize(arguments.capture), indent=2))


if __name__ == "__main__":
    main()
