package io.lumenweave.renderer.core;

import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

public final class WorldColumns {
    public static final int MAGIC = 0x4c574301;
    public static final int DATA_OFFSET = 16;
    public enum Exposure { UNKNOWN, OPEN, BLOCKED }
    public record Key(int x, int z) {}
    public record Snapshot(long worldIdentity, long generation, long epoch,
                           SectionStore.Window window, int missing, int[] words) {
        public Snapshot { words = words.clone(); }
        @Override public int[] words() { return words.clone(); }
        public boolean complete() { return missing == 0; }
    }
    @FunctionalInterface public interface Source {
        int[] read(Key key);
    }

    private final Map<Key, int[]> resident = new HashMap<>();
    private final Set<Key> dirty = new HashSet<>();
    private Snapshot current;
    private long worldIdentity;
    private long generation;
    private long epoch;
    private boolean changed = true;
    private boolean cacheEvicted;

    public void reset(long identity) {
        worldIdentity = identity;
        generation++;
        epoch = 0;
        resident.clear();
        dirty.clear();
        current = null;
        changed = true;
        cacheEvicted = false;
    }

    public void invalidate(Key key) {
        if (current == null || contains(current.window(), key)) {
            dirty.add(key);
            changed = true;
        }
    }

    public void removed(Key key) {
        boolean evicted = resident.remove(key) != null;
        cacheEvicted |= evicted;
        if (evicted || current != null && contains(current.window(), key)) {
            dirty.add(key);
            changed = true;
        }
    }

    public Snapshot update(SectionStore.Window window, Source source) {
        if (window.size() != 32 && window.size() != 64 && window.size() != 96 && window.size() != 128)
            throw new IllegalArgumentException("world column grid");
        if (worldIdentity == 0) throw new IllegalStateException("world identity unavailable");
        if (!changed && current != null && current.complete() && window.equals(current.window())) return current;
        boolean revised = cacheEvicted || current == null || !window.equals(current.window());
        resident.keySet().removeIf(key -> !contains(window, key));
        dirty.removeIf(key -> !contains(window, key));
        int minimumX = Math.floorDiv(window.x(), 16);
        int maximumX = Math.floorDiv(window.x() + window.size() - 1, 16);
        int minimumZ = Math.floorDiv(window.z(), 16);
        int maximumZ = Math.floorDiv(window.z() + window.size() - 1, 16);
        int chunkWidth = maximumX - minimumX + 1;
        int[][] chunks = new int[chunkWidth * (maximumZ - minimumZ + 1)][];
        for (int chunkZ = minimumZ; chunkZ <= maximumZ; chunkZ++) {
            for (int chunkX = minimumX; chunkX <= maximumX; chunkX++) {
                Key key = new Key(chunkX, chunkZ);
                if (!resident.containsKey(key) || dirty.contains(key)) {
                    int[] heights = source.read(key);
                    if (heights == null) {
                        if (resident.remove(key) != null) revised = true;
                    } else {
                        if (heights.length != 256) throw new IllegalArgumentException("chunk height count");
                        if (!Arrays.equals(resident.get(key), heights)) {
                            resident.put(key, heights.clone());
                            revised = true;
                        }
                    }
                    dirty.remove(key);
                }
                chunks[chunkX - minimumX + chunkWidth * (chunkZ - minimumZ)] = resident.get(key);
            }
        }
        changed = false;
        cacheEvicted = false;
        if (!revised) return current;
        int count = window.size() * window.size();
        int[] words = new int[DATA_OFFSET + (count + 3) / 4];
        int missing = 0;
        for (int localZ = 0; localZ < window.size(); localZ++) {
            int worldZ = window.z() + localZ;
            for (int localX = 0; localX < window.size(); localX++) {
                int worldX = window.x() + localX;
                int[] heights = chunks[Math.floorDiv(worldX, 16) - minimumX
                    + chunkWidth * (Math.floorDiv(worldZ, 16) - minimumZ)];
                if (heights == null) {
                    missing++;
                    continue;
                }
                int height = heights[Math.floorMod(worldX, 16) + 16 * Math.floorMod(worldZ, 16)];
                int code = encode(height, window.y(), window.size());
                int index = localX + window.size() * localZ;
                words[DATA_OFFSET + index / 4] |= code << ((index & 3) * 8);
            }
        }
        words[2] = window.size();
        words[3] = window.x();
        words[4] = window.y();
        words[5] = window.z();
        words[6] = (int) worldIdentity;
        words[7] = (int) (worldIdentity >>> 32);
        words[8] = (int) generation;
        words[9] = (int) (generation >>> 32);
        words[10] = (int) ++epoch;
        words[11] = (int) (epoch >>> 32);
        words[12] = missing;
        words[13] = count - missing;
        words[14] = DATA_OFFSET;
        if (words.length > count) throw new IllegalStateException("world column plane overflow");
        current = new Snapshot(worldIdentity, generation, epoch, window, missing, words);
        changed = false;
        return current;
    }

    public static int encode(int height, int originY, int size) {
        long relative = (long) height - originY;
        return (int) Math.max(-1L, Math.min((long) size + 1, relative)) + 2;
    }

    public static int code(Snapshot snapshot, int localX, int localZ) {
        int size = snapshot.window().size();
        if (localX < 0 || localZ < 0 || localX >= size || localZ >= size)
            throw new IndexOutOfBoundsException("world column");
        int index = localX + size * localZ;
        return snapshot.words[DATA_OFFSET + index / 4] >>> ((index & 3) * 8) & 255;
    }

    public static int[] uploadRows(Snapshot snapshot) {
        int size = snapshot.window().size();
        return Arrays.copyOf(snapshot.words, ((snapshot.words.length + size - 1) / size) * size);
    }

    public static Exposure exposure(Snapshot snapshot, int worldX, int worldY, int worldZ) {
        SectionStore.Window window = snapshot.window();
        long localX = (long) worldX - window.x();
        long localY = (long) worldY - window.y();
        long localZ = (long) worldZ - window.z();
        if (localX < 0 || localY < 0 || localZ < 0
            || localX >= window.size() || localY >= window.size() || localZ >= window.size())
            return Exposure.UNKNOWN;
        int encoded = code(snapshot, (int) localX, (int) localZ);
        if (encoded == 0) return Exposure.UNKNOWN;
        return localY >= encoded - 2 ? Exposure.OPEN : Exposure.BLOCKED;
    }

    private static boolean contains(SectionStore.Window window, Key key) {
        return (long) key.x * 16 < (long) window.x() + window.size()
            && (long) key.x * 16 + 16 > window.x()
            && (long) key.z * 16 < (long) window.z() + window.size()
            && (long) key.z * 16 + 16 > window.z();
    }
}
