"""EasyHopper auto-test framework engine.

Each test item is a separate ``test_*.py`` file exposing a ``SPEC`` dict:

    SPEC = {
      "id": "A1",
      "title": "...",
      "config": {KEY: value, ...},          # /easyhopper set applied before the test
      "space": [dx, dy, dz],                # footprint needed (blocks), for origin allocation
      "blocks": [ {"pos":[rx,ry,rz], "id":"minecraft:hopper[facing=down]"}, ... ],
                                            # relative to test origin; ry=0 is first air above ground
      "timeline": [
         {"tick": 0,
          "expect": [ ... ],                # checked AFTER stepping to this tick, BEFORE actions
          "actions": [ ... ]},              # executed while frozen at this tick
          ...
       ],
    }

Relative block coords ``[rx,ry,rz]`` map to absolute
``(origin_x+rx, base_y+ry, origin_z+rz)`` where ``base_y = grass_y + 1``.

Action kinds (``a``):
  item            pos, slot, item, count          -> item replace block ... container.slot
  cooldown        pos, value                      -> data modify ... TransferCooldown
  config          key, value                      -> /easyhopper set (mid-test config change)
  clear           pos                             -> data remove block ... Items
  setblock        pos, id                         -> setblock (e.g. remove a chest)
  summon_item     at=[dx,dy,dz], item, count, nogravity   (floats relative to origin)
  summon_cart     at=[dx,dy,dz]                   -> summon hopper_minecart
  read_cart                                       -> record cart pos into context
  summon_item_cart d=[dx,dy,dz], item, count, nogravity   (relative to cart pos)
  kill_items / kill_carts

Expect kinds (``e``):
  container       pos, items={slot:(id,count)}    -> exact non-empty slot match
  cooldown        pos, value
  cart_items      items={slot:(id,count)}
  cart_count      count=N                         -> total item count in cart
  item_entities   count=N                         -> number of item drop entities nearby
  item_entities_items items=[(id,count), ...]     -> multiset of nearby drops

Output: one live line per task (green spinner while running, check mark when
done). Per-task logs are kept in memory and only printed for failed tasks.
"""
import importlib.util
import json
import os
import re
import sys
import threading
import time
import unicodedata

import websocket

URL = "ws://127.0.0.1:25599/"
HERE = os.path.dirname(os.path.abspath(__file__))

# 启用 Windows 终端 ANSI 转义支持
if os.name == "nt":
    os.system("")

GREEN = "\033[32m"
RED = "\033[31m"
DIM = "\033[2m"
RESET = "\033[0m"
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class GameLostError(RuntimeError):
    """与客户端的连接中断（进程退出/崩溃/卡死超时），区别于普通 RPC 错误。"""


# --------------------------------------------------------------------------- RPC
class MC:
    def __init__(self, url=URL, timeout=240):
        self.ws = websocket.create_connection(url, timeout=timeout)
        self._id = 0

    def call(self, method, **params):
        self._id += 1
        mid = self._id
        try:
            self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
            while True:
                raw = self.ws.recv()
                if not raw:
                    raise GameLostError("连接已关闭（游戏进程可能已退出）")
                msg = json.loads(raw)
                if msg.get("id") == mid:
                    if msg.get("error") is not None:
                        raise RuntimeError(f"{method} error: {msg['error']}")
                    return msg.get("result")
        except (websocket.WebSocketException, OSError) as e:
            raise GameLostError(f"与客户端的连接中断: {e}") from e

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass

    def cmd(self, text, ticks=5):
        r = self.call("command", command=text, ticks=ticks)
        return "\n".join(l.get("text", "") for l in (r.get("output") or []))

    def freeze(self):
        return self.call("time.freeze", full=True)

    def unfreeze(self):
        return self.call("time.unfreeze")

    def step(self, n):
        return self.call("time.step", ticks=n)

    def block(self, x, y, z):
        return self.call("block", x=x, y=y, z=z)

    def entities(self, type=None, radius=80, limit=300):
        p = {"radius": radius, "limit": limit}
        if type:
            p["type"] = type
        return self.call("entities", **p)

    def tp(self, x, y, z):
        return self.call("teleport", x=x, y=y, z=z)

    def world_list(self):
        return self.call("world.list")

    def world_create(self, name, **kw):
        return self.call("world.create", name=name, **kw)

    def world_join(self, name):
        return self.call("world.join", name=name)

    def wait_ready(self, timeout_s=600):
        """等待客户端真正就绪（MCTest 控制端口在加载早期就已监听，能连上不代表能操作）。"""
        start = time.time()
        last = None
        while time.time() - start < timeout_s:
            try:
                st = self.call("status")
                if st.get("ready") and st.get("state") in ("title", "in-world"):
                    return st
                last = st.get("state")
            except GameLostError:
                raise  # 连接已断，重试无意义，立即上报
            except Exception as e:  # noqa
                last = str(e)
            time.sleep(1)
        raise RuntimeError(f"客户端 {timeout_s}s 内未就绪 (最后状态: {last})")

    def quit(self):
        return self.call("quit")

    # ---- GUI (MCTest snapshot/click) ----
    def snapshot(self):
        return self.call("snapshot")

    def click_widget(self, wid):
        return self.call("clickWidget", id=wid)

    def key(self, key, action="tap"):
        return self.call("key", key=key, action=action)

    def close_screen(self):
        return self.call("closeScreen")


def connect_retry(timeout_s=900):
    start = time.time()
    last = None
    while time.time() - start < timeout_s:
        mc = None
        try:
            mc = MC()
            mc.world_list()
            mc.wait_ready(max(30, timeout_s - (time.time() - start)))
            return mc
        except Exception as e:  # noqa
            last = e
            if mc:
                mc.close()
            time.sleep(3)
    raise RuntimeError(f"MCTest not reachable: {last}")


# --------------------------------------------------------------------------- parsing
def parse_items(nbt):
    res = {}
    if not nbt:
        return res
    # 兼容两种 SNBT: 方块 NBT 紧凑格式 {Slot:0b,count:1,id:"..."}
    # 与 data get 命令输出 {count: 5, Slot: 0b, id: "..."}（带空格、字段顺序不定）
    for obj in re.finditer(r"\{[^{}]*?Slot:\s*(\d+)b[^{}]*\}", nbt):
        s = obj.group(0)
        slot = int(obj.group(1))
        idm = re.search(r'id:\s*"([^"]+)"', s)
        cm = re.search(r'count:\s*(\d+)', s)
        if idm and cm:
            iid = idm.group(1)
            if iid.startswith("minecraft:"):
                iid = iid[10:]
            res[slot] = (iid, int(cm.group(1)))
    return res


def parse_cooldown(nbt):
    m = re.search(r"TransferCooldown:(-?\d+)", nbt or "")
    return int(m.group(1)) if m else None


def norm_items(d):
    return {int(k): (v[0], int(v[1])) for k, v in d.items()}


def fmt_items(d):
    if not d:
        return "empty"
    return " ".join(f"[{k}]{v[0]}x{v[1]}" for k, v in sorted(d.items()))


def read_container(mc, pos):
    b = mc.block(*pos)
    be = b.get("blockEntity")
    nbt = be.get("nbt", "") if be else ""
    return parse_items(nbt), parse_cooldown(nbt), b.get("id"), b.get("properties") or {}, nbt


def cart_items(mc):
    txt = mc.cmd("data get entity @e[type=hopper_minecart,sort=nearest,limit=1] Items")
    return parse_items(txt)


def cart_pos(mc):
    txt = mc.cmd("data get entity @e[type=hopper_minecart,sort=nearest,limit=1] Pos")
    nums = re.findall(r"(-?\d+(?:\.\d+)?)d", txt)
    return [float(n) for n in nums[:3]] if len(nums) >= 3 else None


def item_drops(mc, radius=80):
    r = mc.entities(type="item", radius=radius)
    out = []
    for e in r.get("entities", []):
        it = e.get("item") or {}
        iid = it.get("item", "?")
        if iid.startswith("minecraft:"):
            iid = iid[10:]
        out.append((iid, int(it.get("count", 0))))
    return out


# --------------------------------------------------------------------------- spec loading
def load_specs(directory=HERE):
    specs = []
    for fn in sorted(os.listdir(directory)):
        if fn.startswith("test_") and fn.endswith(".py"):
            path = os.path.join(directory, fn)
            mod_name = fn[:-3]
            spec_mod = importlib.util.spec_from_file_location(mod_name, path)
            mod = importlib.util.module_from_spec(spec_mod)
            spec_mod.loader.exec_module(mod)
            if hasattr(mod, "SPEC"):
                s = mod.SPEC
                s.setdefault("id", mod_name)
                s["_file"] = fn
                specs.append(s)
    specs.sort(key=lambda s: s.get("order", s["id"]))
    return specs


# --------------------------------------------------------------------------- world setup
def setup_world(mc, world_name="EasyHopper Test"):
    worlds = mc.world_list().get("worlds", [])
    target = next((w for w in worlds if w.get("name") == world_name), None)
    if target:
        mc.world_join(target["levelId"])
    else:
        mc.world_create(world_name, flat=True, gamemode="creative",
                        difficulty="peaceful", cheats=True, structures=False)
    grass_y = None
    for y in range(-40, -65, -1):
        b = mc.block(0, y, 0)
        if b.get("id") == "minecraft:grass_block":
            grass_y = y
            break
    if grass_y is None:
        for y in range(-40, -65, -1):
            b = mc.block(0, y, 0)
            if b.get("id") not in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air"):
                grass_y = y
                break
    if grass_y is None:
        raise RuntimeError("could not detect superflat surface")
    base_y = grass_y + 1
    mc.cmd(f"setworldspawn 0 {base_y} 0")
    mc.tp(-4, base_y, -4)
    return base_y, grass_y


# --------------------------------------------------------------------------- live display
class Task:
    def __init__(self, spec, loader=None):
        self.loader = loader
        self.id = spec["id"]
        self.title = spec.get("title", "")
        self.total = max((ev["tick"] for ev in spec.get("timeline", [])), default=0)
        self.tick = 0
        self.status = "pending"   # pending / running / done / error
        self.passed = 0
        self.failed = 0
        self.error = None


def _disp_width(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _pad(s, w):
    return s + " " * max(0, w - _disp_width(s))


class Display:
    """多行任务进度：每任务一行，运行中绿色旋转圈，完成后变勾勾；出错变红叉。"""

    def __init__(self, tasks):
        self.tasks = tasks
        self.lock = threading.Lock()
        self.frame = 0
        self._stop = False
        self._started = False
        self.title_w = max((_disp_width(t.title) for t in tasks), default=0)
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self.thread.start()

    def _loop(self):
        while not self._stop:
            with self.lock:
                self._render()
            self.frame += 1
            time.sleep(0.1)

    def _line(self, t):
        pref = f"{t.loader:<9} " if t.loader else ""
        name = f"{pref}{t.id:<11} {_pad(t.title, self.title_w)}"
        if t.status == "running":
            pct = (t.tick / t.total * 100) if t.total else 100.0
            w = 12
            filled = int(w * pct / 100)
            bar = "█" * filled + "░" * (w - filled)
            return (f"{GREEN}{SPINNER[self.frame % len(SPINNER)]}{RESET} {name}  "
                    f"{bar} {pct:5.1f}%  tick {t.tick}/{t.total}")
        if t.status == "done":
            return f"{GREEN}✔{RESET} {name}  {t.passed}/{t.passed + t.failed} 通过"
        if t.status == "error":
            return f"{RED}✘{RESET} {name}  {t.error or '失败'}"
        return f"{DIM}○ {name}{RESET}"

    def _render(self):
        lines = [self._line(t) for t in self.tasks]
        if not lines:
            return
        if not self._started:
            sys.stdout.write("\n".join(lines) + "\n")
            self._started = True
        else:
            sys.stdout.write(f"\033[{len(lines)}F" + "".join(l + "\033[K\n" for l in lines))
        sys.stdout.flush()

    def stop(self):
        self._stop = True
        self.thread.join(timeout=2)
        with self.lock:
            self._render()


# --------------------------------------------------------------------------- runner
class Runner:
    def __init__(self, mc, base_y, gap=3):
        self.mc = mc
        self.base_y = base_y
        self.gap = gap
        self.next_x = 0
        self.results = []
        self.test_summary = []
        self.task_logs = {}
        self.game_lost = None  # 非 None 表示游戏中途退出，值为原因

    def allocate(self, spec):
        dx = spec.get("space", [1, 1, 1])[0]
        ox = self.next_x
        self.next_x += dx + self.gap
        return ox, self.base_y, 0

    def abs(self, origin, rel):
        return (origin[0] + rel[0], origin[1] + rel[1], origin[2] + rel[2])

    def absf(self, origin, rel):
        return (origin[0] + rel[0], origin[1] + rel[1], origin[2] + rel[2])

    def place_blocks(self, spec, origin):
        placed, skipped = 0, 0
        for blk in spec.get("blocks", []):
            pos = self.abs(origin, blk["pos"])
            desired = blk["id"]
            base_id, _, state = desired.partition("[")
            state = state.rstrip("]")
            want_props = {}
            if state:
                for kv in state.split(","):
                    k, _, v = kv.partition("=")
                    want_props[k] = v
            cur = self.mc.block(*pos)
            cur_id = cur.get("id")
            cur_props = cur.get("properties") or {}
            ok = cur_id == base_id and all(cur_props.get(k) == v for k, v in want_props.items())
            if ok:
                skipped += 1
                continue
            self.mc.cmd(f"setblock {pos[0]} {pos[1]} {pos[2]} {desired}")
            placed += 1
        return placed, skipped

    def clear_area(self, spec, origin):
        # 原点随测试集/顺序变化，先清空区域内旧运行残留的方块（fill 可能洒落容器内容物，随后统一 kill）
        sx, sy, sz = spec["space"]
        x, y, z = origin
        self.mc.cmd(f"fill {x} {y} {z} {x + sx - 1} {y + sy - 1} {z + sz - 1} air")

    def clear_containers(self, spec, origin):
        for blk in spec.get("blocks", []):
            base_id = blk["id"].partition("[")[0]
            if base_id in ("minecraft:chest", "minecraft:hopper", "minecraft:trapped_chest"):
                pos = self.abs(origin, blk["pos"])
                self.mc.cmd(f"data remove block {pos[0]} {pos[1]} {pos[2]} Items")

    def set_config(self, spec):
        cfg = spec.get("config", {})
        for k, v in cfg.items():
            val = str(v).lower() if isinstance(v, bool) else str(v)
            self.mc.cmd(f"easyhopper set {k} {val}")

    def do_action(self, act, origin, ctx):
        a = act["a"]
        mc = self.mc
        if a == "item":
            p = self.abs(origin, act["pos"])
            mc.cmd(f"item replace block {p[0]} {p[1]} {p[2]} container.{act['slot']} with minecraft:{act['item']} {act['count']}")
        elif a == "cooldown":
            p = self.abs(origin, act["pos"])
            mc.cmd(f"data modify block {p[0]} {p[1]} {p[2]} TransferCooldown set value {act['value']}")
        elif a == "clear":
            p = self.abs(origin, act["pos"])
            mc.cmd(f"data remove block {p[0]} {p[1]} {p[2]} Items")
        elif a == "setblock":
            p = self.abs(origin, act["pos"])
            mc.cmd(f"setblock {p[0]} {p[1]} {p[2]} {act['id']}")
        elif a == "summon_item":
            x, y, z = self.absf(origin, act["at"])
            ng = "1b" if act.get("nogravity") else "0b"
            mc.cmd(f'summon item {x} {y} {z} {{Item:{{id:"minecraft:{act["item"]}",count:{act["count"]}}},NoGravity:{ng},Motion:[0d,0d,0d]}}')
        elif a == "summon_cart":
            x, y, z = self.absf(origin, act["at"])
            mc.cmd(f"summon hopper_minecart {x} {y} {z}")
        elif a == "read_cart":
            ctx["cart"] = cart_pos(mc)
        elif a == "summon_item_cart":
            cart = ctx.get("cart")
            if not cart:
                raise RuntimeError("summon_item_cart before read_cart")
            d = act["d"]
            x, y, z = cart[0] + d[0], cart[1] + d[1], cart[2] + d[2]
            ng = "1b" if act.get("nogravity") else "0b"
            mc.cmd(f'summon item {x} {y} {z} {{Item:{{id:"minecraft:{act["item"]}",count:{act["count"]}}},NoGravity:{ng},Motion:[0d,0d,0d]}}')
        elif a == "kill_items":
            mc.cmd("kill @e[type=item]")
        elif a == "kill_carts":
            mc.cmd("kill @e[type=hopper_minecart]")
        elif a == "config":
            v = act["value"]
            val = str(v).lower() if isinstance(v, bool) else str(v)
            mc.cmd(f"easyhopper set {act['key']} {val}")
        else:
            raise RuntimeError(f"unknown action {a}")

    def check_expect(self, exp, origin, ctx, spec, tick):
        e = exp["e"]
        mc = self.mc
        if e == "container":
            p = self.abs(origin, exp["pos"])
            items, cd, bid, _, nbt = read_container(mc, p)
            want = norm_items(exp["items"])
            desc = f"container{exp['pos']}"
            expected, actual = fmt_items(want), fmt_items(items)
            ok = items == want
        elif e == "cooldown":
            p = self.abs(origin, exp["pos"])
            _, cd, _, _, _ = read_container(mc, p)
            desc = f"cooldown{exp['pos']}"
            expected, actual = str(exp["value"]), str(cd)
            ok = cd == exp["value"]
        elif e == "cart_items":
            items = cart_items(mc)
            want = norm_items(exp["items"])
            desc = "cart_items"
            expected, actual = fmt_items(want), fmt_items(items)
            ok = items == want
        elif e == "cart_count":
            items = cart_items(mc)
            total = sum(v[1] for v in items.values())
            desc = "cart_count"
            expected, actual = str(exp["count"]), str(total)
            ok = total == exp["count"]
        elif e == "item_entities":
            time.sleep(0.25)  # 等客户端同步实体增删包（entities 读客户端 level）
            drops = item_drops(mc)
            desc = "item_entities"
            expected, actual = str(exp["count"]), str(len(drops))
            ok = len(drops) == exp["count"]
        elif e == "item_entities_items":
            time.sleep(0.25)
            drops = item_drops(mc)
            want = sorted((i, int(c)) for i, c in exp["items"])
            got = sorted(drops)
            desc = "item_entities_items"
            expected, actual = str(want), str(got)
            ok = got == want
        else:
            raise RuntimeError(f"unknown expect {e}")
        self.results.append({
            "test": spec["id"], "tick": tick, "check": desc,
            "expected": expected, "actual": actual, "ok": ok,
        })
        return ok

    def run_test(self, spec, task, barrier=None):
        origin = self.allocate(spec)
        ctx = {}
        logs = self.task_logs.setdefault(spec["id"], [])
        logs.append(f"=== {spec['id']} {spec.get('title','')} origin={origin} ===")
        self.mc.freeze()  # full freeze：time.step 才能按刻推进（冻结期命令/网络包照常处理）
        self.clear_area(spec, origin)
        # 先杀矿车再杀掉落物：矿车被杀会掉落其内容物，清区域也可能洒落旧容器内容物
        self.mc.cmd("kill @e[type=hopper_minecart]")
        self.mc.cmd("kill @e[type=item]")
        self.set_config(spec)
        placed, skipped = self.place_blocks(spec, origin)
        self.clear_containers(spec, origin)
        logs.append(f"blocks placed={placed} skipped={skipped}")
        timeline = sorted(spec.get("timeline", []), key=lambda ev: ev["tick"])
        cur = 0
        passed = failed = 0
        task.status = "running"
        for ev in timeline:
            t = ev["tick"]
            if t > cur:
                self.mc.step(t - cur)
                cur = t
                task.tick = cur
            for exp in ev.get("expect", []):
                if self.check_expect(exp, origin, ctx, spec, t):
                    passed += 1
                else:
                    failed += 1
                task.passed, task.failed = passed, failed
            for act in ev.get("actions", []):
                self.do_action(act, origin, ctx)
            if barrier is not None:
                barrier.wait(timeout=600)  # 双端同步：两端都完成本事件才继续
        self.test_summary.append({
            "id": spec["id"], "title": spec.get("title", ""),
            "checks": passed + failed, "passed": passed, "failed": failed,
            "ticks": cur, "origin_x": origin[0],
        })
        logs.append(f"{spec['id']}: passed={passed} failed={failed} ticks={cur}")
        if failed == 0:
            task.status = "done"
        else:
            task.status = "error"
            task.error = f"{failed} 项检查失败"
        return failed == 0

    def run_all(self, specs):
        tasks = [Task(s) for s in specs]
        display = Display(tasks)
        display.start()
        for i, (spec, task) in enumerate(zip(specs, tasks)):
            try:
                self.run_test(spec, task)
            except GameLostError as e:
                # 游戏中途退出：当前任务失败，剩余任务不再执行，整体判失败
                task.status = "error"
                task.error = "客户端已退出"
                self.task_logs.setdefault(spec["id"], []).append(f"{spec['id']} GAME LOST: {e}")
                self.test_summary.append({
                    "id": spec["id"], "title": spec.get("title", ""),
                    "checks": task.passed + task.failed, "passed": task.passed,
                    "failed": -1, "ticks": task.tick, "origin_x": None, "error": str(e),
                })
                self.game_lost = str(e)
                for t2, s2 in zip(tasks[i + 1:], specs[i + 1:]):
                    t2.status = "error"
                    t2.error = "未执行：客户端已退出"
                    self.test_summary.append({
                        "id": s2["id"], "title": s2.get("title", ""),
                        "checks": 0, "passed": 0, "failed": -1, "ticks": 0,
                        "origin_x": None, "error": "未执行：客户端已退出",
                    })
                break
            except Exception as e:  # noqa
                task.status = "error"
                task.error = str(e)
                self.task_logs.setdefault(spec["id"], []).append(f"{spec['id']} EXCEPTION: {e}")
                self.test_summary.append({
                    "id": spec["id"], "title": spec.get("title", ""),
                    "checks": task.passed + task.failed, "passed": task.passed,
                    "failed": -1, "ticks": task.tick, "origin_x": None, "error": str(e),
                })
        try:
            self.mc.cmd("kill @e[type=hopper_minecart]")
            self.mc.cmd("kill @e[type=item]")
        except Exception:
            pass
        display.stop()
        return self.test_summary

    def print_error_details(self):
        """仅出错的任务才显示其日志与失败明细（未执行的跳过）。"""
        bad = [r for r in self.test_summary
               if r["failed"] != 0 and not str(r.get("error", "")).startswith("未执行")]
        for r in bad:
            tid = r["id"]
            print(f"\n---------- {tid} 任务日志 ----------")
            for l in self.task_logs.get(tid, []):
                print(l)
            fails = [c for c in self.results if c["test"] == tid and not c["ok"]]
            if fails:
                print(f"{'刻':>5}  {'检查':<22}{'期望':<30}{'实际':<30}")
                for c in fails:
                    print(f"{c['tick']:>5}  {c['check']:<22}{c['expected']:<30}{c['actual']:<30}")


def run_dual(runners, specs):
    """双端同步执行：各端并行推进同一 SPEC 时间线，每个事件边界互等
    （两端都检测完毕后才继续下一刻）。任一端客户端退出即中止整轮，
    剩余测试标记为未执行。各端 world 冻结静止，互不影响。"""
    tasks = {}
    flat = []
    for spec in specs:
        for loader, _runner in runners.items():
            t = Task(spec, loader)
            tasks[(loader, spec["id"])] = t
            flat.append(t)
    display = Display(flat)
    display.start()
    aborted = False
    try:
        for spec in specs:
            if aborted:
                for loader, runner in runners.items():
                    task = tasks[(loader, spec["id"])]
                    task.status = "error"
                    task.error = "未执行：客户端已退出"
                    runner.test_summary.append({
                        "id": spec["id"], "title": spec.get("title", ""),
                        "checks": 0, "passed": 0, "failed": -1, "ticks": 0,
                        "origin_x": None, "error": "未执行：客户端已退出",
                    })
                continue
            barrier = threading.Barrier(len(runners))
            errs = []

            def worker(loader, runner):
                task = tasks[(loader, spec["id"])]
                try:
                    runner.run_test(spec, task, barrier)
                except GameLostError as e:
                    errs.append(e)
                    runner.game_lost = str(e)
                    task.status = "error"
                    task.error = "客户端已退出"
                    runner.task_logs.setdefault(spec["id"], []).append(
                        f"{spec['id']} GAME LOST: {e}")
                    runner.test_summary.append({
                        "id": spec["id"], "title": spec.get("title", ""),
                        "checks": task.passed + task.failed, "passed": task.passed,
                        "failed": -1, "ticks": task.tick, "origin_x": None, "error": str(e),
                    })
                    barrier.abort()
                except threading.BrokenBarrierError:
                    errs.append(GameLostError("同步中断：另一端客户端已退出"))
                    task.status = "error"
                    task.error = "另一客户端已退出"
                    runner.test_summary.append({
                        "id": spec["id"], "title": spec.get("title", ""),
                        "checks": task.passed + task.failed, "passed": task.passed,
                        "failed": -1, "ticks": task.tick, "origin_x": None,
                        "error": "另一客户端已退出",
                    })
                except Exception as e:  # noqa
                    errs.append(e)
                    task.status = "error"
                    task.error = str(e)
                    runner.task_logs.setdefault(spec["id"], []).append(
                        f"{spec['id']} EXCEPTION: {e}")
                    runner.test_summary.append({
                        "id": spec["id"], "title": spec.get("title", ""),
                        "checks": task.passed + task.failed, "passed": task.passed,
                        "failed": -1, "ticks": task.tick, "origin_x": None, "error": str(e),
                    })
                    barrier.abort()

            threads = [threading.Thread(target=worker, args=(l, r), daemon=True)
                       for l, r in runners.items()]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            if errs:
                aborted = True
        # 收尾清理（与单端一致）：矿车被杀会掉落内容物，故先矿车后掉落物
        for runner in runners.values():
            try:
                runner.mc.cmd("kill @e[type=hopper_minecart]")
                runner.mc.cmd("kill @e[type=item]")
            except Exception:
                pass
    finally:
        display.stop()


# --------------------------------------------------------------------------- GUI (配置界面权限)
def gui_snapshot(mc):
    """读取当前界面控件树: {screen:{simpleName,title}, widgets:[{id,type,text,active,visible,...}]}。"""
    return mc.snapshot()


def gui_find_widgets(snap, *, wtype=None, text_in=None):
    """按 type 与 text(子串,忽略大小写) 过滤控件。"""
    out = []
    for w in snap.get("widgets") or []:
        if wtype and w.get("type") != wtype:
            continue
        if text_in:
            text = (w.get("text") or "").lower()
            if not any(t.lower() in text for t in text_in):
                continue
        out.append(w)
    return out


def gui_screen_simple(snap):
    s = snap.get("screen")
    return (s or {}).get("simpleName")


def config_gui_editable_cycles(snap):
    """从配置界面 snapshot 判定权限态。

    boolean 项用 CycleButton、int 项用 EditBox 呈现; 控件 active 源自
    EasyHopperConfigScreen 的 editable = !waitingSync && canModifyInGame && hasPermission。
    有权限 -> 至少一个 cycle active; 无权限 -> 全部 cycle 不 active。
    ALLOW_OP_MODIFY 标注 canModifyInGame=false, 控件恒不可编辑, 不影响本判定。
    返回 (editable_count, total_count); total=0 表示未识别到配置控件。
    """
    cycles = gui_find_widgets(snap, wtype="cycle")
    editable = [w for w in cycles if w.get("active")]
    return len(editable), len(cycles)