execute as @a at @s run tp @s ~0.04 ~ ~0.02 ~0.25 ~
scoreboard players add #frames lw_p7_move 1
execute if score #frames lw_p7_move matches ..79 run schedule function lumenweave:p7_material_motion_tick 1t replace
execute if score #frames lw_p7_move matches 80 run say LumenWeave material motion complete
