# 最近存档的菜：菜名、调料带入的钠、钠最多来自哪种，有没有高盐食材
# 用法：python pm/records.py
# 读的是网页存档用的数据库（data/dishes_*.db），只读，不会改动
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())
sys.path[:0] = [str(HERE), str(ROOT)]
import settings  # noqa: E402
import ui  # noqa: E402
from dishbook import is_high_salt  # noqa: E402

SHOW = 6                    # 列出最近几道
MODE_NAMES = {"sim": "模拟秤", "serial": "真实的秤"}


def open_database():
    """以只读方式打开存过菜的数据库：先看现在选的秤，那边没存过再看另一种。都没有返回 (None, None)"""
    first = settings.saved_mode()
    for mode in [first] + [m for m in MODE_NAMES if m != first]:
        path = ROOT / "data" / f"dishes_{mode}.db"
        if not path.exists():
            continue
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        if db.execute("SELECT COUNT(*) FROM 菜品 WHERE 示例 = 0").fetchone()[0]:
            return mode, db
        db.close()
    return None, None


def main():
    mode, db = open_database()
    if db is None:
        ui.out("这台电脑还没有存档的菜。在网页上做完一道菜就会存档。")
        return
    with closing(db):
        dishes = db.execute("SELECT 编号, 时间, 菜名, 总钠毫克 FROM 菜品 WHERE 示例 = 0 "
                            "ORDER BY 时间 DESC, 编号 DESC").fetchall()
        ui.out(ui.bold("最近存档的菜") + ui.dim(f"   data/dishes_{mode}.db（{MODE_NAMES[mode]}），一共 {len(dishes)} 道"))
        ui.out("  " + ui.ljust("时间", 14) + ui.ljust("菜名", 14) + ui.rjust("调料带入的钠", 14) + "   钠最多来自")
        for number, time, name, total in dishes[:SHOW]:
            top = db.execute("SELECT 调料, 占比 FROM 用料 WHERE 菜品编号 = ? ORDER BY 钠毫克 DESC LIMIT 1",
                             (number,)).fetchone()
            line = ("  " + ui.ljust(time[5:16], 14) + ui.ljust(name, 14) + ui.rjust(f"{total} 毫克", 14)
                    + "   " + (f"{top[0]} {top[1]:.0f}%" if top else "-"))
            if is_high_salt(name):
                line += ui.yellow("   含高盐食材")
            ui.out(line)


if __name__ == "__main__":
    main()
