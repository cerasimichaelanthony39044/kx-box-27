# 高盐食材提醒：菜单里哪些菜会提示“含高盐食材，实际钠含量更高”
# 用法：python pm/high_salt.py
# 词表在 config.py 的 HIGH_SALT_WORDS，判断用的是正式程序的 dishbook.is_high_salt
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = next(p for p in HERE.parents if (p / "config.py").is_file())
sys.path[:0] = [str(HERE), str(ROOT)]
import config  # noqa: E402
import ui  # noqa: E402
from dishbook import is_high_salt  # noqa: E402

MORE = ["豆豉蒸排骨", "榨菜肉丝汤", "麻婆豆腐"]     # 菜单以外再试几道


def main():
    ui.out(ui.bold("高盐食材提醒") + ui.dim(f"   config.py 里有 {len(config.HIGH_SALT_WORDS)} 个词"))
    for name in config.MENU + MORE:
        if is_high_salt(name):
            words = "、".join(w for w in config.HIGH_SALT_WORDS if w in name)
            ui.out("  " + ui.ljust(name, 14) + ui.yellow(f"含高盐食材，实际钠含量更高（{words}）"))
        else:
            ui.out("  " + ui.ljust(name, 14) + ui.dim("不提醒"))
    ui.out(ui.dim("  只认菜名里的字：麻婆豆腐里的豆瓣酱没写进菜名，就不会提醒"))


if __name__ == "__main__":
    main()
