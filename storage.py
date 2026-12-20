# 读写 data 文件夹里的 JSON 文件
import json
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")                  # 这台电脑自己的数据，不上传到 GitHub
DEFAULT_DIR = os.path.join(ROOT, "data_default")       # 初始数据，跟着程序一起更新

# 第一次运行时 data 里还没有文件，从初始数据复制一份。已经有的不动
os.makedirs(DATA_DIR, exist_ok=True)
for name in os.listdir(DEFAULT_DIR):
    if not os.path.exists(os.path.join(DATA_DIR, name)):
        shutil.copy(os.path.join(DEFAULT_DIR, name), DATA_DIR)


def load_json(filename, default=None):
    """读取文件。文件不存在时返回 default。"""
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(filename, content):
    """先写到临时文件再替换，这样写到一半断电也不会弄坏原来的文件。"""
    path = os.path.join(DATA_DIR, filename)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)


def load_calibrations(filename, count):
    """读校准值。秤只有一套，换到哪台电脑上都用同一份校准：

    本机存的和跟着程序发来的，每个秤用校准时间晚的那一份。
    """
    mine = load_json(filename) or [None] * count
    path = os.path.join(DEFAULT_DIR, filename)
    if not os.path.exists(path):
        return mine
    with open(path, encoding="utf-8") as f:
        shared = json.load(f)
    # 没校准过的是 None，模拟秤的没有写时间，都当作最早
    return [max(pair, key=lambda c: c.get("time", "") if c else "") for pair in zip(mine, shared)]
