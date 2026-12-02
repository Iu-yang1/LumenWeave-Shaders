#include "/lib/materials/vanilla.glsl"
#include "/lib/lighting/brdf.glsl"
#include "/lib/voxel/features.glsl"
#ifdef LW_VOXEL_ACTIVE
#include "/lib/voxel/irradiance.glsl"
#endif
#ifdef SCENE_SHADOWS
#include "/lib/lighting/lite_shadows.glsl"
#endif

#ifdef WET_SURFACES
#include "/lib/weather/wet_surface.glsl"
#endif

struct PreparedSurface {
    vec3 albedo;
    Material material;
    vec3 normal;
};

PreparedSurface prepareSurface(vec3 albedo,Material material,vec3 normal,vec2 lightLevels,vec3 viewPosition) {
    #ifdef WET_SURFACES
    vec2 wetResponse=wetMaterialResponse(normal,lightLevels,viewPosition,material);
    vec3 wetNormal=wetRippleNormalFromResponse(normal,viewPosition,material,wetResponse);
    wetSurfaceFromResponse(albedo,material,wetResponse);
    normal=wetNormal;
    #endif
    return PreparedSurface(albedo,material,normal);
}

vec3 preparedSurfaceRadiance(PreparedSurface prepared,vec3 view,vec3 sun,vec2 lightLevels,vec3 viewPosition,out vec4 specularMetadata,out vec4 specularEnvironment) {
    vec3 albedo=prepared.albedo;
    Material material=prepared.material;
    vec3 normal=prepared.normal;
    specularMetadata = vec4(0.0);
    specularEnvironment = vec4(0.0);
    vec3 normalDx = dFdx(normal);
    vec3 normalDy = dFdy(normal);
    float normalVariance = 0.25 * (dot(normalDx, normalDx) + dot(normalDy, normalDy));
    float alpha = material.roughness * material.roughness;
    material.roughness = sqrt(sqrt(clamp(alpha * alpha + normalVariance, 0.000001, 1.0)));
    vec3 f0 = material.f0;
    float skyAccess = smoothstep(0.56, 1.0, lightLevels.y);
    vec3 light = sun.y >= 0.0 ? sun : -sun;
    float normalLight = max(dot(normal, light), 0.0);
    float visibility = celestialVisibility(sun);
    float shadow = 1.0;
#if defined(SCENE_SHADOWS) || defined(LW_VOXEL_ACTIVE)
    vec3 position = (gbufferModelViewInverse * vec4(viewPosition, 1.0)).xyz;
#endif
#if defined(SCENE_SHADOWS) && !defined(LW_DIAGNOSTIC_NO_SHADOW)
    if (skyAccess * visibility * normalLight > 0.0) {
        shadow = sceneShadow(position, normal, light);
    }
#endif
    // Shadowed surfaces still receive sky light; direct occlusion moderately reduces its diffuse approximation.
    vec3 skyAmbient = ambientIrradiance(vec2(0.0, lightLevels.y), normal.y, sun);
    float occludedSky = mix(1.0, mix(0.40, 1.0, shadow), daylight(sun) * (1.0 - rainStrength));
    skyAmbient *= occludedSky;
    vec3 blockAmbient = blockLightIrradiance(lightLevels.x);
#if defined(LW_VOXEL_ACTIVE) && !defined(LW_DIAGNOSTIC_NO_VOXEL_DIRECT)
#ifdef LW_VOXEL_SMOOTH_ACTIVE
    vec3 coloredLight,rawLight;
    voxelDirectPair(position,normal,coloredLight,rawLight);
    coloredLight*=BLOCKLIGHT_STRENGTH;
    vec3 influenceLight=max(coloredLight,rawLight*BLOCKLIGHT_STRENGTH);
#else
    vec3 coloredLight = voxelIrradiance(position, normal) * BLOCKLIGHT_STRENGTH;
    vec3 influenceLight=coloredLight;
#endif
    float influence = smoothstep(0.05, 0.90, max(influenceLight.r, max(influenceLight.g, influenceLight.b)));
    blockAmbient = mix(blockAmbient, coloredLight * 1.18, influence);
#endif
    vec3 diffuse = albedo * (1.0 - material.metallic) * (1.0 - f0);
    vec3 ambient = (skyAmbient + blockAmbient) * material.occlusion;
    vec3 indirect = diffuse * ambient;
    vec3 environmentContribution = vec3(0.0);
#ifdef LITE_LIGHTING
    indirect += f0 * mix(0.27, 0.50, material.roughness) * ambient;
#else
    // Compute view Fresnel once for the environment and SSR metadata.
#if BRDF_REUSE == 1
    vec3 viewFresnel=material.roughness<0.65 ? fresnelSchlick(clamp(dot(normal,view),0.0,1.0),f0) : f0;
#endif
    // Analytic environment specular for smooth materials; no additional screen-space pass.
#ifndef LW_DIAGNOSTIC_NO_ENVIRONMENT
    if (hasSkylight && material.roughness < 0.65 && lightLevels.y > 0.0) {
        vec3 reflected = reflect(-view, normal);
#if BRDF_REUSE == 1
        vec3 fresnel=viewFresnel;
#else
        vec3 fresnel = fresnelSchlick(clamp(dot(normal, view), 0.0, 1.0), f0);
#endif
        float horizonWeight=smoothstep(-0.12, 0.08, reflected.y);
#if BRDF_REUSE == 1
        // Skip the sky lookup when its weight is zero.
        vec3 environment=horizonWeight>0.0 ? mix(skyRadiance(reflected,sun),skyAmbient,material.roughness*material.roughness) : vec3(0.0);
#else
        vec3 environment = mix(skyRadiance(reflected, sun), skyAmbient,
            material.roughness * material.roughness);
#endif
        vec3 specularWeight = fresnel * (lightLevels.y * lightLevels.y)
            * material.occlusion * horizonWeight
            * mix(0.55, 1.0, shadow);
        environmentContribution = environment * specularWeight
            + (1.0-horizonWeight)*f0*mix(0.27,0.50,material.roughness)*ambient;
        indirect += environmentContribution;
    } else {
        environmentContribution = f0 * mix(0.27, 0.50, material.roughness) * ambient;
        indirect += environmentContribution;
    }
#endif
    specularEnvironment = vec4(environmentContribution,1.0);
#ifdef LW_MATERIAL_SSR_ACTIVE
    // The screen ray has its own visibility; do not attenuate it by sky access.
    // Store the exact existing fallback separately, including indoor materials.
    if (material.roughness < 0.65) {
#if BRDF_REUSE == 1
        vec3 reflectance=viewFresnel*material.occlusion;
#else
        vec3 reflectance = fresnelSchlick(clamp(dot(normal,view),0.0,1.0),f0) * material.occlusion;
#endif
        specularMetadata = vec4(reflectance,material.roughness);
    }
#endif
#endif
    if (skyAccess * visibility * normalLight * shadow <= 0.0) {
        return indirect + material.emission;
    }
#ifdef LITE_LIGHTING
    vec3 directResponse = diffuse * (normalLight / LW_PI);
#else
    vec3 directResponse = directBrdf(albedo, material, normal, view, light, f0);
#endif
    return indirect + material.emission + directResponse * celestialIrradiance(sun) * (skyAccess * visibility * shadow);
}

vec3 surfaceRadiance(vec3 albedo, Material material, vec3 normal, vec3 view, vec3 sun, vec2 lightLevels, vec3 viewPosition, out vec4 specularMetadata, out vec4 specularEnvironment) {
    return preparedSurfaceRadiance(prepareSurface(albedo,material,normal,lightLevels,viewPosition),
        view,sun,lightLevels,viewPosition,specularMetadata,specularEnvironment);
}

vec3 surfaceRadiance(vec3 albedo, Material material, vec3 normal, vec3 view, vec3 sun, vec2 lightLevels, vec3 viewPosition) {
    vec4 unusedMetadata, unusedEnvironment;
    return surfaceRadiance(albedo, material, normal, view, sun, lightLevels, viewPosition, unusedMetadata, unusedEnvironment);
}
