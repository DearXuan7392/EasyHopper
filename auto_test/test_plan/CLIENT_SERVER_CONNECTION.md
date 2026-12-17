# 客户端—服务端连接/权限测试方案

本方案覆盖"配置修改权限"的四项要求，并落实命令注册架构约束。被测代码分布在
`common/`，Fabric/NeoForge 仅做平台接入。测试分两个脚本：

| 脚本 | 场景 | 覆盖要求 |
|---|---|---|
| `run_server_control.py` | 专用服务端 + 客户端直连 | 1、2、4，以及命令架构 |
| `run_lan_test.py` | 单人世界 `/publish` + 第二客户端直连（LAN） | 3、4 |

两者都通过 MCTest 的 WebSocket JSON-RPC 驱动真实 dev 客户端/服务端，黑盒观察命令反馈、
配置回读与 GUI 控件状态，不修改被测源码。

---

## 1. 权限模型（源码依据）

三条修改配置的入口共用同一个判定：

```
PlayerUtil.hasPermissionToPushConfig(player)
  = player.permissions().hasPermission(HasCommandLevel(GAMEMASTERS))  // 权限等级 ≥ 2
    && ServerConfig.INSTANCE.ALLOW_OP_MODIFY
```

| 入口 | 调用点 | 权限校验 |
|---|---|---|
| `/easyhopper set`（玩家） | `EasyHopperCommand.applyConfigValue` → `checkModifyPermission` | `source.getPlayer()!=null` 时走 `hasPermissionToPushConfig`，无权限发 `no_permission` |
| `/easyhopper set`（控制台） | 同上 | `source.getPlayer()==null` 直接放行（注释：Console is server-level authority） |
| GUI 保存（C2S `ConfigSyncPayload`） | `ServerConfigHandler.applyConfigFromPlayer` | `hasPermissionToPushConfig`，不足则拒绝并告警 |
| GUI 只读态（S2C `ConfigSyncPayload.hasPermission`） | `FabricEntryPoint`/`NeoForgeEntryPoint` 的 config_request 处理 | 服务端按同一函数计算后下发；客户端 `EasyHopperConfigScreen` 据此设置控件 `editable` |

结论：指令与 GUI 走**同一**校验函数；控制台是唯一绕过点（设计如此，后台无需权限）。

LAN 房主是集成服务器 owner（权限等级 4），天然满足 GAMEMASTERS，故可自由改；LAN 访客
非 OP（等级 0），在 `ALLOW_OP_MODIFY=true` 下仍被拒——与 README 的
"LAN Host 可自由改、其他玩家需管理员"一致。

---

## 2. 命令注册架构（补充要求）

约束：**命令只注册在服务端，客户端无需注册；服务端命令树自动下发客户端并支持补全。**

源码符合：

- Fabric：`FabricEntryPoint` 通过 `CommandRegistrationCallback` 注册到服务端 dispatcher；
- NeoForge：`NeoForgeEntryPoint.GameBusEvents.onRegisterCommands`（`RegisterCommandsEvent`）注册；
- 两个客户端入口（`FabricClientEntryPoint`/`NeoForgeClientEntryPoint`）只注册网络包与 GUI，不注册命令；
- 补全由 `EasyHopperCommand.SUGGEST_KEYS`（反射枚举 `@EasyConfig` 字段）提供，随原版命令树同步到客户端。

测试验证（`run_command_delivery_phase`，`run_server_control.py`）：

1. 服务端控制台 `easyhopper get` 有正常输出 → 命令注册在服务端 dispatcher；
2. 客户端聊天框输入唯一前缀 `/easyhopper set HOPPER_TRANSFER_` 后按 tab，
   `snapshot` 读取输入框文本应补全为 `HOPPER_TRANSFER_COOLDOWN` → 命令树已下发客户端、补全生效。
   用唯一前缀规避多候选时的 tab 循环。

---

## 3. 要求到用例映射

### 要求 1：服务端后台指令无需权限

`run_server_control.py` 的 `run_console_authority_phase`：

- 在玩家被 deop 之后，用**服务端控制端口**执行 `easyhopper set HOPPER_TRANSFER_COOLDOWN 9`，
  断言 `success=true` 且 `get` 回读为 9；随后复位为 8。
- 与"非 OP 玩家指令被拒"形成对照：同一时刻普通玩家无权、控制台有权，证明控制台绕过校验。

### 要求 2：玩家通过指令或 GUI 改配置需管理员权限

- 指令：`run_permission_phase` 原本已覆盖——OP 执行 set 成功并回读生效；deop 后 set 收到
  `no_permission` 提示且回读未变。
- GUI：`run_gui_permission_phase` 新增——op/deop 后分别打开配置界面，`snapshot` 读取 boolean
  配置行的 `CycleButton.active`：OP 时至少一个 active（可编辑），非 OP 时全部 inactive（只读）。

### 要求 3：局域网仅房主可改

`run_lan_test.py`：

- host 创建单人世界并 `/publish`，解析输出中的 LAN 端口；guest 用 `connect localhost:<port>` 加入；
- 房主执行 set 成功并回读生效；房主 GUI 可编辑；
- 访客执行 set / set default 均被拒，房主回读确认配置未被改动；访客 GUI 只读；
- 指令与 GUI 结论做一致性对照。

### 要求 4：指令直通服务端、共用权限校验

- 指令经 `connection.sendCommand` 直达服务端执行（不走客户端本地逻辑）；
- `run_gui_permission_phase` 与 `run_lan_test.py` 各有一条"共用校验"对照断言：指令路径的
  成功/拒绝结论应等于 GUI 路径的可编辑/只读结论。两者一旦分叉即说明校验被复制出第二份实现。

---

## 4. 关键技术细节

- **GUI 权限信号**：配置界面的提示文字是 `graphics.text` 直接绘制，不在 widget 树中，不能作为
  断言依据。可靠信号是配置行控件的 `active`：`EasyHopperConfigScreen` 中
  `editable = !waitingSync && canModifyInGame() && hasPermission`，boolean 行 `CycleButton.active`
  直接取该值。测试统计 `type=="cycle"` 控件的 `active` 数量：`ALLOW_OP_MODIFY` 因
  `canModifyInGame=false` 恒定 inactive，不计入，故"至少一个 active"即代表有权限。
- **同步等待**：打开配置界面会先发 `config_request`，控件在 S2C 到达后重建。测试轮询 `snapshot`
  直到出现 cycle 控件（最多 12s），避免在 syncing 态误判。
- **GUI 导航**：`pause(ESC) → Mods 按钮 → EasyHopper 条目 → 配置界面`，按文本子串宽松匹配以兼容
  `en_us`/`zh_cn`。ModMenu（Fabric）与 NeoForge 内置 Mods 界面流程一致；若 UI 结构变化，
  失败诊断会附带控件树便于校准 `open_config_gui`。
- **命令补全**：MCTest `key(key="tab")` + `type()` + `snapshot()` 读取聊天输入框（`type=="textbox"`）文本。

---

## 5. 已知限制

1. **不实际修改被测源码**：所有验证为黑盒。权限模型与命令架构的"共用代码"结论由源码核对 +
   行为一致性对照共同支撑，并非注入探针直接观测。
2. **GUI 导航依赖 UI 结构**：不同 MC 版本/语言的按钮文本可能变化；失败时以控件树诊断，需按实际
   调整匹配串。这是 GUI 自动化的固有脆弱点。
3. **tab 补全新候选循环**：若前缀不唯一，首次 tab 可能只显示候选列表而不填入文本。测试用唯一前缀
   `HOPPER_TRANSFER_` 规避；若新增以该前缀开头的配置项需同步调整。
4. **LAN 端口解析**：从 `/publish` 输出正则提取端口，兼容 `port`/`端口` 与纯数字兜底。若原版文本
   格式变化，解析可能取到错误数字，断言 `1024<=port<=65535` 只能部分防护。
5. **同加载器双客户端共用 runs/client**：LAN 的 host/guest 同属一个加载器、共用运行目录，仅控制端口
   不同。两个进程对 options.txt 的写入可能互相覆盖（仅图形设置），不影响配置权限测试。
6. **配置持久化**：`/easyhopper set` 与 GUI 保存都会写盘。脚本结束前用 `set default` 恢复默认值；
   若中途崩溃需手动恢复 `runs/*/config/easyhopper.yml`。

---

## 6. 运行方式

在仓库根目录，使用 conda `dev` 环境（需已装 `websocket-client`）：

```bash
# 专用服务端场景（要求 1/2/4 + 命令架构）
python auto_test/run_server_control.py
python auto_test/run_server_control.py --loader fabric   # 单加载器

# LAN 场景（要求 3/4）
python auto_test/run_lan_test.py
python auto_test/run_lan_test.py --loader neoforge

# 全量（先跑 run_all.py 单机行为，再跑上面两个）
python auto_test/run_all.py
```

端口规划（避开冲突）：`run_all.py` 用 25599–25619；两个服务端脚本从 25620 起自动分配控制端口
与 LAN 端口，跳过保留段。启动阶段串行以规避 gradle 配置阶段并发冲突，测试阶段并行（纯 RPC）。

输出：每加载器一张检查表，逐项打印期望/实际；仅失败项展开日志。退出码 0 表示全部通过。
