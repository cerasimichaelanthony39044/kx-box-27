# 模拟秤：没有硬件时用它代替 ESP32，输出的每一行和真实串口的格式完全一样
import json
import random
import threading
import time

# 模拟的秤“真实”的零点和系数，和 data/calibration_sim.json 里的校准值对应
RAW0 = [81234, 79881, 102933, 99120]
FACTOR = [1050.0, 1020.0, 210.0, -205.0]

FULL_BOTTLES = [600, 450, 1600, 1300]    # 装满时每瓶连容器的重量（克）
EMPTY_BOTTLE = 100                       # 空瓶的重量（克），再倒也不会更轻
NOISE = [0.15, 0.15, 0.5, 0.5]           # 平时读数的微小波动（克）
SHAKE = [6, 6, 15, 15]                   # 打开“读数抖动”后的波动（克）

# 测试用例里的用量：(通道, 克)，顺序和演示流程一致
DEMO_STEPS = [(2, 100), (0, 20), (3, 50), (1, 10)]


class Simulator:
    def __init__(self):
        self.lock = threading.RLock()
        self.now = 0.0
        self.reset()

    def reset(self):
        """所有瓶子装满，放回自己的位置。"""
        self.bottles = list(FULL_BOTTLES)   # 每个瓶子现在的重量
        self.trays = [0, 1, 2, 3]           # 每个秤上放着几号瓶子，None 表示空着
        self.weights = [0, 0, 0, 0]         # 每个秤上放着多少克的砝码，校准时用
        self.shaking = False
        self.todo = []                      # 排队等着做的动作：[(时间, 函数, 参数), ...]

    # ---------- 产生读数 ----------

    def next_line(self, now):
        """返回一行串口格式的文字。now 是当前时间（秒）。"""
        with self.lock:
            self.now = now
            # 先做到时间的动作
            due = [job for job in self.todo if job[0] <= now]
            self.todo = [job for job in self.todo if job[0] > now]
            for _, action, args in sorted(due, key=lambda job: job[0]):
                action(*args)

            raw = []
            for i, bottle in enumerate(self.trays):
                weight = self.weights[i] if bottle is None else self.bottles[bottle]
                weight += random.gauss(0, NOISE[i])
                if self.shaking:
                    weight += random.uniform(-SHAKE[i], SHAKE[i])
                raw.append(round(RAW0[i] + weight * FACTOR[i]))
            raw.append(None)                # 通道 4（油）还没接
            return json.dumps({"t": int(now * 1000), "raw": raw})

    def status(self):
        """显示在网页右上角。"""
        return {"ok": True, "text": "模拟数据"}

    def lines(self):
        """每秒约 10 行，一直输出。"""
        while True:
            yield self.next_line(time.monotonic())
            time.sleep(0.1)

    # ---------- 动作 ----------

    def _later(self, seconds, action, *args):
        self.todo.append((self.now + seconds, action, args))

    def _add(self, n, grams):
        self.bottles[n] = max(EMPTY_BOTTLE, self.bottles[n] + grams)

    def take(self, n):
        """拿起 n 号瓶子，n 号秤上有砝码也一起拿走。"""
        self.weights[n] = 0
        if n in self.trays:
            self.trays[self.trays.index(n)] = None

    def put(self, n):
        """把 n 号瓶子放回自己的位置。"""
        self.take(n)
        self.trays[n] = n

    def load(self, n, grams):
        """校准：拿走瓶子，换成砝码。"""
        self.take(n)
        self.weights[n] = grams

    def pour(self, n, grams):
        """拿起，倒出一些，再放回。grams 是负数时表示倒回去或者补货。"""
        self.take(n)
        self._later(1.5, self._add, n, -grams)
        self._later(1.5, self.put, n)

    def scoop(self, n, grams):
        """瓶子不动，用勺在 1 秒内分几次舀走。"""
        for step in range(5):
            self._later(step * 0.2, self._add, n, -grams / 5)

    def swap(self):
        """把盐和鸡精放错格子。"""
        self.trays[0], self.trays[1] = 1, 0

    def put_all(self):
        self.trays = [0, 1, 2, 3]

    def shake(self):
        self.shaking = not self.shaking

    def demo(self):
        """按测试用例的用量，依次放四种调料。"""
        for i, (n, grams) in enumerate(DEMO_STEPS):
            self._later(i * 3.5, self.pour, n, grams)

    def do(self, action, n, grams):
        """网页上的模拟按钮都从这里进来。"""
        with self.lock:
            if action == "pour":
                self.pour(n, grams)
            elif action == "pour_back":
                self.pour(n, -grams)
            elif action == "scoop":
                self.scoop(n, grams)
            elif action == "load":
                self.load(n, grams)
            elif action == "take":
                self.take(n)
            elif action == "put":
                self.put(n)
            elif action in ("swap", "put_all", "shake", "demo", "reset"):
                getattr(self, action)()
            else:
                return ["没有这个模拟动作：" + action]
            return []
