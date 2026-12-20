# 从 GitHub 检查和下载最新版，不用账号。网页的“更新”页面和 update.bat 都用它。
# data 文件夹里是这台电脑自己的数据，更新时不会动。
import io
import json
import os
import shutil
import sys
import threading
import urllib.request
import zipfile
from datetime import datetime

import config

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(ROOT, "data", "更新前的文件")      # 换掉的旧文件留在这里，一次更新一个文件夹
RESTART = 3                     # app.py 用这个退出码告诉 start.py：请重新启动我
AGENT = {"User-Agent": "updater"}

# 连 GitHub 有时不稳定，每样东西都准备两个地址，第一个不行就换第二个
NEWS_URLS = [f"https://api.github.com/repos/{config.GITHUB}/contents/version.json?ref=main",
             f"https://raw.githubusercontent.com/{config.GITHUB}/main/version.json"]
ZIP_URLS = [f"https://codeload.github.com/{config.GITHUB}/zip/refs/heads/main",
            f"https://github.com/{config.GITHUB}/archive/refs/heads/main.zip"]

lock = threading.Lock()         # 同一时间只做一次更新
latest = []                     # 上次检查到的版本说明，最新的在前面


# ---------- 读写文件 ----------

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


# ---------- 版本号 ----------

def history():
    """这台电脑上的版本说明，最新的在前面。"""
    return json.loads(read(os.path.join(ROOT, "version.json")))


def number(version):
    """"1.10" 变成 (1, 10)，这样 1.10 比 1.9 新。"""
    return tuple(int(part) for part in version.split("."))


def news():
    """比这台电脑新的那些版本。"""
    current = number(history()[0]["version"])
    return [v for v in latest if number(v["version"]) > current]


def backups():
    """可以退回的旧版，最近的在最后。"""
    return sorted(os.listdir(BACKUP_DIR)) if os.path.isdir(BACKUP_DIR) else []


def state():
    """网页要显示的内容。"""
    return {"current": history()[0], "news": news(), "checked": bool(latest), "can_undo": bool(backups())}


# ---------- 下载 ----------

def fetch(urls, timeout):
    """依次试每个地址，返回下载到的内容。都不行就报最后一个错误。"""
    for url in urls:
        try:
            request = urllib.request.Request(url, headers={**AGENT, "Accept": "application/vnd.github.raw"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except OSError as e:
            error = e
    raise error


def check():
    """看看有没有新版。返回要提示的问题，空列表表示检查成功。"""
    global latest
    try:
        found = json.loads(fetch(NEWS_URLS, 10))
        number(found[0]["version"])
        latest = found
        return []
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return ["连不上 GitHub，没法检查新版。换成手机热点再试一次"]


def unpack(content):
    """打开下载的压缩包，返回 {文件名: 内容}。坏的或者不是本程序的，会报 ValueError。"""
    try:
        package = zipfile.ZipFile(io.BytesIO(content))
        files = {name.split("/", 1)[1]: package.read(name) for name in package.namelist() if not name.endswith("/")}
    except (zipfile.BadZipFile, IndexError, OSError) as error:
        raise ValueError("压缩包是坏的") from error
    # 只写进本文件夹，也不碰自己的数据
    files = {name: content for name, content in files.items()
             if ".." not in name.split("/") and ":" not in name and not name.startswith(("/", "data/"))}
    if "app.py" not in files or "version.json" not in files:
        raise ValueError("压缩包里没有本程序")
    return files


# ---------- 更新和退回 ----------

def install():
    """下载最新版，换掉改过的文件。返回要提示的问题，空列表表示成功，重启后生效。"""
    if os.path.exists(os.path.join(ROOT, ".git")):
        return ["这台电脑是用来写程序和上传的，不用更新"]
    if not lock.acquire(blocking=False):
        return ["正在更新，请稍等"]
    try:
        files = unpack(fetch(ZIP_URLS, 30))         # 全部下载好、检查过，才开始换
        changed = [name for name, content in files.items() if read(os.path.join(ROOT, name)) != content]
        backup = os.path.join(BACKUP_DIR, datetime.now().strftime("%Y-%m-%d_%H%M%S"))
        for name in changed:
            old = read(os.path.join(ROOT, name))
            if old is not None:
                write(os.path.join(backup, name), old)
        try:
            for name in changed:
                write(os.path.join(ROOT, name), files[name])
        except OSError:
            undo()
            return ["有文件写不进去，已经退回原来的版本。请关掉打开着的文件再试"]
        return []
    except (OSError, ValueError):
        return ["没有下载成功，还是原来的版本。换成手机热点再试一次"]
    finally:
        lock.release()


def undo():
    """退回上一次更新之前的版本，重启后生效。"""
    if not backups():
        return ["没有可以退回的版本"]
    backup = os.path.join(BACKUP_DIR, backups()[-1])
    shutil.copytree(backup, ROOT, dirs_exist_ok=True)
    shutil.rmtree(backup)
    return []


if __name__ == "__main__":          # 双击 update.bat，网页打不开时用
    before = history()[0]["version"]
    print(f"现在是 {before} 版，正在下载最新版……", flush=True)
    problems = install()
    after = history()[0]["version"]
    print("；".join(problems) or (f"已经更新到 {after} 版。" if after != before else f"{after} 已经是最新版。"))
    sys.exit(1 if problems else 0)
