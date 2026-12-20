# 从 GitHub 下载最新版，不用账号，也不用装 Git。双击 update.bat 就会运行它。
# data 文件夹里是这台电脑自己的数据，更新时不会动。
import io
import os
import socket
import sys
import urllib.request
import zipfile
from datetime import datetime

import config

ROOT = os.path.dirname(os.path.abspath(__file__))
URL = f"https://github.com/{config.GITHUB}/archive/refs/heads/main.zip"


def app_is_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", config.WEB_PORT)) == 0


def read(path):
    """读一个文件的内容。没有这个文件时返回 None。"""
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)


def download():
    """下载最新版，返回 (版本号, {文件名: 内容})。全部下载好、检查过才返回。"""
    with urllib.request.urlopen(URL, timeout=30) as response:
        package = zipfile.ZipFile(io.BytesIO(response.read()))
    files = {}
    for name in package.namelist():
        short = name.split("/", 1)[1]               # 去掉最外面那层文件夹
        if not short or name.endswith("/"):
            continue
        if ".." in short.split("/") or ":" in short or short.startswith(("/", "data/")):
            continue                                # 只写进本文件夹，也不碰自己的数据
        files[short] = package.read(name)
    return package.comment.decode()[:7], files


def update():
    """更新到最新版，返回要告诉人的话，以及有没有成功。"""
    if os.path.exists(os.path.join(ROOT, ".git")):
        return "这台电脑是用来写程序和上传的，不用更新。", False
    if app_is_open():
        return "程序还开着。请先关掉它的黑色窗口，再双击 update.bat。", False

    print("正在下载最新版……", flush=True)
    try:
        version, files = download()
    except (OSError, zipfile.BadZipFile):
        return "没有下载成功，还是原来的版本。多半是网络连不上 GitHub，换成手机热点再试一次。", False

    changed = [name for name, content in files.items() if read(os.path.join(ROOT, name)) != content]
    backup = os.path.join(ROOT, "data", "更新前的文件", datetime.now().strftime("%Y-%m-%d_%H%M%S"))
    for name in changed:
        old = read(os.path.join(ROOT, name))
        if old is not None:
            write(os.path.join(backup, name), old)          # 换掉之前先留一份
    for name in changed:
        write(os.path.join(ROOT, name), files[name])

    if not changed:
        return f"已经是最新版，版本号 {version}。", True
    print("更新了这些文件：" + "、".join(changed))
    return f"现在是最新版，版本号 {version}。原来的文件留在 data\\更新前的文件 里。", True


if __name__ == "__main__":
    text, ok = update()
    print(text)
    sys.exit(0 if ok else 1)
