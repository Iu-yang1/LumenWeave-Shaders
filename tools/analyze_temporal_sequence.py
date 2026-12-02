"""Measure display-space temporal settling and matched-camera image differences."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

REGIONS = {
    "courtyard": (120, 80, 1800, 950),
    "thin": (120, 80, 1800, 950),
    "window": (200, 120, 1720, 960),
    "foliage": (100, 100, 1820, 950),
    "wet": (120, 80, 1800, 950),
    "motion": (120, 80, 1800, 950),
}
POSE_FIELDS = ("x", "y", "z", "yaw", "pitch")
FRAME_SIZE = (1920, 1080)
MATERIAL_REGIONS = {
    "window": {
        "glass_frame": (680, 240, 760, 670),
        "side_stone": (280, 350, 490, 580),
        "sill": (800, 620, 1100, 680),
        "interior_stone": (820, 750, 1100, 920),
    },
    "thin": {
        "copper": (460, 300, 550, 420),
        "iron": (650, 300, 720, 410),
        "fence": (1145, 480, 1185, 620),
        "glass_edge": (948, 390, 972, 515),
        "contact": (590, 710, 845, 785),
        "stone": (200, 800, 600, 930),
        "wood": (1350, 760, 1700, 930),
    },
    "wet": {
        "copper": (650, 390, 685, 450),
        "iron": (760, 390, 795, 450),
        "stone": (180, 770, 600, 930),
        "wood": (1300, 770, 1700, 930),
    },
}


def load_sequence(directory, scene):
    sequence = directory / f"sequence-temporal-{scene}"
    with (sequence / "frames.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    count = 120 if scene == "motion" else 60
    if len(rows) != count or len(list(sequence.glob("*.png"))) != count:
        raise ValueError(f"Incomplete sequence: {sequence}")
    if [int(row["frame"]) for row in rows] != list(range(count)):
        raise ValueError(f"Unordered frame indices: {sequence}")
    poses = np.array([[float(row[field]) for field in POSE_FIELDS] for row in rows])
    camera_fields = tuple(f"camera_{field}" for field in POSE_FIELDS)
    has_camera = all(field in rows[0] for field in camera_fields)
    camera = (
        np.array([[float(row[field]) for field in camera_fields] for row in rows])
        if has_camera
        else poses
    )
    times = np.array([int(row["elapsed_ns"]) for row in rows], dtype=np.int64)
    if (
        not np.isfinite(poses).all()
        or not np.isfinite(camera).all()
        or not (np.diff(times) > 0).all()
    ):
        raise ValueError(f"Invalid camera or timestamps: {sequence}")
    matches = np.max(np.abs(camera - camera[-1]), axis=1) < 0.001
    first = next((index for index in range(count) if matches[index:].all()), count)
    if scene in ("thin", "window", "foliage") and first == 0:
        raise ValueError(f"Missing camera transition: {sequence}")
    if count - first < 12:
        raise ValueError(f"Camera did not settle: {sequence}")
    if scene == "motion":
        displacement = poses[-1] - poses[0]
        if (
            np.unique(poses[:, :3], axis=0).shape[0] < 10
            or not np.allclose(displacement[:3], (3.2, 0.0, 1.6), atol=0.001)
            or abs(displacement[3] - 20.0) > 0.001
        ):
            raise ValueError(f"Incomplete continuous motion: {sequence}")

    def read_frame(index):
        with Image.open(sequence / f"{index:03}.png") as image:
            if image.size != FRAME_SIZE:
                raise ValueError(
                    f"Unexpected frame dimensions: {sequence}/{index:03}.png"
                )
            return np.array(image.convert("RGB").crop(REGIONS[scene]), dtype=np.float32)

    tail = read_frame(count - 8)
    anchor = tail / 8
    second_moment = tail * tail / 8
    for index in range(count - 7, count):
        tail = read_frame(index)
        anchor += tail / 8
        second_moment += tail * tail / 8
    deviation = np.sqrt(np.maximum(second_moment - anchor * anchor, 0))
    errors = np.array(
        [np.abs(read_frame(index) - anchor).mean() for index in range(first, count)]
    )
    baseline = float(np.median(errors[-8:]))
    threshold = max(2.0, baseline * 3)
    settled = next(
        (index for index in range(len(errors)) if (errors[index:] <= threshold).all()),
        None,
    )
    elapsed = [
        (int(row["elapsed_ns"]) - int(rows[first]["elapsed_ns"])) / 1_000_000
        for row in rows[first:]
    ]
    return (
        {
            "pose": poses[-1].tolist(),
            "camera_pose": camera[-1].tolist(),
            "camera_source": "render_camera" if has_camera else "legacy_player",
            "first_matched_frame": first,
            "frames": count,
            "distinct_player_poses": int(np.unique(poses, axis=0).shape[0]),
            "capture_interval_median_ms": float(np.median(np.diff(times)) / 1_000_000),
            "baseline_mean_error": baseline,
            "settling_threshold": threshold,
            "settled_after_frames": settled,
            "settled_after_ms": elapsed[settled] if settled is not None else None,
            "mean_errors": errors.tolist(),
            "elapsed_ms": elapsed,
        },
        anchor,
        deviation,
    )


def material_comparison(scene, difference, reference_deviation, candidate_deviation):
    output = {}
    origin_x, origin_y, _, _ = REGIONS[scene]
    for material, bounds in MATERIAL_REGIONS.get(scene, {}).items():
        left, top, right, bottom = bounds
        region = np.s_[
            top - origin_y : bottom - origin_y, left - origin_x : right - origin_x
        ]
        stable = (
            np.maximum(reference_deviation[region], candidate_deviation[region]).max(
                axis=2
            )
            <= 1.5
        )
        values = difference[region][stable]
        output[material] = {
            "bounds": bounds,
            "stable_pixel_fraction": float(stable.mean()),
            "stable_mean_difference": float(values.mean()) if values.size else None,
            "stable_p99_difference": float(np.quantile(values, 0.99))
            if values.size
            else None,
        }
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--scenes", choices=tuple(REGIONS), nargs="+", default=list(REGIONS)
    )
    args = parser.parse_args()
    digest = hashlib.sha256(args.pack.read_bytes()).hexdigest()
    configurations = []
    for directory in (args.reference, args.candidate):
        installed = directory / "shaderpacks/LumenWeave-Shaders-P5-Preview.zip"
        if hashlib.sha256(installed.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Wrong shader candidate in {directory}")
        if (
            "soundCategory_master:0.0"
            not in (directory / "options.txt").read_text(encoding="utf-8").splitlines()
        ):
            raise ValueError(f"Master audio is not zero: {directory}")
        settings_path = installed.with_suffix(".zip.txt")
        options = dict(
            line.split("=", 1)
            for line in settings_path.read_text(encoding="utf-8").splitlines()
            if "=" in line and not line.startswith("#")
        )
        configurations.append(
            {
                "directory": str(directory),
                "settings": options,
                "mods": {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted((directory / "mods").glob("*.jar"))
                },
                "resource_packs": {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted((directory / "resourcepacks").glob("*.zip"))
                },
            }
        )
    differences = {
        key
        for key in configurations[0]["settings"].keys()
        | configurations[1]["settings"].keys()
        if configurations[0]["settings"].get(key)
        != configurations[1]["settings"].get(key)
    }
    if differences - {"AO_NEAR_RECONSTRUCTION", "GI_HISTORY_MODE"}:
        raise ValueError(f"Unpaired shader options: {sorted(differences)}")
    if configurations[0]["resource_packs"] != configurations[1]["resource_packs"]:
        raise ValueError("Unpaired material resource packs")
    results = {}
    for scene in args.scenes:
        formats = [
            (directory / f"pbr-format-temporal-{scene}.txt")
            .read_text(encoding="utf-8")
            .strip()
            for directory in (args.reference, args.candidate)
        ]
        if formats[0] != formats[1]:
            raise ValueError(f"Unpaired texture formats: {scene}")
        reference, reference_image, reference_deviation = load_sequence(
            args.reference, scene
        )
        candidate, candidate_image, candidate_deviation = load_sequence(
            args.candidate, scene
        )
        if reference["pose"] != candidate["pose"] or not np.allclose(
            reference["camera_pose"], candidate["camera_pose"], atol=0.001, rtol=0
        ):
            raise ValueError(f"Unmatched camera poses in {scene}")
        difference = np.abs(reference_image - candidate_image)
        results[scene] = {
            "texture_format": formats[0],
            "reference": reference,
            "candidate": candidate,
            "settled_mean_difference": float(difference.mean()),
            "settled_p99_difference": float(np.quantile(difference, 0.99)),
            "settled_fraction_over_4": float((difference > 4).mean()),
            "materials": material_comparison(
                scene, difference, reference_deviation, candidate_deviation
            ),
        }
    args.output.write_text(
        json.dumps(
            {
                "candidate_sha256": digest,
                "configurations": configurations,
                "scope": "Eight-bit displayed RGB. Settling relative to each sequence tail; wind/rain and exposure also contribute. Not a linear radiance error bound or isolated ghosting score.",
                "scenes": results,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(args.output)


if __name__ == "__main__":
    main()
