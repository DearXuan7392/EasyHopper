# A1 箱子每格 -> 漏斗 -> 下方箱子（默认配置，8 刻节奏，槽位顺序）
# 空间: 1x3x1。相对方块: 底箱B[0,0,0] 漏斗H[0,1,0](朝下) 顶箱A[0,2,0]
# 时间线: tick0 在顶箱放 红石x2(槽0)/泥土x2(槽13)/金锭x2(槽26)，漏斗冷却归零。
#         每 8 刻一个检查点，验证吸入顺序与输出节奏。
SPEC = {
    "id": "A1",
    "title": "箱子每格→漏斗→下箱(8刻)",
    "config": {
        "HOPPER_TRANSFER_COOLDOWN": 8,
        "HOPPER_INPUT_COUNT": 1,
        "HOPPER_OUTPUT_COUNT": 1,
        "HOPPER_FILTERING": False,
        "HOPPER_EXTRACT_COOLDOWN": False,
        "HOPPER_MINECART_TRANSFER_COOLDOWN": 1,
    },
    "space": [1, 3, 1],
    "blocks": [
        {"pos": [0, 0, 0], "id": "minecraft:chest"},
        {"pos": [0, 1, 0], "id": "minecraft:hopper[facing=down]"},
        {"pos": [0, 2, 0], "id": "minecraft:chest"},
    ],
    "timeline": [
        {"tick": 0, "actions": [
            {"a": "item", "pos": [0, 2, 0], "slot": 0, "item": "redstone", "count": 2},
            {"a": "item", "pos": [0, 2, 0], "slot": 13, "item": "dirt", "count": 2},
            {"a": "item", "pos": [0, 2, 0], "slot": 26, "item": "gold_ingot", "count": 2},
            {"a": "cooldown", "pos": [0, 1, 0], "value": 0},
        ]},
        {"tick": 8, "expect": [
            {"e": "container", "pos": [0, 2, 0], "items": {0: ("redstone", 1), 13: ("dirt", 2), 26: ("gold_ingot", 2)}},
            {"e": "container", "pos": [0, 1, 0], "items": {0: ("redstone", 1)}},
            {"e": "container", "pos": [0, 0, 0], "items": {}},
        ]},
        {"tick": 16, "expect": [
            {"e": "container", "pos": [0, 2, 0], "items": {13: ("dirt", 2), 26: ("gold_ingot", 2)}},
            {"e": "container", "pos": [0, 1, 0], "items": {0: ("redstone", 1)}},
            {"e": "container", "pos": [0, 0, 0], "items": {0: ("redstone", 1)}},
        ]},
        {"tick": 24, "expect": [
            {"e": "container", "pos": [0, 2, 0], "items": {13: ("dirt", 1), 26: ("gold_ingot", 2)}},
            {"e": "container", "pos": [0, 1, 0], "items": {0: ("dirt", 1)}},
            {"e": "container", "pos": [0, 0, 0], "items": {0: ("redstone", 2)}},
        ]},
        {"tick": 32, "expect": [
            {"e": "container", "pos": [0, 2, 0], "items": {26: ("gold_ingot", 2)}},
            {"e": "container", "pos": [0, 1, 0], "items": {0: ("dirt", 1)}},
            {"e": "container", "pos": [0, 0, 0], "items": {0: ("redstone", 2), 1: ("dirt", 1)}},
        ]},
        {"tick": 40, "expect": [
            {"e": "container", "pos": [0, 2, 0], "items": {26: ("gold_ingot", 1)}},
            {"e": "container", "pos": [0, 1, 0], "items": {0: ("gold_ingot", 1)}},
            {"e": "container", "pos": [0, 0, 0], "items": {0: ("redstone", 2), 1: ("dirt", 2)}},
        ]},
        {"tick": 48, "expect": [
            {"e": "container", "pos": [0, 2, 0], "items": {}},
            {"e": "container", "pos": [0, 1, 0], "items": {0: ("gold_ingot", 1)}},
            {"e": "container", "pos": [0, 0, 0], "items": {0: ("redstone", 2), 1: ("dirt", 2), 2: ("gold_ingot", 1)}},
        ]},
        {"tick": 56, "expect": [
            {"e": "container", "pos": [0, 2, 0], "items": {}},
            {"e": "container", "pos": [0, 1, 0], "items": {}},
            {"e": "container", "pos": [0, 0, 0], "items": {0: ("redstone", 2), 1: ("dirt", 2), 2: ("gold_ingot", 2)}},
        ]},
    ],
}