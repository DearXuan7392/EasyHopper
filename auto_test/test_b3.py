# B3 前4格满红石粉+第5格红石块 -> 不吸任何物品（含红石块掉落物）（配置B）
# 空间: 1x3x1。底箱B[0,0,0]空；漏斗H[0,1,0]；顶箱A[0,2,0]。
# 阶段1: H前4格64红石粉、槽4红石块1；A槽0红石块64/槽1红石粉64 -> 40刻零转移。
# 阶段2: 临时移除顶箱(setblock air)，使漏斗真正尝试吸实体（有顶箱时只从箱子吸、不吸实体，测试无效）；
#        summon 红石块x1 带重力落在漏斗上 -> 20刻后实体仍在、容器零变化。
B = [0, 0, 0]
H = [0, 1, 0]
A = [0, 2, 0]
H_FULL = {**{i: ("redstone", 64) for i in range(4)}, 4: ("redstone_block", 1)}
A_ITEMS = {0: ("redstone_block", 64), 1: ("redstone", 64)}
SPEC = {
    "id": "B3",
    "title": "满仓红石粉+分类格拒吸实体",
    "config": {
        "HOPPER_TRANSFER_COOLDOWN": 20,
        "HOPPER_INPUT_COUNT": 4,
        "HOPPER_OUTPUT_COUNT": 4,
        "HOPPER_FILTERING": True,
        "HOPPER_EXTRACT_COOLDOWN": False,
        "HOPPER_MINECART_TRANSFER_COOLDOWN": 20,
    },
    "space": [1, 3, 1],
    "blocks": [
        {"pos": [0, 0, 0], "id": "minecraft:chest"},
        {"pos": [0, 1, 0], "id": "minecraft:hopper[facing=down]"},
        {"pos": [0, 2, 0], "id": "minecraft:chest"},
    ],
    "timeline": [
        {"tick": 0, "actions":
            [{"a": "item", "pos": H, "slot": i, "item": "redstone", "count": 64} for i in range(4)]
            + [{"a": "item", "pos": H, "slot": 4, "item": "redstone_block", "count": 1},
               {"a": "item", "pos": A, "slot": 0, "item": "redstone_block", "count": 64},
               {"a": "item", "pos": A, "slot": 1, "item": "redstone", "count": 64},
               {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 40, "expect": [
            {"e": "container", "pos": H, "items": H_FULL},
            {"e": "container", "pos": A, "items": A_ITEMS},
            {"e": "container", "pos": B, "items": {}},
        ], "actions": [
            {"a": "setblock", "pos": A, "id": "minecraft:air"},
            {"a": "summon_item", "at": [0.5, 3.0, 0.5], "item": "redstone_block", "count": 1, "nogravity": False},
        ]},
        {"tick": 60, "expect": [
            {"e": "item_entities", "count": 1},
            {"e": "container", "pos": H, "items": H_FULL},
            {"e": "container", "pos": B, "items": {}},
        ], "actions": [
            {"a": "kill_items"},
        ]},
    ],
}