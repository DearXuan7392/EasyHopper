# EasyHopper 自动化测试方案总览

状态：已实现并双端回归全绿。三轮变更：① 按覆盖判定删除 B1a/B4；② 应用户要求将 10 个箱漏测试（T1/T2/C1/C2/A1/A2/A4/B2/B3/B1b）合并为单个测试（698 tick / 185 检查点，见 §9）；③ 文件名/id 规范化：**test_hopper.py（HOPPER）、test_cart_tick.py（CART_TICK）、test_cart_window.py（CART_WINDOW）**，id 与文件名主体一致。
套件现为 3 项：HOPPER（箱漏合并回归）+ CART_TICK/CART_WINDOW（矿车）。
本目录文档与代码一一对应：`test_hopper.md` / `test_cart_tick.md` / `test_cart_window.md` 各描述同名代码；本文件为总览（机制依据、框架扩展、历史判定）。

---

## 1. 两阶段设计

顺序执行，第一阶段是第二阶段的前提（解耦门禁）：

- **第一阶段 T1/T2 — 冷却与批次门禁**：验证冷却配置 {8, 1, 20} 被如实遵守，输入/输出量独立生效（不对称 8/4 与 4/8）。分类关闭。
- **第二阶段 C1/C2 — 格子与分类逻辑**：重置容器，冷却=1、输入=输出=16（加速值），仅断言「物品进入漏斗/箱子的哪个格子」。两遍仅以分类关/开区分。保留 1728 满箱排空完整性检查。

**门禁含义**：格子选择逻辑（vanilla `addItem` 先合并同类 partial 堆、再找空格；分类排除第5格）与冷却长度、批次大小无关，批次只是重复调用同一套单物品逻辑。T 阶段验完时序后，C 阶段可放心用加速值，不再重测时序。
注意：这是设计上的解耦，**不是运行时跳过**——现有框架 `run_all` 对普通检查失败不会中断后续测试（仅 `GameLostError` 中断）。T 失败会使整轮判失败，但 C 仍会执行。若需「T 失败即跳过 C」的硬门禁，需另改框架（超出本次范围）。

---

## 2. 机制依据（对照 `common/.../HopperBlockEntityMixin.java`）

| 机制 | 代码位置 | 结论 |
|---|---|---|
| 冷却换算 | `injectTryMoveItems`（ModifyVariable on setCooldown, L61-72） | `setCooldown(8)` → `8 - MOVE_ITEM_SPEED(8) + HOPPER_TRANSFER_COOLDOWN` = C；接收 `setCooldown(7)` → C-1（C=1 时为 0） |
| 每周期先输出后输入 | `injectTryMoveItems`（Inject tryMoveItems, L106-112） | 输出 `while outputTimes++ < OUTPUT_COUNT && !isEmpty()`；输入 `while inputTimes++ < INPUT_COUNT && !inventoryFull()`。两循环同周期都执行，每次 eject/suck 移动 1 个 |
| 输出跳过非匹配格 | `redirectIsEmpty`（L187-196） | 非匹配堆视为 empty → 输出扫描跳过 |
| 输出/输入扫描范围 | `redirectGetContainerSize1/2`（L148-177） | 分类开启时扫描 0–3，第5格永不输出/输入 |
| 第5格拒输入 | `canPlaceItem`（L205-218） | 分类开启时 lastSlot 恒 false |
| 分类匹配 | `impl$canTransferItem`（L275-278） | 第5格为空 → 放行任意物品；否则 `isSameItem`（忽略组件/数量） |
| 满仓判断 | `injectInventoryFull`（L246-265） | 分类开启只看 0–3 是否各达 maxStackSize |
| 空仓判断 | `isEmpty`（L225-238） | 分类开启只看 0–3 |

**周期触发时刻**（沿用 B4 实测）：tick0 置 `TransferCooldown=0`，首周期在 **tick1** 触发（cd 0→-1），其后每 C 刻一次（1+C, 1+2C, …）。框架在每个 tick 步进后先查 expect 再执行 actions，故检查点落在动作刻之后、下一动作刻之前。

**关键语义**：分类开启且第5格为空 = 不限种类，任意物品可进 0–3，仅第5格本身不可被输入占用。因此「粉不应输出」必须在第5格预置红石块（过滤器=红石块）后才成立。

---

## 3. 框架最小扩展（实现时）

现有 `do_action` 无中途改配置能力（`set_config` 仅测试开始执行一次）。HOPPER 的 T 段需在同一 SPEC 内切换冷却 8→1→20 与批次，故新增 action：

```python
elif a == "config":
    v = act["value"]
    val = str(v).lower() if isinstance(v, bool) else str(v)
    mc.cmd(f"easyhopper set {act['key']} {val}")
```

用法：`{"a": "config", "key": "HOPPER_TRANSFER_COOLDOWN", "value": 1}`。
**改冷却后必须同刻用 `cooldown` 动作把漏斗 `TransferCooldown` 置 0**，清掉旧倒计时，否则旧 C 拖延第一个新周期。

实现时另修复一处框架缺陷：`run_test` 布置前新增 `clear_area`（`fill … air` 清空该测试的 space 区域）。测试原点随测试集/顺序变化，旧运行残留的漏斗/箱子会干扰新测试（CART_TICK 曾因此双端失败：矿车从残留漏斗每刻吸 1 个红石块，而非召唤的掉落物）。清理后再 kill 矿车/掉落物，洒落的旧容器内容物一并清除。

其余复用现有 action：`item`（精确置槽）、`clear`（整容器清空）、`cooldown`、`setblock`；expect 复用 `container`（精确非空格匹配）、`item_entities`。无需改 MCTest。

---

## 4. 执行顺序与排序

`load_specs` 按 id 字符串排序，实际执行序：**CART_TICK → CART_WINDOW → HOPPER**（order 键已不再使用）。HOPPER 内部段顺序：T → C1 → C2 → A1 → A2 → A4 → B2 → B3 → B1b（见 §9 段表）。

---

## 5. 文件与回归

- `auto_test/test_hopper.py`：箱漏 10 合 1（T/C/A/B 段，见 §9）；`test_cart_tick.py`、`test_cart_window.py`：矿车测试。
- 已删除（回收站）：test_t1/t2/c1/c2、test_a1/a2/a4、test_b1b/b2/b3、test_b1a、test_b4，以及 4 份已整合的旧分项文档（T1/T2/C1/C2 md）。
- `framework.py`：`do_action` 的 `config` 分支 + `run_test` 布置前 `clear_area`（见 §3）。
- 回归：`$env:GRADLE_USER_HOME='E:\Environment\Gradle\.cache\.gradle'`，系统 gradle 启动，双端各跑全部检查点；测后恢复默认配置、正常退出。
- 双端并行同步（已实现）：`run_all.py` 同时拉起两个客户端，用 `MCTEST_PORT` 环境变量显式错开控制端口（MCTest 绑定失败不重试）；`framework.run_dual` 双线程并行推进同一时间线，每个事件边界互等（两端都检测完毕才继续），任一端退出即中止整轮。`--loader fabric|neoforge` 保留单端串行模式。

---

## 6. 时间预算（每端）

| 测试 | 刻数 |
|---|---|
| CART_TICK（矿车每刻吸1） | 24 |
| CART_WINDOW（矿车冷却20窗口） | 241 |
| HOPPER（T 68 + C 262 + A/B 368） | 698 |
| **合计** | **~963** |

---

## 7. 历史覆盖判定（第一轮变更依据）

下表 id 为变更前旧名；映射：A3→CART_TICK、B5→CART_WINDOW，其余箱漏项均已并入 HOPPER。

新方案覆盖矩阵（对照当时已通读的 12 个测试源码）：

| 现有测试 | 独有覆盖 | 新方案是否覆盖 | 处置建议 |
|---|---|---|---|
| A1 | 异种物品在非连续源槽(0/13/26)的吸入顺序 + 底箱有序输出 | 否（新方案只测槽0） | **保留** |
| A2 | 分类关下漏斗每格 k=0..4 可吸（含第5格）+ 5格全满不吸 | 否（新 C2 是分类开；新 C1 输入只落槽0） | **保留** |
| A3 | 矿车每刻吸 1 个掉落物实体 | 否（新方案无矿车） | **保留** |
| A4 | 漏斗吸入整组掉落物实体（summon 红石x64） | 否（新方案无实体吸入） | **保留** |
| B1a | 分类格只吸/输红石块（混合源选择吸入）+ 下级无视上级分类 | 过滤逻辑由新 C2 步骤3 覆盖（接受匹配 k<4 / 拒绝非匹配 k=4 / 输出跳过非匹配）；链式aspect由 B1b 覆盖 | **建议删除**（注：混合源同周期选择吸入未逐字复刻，但 canTransferItem 为逐物品判定，代码路径等价） |
| B1b | 下级漏斗无视上级分类（H1 前4格泥土非匹配，H2 照吸） | 否（新方案单漏斗） | **保留** |
| B2 | 分类开 inventoryFull（前4格各达64）→ 输入循环整体跳过 | 否（新 C2 k=3 是「0–3被粉占满无空格致 addItem 放不下」，代码路径不同） | **保留** |
| B3 | 满仓+分类时拒吸掉落物实体（移除顶箱后 summon） | 否（新方案无实体测试） | **保留** |
| B4 | 冷却20 + 输4 + 吸4 节奏 | 冷却20 由 T1/T2 覆盖；输4 由 T1；吸4 由 T2；批次/冷却与分类无关 | **建议删除** |
| B5 | 矿车冷却20窗口 | 否（新方案无矿车） | **保留** |
| C1 旧 | ① 无底箱(B=air)漏斗吸满5格且**不泄漏掉落物**；② 有底箱满箱1728转移 | ② 由新 C1 步骤6 覆盖；**① 新方案未包含** | **重写替换**（见下方缺口） |
| C2 旧 | ① 无底箱(B=air)漏斗吸满前4格、槽4恒空且**不泄漏**；② 有底箱满箱转移 | ② 由新 C2 步骤6 覆盖；槽4锁定由步骤3 覆盖；**① 新方案未包含** | **重写替换**（见下方缺口） |

### ⚠ 覆盖缺口：无底箱不泄漏检查

旧 C1/C2 的阶段1 先把底箱设为空气（`setblock B air`），让漏斗吸满（C1 五格 / C2 前4格），断言 `item_entities count=0`——验证「下方无容器时 ejectItems 直接返回 false，不泄漏为掉落物」。新方案步骤1–2 与步骤6 全程底箱存在，**未复刻该场景**；A2（底箱铺满石头）、B1b 也不覆盖。

**处置（用户已确认）**：接受简化——新 C1/C2 全程底箱存在，不再守卫「无底箱不泄漏」场景。

### 删除时机（用户已确认，已执行）

先实现新 T1/T2/C1/C2，双端回归通过后删除 B1a/B4（旧 C1/C2 由重写替换），避免覆盖空档。
双端 14 项全绿后，`test_b1a.py`、`test_b4.py` 已移入回收站。

---

## 8. 风险与注意

1. **切换冷却必清待执行冷却**：config 改 C 后同刻 `cooldown` 置 0，否则旧倒计时拖延首周期。
2. **输出量验证必须隔离**：OUT>IN 时自然流动无法体现 OUT（输出循环 `!isEmpty()` 被存量截断），需预填 H≥OUT、清空 A 切断回填。
3. **C2 步骤3 前第5格须置红石块**：空分类格=不限种类，粉会照常输出，与预期相反。
4. **步骤6 前清除过滤器块**：否则 C2 漏斗终态残留第5格块，不满足「全空」。
5. 配置取值合法：输入/输出 1–64（4/8/16 在范围），冷却 1–1200（8/1/20 合法）。
6. 批次16 的多物品转移不改变格子选择逻辑，但快照须按「先合并 partial 堆、再空格」精确推演（本方案用「H 只放粉 + B 槽0满堆」技巧简化）。

---

## 9. 箱漏合并与命名规范化（第二、三轮变更）

10 个箱子+漏斗测试合并为 HOPPER（`test_hopper.py`），详细段设计见 `test_hopper.md`。段顺序与 tick 范围（失败明细按刻定位到段）：

| 段 | tick | 内容 | 源测试 |
|---|---|---|---|
| T | 0-67 | 冷却 8/1/20 × 先 IN8/OUT4 再 IN4/OUT8（交错，各段 tick 间隔不变） | T1+T2 |
| C1 | 68-198 | 关分类格子逻辑 + 满箱排空 | C1 |
| C2 | 199-329 | 开分类格子逻辑 + 满箱排空 | C2 |
| A1 | 330-386 | 非连续源槽 0/13/26 吸入顺序 | A1 |
| A2 | 387-402 | 每格可吸 k=0..4 + 全满不吸 | A2 |
| A4 | 403-440 | 输出节奏 + 吸整组实体 | A4 |
| B2 | 441-601 | 开分类 inventoryFull 两阶段 | B2 |
| B3 | 602-662 | 混合满仓 + 拒吸实体 | B3 |
| B1b | 663-698 | 下级无视上级分类 | B1b |

衔接要点：
- 所有段间切换用 `config` 动作；切冷却后同刻 `cooldown H=0` 清旧倒计时。
- A4/B3 需顶部开放：先 `clear` 容器再 `setblock air`，避免 setblock 洒落容器内容物污染实体计数；B2 前 `setblock chest` 恢复顶箱，B1b 前 `setblock hopper[facing=down]`。
- 每段起始动作自清理所需容器（如 A1 前 `clear_all`、B2 铺满石头覆盖、B3 `clear B`），段间布局兼容。
- 矿车测试无箱漏容器、且冷却配置不同（1 vs 20），不并入 HOPPER，保持独立；第三轮规范化命名：A3→**CART_TICK**（test_cart_tick.py）、B5→**CART_WINDOW**（test_cart_window.py）。