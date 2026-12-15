# CART_WINDOW — 矿车冷却 20 窗口验证

- 代码：`auto_test/test_cart_window.py`
- 配置：`HOPPER_TRANSFER_COOLDOWN=20`、输入/输出 4、分类开 + **矿车冷却 20**（`HOPPER_MINECART_TRANSFER_COOLDOWN=20`）。
- 布局：space `[1,4,1]`，仅铁轨 `[0,0,0]`；矿车召唤在铁轨上方 1 格。
- 物品：依次 summon 5 个 NoGravity 掉落物（redstone/dirt/cobblestone/sand/gravel），放在实测 `cartY+1.5`。

## 时间线

放行刻为 1/21/41/…/161/181/201/221/241（间隔 20）。step160 后矿车已落定（8 个放行刻足够下落 ~0.9 格）且相位对齐：下一刻 161 恰为放行刻。

| tick | 动作 / 断言 | 验证点 |
|---|---|---|
| 0 | kill_carts；summon 矿车 | 干净起点 |
| 160 | read_cart；summon redstone | 相位对齐 |
| 161 | item_entities=0，cart_count=1 | **放行刻吸 1**；同刻 summon dirt |
| 180 | item_entities=1，cart_count=1 | 随后 19 刻节流不吸 |
| 181 | item_entities=0，cart_count=2 | 下一放行刻再吸 1（吸走 dirt）；同刻 summon cobblestone |
| 201 | item_entities=0，cart_count=3 | 同刻 summon sand |
| 221 | item_entities=0，cart_count=4 | 同刻 summon gravel |
| 241 | item_entities=0，cart_count=5 | 5 个全部按窗口吸完 |

## 机制与要点

- 矿车冷却 20：仅放行刻执行吸取（矿车物理照常运行），窗口间隔 20 刻；180 的检查恰好落在节流窗口内，验证「不提前吸」。
- 与 CART_TICK（冷却 1）互补：分别覆盖矿车冷却的最小值与放大窗口。
