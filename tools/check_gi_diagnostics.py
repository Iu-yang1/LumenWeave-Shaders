"""Compile GI cost diagnostics across dimensions, history owners and material formats."""

import argparse

from check_shaders import PREVIEW, VOXEL_FEATURES, compile_pack, preview_profiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True)
    args = parser.parse_args()
    profile = preview_profiles(PREVIEW)["profile.Extreme"]
    sources = [
        path
        for path in PREVIEW.rglob("*")
        if path.suffix in (".vsh", ".fsh") and path.stem in ("deferred", "deferred1")
    ]
    variants = {
        f"gi-cost-{mode}-history-{history}": {
            **profile,
            "GEOMETRY_TAAU_SCALE": "100",
            "AO_NEAR_RECONSTRUCTION": "1",
            "GI_HISTORY_MODE": str(history),
            "LW_DEFERRED_DIAGNOSTIC": str(mode),
        }
        for mode in (0, 4, 11, 12, 13, 14, 15)
        for history in (0, 1)
    }
    for material in ((), ("MC_TEXTURE_FORMAT_LAB_PBR_1_3",)):
        compile_pack(
            args.compiler, PREVIEW, variants, sources, (*VOXEL_FEATURES, *material)
        )


if __name__ == "__main__":
    main()
