"""Compile external weather columns and standalone fallbacks."""

import argparse

from check_shaders import PREVIEW, VOXEL_FEATURES, compile_pack, preview_profiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True)
    args = parser.parse_args()
    base = preview_profiles(PREVIEW)["profile.Extreme"]
    sources = [
        path
        for path in PREVIEW.rglob("*")
        if path.suffix in (".vsh", ".fsh", ".csh")
        and path.stem in ("begin", "prepare7", "deferred1")
    ]
    variants = {
        f"columns-{size}-bridge-{mode}-smooth-{smooth}": {
            **base,
            "VOXEL_GRID_SIZE": str(size),
            "EXTENSION_VOXELS": str(mode),
            "SMOOTH_LIGHTING": "true" if smooth else "false",
        }
        for size in (32, 64, 96, 128)
        for mode in (0, 1, 2)
        for smooth in (0, 1)
    }
    compile_pack(
        args.compiler,
        PREVIEW,
        variants,
        sources,
        (*VOXEL_FEATURES, "MC_GL_ARB_texture_gather", "MC_TEXTURE_FORMAT_LAB_PBR_1_3"),
    )
    compile_pack(
        args.compiler,
        PREVIEW,
        {"columns-no-capabilities": {**base, "EXTENSION_VOXELS": "2"}},
        sources,
    )


if __name__ == "__main__":
    main()
