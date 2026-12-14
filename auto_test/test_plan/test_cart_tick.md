# CART_TICK — 矿车每刻吸 1 个掉落物实体

- 代码：`auto_test/test_cart_tick.py`（原 A3）
- 配置：默认时序（`HOPPER_TRANSFER_COOLDOWN=8`、输入/输出 1、分类关）+ **矿车冷却 1**（`HOPPER_MINECART_TRANSFER_COOLDOWN=1`）。
- 布局：space `[1,4,1]`，仅铁轨 `[0,0,0]`；矿车召唤在铁轨上方 1 格，step20 落定后读实测 `cartY`。
- 物品：4 个 NoGravity 掉落物（redstone / dirt / cobblestone / sand，相对矿车 x/z 各 ±0.2、y=cartY+1.5），固定在矿车吸入框内（y∈[cartY+0.6875, cartY+2]，x/z 各 ±0.5）。

## 时间线

| tick | 动作 / 断言 | 验证点 |
|---|---|---|
| 0 | summon 矿车于 `[0.5,1,0.5]` | — |
| 20 | read_cart（读实测落定位置）；summon 4 个掉落物 | 相位对齐 |
| 21 | item_entities=3，cart_count=1 | 放行刻吸 1 个 |
| 22 | item_entities=2，cart_count=2 | 每刻 1 个 |
| 23 | item_entities=1，cart_count=3 | |
| 24 | item_entities=0，cart_count=4 | 4 个全部吸完 |

## 机制与要点

- 矿车 Mixin 门控整个 tick：冷却 1 = 每刻放行一次，每次吸 1 个**实体**（整组入箱）。
- 吸入顺序不定（4 种异种物品），只断言数量，不断言槽位映射。
- `cart_count` 用 `data get entity @e[type=hopper_minecart,sort=nearest,limit=1] Items` 读取（世界内需保证无其他矿车，框架每测试开始统一 kill）。
