# A2 漏斗每一格都能吸入 / 5 格全满不吸（默认配置）
# 空间: 1x3x1。底箱B[0,0,0]铺满27x64石头阻止输出；漏斗H[0,1,0]；顶箱A[0,2,0]。
# 子用例 k=0..4: 漏斗前 k 格放 64 泥土，顶箱放 1 红石块，冷却0，step1 后红石块应落槽 k。
# 子用例 full: 漏斗 5 格全 64 泥土，顶箱 1 红石块，step10 零转移。
H = [0, 1, 0]
A = [0, 2, 0]
B = [0, 0, 0]
STONE_FULL = {i: ("stone", 64) for i in range(27)}


def setup_k(k):
    acts = [{"a": "clear", "pos": H}, {"a": "clear", "pos": A}]
    acts += [{"a": "item", "pos": H, "slot": i, "item": "dirt", "count": 64} for i in range(k)]
    acts += [{"a": "item", "pos": A, "slot": 0, "item": "redstone_block", "count": 1},
             {"a": "cooldown", "pos": H, "value": 0}]
    return acts


def expect_k(k):
    items = {i: ("dirt", 64) for i in range(k)}
    items[k] = ("redstone_block", 1)
    return [{"e": "container", "pos": H, "items": items},
            {"e": "container", "pos": A, "items": {}}]


SPEC = {
    "id": "A2",
    "title": "漏斗每格可吸/全满不吸",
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
        {"tick": 0, "actions":
            [{"a": "item", "pos": B, "slot": i, "item": "stone", "count": 64} for i in range(27)]
            + setup_k(0)},
        {"tick": 1, "expect": expect_k(0), "actions": setup_k(1)},
        {"tick": 2, "expect": expect_k(1), "actions": setup_k(2)},
        {"tick": 3, "expect": expect_k(2), "actions": setup_k(3)},
        {"tick": 4, "expect": expect_k(3), "actions": setup_k(4)},
        {"tick": 5, "expect": expect_k(4), "actions":
            [{"a": "clear", "pos": H}, {"a": "clear", "pos": A}]
            + [{"a": "item", "pos": H, "slot": i, "item": "dirt", "count": 64} for i in range(5)]
            + [{"a": "item", "pos": A, "slot": 0, "item": "redstone_block", "count": 1},
               {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 15, "expect": [
            {"e": "container", "pos": H, "items": {i: ("dirt", 64) for i in range(5)}},
            {"e": "container", "pos": A, "items": {0: ("redstone_block", 1)}},
            {"e": "container", "pos": B, "items": STONE_FULL},
        ]},
    ],
}