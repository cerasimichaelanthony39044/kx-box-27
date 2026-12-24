# 台下工作台的命令行窗口：别人在台上讲的时候，自己在台下敲命令
#   用法：python offstage/term.py pm|hw|dev
#   · 命令清单（cues-*.txt）里的命令：按任意键打出下一个字，Tab 整条补全，回车执行；没打完按回车不执行
#   · 退格删字；Esc 清空本行；Ctrl+B 退回上一条；Ctrl+N 跳到下一条；敲完一轮从头再来
#   · 敲出来的命令是真的执行：python xxx.py 运行 data/offstage 里的真脚本，python -m 在程序文件夹里运行，
#     ls、head、grep 等读的是真文件（先找 data/offstage，找不到再找程序文件夹）。只有提示符（用户名@主机名）是装出来的样子
import ctypes
import datetime
import msvcrt
import os
import random
import shlex
import shutil
import subprocess
import sys
import time
import traceback
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # 程序文件夹：python -m 在这里运行
WORK = ROOT / "data" / "offstage"               # 台下工作台的文件夹：命令在这里执行（workbench.py 每次打开时准备好）

PROFILES = {
    "pm": dict(user="pm", host="huian-ops", cues="cues-pm.txt", label="台下工作台 · 项目负责人"),
    "hw": dict(user="hw", host="huian-esp32", cues="cues-hw.txt", label="台下工作台 · 硬件"),
    "dev": dict(user="dev", host="huian-qa", cues="cues-dev.txt", label="台下工作台 · 程序"),
}
COLOR = True


def enable_vt():
    """让 Windows 的命令行认得颜色"""
    global COLOR
    try:
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not k.GetConsoleMode(h, ctypes.byref(mode)) or not k.SetConsoleMode(h, mode.value | 0x0004):
            COLOR = False
    except Exception:
        COLOR = False


def col(text, code):
    return f"\x1b[{code}m{text}\x1b[0m" if COLOR else text


def w(s):
    sys.stdout.write(s)
    sys.stdout.flush()


def width(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


# ---------- 几个常用命令：只读 ----------

def allowed(p, base):
    """只能看 base 里面的文件；程序文件夹里的隐藏文件（.env 等）和 data 不给看"""
    if p != base and base not in p.parents:
        return False
    parts = p.relative_to(base).parts
    return base == WORK or not parts or (parts[0] != "data" and not any(x.startswith(".") for x in parts))


def expand(arg):
    """把参数换成真实路径：先找 data/offstage，找不到再找程序文件夹"""
    for base in (WORK, ROOT):
        if any(ch in arg for ch in "*?"):
            parent = (base / arg).parent.resolve()
            found = sorted(q for q in parent.glob(Path(arg).name) if allowed(q, base)) if parent.is_dir() else []
        else:
            p = (base / arg).resolve()
            found = [p] if p.exists() and allowed(p, base) else []
        if found:
            return found
    return []


def read_lines(arg):
    found = expand(arg)
    if not found or found[0].is_dir():
        return None
    for enc in ("utf-8-sig", "gbk"):
        try:
            return found[0].read_text(encoding=enc).splitlines()
        except UnicodeDecodeError:
            continue
    return [f"（二进制文件 {arg}）"]


def human(n):
    """ls -h 的写法：1.5K、48K"""
    if n < 1024:
        return str(n)
    for unit in "KMG":
        n /= 1024
        if n < 1024:
            return f"{n:.1f}{unit}" if n < 10 else f"{n:.0f}{unit}"
    return f"{n:.0f}T"


def cmd_ls(args, prof):
    flags = "".join(a[1:] for a in args if a.startswith("-"))
    out = []
    for t in [a for a in args if not a.startswith("-")] or ["."]:
        found = expand(t)
        if not found:
            out.append(f"ls: cannot access '{t}': No such file or directory")
            continue
        items = []
        for p in found:
            items += sorted(q for q in p.iterdir() if not q.name.startswith((".", "__"))) if p.is_dir() else [p]
        for q in items:
            name = col(q.name, "94;1") if q.is_dir() else q.name
            if "l" in flags:
                st = q.stat()
                size = "4.0K" if q.is_dir() else human(st.st_size) if "h" in flags else str(st.st_size)
                when = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%b %d %H:%M")
                out.append(f"{'drwxr-xr-x' if q.is_dir() else '-rw-r--r--'} 1 {prof['user']} huian {size:>6} {when} {name}")
            else:
                out.append(name)
    return out


def builtin(argv, prof):
    """认识的命令返回输出的行，不认识的返回 None"""
    name, args = argv[0], argv[1:]
    if name == "ls":
        return cmd_ls(args, prof)
    if name in ("cat", "head", "tail"):
        n, files, it = 10, [], iter(args)
        for a in it:
            if a == "-n":
                n = int(next(it, "10"))
            elif a.startswith("-") and a[1:].isdigit():
                n = int(a[1:])
            else:
                files.append(a)
        out = []
        for f in files:
            lines = read_lines(f)
            if lines is None:
                out.append(f"{name}: {f}: No such file or directory")
            else:
                out += lines if name == "cat" else lines[:n] if name == "head" else lines[-n:]
        return out
    if name == "sed" and len(args) >= 3 and args[0] == "-n" and args[1].endswith("p"):
        a, _, b = args[1][:-1].partition(",")
        lines = read_lines(args[2])
        if lines is None:
            return [f"sed: can't read {args[2]}: No such file or directory"]
        return lines[int(a) - 1:int(b or a)]
    if name == "grep" and len(args) >= 2:
        count = args[0] == "-c"
        word, file = (args[1], args[2]) if count and len(args) >= 3 else (args[0], args[1])
        lines = read_lines(file)
        if lines is None:
            return [f"grep: {file}: No such file or directory"]
        found = [ln for ln in lines if word in ln]
        return [str(len(found))] if count else found
    if name == "wc" and len(args) >= 2 and args[0] == "-l":
        lines = read_lines(args[1])
        return [f"{len(lines)} {args[1]}"] if lines is not None else [f"wc: {args[1]}: No such file or directory"]
    if name == "pwd":
        return [f"/home/{prof['user']}/huian"]
    if name == "whoami":
        return [prof["user"]]
    if name == "hostname":
        return [prof["host"]]
    if name == "date":
        return [datetime.datetime.now().strftime("%a %b %d %H:%M:%S CST %Y")]
    if name == "echo":
        return [" ".join(args)]
    if name == "cd":
        return []
    return None


def run_python(argv):
    """python 脚本.py 在 data/offstage 里运行；python -m 模块 在程序文件夹里运行（例如跑测试）"""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    if len(argv) >= 3 and argv[1] == "-m":
        subprocess.call([sys.executable] + argv[1:], cwd=str(ROOT), env=env)
        return
    if len(argv) < 2:
        print("（这里不进入交互式 Python，请用 python 脚本名.py）")
        return
    script = WORK / argv[1]
    if not script.is_file():
        print(f"python: can't open file '{argv[1]}': [Errno 2] No such file or directory")
        return
    subprocess.call([sys.executable, str(script)] + argv[2:], cwd=str(WORK), env=env)


def execute(line, prof):
    """执行一条命令。返回 False 表示要退出"""
    line = line.strip()
    if not line:
        return True
    if line in ("exit", "logout"):
        print("logout")
        return False
    if line == "clear":
        w("\x1b[2J\x1b[3J\x1b[H" if COLOR else "\n" * 3)
        return True
    try:
        argv = shlex.split(line)
    except ValueError:
        print("bash: syntax error")
        return True
    lines = builtin(argv, prof)
    if lines is not None:
        if lines:
            print("\n".join(lines))
    elif argv[0] in ("python", "python3", "py"):
        run_python(argv)
    else:
        print(f"bash: {argv[0]}: command not found")
    return True


# ---------- 命令清单和按键 ----------

def load_cues(path):
    """一行一条命令；# 开头的是给人看的说明，不算命令"""
    cues = []
    for ln in path.read_text(encoding="utf-8-sig").splitlines():
        s = ln.strip()
        if s and not s.startswith("#"):
            cues.append(s)
    return cues


def prompt(prof):
    return col(f"[{prof['user']}@{prof['host']}", "92") + " " + col("huian", "94") + col("]$", "92") + " "


_rows = [0]      # 输入行折成了几行：窗口窄时长命令会折行


def fresh_prompt(prof, lead=""):
    _rows[0] = 0
    w(lead + prompt(prof))


def redraw(prof, buf):
    if not COLOR:
        w("\r" + " " * 110 + "\r" + prompt(prof) + buf)
        return
    # 先回到这一输入行最上面，清掉再整行重画；不然折行以后每按一次键就多出一行
    cols = max(20, shutil.get_terminal_size((120, 30)).columns)
    up = _rows[0]
    shown = width(f"[{prof['user']}@{prof['host']} huian]$ ") + width(buf)
    _rows[0] = (shown - 1) // cols if shown > 0 else 0
    w(("\x1b[%dA" % up if up else "") + "\r\x1b[J" + prompt(prof) + buf)


def flush_keys():
    """命令运行时多按的键不算"""
    while msvcrt.kbhit():
        msvcrt.getwch()


def loop(prof, cues, idx):
    buf = ""
    fresh_prompt(prof)
    while True:
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):          # 方向键、功能键：吃掉第二个字节，当作“任意键”
            msvcrt.getwch()
            ch = "any"
        cue = cues[idx[0]] if idx[0] < len(cues) else None
        if ch == "\r":
            if cue is not None and buf and buf != cue:
                continue                     # 没打完，回车不算数
            w("\n")
            if buf:
                if cue is not None:
                    idx[0] = (idx[0] + 1) % len(cues)       # 敲完一轮从头再来
                if not execute(buf, prof):
                    return
                flush_keys()
                w("\n")                      # 每条命令之间空一行
            buf = ""
            fresh_prompt(prof)
        elif ch == "\x08":
            buf = buf[:-1]
            redraw(prof, buf)
        elif ch == "\x1b":
            buf = ""
            redraw(prof, buf)
        elif ch == "\x03":
            buf = ""
            fresh_prompt(prof, "^C\n")
        elif ch == "\x02":                   # Ctrl+B 退回一条
            idx[0] = max(0, idx[0] - 1)
            buf = ""
            redraw(prof, buf)
        elif ch == "\x0e":                   # Ctrl+N 跳过一条
            idx[0] = (idx[0] + 1) % len(cues)
            buf = ""
            redraw(prof, buf)
        elif cue is not None:
            if ch == "\t":
                buf = cue
            elif cue.startswith(buf) and len(buf) < len(cue):
                step = 2 if random.random() < 0.15 and len(cue) - len(buf) > 2 else 1
                buf = cue[:len(buf) + step]
            elif not cue.startswith(buf):
                buf = ""
            redraw(prof, buf)


def main():
    prof = PROFILES.get(sys.argv[1] if len(sys.argv) > 1 else "pm", PROFILES["pm"])
    enable_vt()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        ctypes.windll.kernel32.SetConsoleTitleW(f"{prof['user']}@{prof['host']}:~/huian")
    except Exception:
        pass
    os.chdir(WORK)
    cues = load_cues(Path(__file__).resolve().parent / prof["cues"])
    w("\x1b[2J\x1b[H" if COLOR else "")
    idx = [0]
    crashes = 0
    while crashes < 3:
        try:
            loop(prof, cues, idx)
            return
        except KeyboardInterrupt:           # 脚本运行时按了 Ctrl+C：回到提示符
            w("^C\n")
        except Exception:
            crashes += 1
            (WORK / f"term-crash-{time.strftime('%H%M%S')}.txt").write_text(traceback.format_exc(), encoding="utf-8")
            print()
            print(col(f"[warn] terminal restarting ({crashes}/3)", "93"))


if __name__ == "__main__":
    main()
