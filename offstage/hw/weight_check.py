# -*- coding: utf-8 -*-
"""
读数换算成克：ESP32 发来的是原始读数，用每个秤自己的校准值换算成克，再看最近 1 秒稳不稳
用法：python hw/weight_check.py
读数在 hw/esp32_sample.txt：2026-12-20 校准后，从四个秤上录的 15 秒真读数（已按现在的通道顺序排好）
重量 = (读数 - 空托盘读数) / 系数；最近 1 秒里最重和最轻相差不到 stable_g 克才算稳定（config.py）
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())
sys.path[:0] = [str(HERE), str(ROOT)]
import config  # noqa: E402
import storage  # noqa: E402
import ui  # noqa: E402
from recorder import Channel  # noqa: E402  正式程序里的秤，最后用它再算一遍

SAMPLE = Path(__file__).resolve().parent / "esp32_sample.txt"
NAMES = ["盐", "鸡精", "生抽", "蚝油"]
# 输出用的中文
MSG = {
    "title": "读数换算成克",
    "file": "   hw/esp32_sample.txt，{} 行，约 {:.0f} 秒",
    "head": ("调料", "原始读数", "重量", "1 秒内波动", "稳定"),
    "gram": "{:.1f} 克",
    "check": "  用正式程序（recorder.py）再算一遍：{} 个秤结果一样  ",
}


def main():
    lines = [json.loads(x) for x in SAMPLE.read_text(encoding="utf-8").splitlines() if x.strip()]
    cals = storage.load_calibrations("calibration_serial.json", len(config.SCALE_TYPES))
    seconds = (lines[-1]["t"] - lines[0]["t"]) / 1000
    ui.out(ui.bold(MSG["title"]) + ui.dim(MSG["file"].format(len(lines), seconds)))
    h = MSG["head"]
    ui.out("  " + ui.ljust(h[0], 8) + ui.rjust(h[1], 10) + ui.rjust(h[2], 12) + ui.rjust(h[3], 14) + ui.rjust(h[4], 8))
    same = 0
    for n, name in enumerate(NAMES):
        cal = cals[n]
        limit = config.SCALE_LIMITS[config.SCALE_TYPES[n]]["stable_g"]
        raws = [x["raw"][n] for x in lines[-10:] if x["raw"][n] is not None]
        grams = [(r - cal["raw0"]) / cal["factor"] for r in raws]
        swing = max(grams) - min(grams)
        ui.out("  " + ui.ljust(name, 8) + ui.rjust(raws[-1], 10) + ui.rjust(MSG["gram"].format(grams[-1]), 12)
               + ui.rjust(MSG["gram"].format(swing), 14) + "     " + ui.mark(swing < limit))
        channel = Channel(n, {"name": name}, cal)
        channel.raws = [(0, r) for r in raws]
        channel._convert()
        close = all(abs(g - w) < 0.01 for g, (_, w) in zip(grams, channel.readings))
        same += close and channel.is_stable() == (swing < limit)
    ui.out(MSG["check"].format(same) + ui.mark(same == len(NAMES)))


if __name__ == "__main__":
    main()
