"""Run the production GI metadata functions in a hidden OpenGL context."""

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", default="java")
    parser.add_argument("--lwjgl-directory", type=Path, required=True)
    parser.add_argument("--lwjgl-version", default="3.3.3")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    history = (ROOT / "shaders/lib/temporal/screen_gi_history.glsl").read_text(
        encoding="utf-8"
    )
    functions = history[
        history.index("uniform float lwGiHistoryTime") : history.index(
            "vec3 temporalScreenBounce"
        )
    ]
    shader = (
        """#version 430 core
#define lwRasterSize(texture) textureSize(texture,0)
uniform sampler2D colortex6,colortex7;
"""
        + functions
        + """
layout(local_size_x=1) in;
layout(rgba16f,binding=0) uniform writeonly image2D metadataOutput;
layout(std430,binding=0) buffer Result {float fresh;};
uniform int writeHeader;
uniform ivec2 targetSize;
void main() {
    if(writeHeader==1) {
        imageStore(metadataOutput,ivec2(0),giHistoryHeader(targetSize));
        imageStore(metadataOutput,ivec2(1,0),giHistoryClock(targetSize));
    } else {
        fresh=giHistoryFresh()?1.0:0.0;
    }
}
"""
    )
    source = output.with_suffix(".comp")
    source.write_text(shader, encoding="utf-8")
    jars = [
        str(
            args.lwjgl_directory
            / module
            / args.lwjgl_version
            / f"{module}-{args.lwjgl_version}{classifier}.jar"
        )
        for module in ("lwjgl", "lwjgl-glfw", "lwjgl-opengl")
        for classifier in ("", "-natives-windows")
    ]
    result = subprocess.run(
        [
            args.java,
            f"-Djava.io.tmpdir={output.parent}",
            f"-Dorg.lwjgl.system.SharedLibraryExtractPath={output.parent / 'gi-state-native'}",
            "-cp",
            os.pathsep.join(jars),
            str(ROOT / "experiments/gi-history/GiStateProbe.java"),
            str(source),
            str(output),
        ]
    )
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
