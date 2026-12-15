# CART_WINDOW 矿车冷却20生效（原 B5；HOPPER_MINECART_TRANSFER_COOLDOWN=20）
# 空间: 1x4x1。铁轨[0,0,0]；矿车召唤在上方1格。
# 矿车Mixin只节流tryConsumeItems(物理tick正常运行)：放行刻 1/21/41/.../161/181/201/221/241，间隔20刻。
# step160 后矿车已落定(8个放行刻足够下落~0.9格)且相位对齐：下一刻161恰为放行刻。
# 读实测cartY，掉落物放 cartY+1.5（吸入框内），NoGravity固定。
# 每个窗口: 放行刻吸1 -> 随后19刻节流不吸 -> 下一放行刻再吸1。
SPEC = {
    "id": "CART_WINDOW",
    "title": "矿车冷却20窗口验证",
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
        {"pos": [0, 0, 0], "id": "minecraft:rail"},
    ],
    "timeline": [
        {"tick": 0, "actions": [
            {"a": "kill_carts"},
            {"a": "summon_cart", "at": [0.5, 1, 0.5]},
        ]},
        {"tick": 160, "actions": [
            {"a": "read_cart"},
            {"a": "summon_item_cart", "d": [0, 1.5, 0], "item": "redstone", "count": 1, "nogravity": True},
        ]},
        {"tick": 161, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "cart_count", "count": 1},
        ], "actions": [
            {"a": "summon_item_cart", "d": [0, 1.5, 0], "item": "dirt", "count": 1, "nogravity": True},
        ]},
        {"tick": 180, "expect": [
            {"e": "item_entities", "count": 1},
            {"e": "cart_count", "count": 1},
        ]},
        {"tick": 181, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "cart_count", "count": 2},
        ], "actions": [
            {"a": "summon_item_cart", "d": [0, 1.5, 0], "item": "cobblestone", "count": 1, "nogravity": True},
        ]},
        {"tick": 201, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "cart_count", "count": 3},
        ], "actions": [
            {"a": "summon_item_cart", "d": [0, 1.5, 0], "item": "sand", "count": 1, "nogravity": True},
        ]},
        {"tick": 221, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "cart_count", "count": 4},
        ], "actions": [
            {"a": "summon_item_cart", "d": [0, 1.5, 0], "item": "gravel", "count": 1, "nogravity": True},
        ]},
        {"tick": 241, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "cart_count", "count": 5},
        ]},
    ],
}