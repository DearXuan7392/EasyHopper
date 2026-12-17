"""EasyHopper 局域网联机(集成服务器/LAN)权限测试。

与 run_server_control.py 的专用服务端场景互补: 本脚本为每个加载器启动两个
runClient —— host 创建单人世界并用 /publish 开放到局域网, guest 用 Direct
Connection 连入, 验证:

  1. 房主(host, 集成服务器 owner, 权限等级 4)可用 /easyhopper set 修改配置,
     且配置真实生效(控制台/房主 get 确认);
  2. 房主配置界面可编辑;
  3. 访客(guest, 非 OP)执行 /easyhopper set / set default 均被拒(无权限提示),
     服务端配置保持不变;
  4. 访客配置界面只读(所有 boolean 控件 inactive);
  5. 访客权限态与指令结论一致(共用 PlayerUtil.hasPermissionToPushConfig)。

这对应 README 的 "LAN Host 可自由改、LAN 其他玩家需管理员" 契约。与专用服务端
不同, LAN 房主权限来自集成服务器 owner 身份, 不依赖 op/deop 或 ALLOW_OP_MODIFY。

用法:
    python auto_test/run_lan_test.py                  # fabric + neoforge 并行
    python auto_test/run_lan_test.py --loader fabric  # 只测一个加载器

端口: 每个加载器分配两个 MCTest 控制端口(host/guest), 避开保留段; LAN 游戏端口
由 /publish 运行时分配并从其输出解析。启动前清理本模组遗留的 MCTest 进程。

实现前提:
    - MCTest 客户端 command RPC 以玩家身份向服务端发包, 故 host 的 /publish 与
      双方的 /easyhopper 都走真实权限链路;
    - /publish 需 host 有权限等级 4(单人世界房主满足); 输出含 LAN 端口;
    - host 与 guest 同加载器共用 runs/client 目录(仅控制端口不同), 进程互不干扰。

失败处理: 进程退出/连接中断立即判失败并打印日志尾部; 任一加载器失败不影响另一端。
Gradle 并发约束: 启动阶段串行(同项目两个 gradle 配置阶段冲突), 测试阶段并行(纯 RPC)。
"""
import argparse
import os
import re
import subprocess
import sys
import threading
import time

import framework as fw
import run_server_control as sc
from run_all import ensure_vulkan, kill_tree, wait_launch, wait_ports_closed

if os.name == "nt":
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass

ROOT = os.path.dirname(fw.HERE)

HOST_CTL_PORT = {}
GUEST_CTL_PORT = {}

CLIENT_STARTUP_TIMEOUT = 240
CONNECT_TIMEOUT_MS = 180000
PUBLISH_WAIT_TICKS = 20


def allocate_ports(loaders):
    ctls = sc.find_free_ports(len(loaders) * 2, sc.CTL_PORT_BASE, host="127.0.0.1")
    for i, l in enumerate(loaders):
        HOST_CTL_PORT[l] = ctls[i]
        GUEST_CTL_PORT[l] = ctls[len(loaders) + i]
    detail = ", ".join(f"{l}: host控制 {HOST_CTL_PORT[l]} / guest控制 {GUEST_CTL_PORT[l]}"
                       for l in loaders)
    print(f"[ports] 自动分配端口: {detail}")


def launch_client(loader, ctl_port, role, ctx):
    ensure_vulkan(loader)
    proc, logf = sc.launch_proc(loader, "runClient", f"lan_{loader}_{role}.log",
                                env_port=ctl_port)
    ctx[f"{role}_proc"], ctx[f"{role}_logf"] = proc, logf
    mc = wait_launch(loader, proc, ctl_port, CLIENT_STARTUP_TIMEOUT)
    ctx[role] = mc
    sc.log(loader, f"{role} 客户端就绪 (控制端口 {ctl_port})")
    return mc


def host_prepare_lan(host, loader, checks):
    """host 创建单人世界并 /publish。返回 LAN 游戏端口。"""
    name = "EasyHopper LAN Test"
    host.call("world.create", name=name, flat=True, gamemode="creative",
              difficulty="peaceful", cheats=True, structures=False,
              wait=True, timeoutMs=180000)
    host.wait_ready(CLIENT_STARTUP_TIMEOUT)
    host.unfreeze()
    sc.log(loader, f"host 已创建单人世界 {name}")

    out = host.cmd("publish", ticks=PUBLISH_WAIT_TICKS)
    m = re.search(r"port\D{0,24}?(\d{4,5})\b", out, re.I) \
        or re.search(r"端口\D{0,12}?(\d{4,5})", out) \
        or re.search(r"\b(\d{4,5})\b", out)
    if not m:
        raise RuntimeError(f"无法从 /publish 输出解析 LAN 端口: {out!r}")
    port = int(m.group(1))
    checks.add("准备", "host 执行 /publish 开放 LAN 并解析端口",
               "取得 4-5 位端口", out.strip() or "(无输出)", 1024 <= port <= 65535)
    sc.log(loader, f"host 已开放 LAN, 端口 {port}")
    return port


def guest_connect(guest, port, loader, checks):
    guest.call("connect", address=f"localhost:{port}",
               wait=True, timeoutMs=CONNECT_TIMEOUT_MS)
    guest.wait_ready(CLIENT_STARTUP_TIMEOUT)
    guest.unfreeze()
    checks.add("准备", "guest 经直连加入 host 的 LAN 世界",
               "state=in-world", str(guest.call("status").get("state")), True)
    sc.log(loader, "guest 已加入 LAN 世界")


def host_get(host, key="HOPPER_FILTERING"):
    return sc.srv_cmd(host, f"easyhopper get {key}")


def run_lan_checks(host, guest, checks, loader):
    """房主/访客权限对照(需求3 + 共用校验)。"""
    # --- 房主: 指令可改且生效 ---
    out = sc.cli_cmd(host, "easyhopper set HOPPER_FILTERING true")
    host_set_ok = any(m in out for m in sc.SET_SUCCESS_MARKERS)
    checks.add("房主", "房主(owner)执行 /easyhopper set 成功",
               "收到修改成功反馈", out.strip() or "(无输出)", host_set_ok)
    ok_g, gout = host_get(host)
    host_effect = ok_g and re.search(r"HOPPER_FILTERING\s*=\s*true", gout) is not None
    checks.add("房主", "房主 get 确认配置已改为 true",
               "HOPPER_FILTERING = true", gout.strip() or "(无输出)", host_effect)

    # --- 房主 GUI 可编辑 ---
    ok, diag = sc.open_config_gui(host)
    host_gui_ok = False
    if ok:
        snap = sc.wait_config_gui_ready(host)
        editable, total = fw.config_gui_editable_cycles(snap)
        host_gui_ok = total > 0 and editable > 0
        checks.add("房主", "房主配置界面控件可编辑",
                   "至少一个 boolean 控件 active", f"editable={editable} total={total}", host_gui_ok)
    else:
        checks.add("房主", "房主配置界面控件可编辑", "可打开配置界面", diag, False)
    try:
        host.close_screen()
    except Exception:
        pass

    # --- 访客: 指令被拒且配置不变 ---
    out = sc.cli_cmd(guest, "easyhopper set HOPPER_FILTERING false")
    guest_denied = any(m in out for m in sc.NO_PERMISSION_MARKERS)
    checks.add("访客", "访客执行 /easyhopper set 被拒",
               "收到无权限提示", out.strip() or "(无输出)", guest_denied)
    out2 = sc.cli_cmd(guest, "easyhopper set default")
    guest_default_denied = any(m in out2 for m in sc.NO_PERMISSION_MARKERS)
    checks.add("访客", "访客执行 /easyhopper set default 被拒",
               "收到无权限提示", out2.strip() or "(无输出)", guest_default_denied)
    ok_g, gout = host_get(host)
    guest_cfg_intact = ok_g and re.search(r"HOPPER_FILTERING\s*=\s*true", gout) is not None
    checks.add("访客", "房主 get 确认访客未改动配置(仍为 true)",
               "HOPPER_FILTERING = true", gout.strip() or "(无输出)", guest_cfg_intact)

    # --- 访客 GUI 只读 ---
    ok, diag = sc.open_config_gui(guest)
    guest_gui_ok = False
    if ok:
        snap = sc.wait_config_gui_ready(guest)
        editable, total = fw.config_gui_editable_cycles(snap)
        guest_gui_ok = total > 0 and editable == 0
        checks.add("访客", "访客配置界面只读",
                   "全部 boolean 控件 inactive", f"editable={editable} total={total}", guest_gui_ok)
    else:
        checks.add("访客", "访客配置界面只读", "可打开配置界面", diag, False)
    try:
        guest.close_screen()
    except Exception:
        pass

    # --- 共用校验对照: 房主/访客的指令与 GUI 结论一致 ---
    consistent = (host_set_ok == host_gui_ok) and (guest_denied == guest_gui_ok)
    checks.add("共用校验", "LAN 下指令权限与 GUI 权限结论一致",
               f"指令(房主)={host_set_ok} 指令(访客被拒)={guest_denied}",
               f"GUI(房主)={host_gui_ok} GUI(访客只读)={guest_gui_ok}", consistent)


def test_loader(loader, ctx, results):
    checks = sc.CheckList()
    try:
        port = host_prepare_lan(ctx["host"], loader, checks)
        guest_connect(ctx["guest"], port, loader, checks)
        run_lan_checks(ctx["host"], ctx["guest"], checks, loader)
        results[loader] = {"checks": checks, "error": None}
    except Exception as e:  # noqa
        results[loader] = {"checks": checks, "error": f"{type(e).__name__}: {e}"}
        sc.log(loader, f"测试异常: {e}")
        for role in ("host", "guest"):
            sc.print_lan_logs(loader, role)


def cleanup(loader, ctx, checks):
    for role in ("guest", "host"):
        mc = ctx.get(role)
        proc = ctx.get(f"{role}_proc")
        logf = ctx.get(f"{role}_logf")
        if mc is not None:
            try:
                mc.call("world.leave", timeoutMs=30000)
            except Exception:
                pass
            try:
                mc.quit()
            except Exception:
                pass
            mc.close()
        if proc is not None:
            try:
                proc.wait(timeout=180)
            except subprocess.TimeoutExpired:
                kill_tree(proc)
        try:
            if logf:
                logf.close()
        except Exception:
            pass
    wait_ports_closed([HOST_CTL_PORT.get(loader), GUEST_CTL_PORT.get(loader)], 120)
    sc.log(loader, "host 与 guest 客户端均已关闭")


def main():
    ap = argparse.ArgumentParser(description="EasyHopper 局域网联机(LAN)权限测试")
    ap.add_argument("--loader", default="both", choices=["fabric", "neoforge", "both"])
    args = ap.parse_args()
    loaders = ["fabric", "neoforge"] if args.loader == "both" else [args.loader]
    print(f"================ EasyHopper LAN 权限测试 ({' + '.join(l.upper() for l in loaders)}) ================")
    allocate_ports(loaders)
    sc.cleanup_stale_processes()
    results = {l: None for l in loaders}
    ctxs = {l: {k: None for k in ("host", "host_proc", "host_logf",
                                  "guest", "guest_proc", "guest_logf")} for l in loaders}

    # 启动串行: 每个加载器先拉起 host 并就绪, 再拉起 guest, 避免 gradle 配置阶段冲突
    for loader in loaders:
        try:
            launch_client(loader, HOST_CTL_PORT[loader], "host", ctxs[loader])
        except Exception as e:  # noqa
            results[loader] = {"checks": sc.CheckList(), "error": f"{type(e).__name__}: {e}"}
            sc.log(loader, f"host 启动失败: {e}")
            sc.print_lan_logs(loader, "host")
            continue
        try:
            launch_client(loader, GUEST_CTL_PORT[loader], "guest", ctxs[loader])
        except Exception as e:  # noqa
            results[loader] = {"checks": sc.CheckList(), "error": f"{type(e).__name__}: {e}"}
            sc.log(loader, f"guest 启动失败: {e}")
            sc.print_lan_logs(loader, "guest")

    # 测试并行(纯 RPC)
    threads = [threading.Thread(target=test_loader, args=(l, ctxs[l], results), daemon=True)
               for l in loaders if results[l] is None]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # 清理并行
    clean_threads = []
    for l in loaders:
        c = ctxs[l]
        if any(c.get(k) is not None for k in ("host", "host_proc", "guest", "guest_proc")):
            checks = results[l]["checks"] if results[l] else sc.CheckList()
            clean_threads.append(threading.Thread(target=cleanup, args=(l, c, checks), daemon=True))
    for t in clean_threads:
        t.start()
    for t in clean_threads:
        t.join()

    return 0 if sc.print_report(results, loaders) else 1


if __name__ == "__main__":
    sys.exit(main())
