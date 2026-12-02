package io.lumenweave.renderer.client;

import io.lumenweave.renderer.core.*;
import org.lwjgl.system.MemoryUtil;
import java.nio.IntBuffer;
import java.nio.ShortBuffer;
import java.util.*;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import static org.lwjgl.opengl.GL45C.*;

/** Real persistent OpenGL seed upload probe. Includes the experimental sparse materialization bridge. */
public final class OpenGlSeedAtlas implements RendererBackend {
    public record Difference(long differing,long referenceNonzero,long candidateNonzero){}
    private final int texture;
    private final ShortBuffer section=MemoryUtil.memCallocShort(4096);
    private long generation=-1;
    private final Map<SectionStore.Key,Long> bricks=new HashMap<>();
    private int brickBuffer,brickCount,materializeProgram;
    private int materializeOrigin,materializeSize;
    private int patchProgram,publishProgram,patchBuffer,patchOrigin,patchResidue,patchSize,publishOrigin,publishSize,publishRebuild;
    private int persistentTarget;
    private SectionStore.Window persistentWindow;
    private final Set<SectionStore.Key> pendingSections=new HashSet<>();
    private int lastPatchedBricks;
    private boolean brickListDirty=true;
    private WorldColumns.Snapshot uploadedColumns;
    private int columnTarget;
    public OpenGlSeedAtlas(){
        texture=glCreateTextures(GL_TEXTURE_3D);
        glTextureStorage3D(texture,1,GL_R16UI,SeedAtlasLayout.SIDE,SeedAtlasLayout.SIDE,SeedAtlasLayout.SIDE);
        glTextureParameteri(texture,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
        glTextureParameteri(texture,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
        clear();
    }
    private void clear(){glClearTexImage(texture,0,GL_RED_INTEGER,GL_UNSIGNED_SHORT,(ShortBuffer)null);}
    public static int width(int texture){return glGetTextureLevelParameteri(texture,0,GL_TEXTURE_WIDTH);}
    public void publishWorldColumns(int occupancy,WorldColumns.Snapshot snapshot){
        try(var unpack=new PixelTransfer(false)){
        int size=snapshot.window().size();
        int plane=new IncrementalSeedLayout(size).flag();
        if(columnTarget!=occupancy||uploadedColumns!=snapshot){
            int[] words=WorldColumns.uploadRows(snapshot);
            glTextureSubImage3D(occupancy,0,0,0,plane,size,words.length/size,1,
                GL_RED_INTEGER,GL_UNSIGNED_INT,words);
            glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT|GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
            columnTarget=occupancy;uploadedColumns=snapshot;
        }
        glClearTexSubImage(occupancy,0,1,0,plane,1,1,1,GL_RED_INTEGER,GL_UNSIGNED_INT,new int[]{WorldColumns.MAGIC});
        glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT|GL_SHADER_IMAGE_ACCESS_BARRIER_BIT|GL_TEXTURE_FETCH_BARRIER_BIT);
        }
    }
    public static int depth(int texture){return glGetTextureLevelParameteri(texture,0,GL_TEXTURE_DEPTH);}
    @Override public Capabilities capabilities(){return new Capabilities(Api.OPENGL,Set.of(Feature.SECTION_SEEDS),0);}
    @Override public Receipt uploadSeeds(SectionStore.Delta d){
        if(generation!=d.generation()){
            clear();generation=d.generation();bricks.clear();brickListDirty=true;
            persistentWindow=null;pendingSections.clear();
        }
        if(!d.upserts().isEmpty()||!d.removals().isEmpty()){
            try(var unpack=new PixelTransfer(false)){
                // Deletes precede upserts; different resident sections never alias.
                for(var k:d.removals()){zero();upload(k);bricks.remove(k);pendingSections.add(k);}
                for(var s:d.upserts()){
                    zero();long occupied=0;
                    for(int e:s.entries()){
                        int i=e&4095;section.put(i,(short)(e>>>12));
                        int x=(i&15)>>2,y=((i>>4)&15)>>2,z=((i>>8)&15)>>2;
                        occupied|=1L<<(x+4*(y+4*z));
                    }
                    if(occupied==0)bricks.remove(s.key());else bricks.put(s.key(),occupied);
                    upload(s.key());
                    pendingSections.add(s.key());
                }
                brickListDirty=true;
            }
            glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT|GL_TEXTURE_FETCH_BARRIER_BIT|GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
        }
        return new Receipt(d.generation(),d.epoch(),d.window(),d.complete(),false,false);
    }
    private void zero(){for(int i=0;i<4096;i++)section.put(i,(short)0);}
    private void upload(SectionStore.Key k){
        glTextureSubImage3D(texture,0,SeedAtlasLayout.sectionAddress(k.x()),SeedAtlasLayout.sectionAddress(k.y()),SeedAtlasLayout.sectionAddress(k.z()),
            16,16,16,GL_RED_INTEGER,GL_UNSIGNED_SHORT,section);
    }
    private void prepareBrickList(){
        if(!brickListDirty)return;
        brickCount=bricks.values().stream().mapToInt(Long::bitCount).sum();
        IntBuffer list=MemoryUtil.memAllocInt(Math.max(4,brickCount*4));
        try{
            for(var entry:bricks.entrySet()){
                var k=entry.getKey();long bits=entry.getValue();
                while(bits!=0){
                    int i=Long.numberOfTrailingZeros(bits);bits&=bits-1;
                    int x=k.x()*16+(i&3)*4,y=k.y()*16+((i>>2)&3)*4,z=k.z()*16+(i>>4)*4;
                    int packed=Math.floorMod(x,SeedAtlasLayout.SIDE)|(Math.floorMod(y,SeedAtlasLayout.SIDE)<<8)|(Math.floorMod(z,SeedAtlasLayout.SIDE)<<16);
                    list.put(x).put(y).put(z).put(packed);
                }
            }
            if(brickCount==0)list.put(0).put(0).put(0).put(0);
            list.flip();
            if(brickBuffer==0)brickBuffer=glCreateBuffers();
            glNamedBufferData(brickBuffer,list,GL_DYNAMIC_DRAW);
            brickListDirty=false;
        }finally{MemoryUtil.memFree(list);}
    }
    private int program(){
        if(materializeProgram!=0)return materializeProgram;
        materializeProgram=loadProgram("materialize_external_seeds.comp");
        materializeOrigin=glGetUniformLocation(materializeProgram,"gridOrigin");
        materializeSize=glGetUniformLocation(materializeProgram,"gridSize");
        return materializeProgram;
    }
    private int loadProgram(String resource){
        String source;
        try(var in=OpenGlSeedAtlas.class.getResourceAsStream("/lumenweave/"+resource)){
            if(in==null)throw new IllegalStateException("external seed kernel missing");
            source=new String(in.readAllBytes(),StandardCharsets.UTF_8);
        }catch(IOException e){throw new IllegalStateException(e);}
        int shader=glCreateShader(GL_COMPUTE_SHADER);
        try{
            glShaderSource(shader,source);glCompileShader(shader);
            if(glGetShaderi(shader,GL_COMPILE_STATUS)==0)throw new IllegalStateException(glGetShaderInfoLog(shader));
            int p=glCreateProgram();glAttachShader(p,shader);glLinkProgram(p);
            if(glGetProgrami(p,GL_LINK_STATUS)==0){String error=glGetProgramInfoLog(p);glDeleteProgram(p);throw new IllegalStateException(error);}
            return p;
        }finally{glDeleteShader(shader);}
    }
    /** Materialize only nonempty 4³ world bricks into the current Iris observation. */
    public Receipt materialize(int occupancy,SectionStore.Delta d){
        var w=d.window();int n=w.size(),flag=n+(n+63)/64;
        if(!d.complete())
            return new Receipt(d.generation(),d.epoch(),w,false,false,false);
        int p=program();prepareBrickList();
        try(var bindings=new ComputeBindings()){
            if(brickCount!=0){
                glUseProgram(p);glBindBufferBase(GL_SHADER_STORAGE_BUFFER,0,brickBuffer);
                glBindImageTexture(0,texture,0,true,0,GL_READ_ONLY,GL_R16UI);
                glBindImageTexture(1,occupancy,0,true,0,GL_READ_WRITE,GL_R32UI);
                glUniform3i(materializeOrigin,w.x(),w.y(),w.z());
                glUniform1i(materializeSize,n);
                glDispatchCompute(brickCount,1,1);
            }
            glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT|GL_TEXTURE_UPDATE_BARRIER_BIT);
            glClearTexSubImage(occupancy,0,0,0,flag,1,1,1,GL_RED_INTEGER,GL_UNSIGNED_INT,new int[]{1});
            glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT|GL_SHADER_IMAGE_ACCESS_BARRIER_BIT|GL_TEXTURE_FETCH_BARRIER_BIT);
            persistentWindow=null;pendingSections.clear();
            return new Receipt(d.generation(),d.epoch(),w,true,true,true);
        }catch(RuntimeException e){
            // The fallback must not inherit partial external seeds.
            glClearTexSubImage(occupancy,0,0,0,0,n,n,n,GL_RED_INTEGER,GL_UNSIGNED_INT,new int[]{0});
            glClearTexSubImage(occupancy,0,0,0,flag,1,1,1,GL_RED_INTEGER,GL_UNSIGNED_INT,new int[]{0});
            glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT|GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
            throw e;
        }
    }
    public int lastPatchedBricks(){return lastPatchedBricks;}
    public Receipt materializeIncremental(int occupancy,SectionStore.Delta delta){
        var window=delta.window();
        var layout=new IncrementalSeedLayout(window.size());
        if(!delta.complete())return new Receipt(delta.generation(),delta.epoch(),window,false,false,false);
        boolean rebuild=persistentTarget!=occupancy||persistentWindow==null||!persistentWindow.equals(window);
        var patches=SeedPatchPlan.build(window,persistentTarget==occupancy?persistentWindow:null,pendingSections);
        lastPatchedBricks=patches.size();
        try(var bindings=new ComputeBindings()){
            prepareIncrementalPrograms();
            glBindImageTexture(0,texture,0,true,0,GL_READ_ONLY,GL_R16UI);
            glBindImageTexture(1,occupancy,0,true,0,GL_READ_WRITE,GL_R32UI);
            if(!patches.isEmpty()){
                IntBuffer list=MemoryUtil.memAllocInt(patches.size()*4);
                try{
                    for(var brick:patches){
                        int packed=Math.floorMod(brick.x(),SeedAtlasLayout.SIDE)|
                            (Math.floorMod(brick.y(),SeedAtlasLayout.SIDE)<<8)|
                            (Math.floorMod(brick.z(),SeedAtlasLayout.SIDE)<<16);
                        list.put(brick.x()).put(brick.y()).put(brick.z()).put(packed);
                    }
                    list.flip();
                    if(patchBuffer==0)patchBuffer=glCreateBuffers();
                    glNamedBufferData(patchBuffer,list,GL_DYNAMIC_DRAW);
                }finally{MemoryUtil.memFree(list);}
                glUseProgram(patchProgram);glBindBufferBase(GL_SHADER_STORAGE_BUFFER,0,patchBuffer);
                glUniform3i(patchOrigin,window.x(),window.y(),window.z());
                glUniform3i(patchResidue,Math.floorMod(window.x(),window.size()),Math.floorMod(window.y(),window.size()),Math.floorMod(window.z(),window.size()));
                glUniform1i(patchSize,window.size());
                glDispatchCompute(patches.size(),1,1);
                glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
            }
            glUseProgram(publishProgram);
            glUniform3i(publishOrigin,Math.floorMod(window.x(),window.size()),Math.floorMod(window.y(),window.size()),Math.floorMod(window.z(),window.size()));
            glUniform1i(publishSize,window.size());glUniform1i(publishRebuild,rebuild?1:0);
            int side=window.size()/4;
            glDispatchCompute((side*side*side+63)/64,1,1);
            glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT|GL_TEXTURE_UPDATE_BARRIER_BIT);
            glClearTexSubImage(occupancy,0,0,0,layout.flag(),1,1,1,GL_RED_INTEGER,GL_UNSIGNED_INT,new int[]{2});
            glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT|GL_SHADER_IMAGE_ACCESS_BARRIER_BIT|GL_TEXTURE_FETCH_BARRIER_BIT);
            persistentTarget=occupancy;persistentWindow=window;pendingSections.clear();
            return new Receipt(delta.generation(),delta.epoch(),window,true,true,true);
        }catch(RuntimeException error){
            persistentWindow=null;
            glClearTexSubImage(occupancy,0,0,0,layout.flag(),1,1,1,GL_RED_INTEGER,GL_UNSIGNED_INT,new int[]{0});
            glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT|GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
            throw error;
        }
    }
    private void prepareIncrementalPrograms(){
        if(patchProgram==0){
            patchProgram=loadProgram("patch_external_seeds.comp");
            patchOrigin=glGetUniformLocation(patchProgram,"gridOrigin");
            patchResidue=glGetUniformLocation(patchProgram,"gridOriginResidue");
            patchSize=glGetUniformLocation(patchProgram,"gridSize");
        }
        if(publishProgram==0){
            publishProgram=loadProgram("publish_external_tiles.comp");
            publishOrigin=glGetUniformLocation(publishProgram,"gridOriginResidue");
            publishSize=glGetUniformLocation(publishProgram,"gridSize");
            publishRebuild=glGetUniformLocation(publishProgram,"rebuildSupport");
        }
    }
    /** Diagnostic synchronous readback, not part of the performance path. */
    public Difference compare(int reference,SectionStore.Window w){
        return compare(reference,w,false);
    }
    public Difference comparePersistent(int reference,SectionStore.Window w){
        return compare(reference,w,true);
    }
    private Difference compare(int reference,SectionStore.Window w,boolean persistent){
        int n=w.size(),s=SeedAtlasLayout.SIDE;
        IntBuffer original=MemoryUtil.memAllocInt(n*n*n);
        ShortBuffer candidate=MemoryUtil.memAllocShort(s*s*s);
        try(var pack=new PixelTransfer(true)){
            glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT|GL_TEXTURE_UPDATE_BARRIER_BIT);
            int base=persistent?new IncrementalSeedLayout(n).persistentBase():0;
            glGetTextureSubImage(reference,0,0,0,base,n,n,n,GL_RED_INTEGER,GL_UNSIGNED_INT,original);
            glGetTextureImage(texture,0,GL_RED_INTEGER,GL_UNSIGNED_SHORT,candidate);
            long diff=0,a=0,b=0;
            for(int z=0;z<n;z++)for(int y=0;y<n;y++)for(int x=0;x<n;x++){
                int index=persistent?Math.floorMod(w.x()+x,n)+n*(Math.floorMod(w.y()+y,n)+n*Math.floorMod(w.z()+z,n)):x+n*(y+n*z);
                int u=original.get(index);
                int v=Short.toUnsignedInt(candidate.get(SeedAtlasLayout.index(w.x()+x,w.y()+y,w.z()+z)));
                if(u!=v){
                    diff++;
                }
                if(u!=0)a++;if(v!=0)b++;
            }
            return new Difference(diff,a,b);
        }finally{MemoryUtil.memFree(original);MemoryUtil.memFree(candidate);}
    }
    @Override public void close(){
        glDeleteTextures(texture);MemoryUtil.memFree(section);
        if(brickBuffer!=0)glDeleteBuffers(brickBuffer);if(materializeProgram!=0)glDeleteProgram(materializeProgram);
        if(patchBuffer!=0)glDeleteBuffers(patchBuffer);if(patchProgram!=0)glDeleteProgram(patchProgram);
        if(publishProgram!=0)glDeleteProgram(publishProgram);
    }
    private static final class ComputeBindings implements AutoCloseable {
        private final int program=glGetInteger(GL_CURRENT_PROGRAM);
        private final int generic=glGetInteger(GL_SHADER_STORAGE_BUFFER_BINDING);
        private final int buffer=glGetIntegeri(GL_SHADER_STORAGE_BUFFER_BINDING,0);
        private final long start=glGetInteger64i(GL_SHADER_STORAGE_BUFFER_START,0),size=glGetInteger64i(GL_SHADER_STORAGE_BUFFER_SIZE,0);
        private final int[][] images=new int[2][6];
        ComputeBindings(){
            int[] names={GL_IMAGE_BINDING_NAME,GL_IMAGE_BINDING_LEVEL,GL_IMAGE_BINDING_LAYERED,GL_IMAGE_BINDING_LAYER,GL_IMAGE_BINDING_ACCESS,GL_IMAGE_BINDING_FORMAT};
            for(int image=0;image<2;image++)for(int field=0;field<names.length;field++)
                images[image][field]=glGetIntegeri(names[field],image);
        }
        @Override public void close(){
            for(int image=0;image<2;image++){
                int[] state=images[image];
                glBindImageTexture(image,state[0],state[1],state[2]!=0,state[3],state[4]==0?GL_READ_ONLY:state[4],state[5]==0?GL_R32UI:state[5]);
            }
            if(buffer!=0&&size>0)glBindBufferRange(GL_SHADER_STORAGE_BUFFER,0,buffer,start,size);
            else glBindBufferBase(GL_SHADER_STORAGE_BUFFER,0,buffer);
            glBindBuffer(GL_SHADER_STORAGE_BUFFER,generic);glUseProgram(program);
        }
    }
    /** Preserve GL pixel-buffer and packing state around a native transfer. */
    private static final class PixelTransfer implements AutoCloseable {
        private final int target,binding;
        private final int[] names,values;
        PixelTransfer(boolean pack){
            target=pack?GL_PIXEL_PACK_BUFFER:GL_PIXEL_UNPACK_BUFFER;
            binding=glGetInteger(pack?GL_PIXEL_PACK_BUFFER_BINDING:GL_PIXEL_UNPACK_BUFFER_BINDING);
            names=pack?new int[]{GL_PACK_ALIGNMENT,GL_PACK_ROW_LENGTH,GL_PACK_IMAGE_HEIGHT,GL_PACK_SKIP_PIXELS,GL_PACK_SKIP_ROWS,GL_PACK_SKIP_IMAGES,GL_PACK_SWAP_BYTES}
                      :new int[]{GL_UNPACK_ALIGNMENT,GL_UNPACK_ROW_LENGTH,GL_UNPACK_IMAGE_HEIGHT,GL_UNPACK_SKIP_PIXELS,GL_UNPACK_SKIP_ROWS,GL_UNPACK_SKIP_IMAGES,GL_UNPACK_SWAP_BYTES};
            values=new int[names.length];glBindBuffer(target,0);
            for(int i=0;i<names.length;i++){values[i]=glGetInteger(names[i]);glPixelStorei(names[i],i==0?1:0);}
        }
        @Override public void close(){for(int i=0;i<names.length;i++)glPixelStorei(names[i],values[i]);glBindBuffer(target,binding);}
    }
}
