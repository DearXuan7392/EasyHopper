# HOPPER 箱漏合并回归（原 T1/T2/C1/C2/A1/A2/A4/B2/B3/B1b 十项合一）
# 布局: 底箱B[0,0,0] 漏斗H[0,1,0](朝下) 顶箱A[0,2,0]，空间 1x3x1。
# A4 段前顶箱临时设为空气（吸实体需要顶部开放），B1b 段前顶箱换成漏斗（链式布局），结束后不恢复。
# 各段 tick 间隔与独立测试版完全一致，仅整体偏移；衔接处用 config 动作切换配置并同刻 cd H=0。
# 段与 tick 范围（失败明细按刻定位到段）：
#   T   0-67:    冷却 8/1/20 × 先 IN8/OUT4 再 IN4/OUT8（输出隔离段）
#   C1  68-198:  关分类 cd1/16/16：格子逻辑（粉出/块入落槽）+ 满箱1728排空
#   C2  199-329: 开分类 同上：空分类格放行异种物品(槽0泥土整组,槽4恒空)、k=3无空格拒收、过滤器切换、块正常进出
#   A1  330-386: 默认配置：非连续源槽 0/13/26 逐槽吸入顺序 + 底箱有序落槽
#   A2  387-402: 漏斗每格可吸 k=0..4 + 5格全满不吸（底箱铺满石头）
#   A4  403-440: 输出节奏（8刻1个）+ 顶开放吸整组掉落物实体64
#   B2  441-601: 开分类 inventoryFull 两阶段（前4格满零转移；槽4=匹配块仍零转移）
#   B3  602-662: 混合满仓（粉0-3+块槽4）零转移 + 移除顶箱后拒吸掉落物实体
#   B1b 663-698: 下级漏斗无视上级分类（H1 分类格屏蔽自身输出，H2 照吸）
B = [0, 0, 0]
H = [0, 1, 0]
A = [0, 2, 0]
RB = "redstone_block"
RS = "redstone"
DIRT = "dirt"
FULL = {i: (RB, 64) for i in range(27)}
STONE_FULL = {i: ("stone", 64) for i in range(27)}


def cfg(key, value):
    return {"a": "config", "key": key, "value": value}


def items(n, item=RB):
    return {0: (item, n)} if n else {}


def expect_s0(a, h, b):
    return [{"e": "container", "pos": A, "items": items(a)},
            {"e": "container", "pos": H, "items": items(h)},
            {"e": "container", "pos": B, "items": items(b)}]


def clear_all():
    return [{"a": "clear", "pos": p} for p in (A, H, B)]


def t_setup_input():
    return clear_all() + [
        {"a": "item", "pos": A, "slot": 0, "item": RB, "count": 64},
        {"a": "cooldown", "pos": H, "value": 0}]


def t_setup_output():
    return clear_all() + [
        {"a": "item", "pos": H, "slot": 0, "item": RB, "count": 64},
        {"a": "cooldown", "pos": H, "value": 0}]


def setup_full():
    return clear_all() + [
        {"a": "item", "pos": A, "slot": i, "item": RB, "count": 64} for i in range(27)
    ] + [{"a": "cooldown", "pos": H, "value": 0}]


def expect_batches(a0, b0):
    a = {i: (RB, 64) for i in range(1, 27)}
    if a0:
        a[0] = (RB, a0)
    return [{"e": "container", "pos": A, "items": a},
            {"e": "container", "pos": H, "items": {0: (RB, 16)}},
            {"e": "container", "pos": B, "items": {0: (RB, b0)} if b0 else {}}]


def c1_setup_k(k):
    return clear_all() + [
        {"a": "item", "pos": A, "slot": 0, "item": RB, "count": 64},
        {"a": "item", "pos": B, "slot": 0, "item": RB, "count": 64},
    ] + [{"a": "item", "pos": H, "slot": i, "item": RS, "count": 1} for i in range(k + 1)] + [
        {"a": "cooldown", "pos": H, "value": 0}]


def c1_expect_k(k):
    return [{"e": "container", "pos": H, "items": {0: (RB, 16)}},
            {"e": "container", "pos": B, "items": {0: (RB, 64), 1: (RS, k + 1)}},
            {"e": "container", "pos": A, "items": {0: (RB, 48)}}]


def setup_mixed():
    return clear_all() + [
        {"a": "item", "pos": A, "slot": 0, "item": DIRT, "count": 64},
    ] + [
        {"a": "item", "pos": A, "slot": i, "item": RB, "count": 64} for i in range(1, 27)
    ] + [{"a": "cooldown", "pos": H, "value": 0}]


def expect_batches_mixed(a0, b0):
    a = {i: (RB, 64) for i in range(1, 27)}
    if a0:
        a[0] = (DIRT, a0)
    return [{"e": "container", "pos": A, "items": a},
            {"e": "container", "pos": H, "items": {0: (DIRT, 16)}},
            {"e": "container", "pos": B, "items": {0: (DIRT, b0)} if b0 else {}}]


def c2_setup_k(k):
    acts = clear_all() + [
        {"a": "item", "pos": A, "slot": 0, "item": RB, "count": 64},
        {"a": "item", "pos": B, "slot": 0, "item": RB, "count": 64},
    ] + [{"a": "item", "pos": H, "slot": i, "item": RS, "count": 1} for i in range(k + 1)]
    if k < 4:
        acts.append({"a": "item", "pos": H, "slot": 4, "item": RB, "count": 1})
    return acts + [{"a": "cooldown", "pos": H, "value": 0}]


def c2_expect_k(k):
    if k <= 2:
        h = {i: (RS, 1) for i in range(k + 1)}
        h[k + 1] = (RB, 16)
        h[4] = (RB, 1)
        a, b = {0: (RB, 48)}, {0: (RB, 64)}
    elif k == 3:
        h = {i: (RS, 1) for i in range(4)}
        h[4] = (RB, 1)
        a, b = {0: (RB, 64)}, {0: (RB, 64)}
    else:
        h = {4: (RS, 1)}
        a, b = {0: (RB, 64)}, {0: (RB, 64), 1: (RS, 4)}
    return [{"e": "container", "pos": H, "items": h},
            {"e": "container", "pos": B, "items": b},
            {"e": "container", "pos": A, "items": a}]


def setup_step5():
    return clear_all() + [
        {"a": "item", "pos": A, "slot": 0, "item": RB, "count": 64},
        {"a": "item", "pos": B, "slot": 0, "item": RB, "count": 64},
        {"a": "item", "pos": H, "slot": 0, "item": RB, "count": 16},
        {"a": "item", "pos": H, "slot": 4, "item": RB, "count": 1},
        {"a": "cooldown", "pos": H, "value": 0}]


def a2_setup_k(k):
    acts = [{"a": "clear", "pos": H}, {"a": "clear", "pos": A}]
    acts += [{"a": "item", "pos": H, "slot": i, "item": "dirt", "count": 64} for i in range(k)]
    acts += [{"a": "item", "pos": A, "slot": 0, "item": RB, "count": 1},
             {"a": "cooldown", "pos": H, "value": 0}]
    return acts


def a2_expect_k(k):
    its = {i: ("dirt", 64) for i in range(k)}
    its[k] = (RB, 1)
    return [{"e": "container", "pos": H, "items": its},
            {"e": "container", "pos": A, "items": {}}]


SPEC = {
    "id": "HOPPER",
    "title": "箱漏合并回归(时序/格子/分类/满仓/实体)",
    "config": {
        "HOPPER_TRANSFER_COOLDOWN": 8,
        "HOPPER_INPUT_COUNT": 8,
        "HOPPER_OUTPUT_COUNT": 4,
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
        # ---- T 段：cd8 × IN8/OUT4 ----
        {"tick": 0, "actions": t_setup_input()},
        {"tick": 1, "expect": expect_s0(56, 8, 0)},
        {"tick": 8, "expect": expect_s0(56, 8, 0)},
        # cd8 × IN4/OUT8
        {"tick": 9, "expect": expect_s0(48, 12, 4),
         "actions": [cfg("HOPPER_INPUT_COUNT", 4), cfg("HOPPER_OUTPUT_COUNT", 8)] + t_setup_input()},
        {"tick": 10, "expect": expect_s0(60, 4, 0)},
        {"tick": 17, "expect": expect_s0(60, 4, 0)},
        {"tick": 18, "expect": expect_s0(56, 4, 4), "actions": t_setup_output()},
        # cd1 × IN8/OUT4
        {"tick": 19, "expect": expect_s0(0, 56, 8),
         "actions": [cfg("HOPPER_TRANSFER_COOLDOWN", 1), cfg("HOPPER_INPUT_COUNT", 8),
                     cfg("HOPPER_OUTPUT_COUNT", 4)] + t_setup_input()},
        {"tick": 20, "expect": expect_s0(56, 8, 0)},
        # cd1 × IN4/OUT8
        {"tick": 21, "expect": expect_s0(48, 12, 4),
         "actions": [cfg("HOPPER_INPUT_COUNT", 4), cfg("HOPPER_OUTPUT_COUNT", 8)] + t_setup_input()},
        {"tick": 22, "expect": expect_s0(60, 4, 0)},
        {"tick": 23, "expect": expect_s0(56, 4, 4), "actions": t_setup_output()},
        # cd20 × IN8/OUT4
        {"tick": 24, "expect": expect_s0(0, 56, 8),
         "actions": [cfg("HOPPER_TRANSFER_COOLDOWN", 20), cfg("HOPPER_INPUT_COUNT", 8),
                     cfg("HOPPER_OUTPUT_COUNT", 4)] + t_setup_input()},
        {"tick": 25, "expect": expect_s0(56, 8, 0)},
        {"tick": 44, "expect": expect_s0(56, 8, 0)},
        # cd20 × IN4/OUT8
        {"tick": 45, "expect": expect_s0(48, 12, 4),
         "actions": [cfg("HOPPER_INPUT_COUNT", 4), cfg("HOPPER_OUTPUT_COUNT", 8)] + t_setup_input()},
        {"tick": 46, "expect": expect_s0(60, 4, 0)},
        {"tick": 65, "expect": expect_s0(60, 4, 0)},
        {"tick": 66, "expect": expect_s0(56, 4, 4), "actions": t_setup_output()},
        {"tick": 67, "expect": expect_s0(0, 56, 8),
         "actions": [cfg("HOPPER_TRANSFER_COOLDOWN", 1), cfg("HOPPER_INPUT_COUNT", 16),
                     cfg("HOPPER_OUTPUT_COUNT", 16)]},
        # ---- C1 段：关分类，格子逻辑 + 满箱排空 ----
        {"tick": 68, "actions": setup_full()},
        {"tick": 69, "expect": expect_batches(48, 0)},
        {"tick": 70, "expect": expect_batches(32, 16)},
        {"tick": 71, "expect": expect_batches(16, 32)},
        {"tick": 72, "expect": expect_batches(0, 48), "actions": c1_setup_k(0)},
        {"tick": 73, "expect": c1_expect_k(0), "actions": c1_setup_k(1)},
        {"tick": 74, "expect": c1_expect_k(1), "actions": c1_setup_k(2)},
        {"tick": 75, "expect": c1_expect_k(2), "actions": c1_setup_k(3)},
        {"tick": 76, "expect": c1_expect_k(3), "actions": c1_setup_k(4)},
        {"tick": 77, "expect": c1_expect_k(4), "actions": setup_full()},
        {"tick": 198, "expect": [
            {"e": "container", "pos": A, "items": {}},
            {"e": "container", "pos": H, "items": {}},
            {"e": "container", "pos": B, "items": FULL},
            {"e": "item_entities", "count": 0},
        ], "actions": [cfg("HOPPER_FILTERING", True)]},
        # ---- C2 段：开分类，格子逻辑 + 满箱排空 ----
        {"tick": 199, "actions": setup_mixed()},
        {"tick": 200, "expect": expect_batches_mixed(48, 0)},
        {"tick": 201, "expect": expect_batches_mixed(32, 16)},
        {"tick": 202, "expect": expect_batches_mixed(16, 32)},
        {"tick": 203, "expect": expect_batches_mixed(0, 48), "actions": c2_setup_k(0)},
        {"tick": 204, "expect": c2_expect_k(0), "actions": c2_setup_k(1)},
        {"tick": 205, "expect": c2_expect_k(1), "actions": c2_setup_k(2)},
        {"tick": 206, "expect": c2_expect_k(2), "actions": c2_setup_k(3)},
        {"tick": 207, "expect": c2_expect_k(3), "actions": c2_setup_k(4)},
        {"tick": 208, "expect": c2_expect_k(4), "actions": setup_step5()},
        {"tick": 209, "expect": [
            {"e": "container", "pos": H, "items": {0: (RB, 16), 4: (RB, 1)}},
            {"e": "container", "pos": B, "items": {0: (RB, 64), 1: (RB, 16)}},
            {"e": "container", "pos": A, "items": {0: (RB, 48)}},
        ], "actions": setup_full()},
        {"tick": 329, "expect": [
            {"e": "container", "pos": A, "items": {}},
            {"e": "container", "pos": H, "items": {}},
            {"e": "container", "pos": B, "items": FULL},
            {"e": "item_entities", "count": 0},
        ], "actions": [cfg("HOPPER_TRANSFER_COOLDOWN", 8), cfg("HOPPER_INPUT_COUNT", 1),
                       cfg("HOPPER_OUTPUT_COUNT", 1), cfg("HOPPER_FILTERING", False)] + clear_all()},
        # ---- A1 段：非连续源槽吸入顺序 ----
        {"tick": 330, "actions": [
            {"a": "item", "pos": A, "slot": 0, "item": "redstone", "count": 2},
            {"a": "item", "pos": A, "slot": 13, "item": "dirt", "count": 2},
            {"a": "item", "pos": A, "slot": 26, "item": "gold_ingot", "count": 2},
            {"a": "cooldown", "pos": H, "value": 0},
        ]},
        {"tick": 338, "expect": [
            {"e": "container", "pos": A, "items": {0: ("redstone", 1), 13: ("dirt", 2), 26: ("gold_ingot", 2)}},
            {"e": "container", "pos": H, "items": {0: ("redstone", 1)}},
            {"e": "container", "pos": B, "items": {}},
        ]},
        {"tick": 346, "expect": [
            {"e": "container", "pos": A, "items": {13: ("dirt", 2), 26: ("gold_ingot", 2)}},
            {"e": "container", "pos": H, "items": {0: ("redstone", 1)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 1)}},
        ]},
        {"tick": 354, "expect": [
            {"e": "container", "pos": A, "items": {13: ("dirt", 1), 26: ("gold_ingot", 2)}},
            {"e": "container", "pos": H, "items": {0: ("dirt", 1)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 2)}},
        ]},
        {"tick": 362, "expect": [
            {"e": "container", "pos": A, "items": {26: ("gold_ingot", 2)}},
            {"e": "container", "pos": H, "items": {0: ("dirt", 1)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 2), 1: ("dirt", 1)}},
        ]},
        {"tick": 370, "expect": [
            {"e": "container", "pos": A, "items": {26: ("gold_ingot", 1)}},
            {"e": "container", "pos": H, "items": {0: ("gold_ingot", 1)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 2), 1: ("dirt", 2)}},
        ]},
        {"tick": 378, "expect": [
            {"e": "container", "pos": A, "items": {}},
            {"e": "container", "pos": H, "items": {0: ("gold_ingot", 1)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 2), 1: ("dirt", 2), 2: ("gold_ingot", 1)}},
        ]},
        {"tick": 386, "expect": [
            {"e": "container", "pos": A, "items": {}},
            {"e": "container", "pos": H, "items": {}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 2), 1: ("dirt", 2), 2: ("gold_ingot", 2)}},
        ]},
        # ---- A2 段：漏斗每格可吸 / 全满不吸（B 铺满石头挡输出）----
        {"tick": 387, "actions": [
            {"a": "item", "pos": B, "slot": i, "item": "stone", "count": 64} for i in range(27)
        ] + a2_setup_k(0)},
        {"tick": 388, "expect": a2_expect_k(0), "actions": a2_setup_k(1)},
        {"tick": 389, "expect": a2_expect_k(1), "actions": a2_setup_k(2)},
        {"tick": 390, "expect": a2_expect_k(2), "actions": a2_setup_k(3)},
        {"tick": 391, "expect": a2_expect_k(3), "actions": a2_setup_k(4)},
        {"tick": 392, "expect": a2_expect_k(4), "actions":
            [{"a": "clear", "pos": H}, {"a": "clear", "pos": A}]
            + [{"a": "item", "pos": H, "slot": i, "item": "dirt", "count": 64} for i in range(5)]
            + [{"a": "item", "pos": A, "slot": 0, "item": RB, "count": 1},
               {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 402, "expect": [
            {"e": "container", "pos": H, "items": {i: ("dirt", 64) for i in range(5)}},
            {"e": "container", "pos": A, "items": {0: (RB, 1)}},
            {"e": "container", "pos": B, "items": STONE_FULL},
        ]},
        # ---- A4 段：输出节奏 + 吸整组掉落物（顶箱移除）----
        {"tick": 403, "actions": [
            {"a": "clear", "pos": A},
            {"a": "setblock", "pos": A, "id": "minecraft:air"},
            {"a": "clear", "pos": H},
            {"a": "clear", "pos": B},
            {"a": "item", "pos": H, "slot": 0, "item": "redstone", "count": 64},
            {"a": "cooldown", "pos": H, "value": 0},
        ]},
        {"tick": 411, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 63)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 1)}},
        ]},
        {"tick": 419, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 62)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 2)}},
        ]},
        {"tick": 427, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 61)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 3)}},
        ], "actions": [
            {"a": "clear", "pos": H},
            {"a": "clear", "pos": B},
            {"a": "cooldown", "pos": H, "value": 0},
            {"a": "summon_item", "at": [0.5, 3.0, 0.5], "item": "redstone", "count": 64, "nogravity": False},
        ]},
        {"tick": 432, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "container", "pos": H, "items": {0: ("redstone", 64)}},
            {"e": "container", "pos": B, "items": {}},
        ], "actions": [{"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 440, "expect": [
            {"e": "container", "pos": H, "items": {0: ("redstone", 63)}},
            {"e": "container", "pos": B, "items": {0: ("redstone", 1)}},
        ]},
        # ---- B2 段：开分类 inventoryFull（顶箱恢复，B 铺满石头挡输出）----
        {"tick": 441, "actions": [
            cfg("HOPPER_TRANSFER_COOLDOWN", 20), cfg("HOPPER_INPUT_COUNT", 4),
            cfg("HOPPER_OUTPUT_COUNT", 4), cfg("HOPPER_FILTERING", True),
            {"a": "setblock", "pos": A, "id": "minecraft:chest"},
            {"a": "clear", "pos": H},
            {"a": "clear", "pos": B},
        ] + [{"a": "item", "pos": B, "slot": i, "item": "stone", "count": 64} for i in range(27)]
        + [{"a": "item", "pos": H, "slot": i, "item": "dirt", "count": 64} for i in range(4)]
        + [{"a": "item", "pos": A, "slot": 0, "item": RB, "count": 64},
           {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 521, "expect": [
            {"e": "container", "pos": H, "items": {i: ("dirt", 64) for i in range(4)}},
            {"e": "container", "pos": A, "items": {0: (RB, 64)}},
            {"e": "container", "pos": B, "items": STONE_FULL},
        ], "actions": [{"a": "clear", "pos": H}]
        + [{"a": "item", "pos": H, "slot": i, "item": RB, "count": 64} for i in range(4)]
        + [{"a": "item", "pos": H, "slot": 4, "item": RB, "count": 1},
           {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 601, "expect": [
            {"e": "container", "pos": H, "items": {**{i: (RB, 64) for i in range(4)}, 4: (RB, 1)}},
            {"e": "container", "pos": A, "items": {0: (RB, 64)}},
            {"e": "container", "pos": B, "items": STONE_FULL},
        ]},
        # ---- B3 段：混合满仓 + 拒吸实体（顶箱移除）----
        {"tick": 602, "actions": [{"a": "clear", "pos": B}]
        + [{"a": "item", "pos": H, "slot": i, "item": RS, "count": 64} for i in range(4)] + [{"a": "item", "pos": H, "slot": 4, "item": RB, "count": 1},
             {"a": "item", "pos": A, "slot": 0, "item": RB, "count": 64},
             {"a": "item", "pos": A, "slot": 1, "item": RS, "count": 64},
             {"a": "cooldown", "pos": H, "value": 0}]},
        {"tick": 642, "expect": [
            {"e": "container", "pos": H, "items": {**{i: (RS, 64) for i in range(4)}, 4: (RB, 1)}},
            {"e": "container", "pos": A, "items": {0: (RB, 64), 1: (RS, 64)}},
            {"e": "container", "pos": B, "items": {}},
        ], "actions": [
            {"a": "clear", "pos": A},
            {"a": "setblock", "pos": A, "id": "minecraft:air"},
            {"a": "summon_item", "at": [0.5, 3.0, 0.5], "item": RB, "count": 1, "nogravity": False},
        ]},
        {"tick": 662, "expect": [
            {"e": "item_entities", "count": 1},
            {"e": "container", "pos": H, "items": {**{i: (RS, 64) for i in range(4)}, 4: (RB, 1)}},
            {"e": "container", "pos": B, "items": {}},
        ], "actions": [{"a": "kill_items"}]},
        # ---- B1b 段：下级漏斗无视上级分类（顶箱换成漏斗 H1）----
        {"tick": 663, "actions": [
            {"a": "setblock", "pos": A, "id": "minecraft:hopper[facing=down]"},
            {"a": "clear", "pos": H},
            {"a": "item", "pos": A, "slot": 0, "item": "dirt", "count": 4},
            {"a": "item", "pos": A, "slot": 4, "item": RB, "count": 1},
            {"a": "cooldown", "pos": A, "value": 0},
            {"a": "cooldown", "pos": H, "value": 10},
        ]},
        {"tick": 678, "expect": [
            {"e": "container", "pos": A, "items": {4: (RB, 1)}},
            {"e": "container", "pos": H, "items": {0: ("dirt", 4)}},
            {"e": "container", "pos": B, "items": {}},
        ]},
        {"tick": 698, "expect": [
            {"e": "container", "pos": A, "items": {4: (RB, 1)}},
            {"e": "container", "pos": H, "items": {}},
            {"e": "container", "pos": B, "items": {0: ("dirt", 4)}},
        ]},
    ],
}
