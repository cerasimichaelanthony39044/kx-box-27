# -*- coding: utf-8 -*-
"""
算钠核对：用项目说明第 6 节的测试用例，检查正式程序算钠的公式（sodium.py）
用法：python dev/calc_check.py
标签值只是测试用的，正式使用以实际标签为准。生抽标的是每 100 毫升，要先用密度把克换成毫升
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())
sys.path[:0] = [str(HERE), str(ROOT)]
import ui  # noqa: E402
from sodium import summarize  # noqa: E402

TEST = [
    {"name": "盐", "sodium_mg": 39300, "unit": "100g"},
    {"name": "生抽", "sodium_mg": 6000, "unit": "100ml", "density": 1.15},
    {"name": "蚝油", "sodium_mg": 4000, "unit": "100g"},
    {"name": "鸡精", "sodium_mg": 19000, "unit": "100g"},
]
USED = [20, 100, 50, 10]                  # 用量（克）
EXPECT = [7860, 5217, 2000, 1900]         # 应得的钠（毫克）
EXPECT_PERCENT = [46.3, 30.7, 11.8, 11.2]
EXPECT_TOTAL = 16977
# 输出用的中文
MSG = {
    "title": "算钠核对",
    "file": "   项目说明第 6 节的测试用例（数值仅供测试）",
    "head": ("调料", "用量", "算出的钠", "应得", "占比"),
    "g": "{} 克",
    "mg": "{:.0f} 毫克",
    "total": "  合计 {:.0f} 毫克，应得 {} 毫克  ",
    "top": "  钠最多来自：{} {:.0f}%",
}


def main():
    result = summarize(USED, TEST)
    ui.out(ui.bold(MSG["title"]) + ui.dim(MSG["file"]))
    h = MSG["head"]
    ui.out("  " + ui.ljust(h[0], 6) + ui.rjust(h[1], 8) + ui.rjust(h[2], 12) + ui.rjust(h[3], 12) + ui.rjust(h[4], 8))
    for item, want, percent in zip(result["items"], EXPECT, EXPECT_PERCENT):
        good = round(item["sodium"]) == want and round(item["percent"], 1) == percent
        ui.out("  " + ui.ljust(item["name"], 6) + ui.rjust(MSG["g"].format(item["used"]), 8)
               + ui.rjust(MSG["mg"].format(item["sodium"]), 12) + ui.rjust(MSG["mg"].format(want), 12)
               + ui.rjust(f"{item['percent']:.1f}%", 8) + "  " + ui.mark(good))
    ui.out(MSG["total"].format(result["total"], EXPECT_TOTAL) + ui.mark(round(result["total"]) == EXPECT_TOTAL))
    ui.out(ui.bold(MSG["top"].format(result["top"]["name"], result["top"]["percent"])))


if __name__ == "__main__":
    main()
