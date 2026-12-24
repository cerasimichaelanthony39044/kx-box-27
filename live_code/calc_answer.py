# 答案（程序与测试专员）：把调料的用量换算成钠
# 运行：.venv\Scripts\python.exe live_code\calc_answer.py
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sodium import calc_sodium          # 正式程序里的算法，用来核对

USED = {"盐": 20, "鸡精": 10, "生抽": 100, "蚝油": 50}      # 一道菜用了多少克


def calc(used, s):
    if s["unit"] == "100ml":
        used = used / s["density"]
    return used * s["sodium_mg"] / 100


# 登记好的调料在 data 里；还没打开过程序时用自带的
path = os.path.join(ROOT, "data", "seasonings.json")
if not os.path.exists(path):
    path = os.path.join(ROOT, "data_default", "seasonings.json")
with open(path, encoding="utf-8") as f:
    seasonings = [s for s in json.load(f) if s["name"] in USED and s["unit"] != "serving"]

results = {s["name"]: calc(USED[s["name"]], s) for s in seasonings}
total = sum(results.values())
for s in seasonings:
    sodium = results[s["name"]]
    percent = sodium / total * 100 if total else 0
    right = abs(sodium - calc_sodium(USED[s["name"]], s)) < 1
    print(f"{s['name']}\t{USED[s['name']]} 克\t钠 {sodium:.0f} 毫克\t{percent:.0f}%\t{'█' * round(percent / 2)}", "" if right else " ← 和正式程序不一样")
print(f"合计 {total:.0f} 毫克")
