# -*- coding: utf-8 -*-
"""
整机测试：用模拟秤连做 20 道菜，看算出来的钠和实际倒出的差多少
用法：python dev/selftest_run.py
每道菜的用量、先后顺序、倒还是舀、倒多了再倒回去，都是随机的。称重和计算用的就是正式程序（recorder.py）
测的是程序算得对不对，不是真实的秤有多少误差
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())
sys.path[:0] = [str(HERE), str(ROOT)]
import seasonings  # noqa: E402
import storage  # noqa: E402
import ui  # noqa: E402
from selftest import cook_once  # noqa: E402

DISHES = 20
# 输出用的中文
MSG = {
    "title": "整机测试",
    "file": "   模拟秤，{} 道菜，用量和动作随机",
    "dish": "  第 {:>2} 道   实际 {:>6} 毫克   算出 {:>6} 毫克   误差 {:+.2f}%   钠最多：{}  ",
    "sum": "  平均误差 {:.2f}%，最大 {:.2f}%；钠最多的调料找对 {} / {} 道",
    "note": "  测的是程序，不是真实的秤",
}


def main():
    items = seasonings.load()
    cals = storage.load_json("calibration_sim.json")
    ui.out(ui.bold(MSG["title"]) + ui.dim(MSG["file"].format(DISHES)))
    errors = []
    right = 0
    for n in range(DISHES):
        r = cook_once(items, cals)
        errors.append(abs(r["error"]))
        right += r["top_ok"]
        good = r["top_ok"] and not r["problems"]
        ui.out(MSG["dish"].format(n + 1, r["real"], r["measured"], r["error"], r["top"]) + ui.mark(good))
        time.sleep(0.15)
    ui.out(ui.bold(MSG["sum"].format(sum(errors) / DISHES, max(errors), right, DISHES)))
    ui.out(ui.dim(MSG["note"]))


if __name__ == "__main__":
    main()
