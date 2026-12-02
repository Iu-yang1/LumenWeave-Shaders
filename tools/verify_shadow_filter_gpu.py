"""Compare production shadow fetch variants in a hidden OpenGL context."""

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", default="java")
    parser.add_argument("--lwjgl-directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    source = (ROOT / "shaders/lib/lighting/lite_shadows.glsl").read_text(
        encoding="utf-8"
    )
    functions = source[
        source.index("float compareShadowPlaneTexel") : source.index(
            "// Volume samples"
        )
    ]
    if "textureGather(" not in functions:
        raise ValueError("Production gather variant is not implemented")
    variants = []
    for mode in (0, 1):
        body = functions
        for name in ("compareShadowPlaneTexel", "filteredReceiverShadow"):
            body = body.replace(name, f"{name}{mode}")
        define = "#define LW_SHADOW_GATHER_AVAILABLE\n" if mode else ""
        variants.append("\n#undef LW_SHADOW_GATHER_AVAILABLE\n" + define + body)
    shader = (
        """#version 430 core
uniform sampler2D shadowtex0;
"""
        + "\n".join(variants)
        + """
layout(local_size_x=64) in;
layout(std430,binding=0) buffer Results {uint failures;uint maxError;};
uint hash(uint value) {
    value^=value>>16u;value*=0x7feb352du;
    value^=value>>15u;value*=0x846ca68bu;
    return value^(value>>16u);
}
float randomValue(uint value) {return float(hash(value)&0x00ffffffu)/16777215.0;}
void main() {
    uint index=gl_GlobalInvocationID.x;
    ivec2 size=textureSize(shadowtex0,0);
    vec2 uv=vec2(randomValue(index*7u+1u),randomValue(index*7u+2u))*1.1-0.05;
    if(index%5u==0u)
        uv=(floor(uv*vec2(size))+0.5)/vec2(size);
    vec3 receiver=vec3(uv,randomValue(index*7u+3u));
    vec2 gradient=(vec2(randomValue(index*7u+4u),randomValue(index*7u+5u))*2.0-1.0)*8.0;
    uv+=(vec2(randomValue(index*7u+6u),randomValue(index*7u+7u))-0.5)*6.0/vec2(size);
    float reference=filteredReceiverShadow0(uv,receiver,gradient,size);
    float candidate=filteredReceiverShadow1(uv,receiver,gradient,size);
    float error=abs(reference-candidate);
    if(isnan(error)||error>0.000002) atomicAdd(failures,1u);
    atomicMax(maxError,floatBitsToUint(error));
}
"""
    )
    shader_path = output.with_suffix(".comp")
    shader_path.write_text(shader, encoding="utf-8")
    jars = [
        str(args.lwjgl_directory / module / "3.3.3" / f"{module}-3.3.3{classifier}.jar")
        for module in ("lwjgl", "lwjgl-glfw", "lwjgl-opengl")
        for classifier in ("", "-natives-windows")
    ]
    result = subprocess.run(
        [
            args.java,
            f"-Djava.io.tmpdir={output.parent}",
            f"-Dorg.lwjgl.system.SharedLibraryExtractPath={output.parent / 'shadow-filter-native'}",
            "-cp",
            os.pathsep.join(jars),
            str(ROOT / "experiments/shadow-filter/ShadowFilterProbe.java"),
            str(shader_path),
            str(output),
        ]
    )
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
