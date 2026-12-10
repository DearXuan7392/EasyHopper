# A4 漏斗输出节奏 + 吸入整组掉落物（默认配置）
# 空间: 1x3x1。底箱B[0,0,0] 漏斗H[0,1,0](朝下)，顶部开放。
# A4a: H槽0红石x64、冷却0 -> 实际动作刻 1/9/17/25...，每 8 刻输出 1 个；检查点 8/16/24。
# A4b: tick24 清空后在漏斗上方 summon 红石x64（带重力），吸入框内整组吸入（约第25刻完成，无需落地）；
#      tick29 验证实体消失、H=64、B空；再冷却0，tick37 验证恢复输出。
H = [0, 1, 0]
B = [0, 0, 0]
SPEC = {
    "id": "A4",
    "title": "漏斗输出节奏/吸整组掉落物",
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
    ],
    "timeline": [
        {"tick": 0, "actions": [
            {"a": "item", "pos": H, "slot": 0, "item": "redstone", "count": 64},
            {"a": "cooldown", "pos": H, "value": 0},
        ]},
        {"tick": 8, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 63)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 1)}},
        ]},
        {"tick": 16, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 62)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 2)}},
        ]},
        {"tick": 24, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 61)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 3)}},
        ], "actions": [
            {"a": "clear", "pos": H},
            {"a": "clear", "pos": B},
            {"a": "cooldown", "pos": H, "value": 0},
            {"a": "summon_item", "at": [0.5, 3.0, 0.5], "item": "redstone", "count": 64, "nogravity": False},
        ]},
        {"tick": 29, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "container", "pos": H, "items": {0: ("redstone", 64)}},
            {"e": "container", "pos": B, "items": {}},
        ], "actions": [
            {"a": "cooldown", "pos": H, "value": 0},
        ]},
        {"tick": 37, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 63)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 1)}},
        ]},
    ],
}