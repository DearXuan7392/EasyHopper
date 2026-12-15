# EXTRACT_COOLDOWN — 空转冷却开关验证

- 代码：`auto_test/test_extract_cooldown.py`（方案阶段，代码未实现）
- 规模：24 tick / 11 检查点
- 目的：验证 `HOPPER_EXTRACT_COOLDOWN` 改变的是「漏斗空转时是否进入冷却」，而非有物品转移时的行为。

## 机制依据（黑盒行为）

`tryMoveItems` 的一个周期里先输出、后输入：

- 有任一转移成功（`changed=true`）时，无论开关如何都会设置冷却 → 配置值。
- 无任何转移（`changed=false`，即「空转」：漏斗空、上方容器空、无掉落物）时：
  - `HOPPER_EXTRACT_COOLDOWN=false`（默认）：不设冷却，下一刻立即重试。
  - `HOPPER_EXTRACT_COOLDOWN=true`：仍设置冷却 = `HOPPER_TRANSFER_COOLDOWN`，下一刻起进入冷却窗口。

**可观测差异**：空转后的 `TransferCooldown` NBT 值 —— false 时为 0，true 时为配置冷却值。框架 `cooldown` expect 读的就是这个字段，无需改 MCTest。

**行为差异**：空转结束后立刻放入物品，false 下下一刻即被吸入；true 下需等完整冷却窗口结束后才吸入。这是「减少空闲漏斗每刻搜索」的直观证据。

## 布局与配置

space `[1,3,1]`：B（底箱 chest）`[0,0,0]`、H（漏斗 facing=down）`[0,1,0]`、A（顶箱 chest）`[0,2,0]`。全程 B 为空。

| 配置项 | 值 | 说明 |
|---|---|---|
| HOPPER_TRANSFER_COOLDOWN | 20 | 放大窗口，便于观察冷却 |
| HOPPER_INPUT_COUNT / OUTPUT_COUNT | 1 / 1 | 每次转移 1 个 |
| HOPPER_FILTERING | false | 不引入分类 |
| HOPPER_MINECART_TRANSFER_COOLDOWN | 1 | 无关项，取默认 |
| HOPPER_EXTRACT_COOLDOWN | false（SPEC 初值） | 段 B 用 `config` 动作切 true |

物品记号：RB = `redstone_block`。

## 时间线

| tick | 动作 | 断言 | 验证点 |
|---|---|---|---|
| 0 | `cfg HOPPER_EXTRACT_COOLDOWN=false`；clear A/H/B；cd H=0 | — | 干净起点，三容器全空 → 空转 |
| 1 | item A0=RB×1；cd H=0 | `cooldown H = 0` | 空转未设冷却，下刻可立即重试 |
| 2 | — | H={0:(RB,1)}、A={} | 下一刻立即吸入，印证未进冷却 |
| 3 | `cfg HOPPER_EXTRACT_COOLDOWN=true`；clear A/H/B；cd H=0 | — | 切开关并清旧倒计时，重新空转 |
| 4 | item A0=RB×1 | `cooldown H = 20` | 空转 changed=false 仍设冷却 = 配置值 |
| 5 | — | H={}、A={0:(RB,1)} | 冷却中，有物也不吸 |
| 23 | — | H={}、A={0:(RB,1)} | 冷却将尽，仍未吸 |
| 24 | `cfg HOPPER_EXTRACT_COOLDOWN=false`（收尾恢复） | H={0:(RB,1)}、A={}、`cooldown H = 20` | 冷却结束后首周期吸入，并重新计时 |

检查点合计 11：tick1 ×1、tick2 ×2、tick4 ×1、tick5 ×2、tick23 ×2、tick24 ×3。

## 关键语义与要点

1. **空转断言必须在纯空场景做**：tick1、tick4 的 cooldown 断言要求 A/H/B 全空、无掉落物。若场上有物品移动，会叠加「转移成功设冷却」和「空漏斗接收冷却」，断言失去区分力。
2. **配置切换必清倒计时**：段 B 切 `EXTRACT_COOLDOWN=true` 时用 `cooldown H=0` 清掉段 A 残留，否则旧倒计时拖延首周期，tick4 的 cooldown=20 断言不成立。
3. **冷却窗口跨度**：tick4 设冷却 20 后，tick5–tick23 共 19 刻处于冷却（cooldown 逐刻递减），tick24 进入首周期。段 A 在 tick2（空转后第 1 刻）即吸入，与段 B 的 tick24 形成 22 刻的对照。
4. **只测开关语义**：有转移时两种配置行为一致（都设冷却），不重复测；本测试不覆盖分类、批次、矿车。

## 风险与注意

1. `cooldown` 的精确值依赖原版「每刻 `cooldownTime--`，≤0 才触发」的时序；MC 版本升级后若周期触发刻变化，需按实测重新校准 tick4/tick24 的断言。
2. 物品从顶箱 A 被漏斗主动吸入走 `addItem` 路径，不触发「外部推入空漏斗」的接收冷却；A1/A4 段的逐刻节奏已间接验证此点。若 tick2 出现额外冷却，优先排查是否存在其他推入源。
3. `run_all` 收尾会统一恢复默认配置，段 B 结尾的 `cfg false` 仅为可读性冗余。

## 覆盖矩阵

| 行为 | 断言 | 覆盖 |
|---|---|---|
| 默认空转不设冷却、下刻可重试 | tick1 `cooldown=0` + tick2 立即吸入 | 是 |
| 开启后空转仍设冷却 = 配置值 | tick4 `cooldown=20` | 是 |
| 冷却窗口内即使有物也不吸 | tick5、tick23 容器不变 | 是 |
| 窗口结束后恢复转移并重新计时 | tick24 吸入 + `cooldown=20` | 是 |
| 有转移时的行为 | — | 不测（两配置一致，无区分力） |
| 与分类/矿车的交互 | — | 不测（正交） |
