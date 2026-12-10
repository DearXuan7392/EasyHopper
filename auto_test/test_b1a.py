# B1a 分类过滤：第5格红石块作分类格 -> 只吸/只输红石块（配置B: 冷却20/输入4/输出4/分类true）
# 空间: 1x4x1。底箱C[0,0,0] 下漏斗H2[0,1,0] 上漏斗H1[0,2,0](槽4红石块x1) 顶箱A[0,3,0]。
# H1冷却0、H2冷却10（错开10刻）。逐刻推演:
#   tick1  H1 从 A槽0 吸 4 红石块（泥土/红石被分类拒绝），cd20
#   tick11 H2 无视 H1 分类吸其前4格 4 红石块，cd20
#   tick21 H1 再吸 4（A槽0清空），cd20
#   tick31 H2 输出 4 到 C 并再吸 H1 的 4，cd20
#   tick41 H1 尝试吸 A槽1泥土/槽2红石 -> 全被拒，无变化
#   tick51 H2 再输出 4 到 C（C=8）；A槽1/2 始终未动。
C = [0, 0, 0]
H2 = [0, 1, 0]
H1 = [0, 2, 0]
A = [0, 3, 0]
SPEC = {
    "id": "B1a",
    "title": "分类格只吸/输红石块",
    "config": {
        "HOPPER_TRANSFER_COOLDOWN": 20,
        "HOPPER_INPUT_COUNT": 4,
        "HOPPER_OUTPUT_COUNT": 4,
        "HOPPER_FILTERING": True,
        "HOPPER_EXTRACT_COOLDOWN": False,
        "HOPPER_MINECART_TRANSFER_COOLDOWN": 20,
    },
    "space": [1, 4, 1],
    "blocks": [
        {"pos": [0, 0, 0], "id": "minecraft:chest"},
        {"pos": [0, 1, 0], "id": "minecraft:hopper[facing=down]"},
        {"pos": [0, 2, 0], "id": "minecraft:hopper[facing=down]"},
        {"pos": [0, 3, 0], "id": "minecraft:chest"},
    ],
    "timeline": [
        {"tick": 0, "actions": [
            {"a": "item", "pos": A, "slot": 0, "item": "redstone_block", "count": 8},
            {"a": "item", "pos": A, "slot": 1, "item": "dirt", "count": 8},
            {"a": "item", "pos": A, "slot": 2, "item": "redstone", "count": 8},
            {"a": "item", "pos": H1, "slot": 4, "item": "redstone_block", "count": 1},
            {"a": "cooldown", "pos": H1, "value": 0},
            {"a": "cooldown", "pos": H2, "value": 10},
        ]},
        {"tick": 5, "expect": [
            {"e": "container", "pos": A, "items": {0: ("redstone_block", 4), 1: ("dirt", 8), 2: ("redstone", 8)}},
            {"e": "container", "pos": H1, "items": {0: ("redstone_block", 4), 4: ("redstone_block", 1)}},
            {"e": "container", "pos": H2, "items": {}},
            {"e": "container", "pos": C, "items": {}},
        ]},
        {"tick": 15, "expect": [
            {"e": "container", "pos": A, "items": {0: ("redstone_block", 4), 1: ("dirt", 8), 2: ("redstone", 8)}},
            {"e": "container", "pos": H1, "items": {4: ("redstone_block", 1)}},
            {"e": "container", "pos": H2, "items": {0: ("redstone_block", 4)}},
            {"e": "container", "pos": C, "items": {}},
        ]},
        {"tick": 25, "expect": [
            {"e": "container", "pos": A, "items": {1: ("dirt", 8), 2: ("redstone", 8)}},
            {"e": "container", "pos": H1, "items": {0: ("redstone_block", 4), 4: ("redstone_block", 1)}},
            {"e": "container", "pos": H2, "items": {0: ("redstone_block", 4)}},
            {"e": "container", "pos": C, "items": {}},
        ]},
        {"tick": 35, "expect": [
            {"e": "container", "pos": A, "items": {1: ("dirt", 8), 2: ("redstone", 8)}},
            {"e": "container", "pos": H1, "items": {4: ("redstone_block", 1)}},
            {"e": "container", "pos": H2, "items": {0: ("redstone_block", 4)}},
            {"e": "container", "pos": C, "items": {0: ("redstone_block", 4)}},
        ]},
        {"tick": 55, "expect": [
            {"e": "container", "pos": A, "items": {1: ("dirt", 8), 2: ("redstone", 8)}},
            {"e": "container", "pos": H1, "items": {4: ("redstone_block", 1)}},
            {"e": "container", "pos": H2, "items": {}},
            {"e": "container", "pos": C, "items": {0: ("redstone_block", 8)}},
        ]},
    ],
}