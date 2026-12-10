"""EasyHopper 自动化测试主脚本（Fabric + NeoForge 双端）。

用法:
    python run_all.py                 # 依次测试 fabric 和 neoforge，测完关闭客户端
    python run_all.py --loader fabric # 只测一个加载器
    python run_all.py --only A1,B2    # 只跑指定测试项

流程（每个 loader）:
    连接/启动客户端并等待真正就绪（控制端口在加载早期就监听，能连上不代表能操作）
    -> 创建或进入超平坦测试世界 -> 冻结世界，按游戏刻执行各测试项时间线
    -> 多行进度显示（每任务一行：绿色旋转圈 -> 完成变勾）
    -> 恢复默认配置（/easyhopper set 会写盘持久化）-> 退出游戏并等待端口释放。
    各 loader 不单独打印结果表，全部测完后仅输出一张双端合并表；
    仅出错的任务在合并表后统一打印其日志与失败明细。

失败检测:
    - 启动超过 180s 未就绪，或启动阶段进程退出 -> 判定启动失败，打印日志
    - 测试中途进程退出/连接中断 -> 当前及剩余任务全部判失败，打印崩溃日志
"""
import argparse
import glob
import os
import socket
import subprocess
import sys
import time

import framework as fw

if os.name == "nt":
    # 进度符号（✔ ⠋ █ 等）超出 GBK 范围，强制 UTF-8 输出避免编码崩溃
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT = os.path.dirname(fw.HERE)
GRADLE_HOME = r"E:\Environment\gradle\.gradle"
PORT = 25599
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
def port_open(timeout=1.0):
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=timeout):
            return True
    except OSError:
        return False


def wait_port_closed(timeout_s=120):
    start = time.time()
    while time.time() - start < timeout_s:
        if not port_open():
            return True
        time.sleep(2)
    return False


def kill_tree(proc):
    """gradlew.bat 经 cmd 启动 java，必须杀进程树，否则会泄漏游戏进程。"""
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
def wait_launch(loader, proc, timeout_s=STARTUP_TIMEOUT):
    """启动后等待就绪；期间进程退出立即判崩溃，超时判启动失败。"""
    start = time.time()
    last_state = None
    while time.time() - start < timeout_s:
        rc = proc.poll()
        if rc is not None:
            raise RuntimeError(f"游戏进程在启动阶段退出 (exit={rc})，判定为启动崩溃")
        if port_open():
            mc = None
            try:
                mc = fw.MC(timeout=8)
                st = mc.call("status")
                if st.get("ready") and st.get("state") in ("title", "in-world"):
                    mc.ws.settimeout(240)  # time.step 大批刻数可能 >8s
                    return mc
                last_state = st.get("state")
                mc.close()
            except Exception:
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


def ensure_game(loader):
    """返回 (mc, proc)。已有客户端且 loader 匹配则复用；不匹配先退出再启动。"""
    if port_open():
        mc = None
        try:
            mc = fw.MC(timeout=30)
            mc.wait_ready(STARTUP_TIMEOUT)  # 可能正在加载中，等真正就绪后再判断 loader
            st = mc.call("status")
            running = (st.get("loader") or "").lower()
            if running == loader:
                mc.ws.settimeout(240)
                print(f"[game] 复用运行中的 {loader} 客户端")
                return mc, None
            print(f"[game] 运行中的客户端是 {running or '未知'}，退出后启动 {loader} ...")
            mc.quit()
            mc.close()
        except Exception:
            if mc:
                mc.close()
        if not wait_port_closed(120):
            raise RuntimeError("旧客户端未退出，端口仍被占用")

    ensure_vulkan(loader)
    print(f"[game] 启动 :{loader}:runClient ...")
    env = os.environ.copy()
    env["GRADLE_USER_HOME"] = GRADLE_HOME
    logdir = os.path.join(ROOT, "build", "mctest-logs")
    os.makedirs(logdir, exist_ok=True)
    logf = open(os.path.join(logdir, f"auto_test_{loader}.log"), "w", encoding="utf-8")
    proc = subprocess.Popen(
        [os.path.join(ROOT, "gradlew.bat"), f":{loader}:runClient", "--console=plain"],
        cwd=ROOT, env=env, stdout=logf, stderr=logf)
    try:
        mc = wait_launch(loader, proc)
    except Exception as e:
        print(f"[game] {loader} 启动失败: {e}")
        if proc.poll() is None:
            kill_tree(proc)
        try:
            proc.wait(timeout=30)
        except Exception:
            pass
        logf.close()
        wait_port_closed(30)
        print_crash_logs(loader)
        raise
    print(f"[game] {loader} 客户端就绪")
    return mc, proc


def shutdown_game(mc, proc, loader):
    """退出游戏并确认进程/端口都已释放，才能启动下一个 loader。"""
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
    if not wait_port_closed(120) and pid:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True)
        wait_port_closed(30)
    print(f"[game] {loader} 客户端已关闭")


# --------------------------------------------------------------------------- 单 loader 流程
def run_loader(loader, only):
    print(f"\n================ {loader.upper()} ================")
    try:
        mc, proc = ensure_game(loader)
    except Exception as e:
        print(f"[game] {loader} 启动/连接失败: {e}")
        return None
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
        if not specs:
            return runner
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
        return None
    except Exception as e:
        print(f"[{loader}] 测试流程异常: {e}")
        return None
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
    header = f"{'测试':<6}" + "".join(f"{l:>14}" for l in loaders)
    print(header)
    print("-" * len(header))
    all_ok = True
    for tid in ids:
        row = f"{tid:<6}"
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
    ap.add_argument("--only", default="", help="逗号分隔的测试 id，如 A1,B2")
    args = ap.parse_args()

    loaders = ["fabric", "neoforge"] if args.loader == "both" else [args.loader]
    results = {}
    for loader in loaders:
        results[loader] = run_loader(loader, args.only)
    return print_merged(results)


if __name__ == "__main__":
    sys.exit(main())