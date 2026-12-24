# 台下工作台的脚本共用：彩色字、中文对齐
import os
import re
import sys
import unicodedata

COLOR = sys.stdout.isatty()
if os.name == "nt":
    os.system("")               # 让 Windows 的命令行认得颜色
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


def paint(text, code):
    return f"\x1b[{code}m{text}\x1b[0m" if COLOR else str(text)


def bold(text):
    return paint(text, "1")


def dim(text):
    return paint(text, "90")


def green(text):
    return paint(text, "92")


def red(text):
    return paint(text, "91")


def yellow(text):
    return paint(text, "93")


def width(text):
    """屏幕上占几格：中文占两格，颜色代码不占格"""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(text))
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def ljust(text, n):
    return str(text) + " " * max(0, n - width(text))


def rjust(text, n):
    return " " * max(0, n - width(text)) + str(text)


def out(text=""):
    print(text, flush=True)


OK, BAD = green("✓"), red("×")


def mark(good):
    return OK if good else BAD
