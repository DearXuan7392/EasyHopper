"""EasyHopper 服务端控制(专用服务端多人联机)测试。

与 run_all.py 的单人世界测试互补: 本脚本为每个加载器独立启动一套
"专用服务端 + 客户端", 客户端经 Direct Connection 连接到各自服务端, 验证:

  1. 管理员(OP): 玩家可用 /easyhopper set 修改服务端配置, 且修改真实生效
     (控制台 get 确认);
  2. 非管理员: /easyhopper set 被拒绝(收到无权限提示), 服务端配置保持不变;
  3. 修改生效: 漏斗 slot0 放 1 个红石粉、分类格 slot4 放 1 个红石块,
     服务端冻结步进 60 刻后下方箱子无输出(分类过滤拦截非匹配物品)。

用法:
    python auto_test/run_server_control.py                  # fabric + neoforge 并行
    python auto_test/run_server_control.py --loader fabric  # 只测一个加载器

端口分配: 启动时自动查找可用端口(每加载器一套: 服务端控制口/游戏端口/客户端控制口),
并避开其他工具的固定端口段: MCTest 默认服务端控制口 25598、run_all.py/MCP 的
客户端扫描段 25599-25619、Minecraft 默认游戏/查询/RCON 端口。启动前会退出本模组
在候选端口段内遗留的 MCTest 进程(上次运行异常退出时), 非本模组进程不动。

实现前提:
    - 服务端 MCTest 控制端口无环境变量入口, 只能经 JVM 属性 mctest.serverPort
      指定; fabric/neoforge 的 build.gradle 支持 -PmctestServerPort 注入,
      本脚本启动服务端时传入;
    - 开发服务端默认会把加入的玩家自动 op(mctest.autoOp=true), 本脚本不依赖
      该行为: 用控制台 op/deop 显式控制并轮询 players 确认;
    - 服务端启动前写入 eula.txt、server.properties(独立超平坦世界, 不随世界
      暂停)与默认 easyhopper 配置; 测试结束后用控制台 set default 恢复默认。

失败处理: 进程退出/连接中断立即判失败并打印日志尾部; 任一加载器失败不影响另一端。

Gradle 并发约束: 同一项目两个 gradle 进程在配置阶段会冲突(Cannot snapshot output
property), 因此启动阶段串行(一个进程完全就绪后再拉起下一个); 就绪后的 gradle
处于执行阶段, 与后续配置中的 gradle 并存无冲突(与 run_all.py 复用模式一致)。
"""
import argparse
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

import framework as fw
from run_all import ensure_vulkan, kill_tree, wait_launch, wait_ports_closed

if os.name == "nt":
    # 进度符号(✔ 等)超出 GBK 范围, 强制 UTF-8
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass

ROOT = os.path.dirname(fw.HERE)
LOGDIR = os.path.join(ROOT, "build", "mctest-logs")

# 端口自动分配(在 main 中按需填充): 控制口/游戏端口各占一个候选段, 互不重叠;
# 候选段起始于 25620, 避开 MCTest 默认服务端口 25598 与 run_all.py/MCP 的
# 客户端扫描段 25599-25619, 也低于 Windows 动态端口段(49152+), 不与临时端口冲突
CTL_PORT_BASE = 25620       # 服务端/客户端 MCTest 控制端口候选段起点
GAME_PORT_BASE = 25720      # 服务端游戏端口(server.properties server-port)候选段起点
PORT_SCAN_SPAN = 80         # 每段搜索宽度
RESERVED_PORTS = set(range(25565, 25576)) | set(range(25598, 25620))

SERVER_CTL_PORT = {}        # {loader: 控制端口}, allocate_ports() 填充
CLIENT_CTL_PORT = {}        # {loader: 控制端口}, allocate_ports() 填充
GAME_PORT = {}              # {loader: 游戏端口}, allocate_ports() 填充

SERVER_STARTUP_TIMEOUT = 300   # 服务端启动上限(含可能的首次世界生成)
CLIENT_STARTUP_TIMEOUT = 240   # 客户端启动上限(双端并行启动留出余量)
CONNECT_TIMEOUT_MS = 180000    # 客户端连服超时
EFFECT_TICKS = 60              # 生效验证的冻结步进刻数

LEVEL_NAME = "easyhopper_server_test"
AIR_IDS = {"minecraft:air", "minecraft:cave_air", "minecraft:void_air"}

# ModConfig 默认值(全键写入, 避免 ConfigManager.load 判定缺键后重写文件)
DEFAULT_CONFIG_YAML = """\
# EasyHopper Configuration File (reset by auto_test/run_server_control.py)

ALLOW_OP_MODIFY: true
HOPPER_EXTRACT_COOLDOWN: false
HOPPER_FILTERING: false
HOPPER_INPUT_COUNT: 1
HOPPER_MINECART_TRANSFER_COOLDOWN: 1
HOPPER_OUTPUT_COUNT: 1
HOPPER_TRANSFER_COOLDOWN: 8
"""

# /easyhopper set 的命令反馈(客户端语言可能是 en_us 或 zh_cn, 两者都匹配)
SET_SUCCESS_MARKERS = ("Configuration updated", "配置已修改")
NO_PERMISSION_MARKERS = ("You do not have permission to modify the EasyHopper configuration",
                         "你没有修改 EasyHopper 配置的权限")

# server.properties 统一 patch: 独立超平坦世界, 不随空场暂停, 和平创造
SERVER_PROPS_PATCH = {
    "level-name": LEVEL_NAME,
    "level-type": "minecraft\\:flat",
    "online-mode": "false",
    "enforce-secure-profile": "false",
    "pause-when-empty-seconds": "0",
    "gamemode": "creative",
    "difficulty": "peaceful",
    "spawn-protection": "0",
}

PRINT_LOCK = threading.Lock()


def log(loader, msg):
    with PRINT_LOCK:
        print(f"[{loader}] {msg}")


class CheckList:
    """单个加载器的检查项收集器。"""

    def __init__(self):
        self.items = []

    def add(self, phase, desc, expected, actual, ok):
        self.items.append({"phase": phase, "desc": desc, "expected": expected,
                           "actual": actual, "ok": bool(ok)})

    def all_ok(self):
        return bool(self.items) and all(c["ok"] for c in self.items)


# --------------------------------------------------------------------------- RPC
def connect_mc(port, timeout=8):
    return fw.MC(url=f"ws://127.0.0.1:{port}/", timeout=timeout)


def srv_cmd(srv, text, ticks=0):
    """服务端控制台命令(全权限)。返回 (success, 输出文本)。"""
    r = srv.call("command", command=text, ticks=ticks)
    out = "\n".join(str(l) if isinstance(l, str) else l.get("text", "")
                    for l in (r.get("output") or []))
    return bool(r.get("success")), out


def cli_cmd(cli, text, ticks=10):
    """以客户端玩家身份执行命令。返回聊天捕获文本。"""
    r = cli.call("command", command=text, ticks=ticks)
    return "\n".join(l.get("text", "") for l in (r.get("output") or []))


# --------------------------------------------------------------------------- 进程与端口
def has_easyhopper(st):
    """status 的 mods 列表是否含本模组(用于区分本脚本与其他项目的 MCTest 进程)。"""
    return "easyhopper" in json.dumps(st.get("mods") or [])


def port_free(port, host="127.0.0.1"):
    """探测端口当前是否可监听。控制口(MCTest 绑定 127.0.0.1)与控制端口同 host;
    游戏端口(Minecraft 空 server-ip 时绑定通配)传 host='0.0.0.0' 更严格。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def find_free_ports(count, base, host="127.0.0.1"):
    """从 base 起向上找 count 个可用端口(跳过保留段与已占用端口), 升序返回。"""
    found = []
    for port in range(base, base + PORT_SCAN_SPAN):
        if len(found) >= count:
            break
        if port in RESERVED_PORTS or not port_free(port, host):
            continue
        found.append(port)
    if len(found) < count:
        raise RuntimeError(f"在 {base}~{base + PORT_SCAN_SPAN - 1} 内未找到 "
                           f"{count} 个可用端口(已跳过保留段)")
    return found


def allocate_ports(loaders):
    """为每个加载器自动分配互不冲突的端口: 服务端控制口/客户端控制口/游戏端口。
    结果写入模块级 SERVER_CTL_PORT/CLIENT_CTL_PORT/GAME_PORT。"""
    ctls = find_free_ports(len(loaders) * 2, CTL_PORT_BASE, host="127.0.0.1")
    games = find_free_ports(len(loaders), GAME_PORT_BASE, host="0.0.0.0")
    for i, l in enumerate(loaders):
        SERVER_CTL_PORT[l] = ctls[i]
        CLIENT_CTL_PORT[l] = ctls[len(loaders) + i]
        GAME_PORT[l] = games[i]
    detail = ", ".join(f"{l}: 服务端控制 {SERVER_CTL_PORT[l]} / 游戏 {GAME_PORT[l]} / "
                       f"客户端控制 {CLIENT_CTL_PORT[l]}" for l in loaders)
    print(f"[ports] 自动分配端口: {detail}")


def cleanup_stale_processes():
    """退出候选控制端口段内本模组遗留的 MCTest 进程(上次运行异常退出时),
    为本轮端口分配腾出干净环境; 非本模组进程(其他项目/会话)不动。"""
    leftovers = []
    for port in range(CTL_PORT_BASE, CTL_PORT_BASE + PORT_SCAN_SPAN):
        if port in RESERVED_PORTS:
            continue
        mc = None
        try:
            mc = connect_mc(port, timeout=1)
            st = mc.call("status")
        except Exception:
            if mc:
                mc.close()
            continue
        side = "server" if st.get("side") == "server" else "client"
        if has_easyhopper(st):
            leftovers.append((port, side))
            try:
                mc.call("stop" if side == "server" else "quit")
            except Exception:
                pass
        mc.close()
    if leftovers:
        wait_ports_closed([p for p, _ in leftovers], 120)
        print("[game] 已清理本模组遗留进程: "
              + ", ".join(f"{side}@{port}" for port, side in leftovers))


def launch_proc(loader, task, log_name, server_port_prop=None, env_port=None):
    gradle = shutil.which("gradle")
    if not gradle:
        raise RuntimeError("未找到 gradle 命令: 请安装 Gradle 并加入 PATH")
    os.makedirs(LOGDIR, exist_ok=True)
    env = os.environ.copy()
    args = [gradle, f":{loader}:{task}", "--console=plain"]
    if server_port_prop is not None:
        args.append(f"-PmctestServerPort={server_port_prop}")
    if env_port is not None:
        env["MCTEST_PORT"] = str(env_port)
    logf = open(os.path.join(LOGDIR, log_name), "w", encoding="utf-8")
    log(loader, f"启动 gradle :{loader}:{task} ...")
    proc = subprocess.Popen(args, cwd=ROOT, env=env, stdout=logf, stderr=logf)
    return proc, logf


def wait_server_ready(loader, proc, ctl_port, timeout_s=SERVER_STARTUP_TIMEOUT):
    """轮询服务端控制端口直到 side=server 且 state=running; 进程退出立即判失败。"""
    start, last = time.time(), ""
    while time.time() - start < timeout_s:
        rc = proc.poll()
        if rc is not None:
            raise RuntimeError(f"服务端进程在启动阶段退出 (exit={rc})")
        mc = None
        try:
            mc = connect_mc(ctl_port, timeout=8)
            st = mc.call("status")
            if st.get("side") == "server" and st.get("ready") and st.get("state") == "running":
                mc.ws.settimeout(300)
                return mc, st
            last = f"state={st.get('state')}"
            mc.close()
        except Exception as e:  # noqa
            last = str(e)
            if mc:
                mc.close()
        time.sleep(2)
    raise RuntimeError(f"服务端 {timeout_s}s 内未就绪 (最后状态: {last})")


# --------------------------------------------------------------------------- 服务端目录准备
def prepare_server_dir(loader, game_port):
    """写 eula/server.properties(独立超平坦世界)/默认配置, 保证状态可复现。"""
    run_dir = os.path.join(ROOT, loader, "runs", "server")
    os.makedirs(os.path.join(run_dir, "config"), exist_ok=True)
    with open(os.path.join(run_dir, "eula.txt"), "w", encoding="utf-8") as f:
        f.write("# 同意 Minecraft EULA (dev 服务端, 由 auto_test/run_server_control.py 写入)\n"
                "eula=true\n")
    props_path = os.path.join(run_dir, "server.properties")
    want = dict(SERVER_PROPS_PATCH)
    want["server-port"] = str(game_port)
    lines = []
    if os.path.exists(props_path):
        with open(props_path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    seen, out = set(), []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in want:
            out.append(f"{key}={want[key]}")
            seen.add(key)
        else:
            out.append(line)
    for k, v in want.items():
        if k not in seen:
            out.append(f"{k}={v}")
    with open(props_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    with open(os.path.join(run_dir, "config", "easyhopper.yaml"), "w", encoding="utf-8") as f:
        f.write(DEFAULT_CONFIG_YAML)


# --------------------------------------------------------------------------- 阶段
def run_preparation_checks(srv, srv_status, cli_status, checks):
    srv_ok = "easyhopper" in json.dumps(srv_status.get("mods") or [])
    cli_ok = "easyhopper" in json.dumps(cli_status.get("mods") or [])
    checks.add("准备", "服务端/客户端均加载 easyhopper 模组",
               "双端 mods 含 easyhopper", f"server={srv_ok} client={cli_ok}", srv_ok and cli_ok)
    ok, out = srv_cmd(srv, "easyhopper get ALLOW_OP_MODIFY")
    ok = ok and re.search(r"ALLOW_OP_MODIFY\s*=\s*true", out) is not None
    checks.add("准备", "服务端 ALLOW_OP_MODIFY = true (否则管理员指令也会被拒)",
               "ALLOW_OP_MODIFY = true", out.strip() or "(无输出)", ok)
    try:
        srv.unfreeze()  # 清除可能残留的冻结状态
    except Exception:
        pass


def wait_player_online(srv, timeout_s=60):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            players = srv.call("players").get("players", [])
            if players:
                return players[0].get("name")
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError("服务端未看到玩家加入")


def ensure_op(srv, name, want, checks, phase, desc_prefix):
    """控制台 op/deop 并轮询 players 确认; 兼容开发服务端 auto-op 的 10 刻窗口。"""
    for _attempt in range(4):
        players = srv.call("players").get("players", [])
        p = next((x for x in players if x.get("name") == name), None)
        if p is not None and bool(p.get("op")) == want:
            checks.add(phase, f"{desc_prefix} OP 状态 = {want}",
                       f"op={'true' if want else 'false'}",
                       f"op={'true' if p.get('op') else 'false'}", True)
            return
        srv_cmd(srv, f"op {name}" if want else f"deop {name}")
        time.sleep(1.6)  # 越过 auto-op 的 10 刻窗口再复核
    raise RuntimeError(f"无法把玩家 {name} 的 OP 状态设为 {want}")


def run_permission_phase(cli, srv, checks):
    name = wait_player_online(srv)
    # ---- 管理员: op 后应能修改配置且真实生效 ----
    ensure_op(srv, name, True, checks, "管理员", "op 后")
    out = cli_cmd(cli, "easyhopper set HOPPER_FILTERING true")
    ok = any(m in out for m in SET_SUCCESS_MARKERS)
    checks.add("管理员", "OP 玩家执行 /easyhopper set HOPPER_FILTERING true",
               "收到修改成功反馈", out.strip() or "(无输出)", ok)
    ok_g, gout = srv_cmd(srv, "easyhopper get HOPPER_FILTERING")
    ok = ok_g and re.search(r"HOPPER_FILTERING\s*=\s*true", gout) is not None
    checks.add("管理员", "控制台 get 确认服务端配置已改为 true",
               "HOPPER_FILTERING = true", gout.strip() or "(无输出)", ok)

    # ---- 非管理员: deop 后应被拒绝且配置不变 ----
    ensure_op(srv, name, False, checks, "非管理员", "deop 后")
    out = cli_cmd(cli, "easyhopper set HOPPER_FILTERING false")
    ok = any(m in out for m in NO_PERMISSION_MARKERS)
    checks.add("非管理员", "非 OP 玩家执行 /easyhopper set HOPPER_FILTERING false",
               "收到无权限提示", out.strip() or "(无输出)", ok)
    ok_g, gout = srv_cmd(srv, "easyhopper get HOPPER_FILTERING")
    ok = ok_g and re.search(r"HOPPER_FILTERING\s*=\s*true", gout) is not None
    checks.add("非管理员", "控制台 get 确认配置未被改动(仍为 true)",
               "HOPPER_FILTERING = true", gout.strip() or "(无输出)", ok)


def find_ground_y(srv, x, z, y_hint):
    for y in range(y_hint + 12, y_hint - 24, -1):
        b = srv.call("block", x=x, y=y, z=z)
        if b.get("id") not in AIR_IDS:
            return y
    raise RuntimeError(f"({x},{z}) 附近 {y_hint}±12 未找到地面")


def build_and_test_filter(srv, checks):
    """生效验证: 漏斗 slot0 放红石粉、分类格 slot4 放红石块, 步进后下方无输出。"""
    p = srv.call("players").get("players", [])[0]
    bp = p.get("blockPos") or {}
    px, py, pz = int(bp.get("x", 0)), int(bp.get("y", 0)), int(bp.get("z", 0))
    bx, bz = px + 3, pz + 3
    gy = find_ground_y(srv, bx, bz, py)
    chest_pos, hopper_pos = (bx, gy + 1, bz), (bx, gy + 2, bz)
    ok_c, _ = srv_cmd(srv, f"setblock {bx} {gy + 1} {bz} minecraft:chest")
    ok_h, _ = srv_cmd(srv, f"setblock {bx} {gy + 2} {bz} minecraft:hopper[facing=down]")
    checks.add("生效", f"放置箱子{chest_pos}与朝下漏斗{hopper_pos}",
               "setblock 成功", f"chest={ok_c} hopper={ok_h}", ok_c and ok_h)

    srv.freeze()  # full freeze: 世界完全停摆, 命令仍被处理
    try:
        ok_i1, _ = srv_cmd(srv, f"item replace block {bx} {gy + 2} {bz} container.0 with minecraft:redstone 1")
        ok_i2, _ = srv_cmd(srv, f"item replace block {bx} {gy + 2} {bz} container.4 with minecraft:redstone_block 1")
        checks.add("生效", "漏斗 slot0 放红石粉, 分类格 slot4 放红石块",
                   "item replace 成功", f"dust={ok_i1} filter={ok_i2}", ok_i1 and ok_i2)
        srv.step(EFFECT_TICKS)
        hop = srv.block(bx, gy + 2, bz)
        chest = srv.block(bx, gy + 1, bz)
    finally:
        try:
            srv.unfreeze()
        except Exception:
            pass

    hop_items = fw.parse_items((hop.get("blockEntity") or {}).get("nbt", ""))
    chest_items = fw.parse_items((chest.get("blockEntity") or {}).get("nbt", ""))
    want = {0: ("redstone", 1), 4: ("redstone_block", 1)}
    checks.add("生效", f"{EFFECT_TICKS} 刻后漏斗内容保持(红石粉未被移出/消耗)",
               fw.fmt_items(want), fw.fmt_items(hop_items), hop_items == want)
    checks.add("生效", f"{EFFECT_TICKS} 刻后下方箱子为空(分类过滤拦截, 无输出)",
               "empty", fw.fmt_items(chest_items), chest_items == {})
    hop_ok = (hop.get("id") == "minecraft:hopper"
              and (hop.get("properties") or {}).get("facing") == "down")
    chest_ok = chest.get("id") == "minecraft:chest"
    checks.add("生效", "方块身份核对(漏斗朝下/箱子)",
               "hopper[facing=down] + chest",
               f"{hop.get('id')}[facing={(hop.get('properties') or {}).get('facing')}] + {chest.get('id')}",
               hop_ok and chest_ok)


# --------------------------------------------------------------------------- 清理
def cleanup(loader, ctx, checks):
    cli, cli_proc, cli_logf = ctx.get("cli"), ctx.get("cli_proc"), ctx.get("cli_logf")
    srv, srv_proc, srv_logf = ctx.get("srv"), ctx.get("srv_proc"), ctx.get("srv_logf")
    if srv is not None and checks is not None:
        # 恢复默认配置(控制台全权限); set default 只重置可游戏内修改项
        try:
            ok, _ = srv_cmd(srv, "easyhopper set default")
            ok_g, gout = srv_cmd(srv, "easyhopper get HOPPER_FILTERING")
            ok2 = ok and ok_g and re.search(r"HOPPER_FILTERING\s*=\s*false", gout) is not None
            checks.add("恢复", "set default 后 HOPPER_FILTERING 恢复 false",
                       "HOPPER_FILTERING = false", gout.strip() or "(无输出)", ok2)
        except Exception as e:
            log(loader, f"恢复默认配置失败: {e}")
    if cli is not None:
        try:
            cli.call("world.leave", timeoutMs=30000)
        except Exception:
            pass
        try:
            cli.quit()
        except Exception:
            pass
        cli.close()
    if cli_proc is not None:
        try:
            cli_proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            kill_tree(cli_proc)
    if srv is not None:
        try:
            srv.call("stop")
        except Exception:
            pass
        srv.close()
    if srv_proc is not None:
        try:
            srv_proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            kill_tree(srv_proc)
    for f in (cli_logf, srv_logf):
        try:
            if f:
                f.close()
        except Exception:
            pass
    ports = [p for p in (SERVER_CTL_PORT.get(loader), CLIENT_CTL_PORT.get(loader)) if p]
    wait_ports_closed(ports, 120)
    log(loader, "客户端与服务端均已关闭")


def _tail(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:]
    except OSError:
        return None


def print_run_logs(loader, side):
    """失败时打印 gradle 日志尾部/崩溃报告/latest.log。side: client|server"""
    print(f"\n########## {loader} {side} 日志 ##########")
    run_dir = os.path.join(ROOT, loader, "runs", side)
    glog = os.path.join(LOGDIR, f"server_control_{loader}_{side}.log")
    t = _tail(glog, 60)
    if t:
        print(f"--- gradle 日志尾部: {glog} ---")
        print("\n".join(t))
    reports = sorted(glob.glob(os.path.join(run_dir, "crash-reports", "*.txt")),
                     key=os.path.getmtime)
    if reports:
        p = reports[-1]
        print(f"--- 崩溃报告: {p} ---")
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                print("\n".join(f.read().splitlines()[:80]))
        except OSError:
            pass
    hs = sorted(glob.glob(os.path.join(run_dir, "hs_err_pid*.log")), key=os.path.getmtime)
    if hs:
        p = hs[-1]
        print(f"--- JVM 崩溃日志: {p} ---")
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                print("\n".join(f.read().splitlines()[:50]))
        except OSError:
            pass
    t = _tail(os.path.join(run_dir, "logs", "latest.log"), 60)
    if t:
        print("--- 游戏 latest.log 尾部 ---")
        print("\n".join(t))
    print(f"########## {loader} {side} 日志结束 ##########")


# --------------------------------------------------------------------------- 主流程
def launch_server(loader, ctx):
    """启动专用服务端并等待就绪。"""
    prepare_server_dir(loader, GAME_PORT[loader])
    proc, logf = launch_proc(loader, "runServer", f"server_control_{loader}_server.log",
                             server_port_prop=SERVER_CTL_PORT[loader])
    ctx["srv_proc"], ctx["srv_logf"] = proc, logf
    srv, srv_status = wait_server_ready(loader, proc, SERVER_CTL_PORT[loader])
    ctx["srv"], ctx["srv_status"] = srv, srv_status
    log(loader, f"服务端就绪 (控制端口 {SERVER_CTL_PORT[loader]}, 游戏端口 {GAME_PORT[loader]})")


def launch_client(loader, ctx):
    """启动客户端, 就绪后连接到本加载器的服务端。"""
    ensure_vulkan(loader)
    proc, logf = launch_proc(loader, "runClient", f"server_control_{loader}_client.log",
                             env_port=CLIENT_CTL_PORT[loader])
    ctx["cli_proc"], ctx["cli_logf"] = proc, logf
    cli = wait_launch(loader, proc, CLIENT_CTL_PORT[loader], CLIENT_STARTUP_TIMEOUT)
    ctx["cli"], ctx["cli_status"] = cli, cli.call("status")
    log(loader, "客户端就绪, 连接服务器 ...")
    cli.call("connect", address=f"localhost:{GAME_PORT[loader]}",
             wait=True, timeoutMs=CONNECT_TIMEOUT_MS)
    log(loader, "已连接到服务器")


def test_loader(loader, ctx, results):
    """纯 RPC 测试(无 gradle 活动), 可与其他加载器并行。"""
    checks = CheckList()
    try:
        run_preparation_checks(ctx["srv"], ctx["srv_status"], ctx["cli_status"], checks)
        run_permission_phase(ctx["cli"], ctx["srv"], checks)
        build_and_test_filter(ctx["srv"], checks)
        results[loader] = {"checks": checks, "error": None}
    except Exception as e:  # noqa
        results[loader] = {"checks": checks, "error": f"{type(e).__name__}: {e}"}
        log(loader, f"测试异常: {e}")
        for side in ("client", "server"):
            print_run_logs(loader, side)


def print_report(results, loaders):
    print("\n================ 服务端控制测试结果 ================")
    all_ok = True
    for loader in loaders:
        r = results.get(loader) or {}
        print(f"\n----- {loader.upper()} -----")
        checks = (r.get("checks") or CheckList()).items
        err = r.get("error")
        if not checks and err:
            print(f"  ✘ 未产生任何检查项: {err}")
            all_ok = False
        for c in checks:
            mark = "✔" if c["ok"] else "✘"
            print(f"  {mark} [{c['phase']}] {c['desc']}")
            if not c["ok"]:
                print(f"      期望: {c['expected']}")
                print(f"      实际: {c['actual']}")
                all_ok = False
        if err:
            print(f"  ✘ 流程错误: {err}")
            all_ok = False
        if checks and all(c["ok"] for c in checks) and not err:
            print(f"  ✔ {loader}: {len(checks)} 项检查全部通过")
    print()
    if all_ok:
        print("全部加载器、全部检查点通过。")
    else:
        print("存在失败项, 详见上方明细。")
    return all_ok


def main():
    ap = argparse.ArgumentParser(description="EasyHopper 服务端控制(专用服务端联机)测试")
    ap.add_argument("--loader", default="both", choices=["fabric", "neoforge", "both"])
    args = ap.parse_args()
    loaders = ["fabric", "neoforge"] if args.loader == "both" else [args.loader]
    print(f"================ EasyHopper 服务端控制测试 ({' + '.join(l.upper() for l in loaders)}) ================")
    allocate_ports(loaders)
    cleanup_stale_processes()
    results = {l: None for l in loaders}
    ctxs = {l: {"cli": None, "cli_proc": None, "cli_logf": None,
                "srv": None, "srv_proc": None, "srv_logf": None,
                "srv_status": None, "cli_status": None} for l in loaders}

    # 启动阶段串行: 同项目两个 gradle 在配置阶段冲突, 必须等前一个完全就绪
    # (进入执行阶段)后再拉起下一个; 与 run_all.py 复用模式相同的共存形态
    for loader in loaders:
        try:
            launch_server(loader, ctxs[loader])
        except Exception as e:  # noqa
            results[loader] = {"checks": CheckList(), "error": f"{type(e).__name__}: {e}"}
            log(loader, f"服务端启动失败: {e}")
            print_run_logs(loader, "server")
    for loader in loaders:
        if results[loader] is not None:  # 服务端已失败, 跳过其客户端
            continue
        try:
            launch_client(loader, ctxs[loader])
        except Exception as e:  # noqa
            results[loader] = {"checks": CheckList(), "error": f"{type(e).__name__}: {e}"}
            log(loader, f"客户端启动/连接失败: {e}")
            print_run_logs(loader, "client")

    # 测试阶段并行(纯 RPC, 无 gradle 活动)
    threads = [threading.Thread(target=test_loader, args=(l, ctxs[l], results), daemon=True)
               for l in loaders if results[l] is None]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # 清理并行: 退出/停止均为 RPC + 进程等待, 无 gradle 配置活动
    cleanup_threads = []
    for l in loaders:
        if ctxs[l]["srv"] or ctxs[l]["cli"] or ctxs[l]["srv_proc"] or ctxs[l]["cli_proc"]:
            checks = results[l]["checks"] if results[l] else CheckList()
            cleanup_threads.append(threading.Thread(
                target=cleanup, args=(l, ctxs[l], checks), daemon=True))
    for t in cleanup_threads:
        t.start()
    for t in cleanup_threads:
        t.join()

    return 0 if print_report(results, loaders) else 1


if __name__ == "__main__":
    sys.exit(main())
