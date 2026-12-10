# B4 冷却20+输入4+输出4 的批量转移节奏（配置B，无分类）
# 空间: 1x3x1。底箱B[0,0,0] 漏斗H[0,1,0] 顶箱A[0,2,0]。
# A槽0圆石16、H冷却0。动作刻 1/21/41/61/81：每次「先输出4再吸入4」（首刻只吸）。
#   tick1  吸4: A12 H4 B0
#   tick21 输4+吸4: A8 H4 B4
#   tick41 输4+吸4: A4 H4 B8
#   tick61 输4+吸4: A0 H4 B12
#   tick81 输4: A0 H0 B16
# 检查点取 10/30/50/70/90（动作刻之后、下一动作刻之前）。
B = [0, 0, 0]
H = [0, 1, 0]
A = [0, 2, 0]
SPEC = {
    "id": "B4",
    "title": "冷却20批量输4吸4",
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
        {"tick": 0, "actions": [
            {"a": "item", "pos": A, "slot": 0, "item": "cobblestone", "count": 16},
            {"a": "cooldown", "pos": H, "value": 0},
        ]},
        {"tick": 10, "expect": [
            {"e": "container", "pos": A, "items": {0: ("cobblestone", 12)}},
            {"e": "container", "pos": H, "items": {0: ("cobblestone", 4)}},
            {"e": "container", "pos": B, "items": {}},
        ]},
        {"tick": 30, "expect": [
            {"e": "container", "pos": A, "items": {0: ("cobblestone", 8)}},
            {"e": "container", "pos": H, "items": {0: ("cobblestone", 4)}},
            {"e": "container", "pos": B, "items": {0: ("cobblestone", 4)}},
        ]},
        {"tick": 50, "expect": [
            {"e": "container", "pos": A, "items": {0: ("cobblestone", 4)}},
            {"e": "container", "pos": H, "items": {0: ("cobblestone", 4)}},
            {"e": "container", "pos": B, "items": {0: ("cobblestone", 8)}},
        ]},
        {"tick": 70, "expect": [
            {"e": "container", "pos": A, "items": {}},
            {"e": "container", "pos": H, "items": {0: ("cobblestone", 4)}},
            {"e": "container", "pos": B, "items": {0: ("cobblestone", 12)}},
        ]},
        {"tick": 90, "expect": [
            {"e": "container", "pos": A, "items": {}},
            {"e": "container", "pos": H, "items": {}},
            {"e": "container", "pos": B, "items": {0: ("cobblestone", 16)}},
        ]},
    ],
}