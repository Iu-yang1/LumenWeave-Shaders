package io.lumenweave.renderer.core;

import java.util.Arrays;

public final class WorldColumnsRegression {
    public static void run() {
        WorldColumns store = new WorldColumns();
        store.reset(17);
        SectionStore.Window window = new SectionStore.Window(-17, -64, -17, 32);
        int[] calls = {0};
        WorldColumns.Source source = key -> {
            calls[0]++;
            int[] heights = new int[256];
            Arrays.fill(heights, key.x() == -2 ? 200 : -60);
            return heights;
        };
        var first = store.update(window, source);
        check(first.complete() && first.missing() == 0 && calls[0] == 9, "unaligned negative window");
        check(WorldColumns.code(first, 0, 0) == 35, "blocker above window");
        check(WorldColumns.code(first, 1, 0) == 6, "height below camera");
        check(WorldColumns.exposure(first, -17, -40, -17) == WorldColumns.Exposure.BLOCKED, "roof outside volume");
        check(WorldColumns.exposure(first, -16, -60, -17) == WorldColumns.Exposure.OPEN, "known open");
        check(WorldColumns.exposure(first, -16, -61, -17) == WorldColumns.Exposure.BLOCKED, "below known surface");
        check(WorldColumns.exposure(first, -18, -40, -17) == WorldColumns.Exposure.UNKNOWN, "outside window");
        int[] copy = first.words();
        copy[16] = 0;
        check(WorldColumns.code(first, 0, 0) == 35, "immutable snapshot");
        check(store.update(window, unused -> { throw new AssertionError("stationary read"); }) == first, "idle reuse");
        store.invalidate(new WorldColumns.Key(-2, -2));
        check(store.update(window, source) == first, "unchanged dirty heightmap reuses payload");
        check(store.update(window, unused -> { throw new AssertionError("unchanged dirty retry"); }) == first,
            "unchanged dirty state settles");
        store.invalidate(new WorldColumns.Key(-2, -2));
        var edited = store.update(window, key -> {
            calls[0]++;
            int[] heights = new int[256];
            Arrays.fill(heights, -64);
            return heights;
        });
        check(edited.epoch() > first.epoch() && WorldColumns.code(edited, 0, 0) == 2
            && calls[0] == 11, "dirty chunk update");
        store.removed(new WorldColumns.Key(-2, -2));
        var missing = store.update(window, key -> null);
        check(missing.missing() == 1 && WorldColumns.code(missing, 0, 0) == 0, "missing differs from open");
        check(WorldColumns.exposure(missing, -17, -40, -17) == WorldColumns.Exposure.UNKNOWN, "missing exposure");
        check(store.update(window, key -> null) == missing, "unchanged missing snapshot reuse");
        var recovered = store.update(window, source);
        check(recovered.complete(), "retry missing without event");
        store.reset(18);
        var replacement = store.update(window, key -> null);
        check(replacement.worldIdentity() == 18 && replacement.generation() > first.generation()
            && replacement.missing() == 1024, "world identity and generation invalidation");
        check(WorldColumns.encode(Integer.MIN_VALUE, Integer.MAX_VALUE, 128) == 1, "open below window");
        check(WorldColumns.encode(Integer.MAX_VALUE, Integer.MIN_VALUE, 128) == 131, "above window clamp");
        for (int size : new int[]{32,64,96,128}) {
            store.reset(20 + size);
            var sized = store.update(new SectionStore.Window(0, 0, 0, size), key -> new int[256]);
            check(WorldColumns.uploadRows(sized).length <= size * size, "reserved plane bounds");
            check(WorldColumns.code(sized, size - 1, size - 1) == 2, "last packed column");
        }
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private WorldColumnsRegression() {}
}
