# B2 前4格满时不得吸入空第5格（配置B: 分类true，槽4=分类格）
# 空间: 1x3x1。底箱B[0,0,0]铺满27x64石头阻止输出；漏斗H[0,1,0]；顶箱A[0,2,0]。
# 阶段1: H前4格64泥土、槽4空，A槽0红石块64 -> 40刻零转移（inventoryFull只看前4格，槽4拒收）。
# 阶段2: H前4格64红石块、槽4红石块1（分类匹配且前4格满）-> 40刻仍零转移（含红石块也不吸）。
B = [0, 0, 0]
H = [0, 1, 0]
A = [0, 2, 0]
STONE_FULL = {i: ("stone", 64) for i in range(27)}
DIRT4 = {i: ("dirt", 64) for i in range(4)}
RB4 = {i: ("redstone_block", 64) for i in range(4)}
SPEC = {
    "id": "B2",
    "title": "前4格满不吸空第5格",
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
            [{"a": "item", "pos": B, "slot": i, "item": "stone", "count": 64} for i in range(27)]
            + [{"a": "item", "pos": H, "slot": i, "item": "dirt", "count": 64} for i in range(4)]
            + [{"a": "item", "pos": A, "slot": 0, "item": "redstone_block", "count": 64},
               {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 40, "expect": [
            {"e": "container", "pos": H, "items": DIRT4},
            {"e": "container", "pos": A, "items": {0: ("redstone_block", 64)}},
            {"e": "container", "pos": B, "items": STONE_FULL},
        ], "actions":
            [{"a": "clear", "pos": H}]
            + [{"a": "item", "pos": H, "slot": i, "item": "redstone_block", "count": 64} for i in range(4)]
            + [{"a": "item", "pos": H, "slot": 4, "item": "redstone_block", "count": 1},
               {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 80, "expect": [
            {"e": "container", "pos": H, "items": {**RB4, 4: ("redstone_block", 1)}},
            {"e": "container", "pos": A, "items": {0: ("redstone_block", 64)}},
            {"e": "container", "pos": B, "items": STONE_FULL},
        ]},
    ],
}