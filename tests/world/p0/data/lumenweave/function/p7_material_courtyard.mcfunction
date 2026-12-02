fill -12 119 -5 12 128 22 minecraft:air
fill -10 119 -3 10 119 20 minecraft:stone_bricks
fill -8 119 0 -2 119 18 minecraft:oak_planks
fill 2 119 0 8 119 18 minecraft:stone
fill -8 124 11 -3 124 18 minecraft:oak_planks
fill -8 120 11 -8 123 18 minecraft:stone_bricks
fill -8 121 12 -8 123 15 minecraft:glass
fill -8 120 18 -3 123 18 minecraft:stone_bricks
setblock -5 122 16 minecraft:lantern
setblock -1 120 5 minecraft:oak_fence
setblock 1 120 5 minecraft:stone_brick_stairs[facing=north]
setblock 0 120 8 minecraft:glass_pane
fill 3 120 10 3 121 10 minecraft:iron_block
fill 5 120 10 5 121 10 minecraft:copper_block
fill -5 120 8 -5 121 8 minecraft:oak_planks
fill -3 120 8 -3 122 8 minecraft:white_concrete
fill 8 119 2 10 119 18 minecraft:grass_block
fill 8 120 2 10 120 18 minecraft:short_grass
fill 10 120 5 10 123 5 minecraft:oak_log
fill 8 123 3 12 125 7 minecraft:oak_leaves[persistent=true]
fill 10 120 13 10 123 13 minecraft:birch_log
fill 8 123 11 12 125 15 minecraft:birch_leaves[persistent=true]
fill -11 120 7 -11 123 7 minecraft:oak_log
fill -12 123 5 -9 125 10 minecraft:oak_leaves[persistent=true]
kill @e[type=minecraft:item]
gamemode spectator @a
tp @a 0.5 120 -1.5 0 12
time set 6000
weather clear
say LumenWeave material courtyard ready
