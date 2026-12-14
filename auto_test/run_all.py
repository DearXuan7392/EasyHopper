"""EasyHopper 自动化测试主脚本（Fabric + NeoForge 双端并行同步）。

用法:
    python run_all.py                 # 双端并行：同时启动 fabric+neoforge，同步测试
    python run_all.py --loader fabric # 只测一个加载器
    python run_all.py --only CART_TICK,HOPPER  # 只跑指定测试项

游戏通过系统 PATH 中的 gradle 命令启动（不使用项目 wrapper）；Gradle 主目录沿用
GRADLE_USER_HOME 环境变量，未设置时为默认主目录，缺少依赖缓存时首次运行自动下载。

双端并行模式（--loader both）:
    同时拉起两个 gradle runClient，扫描 MCTest 控制端口段 25599-25619，
    按 status.loader 识别归属；已在运行的匹配客户端直接复用，不匹配的退出。
    两端并行推进同一测试时间线，每个事件边界互等（一端检测完毕需等另一端
    完成同一事件后才继续），进度完全同步；两端世界各自冻结，互不干扰。
    任一端退出即中止整轮，剩余测试标记为未执行。

流程:
    连接/启动客户端并等待真正就绪（控制端口在加载早期就监听，能连上不代表能操作）
    -> 创建或进入超平坦测试世界 -> 冻结世界，按游戏刻执行各测试项时间线
    -> 多行进度显示（每端每任务一行：旋转圈 -> 完成/失败标记）
    -> 恢复默认配置（/easyhopper set 会写盘持久化）-> 退出游戏并等待端口释放。
    全部测完后输出一张双端合并表；仅出错的任务统一打印其日志与失败明细。

失败检测:
    - 启动超过 180s 未就绪，或启动阶段进程退出 -> 判定启动失败，打印日志
    - 测试中途进程退出/连接中断 -> 当前及剩余任务全部判失败，打印崩溃日志
"""
import argparse
import glob
import os
import shutil
import socket
import subprocess
import sys
import time

import framework as fw

if os.name == "nt":
    # 进度符号（✔ ⠋ █ 等）超出 GBK 范围，强制 UTF-8；行缓冲让 print 在管道下实时可见
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass

ROOT = os.path.dirname(fw.HERE)
PORT = 25599
PORT_RANGE = range(25599, 25620)  # MCTest 控制端口段
STARTUP_TIMEOUT = 180  # 超过 3 分钟未就绪直接判定启动失败

DEFAULT_CFG = {
    "HOPPER_TRANSFER_COOLDOWN": 8,
    "HOPPER_INPUT_COUNT": 1,
    "HOPPER_OUTPUT_COUNT": 1,
    "HOPPER_FILTERING": False,
    "HOPPER_EXTRACT_COOLDOWN": False,
    "HOPPER_MINECART_TRANSFER_COOLDOWN": 1,
}


# --------------------------------------------------------------------------- 端口与进程
def port_open(port=PORT, timeout=1.0):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def mc_port(mc):
    try:
        return int(mc.url.rsplit(":", 1)[1].split("/")[0])
    except Exception:
        return PORT


def wait_ports_closed(ports, timeout_s=120):
    ports = [p for p in ports if p]
    start = time.time()
    while time.time() - start < timeout_s:
        if not any(port_open(p) for p in ports):
            return True
        time.sleep(2)
    return False


def scan_ports(occupied=()):
    """扫描 MCTest 控制端口段，返回 {port: status}；occupied 中的端口跳过。"""
    found = {}
    for port in PORT_RANGE:
        if port in occupied:
            continue
        mc = None
        try:
            mc = fw.MC(url=f"ws://127.0.0.1:{port}/", timeout=3)
            st = mc.call("status")
            if isinstance(st, dict):
                found[port] = st
        except Exception:
            pass
        finally:
            if mc:
                mc.close()
    return found


def kill_tree(proc):
    """gradle 启动器经 cmd 启动 java，必须杀进程树，否则会泄漏游戏进程。"""
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True, timeout=30)
    except Exception:
        proc.kill()


# --------------------------------------------------------------------------- 崩溃日志
def _tail(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:]
    except OSError:
        return None


def print_crash_logs(loader):
    """游戏崩溃/异常退出时打印：gradle 日志尾部、崩溃报告、hs_err、latest.log 尾部。"""
    print(f"\n########## {loader} 崩溃/退出日志 ##########")
    glog = os.path.join(ROOT, "build", "mctest-logs", f"auto_test_{loader}.log")
    t = _tail(glog, 50)
    if t:
        print(f"--- gradle 日志尾部: {glog} ---")
        print("\n".join(t))
    gdir = os.path.join(ROOT, loader, "runs", "client")
    reports = sorted(glob.glob(os.path.join(gdir, "crash-reports", "*.txt")),
                     key=os.path.getmtime)
    if reports:
        p = reports[-1]
        print(f"--- 崩溃报告: {p} ---")
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                print("\n".join(f.read().splitlines()[:80]))
        except OSError:
            pass
    hs = sorted(glob.glob(os.path.join(gdir, "hs_err_pid*.log"))
                + glob.glob(os.path.join(ROOT, "hs_err_pid*.log")),
                key=os.path.getmtime)
    if hs:
        p = hs[-1]
        print(f"--- JVM 崩溃日志: {p} ---")
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                print("\n".join(f.read().splitlines()[:50]))
        except OSError:
            pass
    t = _tail(os.path.join(gdir, "logs", "latest.log"), 60)
    if t:
        print(f"--- 游戏 latest.log 尾部 ---")
        print("\n".join(t))
    print(f"########## {loader} 日志结束 ##########\n")


# --------------------------------------------------------------------------- 启动等待
def wait_launch(loader, proc, port, timeout_s=STARTUP_TIMEOUT):
    """等待指定控制端口上的客户端就绪；期间进程退出立即判崩溃，超时判启动失败。"""
    start = time.time()
    last_state = None
    url = f"ws://127.0.0.1:{port}/"
    while time.time() - start < timeout_s:
        rc = proc.poll()
        if rc is not None:
            raise RuntimeError(f"游戏进程在启动阶段退出 (exit={rc})，判定为启动崩溃")
        mc = None
        try:
            mc = fw.MC(url=url, timeout=8)
            st = mc.call("status")
            if st.get("ready") and st.get("state") in ("title", "in-world"):
                mc.ws.settimeout(240)  # time.step 大批刻数可能 >8s
                return mc
            last_state = st.get("state")
            mc.close()
        except Exception as e:
            last_state = str(e)
            if mc:
                mc.close()
        time.sleep(2)
    raise RuntimeError(f"启动超时：{timeout_s}s 内未就绪 (最后状态: {last_state})")


def ensure_vulkan(loader):
    """本机 OpenGL 后端会在纹理上传阶段原生崩溃，启动前强制 Vulkan。

    同时把 startedCleanly 置 true：游戏检测到上次异常退出会强制回退 OpenGL。
    仅在启动路径调用（运行中修改会被退出时覆写）。
    """
    path = os.path.join(ROOT, loader, "runs", "client", "options.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    keys = {"preferredGraphicsBackend": '"vulkan"', "startedCleanly": "true"}
    seen = set()
    out = []
    for line in lines:
        k = line.split(":", 1)[0]
        if k in keys:
            out.append(f"{k}:{keys[k]}")
            seen.add(k)
        else:
            out.append(line)
    if not seen:
        out.insert(0, "version:5023")
    for k, v in keys.items():
        if k not in seen:
            out.append(f"{k}:{v}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def ensure_games(loaders):
    """返回 ({loader: mc}, {loader: proc})。

    已运行且 loader 匹配的客户端直接复用（proc=None）；不匹配的全部退出；
    缺失的加载器并行拉起 gradle runClient。MCTest 绑定失败不重试，故通过
    MCTEST_PORT 环境变量为每个客户端显式指定互不冲突的控制端口。
    任一端启动失败则清理全部并抛出。
    """
    result, procs, ports = {}, {}, {}
    existing = scan_ports()
    # 复用匹配的运行中客户端
    for loader in loaders:
        for port, st in existing.items():
            if not (st.get("loader") or "").lower().startswith(loader):
                continue
            mc = None
            try:
                mc = fw.MC(url=f"ws://127.0.0.1:{port}/", timeout=30)
                mc.wait_ready(STARTUP_TIMEOUT)
                mc.ws.settimeout(240)
                result[loader] = mc
                ports[loader] = port
                print(f"[game] 复用运行中的 {loader} 客户端 (端口 {port})")
            except Exception:
                if mc:
                    mc.close()
            break
    # 退出不匹配的客户端
    reused = set(ports.values())
    for port, st in existing.items():
        if port in reused:
            continue
        mc = None
        try:
            mc = fw.MC(url=f"ws://127.0.0.1:{port}/", timeout=5)
            mc.quit()
            print(f"[game] 已退出不匹配的客户端 {(st.get('loader') or '未知')} (端口 {port})")
        except Exception:
            pass
        finally:
            if mc:
                mc.close()
    wait_ports_closed(set(existing) - reused, 120)
    # 并行启动缺失端：为每个客户端分配空闲且互不冲突的控制端口
    missing = [l for l in loaders if l not in result]
    if missing:
        gradle = shutil.which("gradle")
        if not gradle:
            raise RuntimeError("未找到 gradle 命令: 请安装 Gradle 并加入 PATH")
        assigned = {mc_port(m) for m in result.values()}
        for l in missing:
            p = next((q for q in PORT_RANGE
                      if q not in assigned and not port_open(q)), None)
            if p is None:
                raise RuntimeError(f"无可用 MCTest 控制端口分配给 {l}")
            assigned.add(p)
            ports[l] = p
        logdir = os.path.join(ROOT, "build", "mctest-logs")
        os.makedirs(logdir, exist_ok=True)
        started = []
        try:
            for l in missing:
                ensure_vulkan(l)
                print(f"[game] 使用 {gradle} 启动 :{l}:runClient (控制端口 {ports[l]}) ...")
                # GRADLE_USER_HOME 沿用外部环境；未设置时使用 gradle 默认主目录
                env = os.environ.copy()
                env["MCTEST_PORT"] = str(ports[l])
                logf = open(os.path.join(logdir, f"auto_test_{l}.log"), "w",
                            encoding="utf-8")
                started.append((l, logf))
                procs[l] = subprocess.Popen(
                    [gradle, f":{l}:runClient", "--console=plain"],
                    cwd=ROOT, env=env, stdout=logf, stderr=logf)
            for l in missing:
                result[l] = wait_launch(l, procs[l], ports[l])
                print(f"[game] {l} 客户端就绪 (端口 {ports[l]})")
        except Exception as e:
            print(f"[game] 启动失败: {e}")
            for l, p in procs.items():
                if p.poll() is None:
                    kill_tree(p)
            for l, m in result.items():
                try:
                    m.quit()
                except Exception:
                    pass
                m.close()
            for l, logf in started:
                try:
                    logf.close()
                except Exception:
                    pass
            for l in missing:
                print_crash_logs(l)
            raise
    return result, procs


def shutdown_game(mc, proc, loader):
    """退出游戏并确认进程/端口都已释放。"""
    port = mc_port(mc)
    pid = None
    try:
        pid = mc.call("status").get("pid")
    except Exception:
        pass
    try:
        mc.quit()  # 像"退出游戏"一样存档并退出，gradle run 任务随之结束
    except Exception:
        pass
    mc.close()
    if proc is not None:
        try:
            proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            proc.kill()
    if not wait_ports_closed([port], 120) and pid:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True)
        wait_ports_closed([port], 30)
    print(f"[game] {loader} 客户端已关闭")


# --------------------------------------------------------------------------- 双端并行流程
def run_both(loaders, only):
    print(f"\n================ 双端并行 ({' + '.join(l.upper() for l in loaders)}) ================")
    results = {l: None for l in loaders}
    try:
        mcs, procs = ensure_games(loaders)
    except Exception as e:
        print(f"[game] 双端启动/连接失败: {e}")
        return results
    runners = {}
    try:
        for l in loaders:
            mc = mcs[l]
            base_y, grass_y = fw.setup_world(mc)
            print(f"[world][{l}] grass_y={grass_y} base_y={base_y}")
            mc.unfreeze()  # 清除可能残留的冻结状态
            runners[l] = fw.Runner(mc, base_y)
        specs = fw.load_specs()
        if only:
            want = {s.strip().upper() for s in only.split(",") if s.strip()}
            specs = [s for s in specs if s["id"].upper() in want]
        print(f"[specs] {len(specs)} 个测试项: {', '.join(s['id'] for s in specs)}")
        if specs:
            fw.run_dual(runners, specs)
        for l in loaders:
            runner = runners[l]
            try:
                mcs[l].unfreeze()
            except Exception:
                pass
            if runner.game_lost:
                print(f"[{l}] 游戏中途退出: {runner.game_lost}")
                print_crash_logs(l)
                print(f"[{l}] 客户端已退出，跳过配置恢复")
            else:
                for k, v in DEFAULT_CFG.items():
                    val = str(v).lower() if isinstance(v, bool) else str(v)
                    mcs[l].cmd(f"easyhopper set {k} {val}")
                print(f"[{l}] 已恢复默认配置")
    except fw.GameLostError as e:
        print(f"客户端连接中断: {e}")
        for l in loaders:
            if runners.get(l) is None or runners[l].game_lost is None:
                print_crash_logs(l)
    except Exception as e:
        print(f"测试流程异常: {e}")
    finally:
        for l in loaders:
            results[l] = runners.get(l)
        for l in loaders:
            shutdown_game(mcs[l], procs.get(l), l)
    return results


# --------------------------------------------------------------------------- 单 loader 流程
def run_loader(loader, only):
    print(f"\n================ {loader.upper()} ================")
    try:
        mcs, procs = ensure_games([loader])
        mc, proc = mcs[loader], procs.get(loader)
    except Exception as e:
        print(f"[game] {loader} 启动/连接失败: {e}")
        return None
    runner = None
    try:
        base_y, grass_y = fw.setup_world(mc)
        print(f"[world] grass_y={grass_y} base_y={base_y}")
        specs = fw.load_specs()
        if only:
            want = {s.strip().upper() for s in only.split(",") if s.strip()}
            specs = [s for s in specs if s["id"].upper() in want]
        print(f"[specs] {len(specs)} 个测试项: {', '.join(s['id'] for s in specs)}")

        mc.unfreeze()  # 清除可能残留的冻结状态
        runner = fw.Runner(mc, base_y)
        if specs:
            try:
                runner.run_all(specs)
            finally:
                try:
                    mc.unfreeze()
                except Exception:
                    pass

        if runner.game_lost:
            print(f"[{loader}] 游戏中途退出: {runner.game_lost}")
            print_crash_logs(loader)
            print("[config] 客户端已退出，跳过配置恢复")
        else:
            for k, v in DEFAULT_CFG.items():
                val = str(v).lower() if isinstance(v, bool) else str(v)
                mc.cmd(f"easyhopper set {k} {val}")
            print("[config] 已恢复默认配置")
        return runner
    except fw.GameLostError as e:
        print(f"[{loader}] 客户端连接中断: {e}")
        print_crash_logs(loader)
        return runner
    except Exception as e:
        print(f"[{loader}] 测试流程异常: {e}")
        return runner
    finally:
        shutdown_game(mc, proc, loader)


# --------------------------------------------------------------------------- 合并结果
def print_merged(results):
    """results 值为 Runner（含 test_summary）或 None（启动/连接失败）。"""
    print("\n================ 双端合并结果 ================")
    loaders = list(results.keys())
    ids = []
    for runner in results.values():
        for r in (runner.test_summary if runner else []):
            if r["id"] not in ids:
                ids.append(r["id"])
    id_w = max([6] + [len(i) for i in ids])
    header = f"{'测试':<{id_w}}" + "".join(f"{l:>14}" for l in loaders)
    print(header)
    print("-" * len(header))
    all_ok = True
    for tid in ids:
        row = f"{tid:<{id_w}}"
        for l in loaders:
            runner = results[l]
            if runner is None:
                cell = "启动失败"
                all_ok = False
            else:
                r = next((x for x in runner.test_summary if x["id"] == tid), None)
                if r is None:
                    cell = "-"
                elif r["failed"] == -1:
                    cell = "ERR"
                    all_ok = False
                elif r["failed"] > 0:
                    cell = f"✘ {r['passed']}/{r['checks']}"
                    all_ok = False
                else:
                    cell = f"✔ {r['passed']}/{r['checks']}"
            row += f"{cell:>14}"
        print(row)
    print("-" * len(header))
    # 仅最终输出一次失败任务的日志与失败明细
    for l in loaders:
        runner = results[l]
        if runner and any(x["failed"] != 0 for x in runner.test_summary):
            runner.print_error_details()
    if all_ok and ids:
        print("全部加载器、全部检查点通过。")
    return 0 if (all_ok and ids) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loader", default="both", choices=["fabric", "neoforge", "both"])
    ap.add_argument("--only", default="", help="逗号分隔的测试 id，如 CART_TICK,HOPPER")
    args = ap.parse_args()

    loaders = ["fabric", "neoforge"] if args.loader == "both" else [args.loader]
    if len(loaders) == 2:
        results = run_both(loaders, args.only)
    else:
        results = {loaders[0]: run_loader(loaders[0], args.only)}
    return print_merged(results)


if __name__ == "__main__":
    sys.exit(main())
