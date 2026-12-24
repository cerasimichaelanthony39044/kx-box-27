# -*- coding: utf-8 -*-
"""
信号检查：ESP32 每秒发几行，每个秤读不到几次，最长连着几次读不到
用法：python hw/signal_check.py
偶尔读不到一次没关系；连着读不到超过 config.SIGNAL_TIMEOUT 秒，网页上就显示“没有信号”，多半是线松了
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())
sys.path[:0] = [str(HERE), str(ROOT)]
import config  # noqa: E402
import ui  # noqa: E402

SAMPLE = Path(__file__).resolve().parent / "esp32_sample.txt"
NAMES = ["盐", "鸡精", "生抽", "蚝油"]
# 输出用的中文
MSG = {
    "title": "信号检查",
    "rate": "   hw/esp32_sample.txt，{} 行，每秒 {:.1f} 行",
    "head": ("调料", "读不到", "最长连着", "判断"),
    "times": "{} 次",
    "ok": "正常",
    "lost": "可能断线",
    "limit": "  连着 {:.0f} 行（{} 秒）读不到算没有信号",
    "oil": "  通道 4（油）还没启用，一直是 null  ",
}


def main():
    lines = [json.loads(x) for x in SAMPLE.read_text(encoding="utf-8").splitlines() if x.strip()]
    seconds = (lines[-1]["t"] - lines[0]["t"]) / 1000
    rate = (len(lines) - 1) / seconds
    ui.out(ui.bold(MSG["title"]) + ui.dim(MSG["rate"].format(len(lines), rate)))
    h = MSG["head"]
    ui.out("  " + ui.ljust(h[0], 8) + ui.rjust(h[1], 8) + ui.rjust(h[2], 12) + "    " + h[3])
    limit = config.SIGNAL_TIMEOUT * rate
    for n, name in enumerate(NAMES):
        values = [x["raw"][n] for x in lines]
        longest = run = 0
        for v in values:
            run = run + 1 if v is None else 0
            longest = max(longest, run)
        good = longest < limit
        ui.out("  " + ui.ljust(name, 8) + ui.rjust(MSG["times"].format(values.count(None)), 8)
               + ui.rjust(MSG["times"].format(longest), 12) + "    " + ui.mark(good) + " " + MSG["ok" if good else "lost"])
    ui.out(ui.dim(MSG["limit"].format(limit, config.SIGNAL_TIMEOUT)))
    oil_off = all(x["raw"][4] is None for x in lines)
    ui.out(MSG["oil"] + ui.mark(oil_off))


if __name__ == "__main__":
    main()
