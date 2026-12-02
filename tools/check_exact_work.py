"""Compile exact material, voxel support and shadow fetch paths."""

import argparse

from check_shaders import PREVIEW, VOXEL_FEATURES, compile_pack, preview_profiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True)
    args = parser.parse_args()
    profiles = preview_profiles(PREVIEW)
    selected = {
        name: profiles[f"profile.{name}"]
        for name in ("Low", "High", "Ultra", "Extreme")
    }
    selected["Extreme-gather"] = {**profiles["profile.Extreme"], "SHADOW_GATHER": "1"}
    for environment in (
        (*VOXEL_FEATURES, "MC_GL_ARB_texture_gather"),
        (
            *VOXEL_FEATURES,
            "MC_GL_ARB_texture_gather",
            "IRIS_FEATURE_SEPARATE_HARDWARE_SAMPLERS",
        ),
        (*VOXEL_FEATURES, "MC_GL_ARB_texture_gather", "MC_TEXTURE_FORMAT_LAB_PBR_1_3"),
    ):
        compile_pack(args.compiler, PREVIEW, selected, environment=environment)


if __name__ == "__main__":
    main()
