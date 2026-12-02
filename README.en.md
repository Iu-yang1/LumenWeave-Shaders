# LumenWeave Shaders

[简体中文](README.md) · [Releases](https://github.com/Iu-yang1/LumenWeave-Shaders/releases) · [Issues](https://github.com/Iu-yang1/LumenWeave-Shaders/issues)

LumenWeave is a Minecraft Java Edition shader pack for Iris and OpenGL. It focuses on natural soft lighting, clear water, atmospheric skies and colored artificial lights that preserve dark surroundings. Quality settings range from a lightweight forward renderer to advanced hybrid deferred lighting.

**Renderer Extension is optional.** The shader ZIP works with matching Iris and
Sodium versions without the companion mod. The experimental voxel bridge is off
by default. Enabling it without a complete handoff retains the shader's own
voxel producer. See [ROADMAP.md](ROADMAP.md) for development and validation scope.
The [December 2 candidate report](ITERATION-20261202.md) records the current
quality checks, performance measurements and known limitations.

## Gallery

<!-- Add actual in-game screenshots from screenshots/ -->
<img width="1916" height="1071" alt="2026-11-26_15 03 31" src="https://github.com/user-attachments/assets/1bd40d47-486f-42dc-8ee6-af8786cd8207" />

## Features

- Natural daylight and night lighting, soft shadows, GTAO and HDR tone mapping.
- Physical atmosphere LUTs, volumetric clouds, light shafts and depth-aware reconstruction.
- Colored voxel lighting, local scattering, SSGI and material SSR on advanced presets.
- Multi-scale waves, depth-dependent water absorption and scattering, reflections and refraction.
- LabPBR, vegetation wind, TAA / FXAA, adjustable bloom and color.
- Distinct vanilla dimensions and optional Distant Horizons integration.
- Precomputed assets, incremental caches, adaptive sampling and temporal reuse.

## Installation

1. Install Iris and Sodium appropriate for your Minecraft version and mod loader.
2. Download the matching inner shader ZIP from [Releases](https://github.com/Iu-yang1/LumenWeave-Shaders/releases).
3. Place that ZIP in your instance's `shaderpacks` directory. Extract the All-Versions bundle first if using it.
4. Select LumenWeave in Options → Video Settings → Shader Packs.
5. Start with **High** and adjust quality for your GPU. Reselect a preset if upgrading from a development build.

## Quality presets

| Preset | Focus | Shadows / AA |
| --- | --- | --- |
| Potato | Lightweight / integrated graphics | No scene shadows / FXAA |
| Low | Basic lighting | 1024 hard / FXAA |
| Medium | Deferred lighting, AO, advanced water | 1024 hard / TAA + FXAA |
| High | Recommended everyday balance | 2048 soft / TAA + FXAA |
| Ultra | Physical atmosphere, volumes, SSGI, SSR, colored voxels | 2048 soft / TAA |
| Extreme | Largest default coverage and voxel diffuse GI | 4096 soft / TAA |


