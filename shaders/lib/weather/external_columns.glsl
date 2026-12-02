#ifdef LW_EXTERNAL_VOXEL_ACTIVE
#include "/lib/voxel/occupancy_tiles.glsl"
#ifndef LW_CAMERA_INT_UNIFORM
#define LW_CAMERA_INT_UNIFORM
uniform ivec3 cameraPositionInt;
#endif
shared bool lwWorldColumnsValid;
void initializeWorldColumns() {
    if(gl_LocalInvocationIndex==0u) {
        uint magic=imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(1)).r;
        uint size=imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(2)).r;
        uvec3 origin=uvec3(imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(3)).r,
            imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(4)).r,
            imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(5)).r);
        uvec2 identity=uvec2(imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(6)).r,
            imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(7)).r);
        uvec2 generation=uvec2(imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(8)).r,
            imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(9)).r);
        uint offset=imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(14)).r;
        lwWorldColumnsValid=magic==0x4c574301u && size==uint(LW_GRID_SIZE) && offset==16u &&
            all(equal(origin,uvec3(cameraPositionInt-ivec3(LW_GRID_SIZE/2)))) &&
            any(notEqual(identity,uvec2(0u))) && any(notEqual(generation,uvec2(0u)));
    }
    barrier();
}
float externalColumnTop(ivec2 column,out bool known) {
    known=false;
    if(!lwWorldColumnsValid) return -1.0;
    int index=column.x+LW_GRID_SIZE*column.y;
    uint columnWord=imageLoad(lwVoxelOccupancy,lwWorldColumnAddress(16+index/4)).r;
    uint code=(columnWord>>uint((index&3)*8))&255u;
    known=code>0u && code<=uint(LW_GRID_SIZE+3);
    return float(int(code)-2);
}
#else
void initializeWorldColumns() {}
float externalColumnTop(ivec2 column,out bool known) { known=false;return -1.0; }
#endif
