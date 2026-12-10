# B1b 下级漏斗无视上级分类：H1 前4格泥土+槽4红石块（分类格），顶部无箱子（配置B）
# 空间: 1x3x1。底箱C[0,0,0] 下漏斗H2[0,1,0] 上漏斗H1[0,2,0]。
# H1 自身不能输出泥土（分类不匹配视为空），但 H2 吸取时仅槽4被屏蔽，前4格泥土照吸。
#   tick11 H2(cd10到期) 吸 H1 前4格 4 泥土 -> H1{4:rb1} H2{0:dirt4}
#   tick31 H2 输出 4 泥土到 C；H1 槽4 仍被屏蔽吸不动。
C = [0, 0, 0]
H2 = [0, 1, 0]
H1 = [0, 2, 0]
SPEC = {
    "id": "B1b",
    "title": "下级漏斗无视上级分类",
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
        {"pos": [0, 2, 0], "id": "minecraft:hopper[facing=down]"},
    ],
    "timeline": [
        {"tick": 0, "actions": [
            {"a": "item", "pos": H1, "slot": 0, "item": "dirt", "count": 4},
            {"a": "item", "pos": H1, "slot": 4, "item": "redstone_block", "count": 1},
            {"a": "cooldown", "pos": H1, "value": 0},
            {"a": "cooldown", "pos": H2, "value": 10},
        ]},
        {"tick": 15, "expect": [
            {"e": "container", "pos": H1, "items": {4: ("redstone_block", 1)}},
            {"e": "container", "pos": H2, "items": {0: ("dirt", 4)}},
            {"e": "container", "pos": C, "items": {}},
        ]},
        {"tick": 35, "expect": [
            {"e": "container", "pos": H1, "items": {4: ("redstone_block", 1)}},
            {"e": "container", "pos": H2, "items": {}},
            {"e": "container", "pos": C, "items": {0: ("dirt", 4)}},
        ]},
    ],
}