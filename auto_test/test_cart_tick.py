# CART_TICK 矿车每刻吸入 1 个物品实体（默认配置，矿车冷却 1；原 A3）
# 空间: 1x4x1。铁轨[0,0,0]；矿车召唤在铁轨上方 1 格，step20 落定后读实测 cartY。
# 掉落物放在 cartY+1.5（矿车吸入框 y∈[cartY+0.6875, cartY+2]，x/z 各 ±0.5），NoGravity 固定位置。
# 矿车每刻最多吸 1 个实体（整组）；吸入顺序不定，只断言数量，不断言槽位映射。
SPEC = {
    "id": "CART_TICK",
    "title": "矿车每刻吸1个掉落物",
    "config": {
        "HOPPER_TRANSFER_COOLDOWN": 8,
        "HOPPER_INPUT_COUNT": 1,
        "HOPPER_OUTPUT_COUNT": 1,
        "HOPPER_FILTERING": False,
        "HOPPER_EXTRACT_COOLDOWN": False,
        "HOPPER_MINECART_TRANSFER_COOLDOWN": 1,
    },
    "space": [1, 4, 1],
    "blocks": [
        {"pos": [0, 0, 0], "id": "minecraft:rail"},
    ],
    "timeline": [
        {"tick": 0, "actions": [
            {"a": "summon_cart", "at": [0.5, 1, 0.5]},
        ]},
        {"tick": 20, "actions": [
            {"a": "read_cart"},
            {"a": "summon_item_cart", "d": [-0.2, 1.5, -0.1], "item": "redstone", "count": 1, "nogravity": True},
            {"a": "summon_item_cart", "d": [0, 1.5, 0], "item": "dirt", "count": 1, "nogravity": True},
            {"a": "summon_item_cart", "d": [0.2, 1.5, 0.1], "item": "cobblestone", "count": 1, "nogravity": True},
            {"a": "summon_item_cart", "d": [0, 1.5, 0.2], "item": "sand", "count": 1, "nogravity": True},
        ]},
        {"tick": 21, "expect": [
            {"e": "item_entities", "count": 3},
            {"e": "cart_count", "count": 1},
        ]},
        {"tick": 22, "expect": [
            {"e": "item_entities", "count": 2},
            {"e": "cart_count", "count": 2},
        ]},
        {"tick": 23, "expect": [
            {"e": "item_entities", "count": 1},
            {"e": "cart_count", "count": 3},
        ]},
        {"tick": 24, "expect": [
            {"e": "item_entities", "count": 0},
            {"e": "cart_count", "count": 4},
        ]},
    ],
}