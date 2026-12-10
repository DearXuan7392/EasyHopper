# EasyHopper 游戏内测试方案（待审查）

> 状态：**待审查**。审查通过后按本文档执行，并在第 9 节记录实际结果。
> 适用版本：EasyHopper 3.2 / Minecraft 26.3 / Fabric 主测，NeoForge 可选回归（第 8 节）。
> 所有游戏刻（tick）预测均基于 26.3 反编译源码与模组 Mixin 逻辑推演，依据见第 2 节。

---

## 1. 目标与范围

在超平坦、和平、创造模式的单人世界中，用 `/easyhopper` 指令切换两组配置，验证：

**阶段 A（默认配置）**
- A1：上方箱子每一格的物品按正确游戏刻进入漏斗、再进入下方箱子（8 刻节奏、槽位顺序）。
- A2：漏斗 5 个格子每一格都能吸入物品；5 格全满时不再吸入。
- A3：漏斗矿车每游戏刻吸入 1 个掉落物（count=1 的实体）。
- A4：漏斗对掉落物的整组吸入；默认输出节奏（每 8 刻 1 个）。

**阶段 B（冷却 20 / 输入 4 / 输出 4 / 开启分类 / 矿车冷却 20）**
- B1a：分类漏斗只吸入、只输出与分类格相同的物品；其余物品留在源箱子。
- B1b：下方漏斗无视上方漏斗的分类限制吸取其前 4 格；分类格（第 5 格）永不被输出、也永不被下方漏斗吸取。
- B2：前 4 格满时不再吸入任何物品（含第 5 格为空、以及第 5 格有分类物两种情况）。
- B3：前 4 格全满红石粉 + 第 5 格红石块时，不吸入任何物品（包括红石块），也不输出红石粉。
- B4：冷却 20、单次输入 4、单次输出 4 的吞吐节奏。
- B5：漏斗矿车正确应用冷却 20（每 20 刻吸 1 个掉落物实体）。

不在本轮范围：指令本身的参数校验/权限测试（按用户要求，指令仅作为改配置手段）、配置文件 GUI、多人同步。

---

## 2. 机制依据（源码结论）

### 2.1 漏斗游戏刻模型

原版 `HopperBlockEntity.pushItemsTick`（26.3，L97-104）：每刻 `cooldownTime--`；降到 ≤0 时调用 `tryMoveItems`。
模组 `HopperBlockEntityMixin` 重写 `tryMoveItems`（L90-124）：

1. 不在冷却且漏斗未充能时，**先输出**：循环最多 `HOPPER_OUTPUT_COUNT` 次 `ejectItems`，原版每次调用只输出 **1 个**物品（取第一个可输出格）。
2. **再输入**：前 4/5 格未满时循环最多 `HOPPER_INPUT_COUNT` 次 `suckInItems`，每次从上方容器取 **1 个**物品（按槽位 0→26 顺序取第一个可取格）；上方无容器时吸取掉落物实体。
3. 有变化则 `setCooldown(8)`，经 `@ModifyVariable`（L61-72）改写为 `HOPPER_TRANSFER_COOLDOWN`。**无变化则不设冷却**，下一刻继续尝试（空闲漏斗每刻重试）。

结论：默认配置每 8 刻动作一次；冷却 20 时每 20 刻动作一次。动作刻序列为 T1、T1+冷却、T1+2×冷却…（T1 为冷却归零后的第一刻）。

另：原版 `tryMoveInItem`（L332-338）在物品进入**空漏斗**时会给该漏斗设置冷却（8 或 7，模组改写后为 冷却 或 冷却-1）。本方案中接收方为箱子时不受影响；B1 双漏斗链已通过错开冷却使时序与该规则一致。

### 2.2 分类规则（HOPPER_FILTERING=true）

- 第 5 格（索引 4）为分类格。`canPlaceItem`（Mixin L205-218）：索引 4 永远拒绝插入；其余格仅接受与分类格 `ItemStack.isSameItem`（**仅物品种类相同，忽略组件与数量**）的物品。分类格为空时视为无分类限制（但仍拒绝插入索引 4）。
- `isEmpty`/`inventoryFull`（L225-265）只看前 4 格；`inventoryFull` = 前 4 格全部达到最大堆叠。
- 输出：`ejectItems` 扫描范围重定向为前 4 格（L148-156），且与分类物不同的堆叠被视为空（L187-196）→ 不输出。
- 下方漏斗吸取：`tryTakeInItemFromSlot` 的 `getItem` 重定向（L126-139）仅在**源是漏斗且 slot==4** 时返回 EMPTY → 分类格不可被吸取；源漏斗前 4 格不受其自身分类限制，可被下方漏斗正常吸取。
- 手动放置（创造模式 GUI / `item replace` 指令）不走 `canPlaceItem`，可任意布置前 4 格内容。

### 2.3 漏斗矿车

26.3 原版 `MinecartHopper` **没有内部冷却**：每刻 `tryConsumeItems`，`consumedItemThisFrame` 限制每刻最多成功吸入 **1 个掉落物实体**（整组）。
模组 `MinecartHopperMixin`（L31-45）在 `tick` 头部用自有计数器门控：计数器初始 0，每刻 -1，≤0 时重置为 `HOPPER_MINECART_TRANSFER_COOLDOWN` 并放行原版 tick，否则**取消整个 tick**（含移动物理）。

结论：冷却 1 → 每刻放行（每刻吸 1 个实体）；冷却 20 → 第 1、21、41… 刻放行。计数器不随配置修改重置、不存档 → 阶段 B 需重新召唤矿车。

**吸入框**（源码 getItemsAtAndAbove L358-361）：`SUCK_AABB.move(levelX-0.5, levelY-0.5, levelZ-0.5)`，SUCK_AABB=box(0,0.6875,0,1,2,1)。矿车 levelX=cartX、levelY=cartY+0.5、levelZ=cartZ → 框为 x/z 各 ±0.5、**y ∈ [cartY+0.6875, cartY+2]**。
**落定问题**：召唤后矿车会下落到铁轨/支撑面，吸入框随 cartY 下移；冷却 20 时物理被门控、只在放行刻下落，落定更慢（约需 7 个放行刻）。因此 A3/B5 必须**先让矿车落定、读实际 cartY，再把掉落物放在 cartY+1.5**（框内），否则固定 y 的掉落物会移出吸入框导致漏吸。

### 2.4 掉落物吸入语义（原版，非模组改动）

- `addItem(Container, ItemEntity)`（L265-278）一次尝试吸入该实体的**整组**物品；装不下则部分吸入、剩余留在实体。
- 方块漏斗：`entityInside`（L448-454）在物品进入吸入框时立即调用 `tryMoveItems`，但模组 HEAD 仍检查 `!isOnCooldown()`（Mixin L103）→ **冷却中不会吸入**，只有冷却归零时才即时吸入。漏斗自身 tick 的 suckInItems 也会吸取吸入框（y∈[posY+0.6875, posY+2]）内的实体，掉落物**无需落地**、进入框内即被整组吸入。
- 因此“每刻吸 1 个物品”的测试必须使用 **count=1 的掉落物实体**；整组掉落物被一次吸完是预期行为。
- 同类掉落物实体相距 <0.5 格会**合并** → 测试用不同物品类型或逐个召唤避免合并。

---

## 3. 测试环境与执行工具

### 3.1 启动与世界

```powershell
# 项目根目录（Java 25，Gradle 按 AGENTS.md）
.\gradlew :fabric:runClient
```

- dev 运行时自带 MCTest 26.3.0.4（`fabric/build.gradle` localRuntime），启动后监听 `ws://127.0.0.1:25599/`。
- 世界：`world.list` 检查是否已有测试世界（名为 `EasyHopper Test`）；有则 `world.join`，无则创建：

```json
{"method":"world.create","params":{"name":"EasyHopper Test","flat":true,"gamemode":"creative","difficulty":"peaceful","cheats":true,"structures":false}}
```

- 创造+作弊 → 玩家权限等级 4，满足 `/easyhopper set` 的 GAMEMASTERS 要求（`PlayerUtil.hasPermissionToPushConfig`，ALLOW_OP_MODIFY 默认 true）。
- 超平坦地表默认在 **y=-60**（grass_block）。执行前先读 (0,-60,0) 确认；若不符，全部坐标按实际地表平移。
- 玩家传送到 **(-3, -59, -3)**（用户指定 -3,-3；y 取地表上方）。装置区在玩家 3 格外，创造模式玩家不会误吸掉落物。

### 3.2 MCTest RPC 驱动

MCTest 是 WebSocket JSON-RPC：发 `{id, method, params}`，收 `{id, result}` / `{id, error}`。
执行阶段在 `.temp/` 编写 Python 驱动脚本（conda dev 环境，`websocket-client`），封装：

| 封装函数 | 对应 RPC | 用途 |
|---|---|---|
| `cmd(text)` | `command {command, ticks:5}` | 执行任意指令并取回输出 |
| `freeze()` / `unfreeze()` | `time.freeze {full:true}` / `time.unfreeze` | 完全暂停/恢复服务器 tick |
| `step(n)` | `time.step {ticks:n}` | 精确推进 n 个完整服务器刻 |
| `block(x,y,z)` | `block {x,y,z}` | 读方块+完整 BE NBT（单人游戏读服务端，权威） |
| `entities(type)` | `entities {type, radius:32}` | 数掉落物实体、读其物品 |
| `tp(x,y,z)` | `teleport` | 传送 |

关键能力（已核实源码）：`time.freeze {full:true}` 跳过整个 `tickServer`，但**网络包照常处理** → 冻结期间可执行 setblock / item replace / summon / data modify；`time.step` 精确跑 N 个完整刻。这使所有“第多少刻出现什么结果”的断言完全确定。

### 3.3 断言方式

- 容器内容：`block` 返回 `blockEntity.nbt`（SNBT 字符串），解析 `Items:[{Slot:Nb, id:"minecraft:xxx", count:N}]` 与 `TransferCooldown`，逐格比对 id+count。
- 矿车内容：`cmd("data get entity @e[type=hopper_minecart,limit=1] Items")`。
- 矿车位置：`cmd("data get entity @e[type=hopper_minecart,limit=1] Pos")` → 解析 cartY，用于按 cartY+1.5 摆放掉落物（A3/B5）。
- 掉落物：`entities {type:"item"}` 计数并核对每个实体的 item/count。
- 每个断言点记录：目标刻、期望值、实际值、判定。任何不符 → 记录现场 NBT，暂停分析（区分模组缺陷与预测误差），未经确认不改代码。

### 3.4 指令长度限制

客户端指令上限 256 字符 → 不能用一条超长 `/data modify ... Items set value [...]` 铺满箱子。
改用**逐格** `/item replace block <pos> container.<N> with <item> <count>`（每条约 70 字符）；清空用 `/data remove block <pos> Items`。

---

## 4. 装置布局

竖直摆放；各列 x 间隔 2（中间空 1 格），两排 z=0 与 z=4。y 分层：

| 层 | y | 用途 |
|---|---|---|
| L0 | -59 | 底部箱子 / 铁轨 |
| L1 | -58 | 漏斗（朝下）/ 矿车 |
| L2 | -57 | 顶部箱子 / 双漏斗链的下漏斗 H1 |
| L3 | -56 | 双漏斗链的源箱子 |

```
        x=0      x=2      x=4      x=6      x=8
z=0   [A1]     [A2]     [A4]     [A3矿车]   —
z=4   [B1]     [B2]     [B3]     [B4]     [B5矿车]
```

| 编号 | 列坐标 (x,z) | 结构（自下而上） |
|---|---|---|
| A1 | (0,0) | 箱 B(-59) ← 漏斗 H(-58) ← 箱 A(-57) |
| A2 | (2,0) | 箱 B(-59，**全满**) ← 漏斗 H(-58) ← 箱 A(-57) |
| A4 | (4,0) | 箱 B(-59) ← 漏斗 H(-58)，**顶部开放**（无箱） |
| A3 | (6,0) | 铁轨(-59) + 漏斗矿车(6.5,-58,0.5)，上方开放 |
| B1 | (0,4) | 箱 C(-59) ← 漏斗 H2(-58) ← 漏斗 H1(-57) ← 箱 A(-56) |
| B2 | (2,4) | 箱 B(-59，**全满**) ← 漏斗 H(-58) ← 箱 A(-57) |
| B3 | (4,4) | 箱 B(-59，空) ← 漏斗 H(-58) ← 箱 A(-57) |
| B4 | (6,4) | 箱 B(-59) ← 漏斗 H(-58) ← 箱 A(-57) |
| B5 | (8,4) | 铁轨(-59) + 漏斗矿车(8.5,-58,4.5)，上方开放 |

箱子均为单箱（列间隔 ≥2，不会连成大箱）。漏斗统一 `minecraft:hopper[facing=down]`。

**通用准备**（建装置前，冻结状态下执行）：

```
/setworldspawn 0 -59 0
/tp @s -3 -59 -3
```

---

## 5. 阶段 A：默认配置

### 5.0 确认/恢复默认配置

```
/easyhopper get
/easyhopper set HOPPER_TRANSFER_COOLDOWN 8
/easyhopper set HOPPER_INPUT_COUNT 1
/easyhopper set HOPPER_OUTPUT_COUNT 1
/easyhopper set HOPPER_FILTERING false
/easyhopper set HOPPER_EXTRACT_COOLDOWN false
/easyhopper set HOPPER_MINECART_TRANSFER_COOLDOWN 1
```

`get` 回读确认 7 项均为默认值。随后 `time.freeze {full:true}`，开始建装置。

### A1 箱子每格 → 漏斗 → 下方箱子（8 刻节奏）

**布置** (0,0) 列三层；内容：

```
/item replace block 0 -57 0 container.0 with minecraft:redstone 2
/item replace block 0 -57 0 container.13 with minecraft:dirt 2
/item replace block 0 -57 0 container.26 with minecraft:gold_ingot 2
/data modify block 0 -58 0 TransferCooldown set value 0
```

漏斗 H 与箱 B 为空。

**推演**：动作刻 T1、T9、T17、T25、T33、T41、T49。每动作刻先输出 1 个（H 非空时）再吸入 1 个；吸入按箱 A 槽位 0→13→26 顺序。

**断言表**（累计 step 到目标刻后读 NBT；“H0”=漏斗槽 0，“B0”=箱 B 槽 0，余同）：

| 累计刻 | 箱 A | 漏斗 H | 箱 B |
|---|---|---|---|
| 8 | A0=1红石, A13=2泥土, A26=2金锭 | H0=1红石 | 空 |
| 16 | A0=0, A13=2泥土, A26=2金锭 | H0=1红石 | B0=1红石 |
| 24 | A13=1泥土, A26=2金锭 | H0=1泥土 | B0=2红石 |
| 32 | A13=0, A26=2金锭 | H0=1泥土 | B0=2红石, B1=1泥土 |
| 40 | A26=1金锭 | H0=1金锭 | B0=2红石, B1=2泥土 |
| 48 | A26=0 | H0=1金锭 | B0=2红石, B1=2泥土, B2=1金锭 |
| 56 | 空 | 空 | B0=2红石, B1=2泥土, B2=2金锭 |

**通过标准**：7 个断言点全部一致；物品顺序红石→泥土→金锭；相邻两次转移间隔恰为 8 刻。

### A2 漏斗每一格都能吸入 / 全满不吸

**布置** (2,0) 列；箱 B 铺满 27 格 ×64 石头（27 条 `item replace block 2 -59 0 container.N with minecraft:stone 64`，N=0..26），阻止输出。

**子用例 k=0..4**（每轮先重置）：

```
/data remove block 2 -58 0 Items
/data remove block 2 -57 0 Items
# 漏斗槽 0..k-1 各放 64 泥土（k=0 时不放）
/item replace block 2 -58 0 container.<i> with minecraft:dirt 64
/item replace block 2 -57 0 container.0 with minecraft:redstone_block 1
/data modify block 2 -58 0 TransferCooldown set value 0
```

step 1 → **断言**：红石块进入漏斗**槽 k**（前 k 格已满且不可合并，只能落第 k+1 格）；箱 A 空；箱 B 不变。

**子用例 full**：漏斗 5 格全放 64 泥土，箱 A 槽 0=1 红石块，冷却 0；step 10 → **断言**：无任何变化（原版 inventoryFull 检查全部 5 格）。

**通过标准**：k=0..4 红石块分别落在槽 0..4；full 用例 10 刻内零转移。

### A3 漏斗矿车每刻吸 1 个（冷却 1）

**先让矿车落定**（召唤后矿车下落到铁轨，吸入框随之下移；必须先落定再放掉落物，否则掉落物移出吸入框漏吸）：

```
/setblock 6 -59 0 minecraft:rail
/summon hopper_minecart 6.5 -58 0.5
```

step 20 → 矿车落定。读 `data get entity @e[type=hopper_minecart,limit=1] Pos` 记实际 **cartY**（约 -58.875）。吸入框 y∈[cartY+0.6875, cartY+2]（见 2.3）。

**在落定后的吸入框内**召唤 4 个**不同物品**的 count=1 实体（NoGravity 悬停，避免同类合并），y 统一取 **cartY+1.5**（稳落框内），z 错开避免重叠：

```
/summon item 6.3 <cartY+1.5> 0.4 {Item:{id:"minecraft:redstone",count:1},NoGravity:1b,Motion:[0d,0d,0d]}
/summon item 6.5 <cartY+1.5> 0.5 {Item:{id:"minecraft:dirt",count:1},NoGravity:1b,Motion:[0d,0d,0d]}
/summon item 6.7 <cartY+1.5> 0.6 {Item:{id:"minecraft:cobblestone",count:1},NoGravity:1b,Motion:[0d,0d,0d]}
/summon item 6.5 <cartY+1.5> 0.7 {Item:{id:"minecraft:sand",count:1},NoGravity:1b,Motion:[0d,0d,0d]}
```

（`<cartY+1.5>` 由驱动脚本按实测 cartY 计算填入。）

**断言**（放置掉落物后重新计刻，每次 step 1）：

| 累计刻 | 剩余实体数 | 矿车物品数 |
|---|---|---|
| 1 | 3 | 1 |
| 2 | 2 | 2 |
| 3 | 1 | 3 |
| 4 | 0 | 4 |

矿车内容用 `data get entity @e[type=hopper_minecart,limit=1] Items` 核对（4 种物品各 1）。

**通过标准**：每刻恰好消耗 1 个实体，不多吸；4 刻吸完。

### A4 掉落物整组吸入 + 默认输出节奏

**布置** (4,0)：漏斗 H(-58) + 箱 B(-59)，顶部开放。

**A4a 输出节奏**：

```
/item replace block 4 -58 0 container.0 with minecraft:redstone 64
/data modify block 4 -58 0 TransferCooldown set value 0
```

| 累计刻 | 漏斗 H0 | 箱 B0 |
|---|---|---|
| 8 | 63 | 1 |
| 16 | 62 | 2 |
| 24 | 61 | 3 |

（每 8 刻输出 1 个；整组 64 个需 512 刻，抽验前 3 次即可。）

**A4b 整组吸入**：重置 H、B 为空，冷却 0：

```
/data remove block 4 -58 0 Items
/data remove block 4 -59 0 Items
/data modify block 4 -58 0 TransferCooldown set value 0
/summon item 4.5 -56.0 0.5 {Item:{id:"minecraft:redstone",count:64},Motion:[0d,0d,0d]}
```

step 5 → **断言**：实体消失，H0=64 红石（**整组一次吸入**），B 空。
（掉落物进入吸入框 y∈[-57.3125,-56.0] 后由漏斗 tick 的 suckInItems→addItem 整组吸入，约第 2 刻完成，无需落地；取 step 5 避开第 9/10 刻的首次输出。）
随后重置冷却，消除吸入时刻浮动的影响：

```
/data modify block 4 -58 0 TransferCooldown set value 0
```

再 step 8 → **断言**：B0=1，H0=63（重置后第 1 刻输出 1 个，随后进入 8 刻冷却，8 刻内恰好输出 1 次）。

**通过标准**：整组吸入成立；输出节奏 8 刻/个。

---

## 6. 阶段 B：修改配置

### 6.0 切换配置

```
/easyhopper set HOPPER_TRANSFER_COOLDOWN 20
/easyhopper set HOPPER_INPUT_COUNT 4
/easyhopper set HOPPER_OUTPUT_COUNT 4
/easyhopper set HOPPER_FILTERING true
/easyhopper set HOPPER_MINECART_TRANSFER_COOLDOWN 20
/easyhopper get
```

回读确认 5 项生效（HOPPER_EXTRACT_COOLDOWN 保持 false）。
注意：既有漏斗的 `TransferCooldown` 残留值不会因配置修改而重置 → 每个用例显式 `data modify` 归位；矿车计数器不重置 → B5 重新召唤。

### B1a 分类选择性（只吸/只输红石块）

**布置** (0,4) 四层：箱 A(-56)、H1(-57)、H2(-58)、箱 C(-59)。

```
/item replace block 0 -56 4 container.0 with minecraft:redstone_block 8
/item replace block 0 -56 4 container.1 with minecraft:dirt 8
/item replace block 0 -56 4 container.2 with minecraft:redstone 8
/item replace block 0 -57 4 container.4 with minecraft:redstone_block 1
/data modify block 0 -57 4 TransferCooldown set value 0
/data modify block 0 -58 4 TransferCooldown set value 10
```

H1 分类格=红石块；H2 无分类（槽 4 空）。**冷却错开 10 刻**，规避同刻内两个漏斗 BE 的 tick 顺序不确定性：
H1 动作刻 T1、T21、T41；H2 动作刻 T10、T30、T50。

**推演**：
- T1：H1 吸 4 个红石块（A0: 8→4）；泥土/红石粉被 canPlaceItem 拒绝。
- T10：H2 从 H1 吸 4 个红石块（H1 槽 0→0，H2 槽 0=4）。
- T21：H1 再吸 4 个（A0: 4→0）。
- T30：H2 输出 4 个到 C（C0=4），再吸 4 个（H1→0，H2=4）。
- T41：H1 无可吸物（A0 空，泥土/红石粉不匹配）→ 空闲。
- T50：H2 输出 4 个（C0=8），无可吸 → 结束。

**断言表**：

| 累计刻 | 箱 A | H1 | H2 | 箱 C |
|---|---|---|---|---|
| 5 | A0=4红石块, A1=8泥土, A2=8红石粉 | 槽0=4红石块, 槽4=1红石块 | 空 | 空 |
| 15 | A0=4 | 槽0=0, 槽4=1红石块 | 槽0=4红石块 | 空 |
| 25 | A0=0, A1=8泥土, A2=8红石粉 | 槽0=4红石块, 槽4=1红石块 | 槽0=4红石块 | 空 |
| 35 | 同上 | 槽0=0, 槽4=1红石块 | 槽0=4红石块 | C0=4红石块 |
| 55 | A1=8泥土, A2=8红石粉（始终未动） | 仅槽4=1红石块 | 空 | C0=8红石块 |

**通过标准**：全程只有红石块移动；泥土 8、红石粉 8 始终留在箱 A；H1 槽 4 的分类红石块始终为 1 个（未被输出/吸取）；节奏符合 20 刻。

### B1b 下方漏斗无视上级分类 + 分类格保护

同列重置（B1a 之后）：

```
/setblock 0 -56 4 minecraft:air
/data remove block 0 -57 4 Items
/data remove block 0 -58 4 Items
/data remove block 0 -59 4 Items
/item replace block 0 -57 4 container.0 with minecraft:dirt 4
/item replace block 0 -57 4 container.4 with minecraft:redstone_block 1
/data modify block 0 -57 4 TransferCooldown set value 0
/data modify block 0 -58 4 TransferCooldown set value 10
```

H1 前 4 格只有泥土（与分类物红石块**不同**，手动放置绕过 canPlaceItem）；H1 顶部为空气。

**推演**：H1 每刻尝试：泥土不匹配分类 → 视为空，不输出；槽 4 不参与输出；上方无容器无实体 → 不吸；无变化不设冷却。H2 在 T10 从 H1 **槽 0** 吸走 4 泥土（下方吸取不受上级分类限制；槽 4 被重定向隐藏，吸不到红石块）；T30 输出 4 泥土到箱 C。

**断言表**：

| 累计刻 | H1 | H2 | 箱 C |
|---|---|---|---|
| 15 | 槽0=0, 槽4=1红石块 | 槽0=4泥土 | 空 |
| 35 | 槽0=0, 槽4=1红石块 | 空 | C0=4泥土 |

**通过标准**：泥土被下方漏斗吸走并送达箱 C（无视上级分类）；H1 槽 4 红石块全程不动（既不被输出也不被吸取）。

### B2 前 4 格满 → 不吸入（第 5 格空 / 有分类物）

**布置** (2,4) 三层；箱 B 铺满 27×64 石头（同 A2，阻止输出）。

**B2a 第 5 格为空**：

```
/data remove block 2 -58 4 Items
/item replace block 2 -58 4 container.0 with minecraft:dirt 64
/item replace block 2 -58 4 container.1 with minecraft:dirt 64
/item replace block 2 -58 4 container.2 with minecraft:dirt 64
/item replace block 2 -58 4 container.3 with minecraft:dirt 64
/item replace block 2 -57 4 container.0 with minecraft:redstone_block 64
/data modify block 2 -58 4 TransferCooldown set value 0
```

step 40 → **断言**：漏斗槽 4 仍为空；箱 A 仍 64 红石块；箱 B 不变。
（inventoryFull 只看前 4 格 → 满 → 不吸；且 canPlaceItem 本就拒绝槽 4。）

**B2b 第 5 格有分类物且前 4 格满（匹配物）**：

```
/data remove block 2 -58 4 Items
# 槽 0..3 各 64 红石块，槽 4 = 1 红石块
/item replace block 2 -58 4 container.<0..3> with minecraft:redstone_block 64
/item replace block 2 -58 4 container.4 with minecraft:redstone_block 1
/data modify block 2 -58 4 TransferCooldown set value 0
```

step 40 → **断言**：零转移（即使上方全是匹配的红石块，满则不吸）。

**通过标准**：两子用例 40 刻内无任何物品移动。

### B3 满红石粉 + 分类红石块 → 不吸不输

**布置** (4,4) 三层，箱 B 空：

```
# 漏斗槽 0..3 各 64 红石粉，槽 4 = 1 红石块
/item replace block 4 -58 4 container.<0..3> with minecraft:redstone 64
/item replace block 4 -58 4 container.4 with minecraft:redstone_block 1
/item replace block 4 -57 4 container.0 with minecraft:redstone_block 64
/item replace block 4 -57 4 container.1 with minecraft:redstone 64
/data modify block 4 -58 4 TransferCooldown set value 0
```

step 40 → **断言**：漏斗、箱 A 完全不变；箱 B 始终空。
（前 4 格满 → 不吸，红石块也不吸；红石粉不匹配分类 → 视为空 → 不输出；槽 4 不参与输出。）

**B3b 掉落物也不吸**（临时移除顶部箱子使漏斗顶开放，才能真正测试满仓拒吸掉落物；否则上方有箱子时漏斗只从箱子吸取、根本不尝试吸实体）：

```
/setblock 4 -57 4 minecraft:air
/summon item 4.5 -56.0 4.5 {Item:{id:"minecraft:redstone_block",count:1},Motion:[0d,0d,0d]}
```

step 20 → **断言**：该实体仍存在（1 个，落在漏斗上），漏斗内容不变（前 4 格满 → inventoryFull → 不吸；红石块虽匹配分类也被拒），箱 B 空。随后 `/kill @e[type=item]`。

**通过标准**：40+20 刻零转移；匹配分类的掉落物同样被拒。

### B4 冷却 20 / 输入 4 / 输出 4 吞吐

**布置** (6,4) 三层（漏斗槽 4 空 → 分类开启但无分类物 = 不限种类）：

```
/item replace block 6 -57 4 container.0 with minecraft:cobblestone 16
/data modify block 6 -58 4 TransferCooldown set value 0
```

**推演**：动作刻 T1、T21、T41、T61、T81。T1 只吸 4（空漏斗无输出）；其后每动作刻输 4 吸 4；T81 输完最后 4 个。

**断言表**：

| 累计刻 | 箱 A0 | 漏斗 H0 | 箱 B0 |
|---|---|---|---|
| 10 | 12 | 4 | 0 |
| 30 | 8 | 4 | 4 |
| 50 | 4 | 4 | 8 |
| 70 | 0 | 4 | 12 |
| 90 | 0（空） | 0（空） | 16 |

**通过标准**：每 20 刻一批、每批 4 个；中间刻（如 15、25）状态与上一断言点相同（无额外转移）。

### B5 漏斗矿车冷却 20

**先清旧矿车并落定**（冷却 20 时 Mixin 取消整个 tick 含物理，矿车只在放行刻下落，落定约需 7 个放行刻≈140 刻；故先 step 160 充分落定并对齐相位）：

```
/kill @e[type=hopper_minecart]
/setblock 8 -59 4 minecraft:rail
/summon hopper_minecart 8.5 -58 4.5
```

step 160 → 矿车落定。读 `data get entity @e[type=hopper_minecart,limit=1] Pos` 记 **cartY**。160=8×20，放行刻 T1/21/…/141，故 **step 160 后的下一刻恰为放行刻**。掉落物统一放 **cartY+1.5**（吸入框内，见 2.3/A3）。

**逐个**召唤 count=1 实体（不同物品避免合并），验证放行刻吸入 + 冷却窗口内不吸：

| 步骤 | 指令/动作 | 断言 |
|---|---|---|
| 1 | 召唤红石×1 于 (8.5, cartY+1.5, 4.5)（NoGravity）；step 1 | 实体 0，矿车 1 物品（放行刻吸入） |
| 2 | 召唤泥土×1；step 19 | 实体仍 1，矿车仍 1（冷却窗口内未吸） |
| 3 | step 1 | 实体 0，矿车 2 物品（下一放行刻吸入） |
| 4 | 召唤圆石×1；step 20 | 实体 0，矿车 3 物品 |
| 5 | 召唤沙子×1；step 20 | 实体 0，矿车 4 物品 |
| 6 | 召唤沙砾×1；step 20 | 实体 0，矿车 5 物品 |

**通过标准**：吸入只发生在放行刻（间隔 20 刻）；步骤 2 的 19 刻窗口内实体悬停不丢；每次恰吸 1 个实体。

---

## 7. 清理与配置恢复

```
/kill @e[type=item]
/kill @e[type=hopper_minecart]
/easyhopper set HOPPER_TRANSFER_COOLDOWN 8
/easyhopper set HOPPER_INPUT_COUNT 1
/easyhopper set HOPPER_OUTPUT_COUNT 1
/easyhopper set HOPPER_FILTERING false
/easyhopper set HOPPER_MINECART_TRANSFER_COOLDOWN 1
/easyhopper get
```

`time.unfreeze`，保存退出。装置方块保留在世界中供人工复查。
**注意**：`/easyhopper set` 会持久化配置文件（ConfigManager.save），必须恢复默认，避免污染后续开发运行。

---

## 8. 可选：NeoForge 回归

逻辑在 common/ 共享，但双加载器 Mixin 应用环境不同。建议 Fabric 全量通过后，用同一脚本对 `:neoforge:runClient` 重跑关键用例：**A1、A3、B1a、B3、B5**（覆盖节奏、矿车、分类、满仓拒吸）。NeoForge 的 runs/ 目录独立，世界与配置互不影响。是否执行由审查时决定。

---

## 9. 执行顺序与结果记录

执行顺序：准备 → A1 → A2 → A4 → A3 → 切配置 → B1a → B1b → B2 → B3 → B4 → B5 → 恢复默认 →（可选 NeoForge）。

驱动脚本与原始断言日志放 `.temp/`；结果汇总写入本文档副本或单独报告。记录模板：

| 用例 | 断言点 | 期望 | 实际 | 判定 |
|---|---|---|---|---|
| A1 | T8 | H0=1红石 | | |
| … | | | | |

失败处理：保留现场（冻结+NBT 快照），先核对预测推演是否有误，再判定模组缺陷；**未经用户确认不修改代码**。

---

## 10. 已知风险与说明

1. **同刻 BE 顺序**：同一游戏刻内多个漏斗的 tick 顺序不保证。双漏斗链（B1）用冷却错开 10 刻规避；单漏斗用例不受影响。
2. **掉落物合并**：同类实体近距离会合并成整组。A3 用 4 种不同物品；B5 逐个召唤。
3. **整组吸入是原版语义**：count>1 的掉落物被一次吸完属预期，不是缺陷；“每刻 1 个”仅对 count=1 实体成立。
4. **矿车计数器与落定**：@Unique 字段不存档、不随配置重置，阶段 B 必须重新召唤；召唤后矿车下落使吸入框移动（冷却 20 时下落仅在放行刻），A3/B5 先 step 落定再按实测 cartY+1.5 放掉落物。
5. **配置持久化**：set 即写盘，结束必须恢复默认。
6. **地表高度**：坐标假设超平坦地表 y=-60，执行前验证，不符则整体平移。
7. **指令 256 字符上限**：铺满箱子用逐格 item replace（27 条），不用超长 data modify。
8. **接收冷却**：物品进入空漏斗会触发原版接收冷却（2.1 节），B1 时序推演已包含该规则；若实测偏差优先检查此处。