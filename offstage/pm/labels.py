# 调料标签核对：每种调料的标签上写了多少钠，放 10 克带入多少毫克钠
# 用法：python pm/labels.py
# 标签是在“调料登记”页面登记的（data/seasonings.json），钠用正式程序的 sodium.py 来算
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent                          # 台下工作台的文件夹（ui.py 在这里）
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())   # 程序文件夹
sys.path[:0] = [str(HERE), str(ROOT)]
import seasonings  # noqa: E402
import ui  # noqa: E402
from sodium import calc_sodium  # noqa: E402

UNITS = {"100g": "毫克/100克", "100ml": "毫克/100毫升", "serving": "毫克/份"}


def main():
    items = seasonings.load()
    ui.out(ui.bold("调料标签核对") + ui.dim(f"   data/seasonings.json，{len(items)} 种调料"))
    ui.out("  " + ui.ljust("调料", 8) + ui.ljust("标签上的钠", 22) + ui.ljust("密度（克/毫升）", 20) + "放 10 克带入的钠")
    for s in items:
        label = f"{s['sodium_mg']} {UNITS.get(s['unit'], s['unit'])}"
        if s["unit"] == "100g":
            density = ui.dim("不用")
        elif s.get("density_measured"):
            density = f"{s['density']} 实测"
        else:
            density = ui.yellow(f"{s['density']} 默认值")
        ui.out("  " + ui.ljust(s["name"], 8) + ui.ljust(label, 22) + ui.ljust(density, 20)
               + ui.rjust(f"{calc_sodium(10, s):.0f} 毫克", 16))
    confirmed = sum(bool(s.get("label_confirmed")) for s in items)
    ui.out(f"  标签已经人工确认：{confirmed} / {len(items)}  " + ui.mark(confirmed == len(items)))


if __name__ == "__main__":
    main()
