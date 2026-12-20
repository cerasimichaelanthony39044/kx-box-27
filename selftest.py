# 整机测试：用模拟秤自动连做很多道菜，把算出来的结果和“实际倒出的量”对比
# 称重和计算用的就是正式程序的 recorder.py，所以能检查出程序算得对不对。
# 测的是程序，不是真实的秤。真实的秤有多少误差，要用砝码另外测。
import random
import threading
import time

import config
from recorder import Recorder
from simulator import Simulator
from sodium import summarize

DISHES = 100                # 一次测多少道菜
SECONDS_PER_DISH = 0.5      # 每道菜之间停一下，让人看清楚
# 每种调料随机用多少克：(最少, 最多)，顺序是通道 0–3：盐、鸡精、生抽、蚝油
AMOUNTS = [(8, 30), (4, 15), (30, 150), (20, 80)]


class NoBook:
    """测试时不存档，也不碰真正的数据库。"""
    database = None

    def find_recipe(self, name):
        return None

    def add_record(self, name, summary):
        return None


class NoDatabase:
    def add_log(self, *args):
        pass


NoBook.database = NoDatabase()


def cook_once(seasonings, calibrations):
    """随机做一道菜，返回测试结果。时间是假的，所以一瞬间就能做完。"""
    simulator = Simulator()
    recorder = Recorder(seasonings, calibrations, NoBook())
    now = 100.0

    def run(seconds):
        nonlocal now
        for _ in range(round(seconds * 10)):
            now += 0.1
            recorder.add_line(simulator.next_line(now), now)

    run(2)
    before = list(simulator.bottles)
    problems = recorder.start(now)
    order = random.sample(range(4), 4)                  # 放调料的先后顺序也随机
    for n in order:
        grams = random.uniform(*AMOUNTS[n])          # 人倒调料不会刚好是整数克
        action = random.choice(["pour", "scoop", "pour_back"])
        if action == "pour_back":                       # 倒多了，再倒回去一些
            extra = random.uniform(5, 20)
            simulator.do("pour", n, grams + extra)
            run(4)
            simulator.do("pour_back", n, extra)
        else:
            simulator.do(action, n, grams)
        run(4)
    problems += recorder.finish(now)

    real = summarize([a - b for a, b in zip(before, simulator.bottles)], recorder.seasonings)
    measured = recorder.state(now)
    return {
        "real": round(real["total"]),
        "measured": round(measured["total"]),
        "error": (measured["total"] - real["total"]) / real["total"] * 100,
        "top": real["top"]["name"],
        "top_ok": measured["top"] is not None and measured["top"]["name"] == real["top"]["name"],
        "problems": problems,
    }


class SelfTest:
    def __init__(self):
        self.lock = threading.Lock()
        self.results = []
        self.running = False

    def start(self, seasonings, calibrations, dishes=DISHES, pause=SECONDS_PER_DISH):
        with self.lock:
            if self.running:
                return ["正在测试，请等它做完"]
            self.running = True
            self.results = []
        threading.Thread(target=self._run, args=(seasonings, calibrations, dishes, pause), daemon=True).start()
        return []

    def _run(self, seasonings, calibrations, dishes, pause):
        try:
            for _ in range(dishes):
                result = cook_once(seasonings, calibrations)
                with self.lock:
                    self.results.append(result)
                time.sleep(pause)
        finally:
            self.running = False

    def state(self):
        with self.lock:
            results = list(self.results)
        errors = [abs(r["error"]) for r in results]
        return {
            "running": self.running,
            "total": DISHES,
            "done": len(results),
            "average_error": sum(errors) / len(errors) if errors else 0,
            "max_error": max(errors, default=0),
            "top_ok": sum(r["top_ok"] for r in results),
            "failed": sum(bool(r["problems"]) for r in results),
            "results": results,
        }
