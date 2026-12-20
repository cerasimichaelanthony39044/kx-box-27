# 硬件监测：记住最近收到的读数，给“硬件监测”页面画曲线、看收发是否正常
import threading
import time
from collections import deque

KEEP_LINES = 300        # 记住最近多少行，大约 30 秒


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.lines = deque(maxlen=KEEP_LINES)
        self.count = 0          # 一共收到多少行读数

    def add(self, line, weights, now=None):
        if '"raw"' not in line:
            return              # ESP32 开机时会输出几行别的文字
        with self.lock:
            self.count += 1
            self.lines.append({"n": self.count, "time": time.monotonic() if now is None else now,
                               "line": line, "weights": weights})

    def state(self, after=0, now=None):
        """返回第 after 行之后的新读数，以及最近 5 秒平均每秒几行。"""
        now = time.monotonic() if now is None else now
        with self.lock:
            recent = [x for x in self.lines if now - x["time"] < 5]
            return {"count": self.count, "rate": round(len(recent) / 5, 1),
                    "lines": [{"n": x["n"], "line": x["line"], "weights": x["weights"]}
                              for x in self.lines if x["n"] > after]}
