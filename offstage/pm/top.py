# 钠最多来自哪种调料：最近一道菜里，每种调料带入的钠各占多少
# 用法：python pm/top.py
# 这台电脑还没存过菜时，用项目说明里测试用例的用量（盐 20 克、鸡精 10 克、生抽 100 克、蚝油 50 克），
# 按登记的标签用正式程序的 sodium.py 算一遍
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())
sys.path[:0] = [str(HERE), str(ROOT)]
import seasonings  # noqa: E402
import settings  # noqa: E402
import ui  # noqa: E402
from sodium import summarize  # noqa: E402

TEST_USED = [20, 10, 100, 50]           # 通道 0–3：盐、鸡精、生抽、蚝油
BAR = 30                                # 占比 100% 时画多长


def latest_dish():
    """最近一道菜：(菜名, 时间, [(调料, 用量, 钠), ...])。先看现在选的秤，那边没存过再看另一种。没有就返回 None"""
    first = settings.saved_mode()
    for mode in [first] + [m for m in ("sim", "serial") if m != first]:
        path = ROOT / "data" / f"dishes_{mode}.db"
        if not path.exists():
            continue
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            dish = db.execute("SELECT 编号, 菜名, 时间 FROM 菜品 WHERE 示例 = 0 "
                              "ORDER BY 时间 DESC, 编号 DESC LIMIT 1").fetchone()
            if dish:
                items = db.execute("SELECT 调料, 用量克, 钠毫克 FROM 用料 WHERE 菜品编号 = ?", (dish[0],)).fetchall()
                return dish[1], dish[2], items
    return None


def main():
    found = latest_dish()
    if found:
        name, time, items = found
        ui.out(ui.bold("钠最多来自哪种调料") + ui.dim(f"   最近一道：{name}，{time}"))
    else:
        result = summarize(TEST_USED, seasonings.load()[:4])
        items = [(i["name"], i["used"], i["sodium"]) for i in result["items"]]
        ui.out(ui.bold("钠最多来自哪种调料") + ui.dim("   还没有存档的菜，用测试用例的用量"))
    total = sum(i[2] for i in items)
    if total <= 0:
        ui.out("  这道菜没有用到带钠的调料")
        return
    for seasoning, used, sodium in sorted(items, key=lambda i: -i[2]):
        share = sodium / total
        ui.out("  " + ui.ljust(seasoning, 6) + ui.rjust(f"{used:.0f} 克", 8) + ui.rjust(f"{sodium:.0f} 毫克", 12)
               + "  " + ui.green("█" * round(share * BAR)) + f" {share:.0%}")
    top = max(items, key=lambda i: i[2])
    ui.out(f"  调料带入的钠合计 {total:.0f} 毫克")
    ui.out("  " + ui.bold(f"钠最多来自：{top[0]} {top[2] / total:.0%}"))


if __name__ == "__main__":
    main()
