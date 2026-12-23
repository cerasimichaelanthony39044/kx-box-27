# “设置”页面用：秤用哪一种、安装拍标签识别、下载视觉模型。
# 装东西要好几分钟，所以在后台做，网页每隔一会儿来问一次进度。
import os
import shutil
import subprocess
import sys
import threading
from importlib import invalidate_caches
from importlib.util import find_spec

import config
import storage
import vision_reader

ROOT = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = "settings.json"             # 存在 data 里，更新不会动它
MODES = {"sim": "模拟秤", "serial": "真秤"}
SWITCH = 4          # app.py 用这个退出码告诉 start.py：换了秤，请重新启动（和更新用的 3 分开）

# 后台在做的事。running：是不是正在做；text：给人看的进度；ok：做完以后成功没有，还没做过是 None
jobs = {
    "ocr": {"running": False, "text": "", "ok": None},
    "model": {"running": False, "text": "", "ok": None},
}
lock = threading.Lock()


# ---------- 用哪种秤 ----------

def saved_mode():
    """上次在“设置”里选的秤。没选过时用模拟秤，这样哪台电脑双击都能先试一试。"""
    mode = (storage.load_json(SETTINGS_FILE) or {}).get("mode")
    return mode if mode in MODES else "sim"


def save_mode(mode):
    """记住选的秤，下次启动也用它。返回要提示的问题。"""
    if mode not in MODES:
        return ["没有这种秤"]
    content = storage.load_json(SETTINGS_FILE) or {}
    content["mode"] = mode
    storage.save_json(SETTINGS_FILE, content)
    return []


# ---------- 现在装了什么 ----------

def ocr_ready():
    """拍标签识别装好了没有。"""
    invalidate_caches()             # 刚在后台装好的，也能马上找到
    return find_spec("rapidocr_onnxruntime") is not None


def ollama_installed():
    """电脑上有没有装 Ollama。装了不一定开着。"""
    default = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return shutil.which("ollama") is not None or os.path.exists(default)


def vision_state():
    """视觉模型现在的情况：
    ready 能用了；no_model Ollama 开着，模型还没下载；closed Ollama 装了没打开；missing 没装 Ollama。
    """
    names = vision_reader.models()
    if names is None:
        return "closed" if ollama_installed() else "missing"
    return "ready" if config.VISION_MODEL in names else "no_model"


# ---------- 在后台装东西 ----------

def start(name, work):
    """在后台开始做一件事。已经在做了就不重复开始。返回要提示的问题。"""
    with lock:
        if jobs[name]["running"]:
            return ["已经在装了，请等一会儿"]
        jobs[name].update(running=True, text="正在准备……", ok=None)
    threading.Thread(target=run, args=(name, work), daemon=True).start()
    return []


def run(name, work):
    job = jobs[name]
    ok = False
    try:
        ok = work(lambda text: job.update(text=text))
    finally:
        job.update(running=False, ok=ok)        # 出了意外也要停下来，不然网页一直显示“正在装”


def install_ocr(report):
    """安装拍标签识别，和双击 install_ocr.bat 一样。下载的过程显示在黑色窗口里。"""
    report("正在下载和安装，大约 320 MB，要几分钟。黑色窗口里能看到进度，不要关掉它")
    if subprocess.run([sys.executable, "prepare.py", "ocr"], cwd=ROOT).returncode != 0 or not ocr_ready():
        report("没有装好。检查一下网络，或者换成手机热点再试一次。其他功能不受影响，标签可以手动输入")
        return False
    # 装好了再试着打开一次。有的电脑缺微软的运行库，装上了也打不开
    if subprocess.run([sys.executable, "-c", "import rapidocr_onnxruntime"], cwd=ROOT).returncode != 0:
        report("装好了，但是打不开。这台电脑可能缺“微软 VC++ 运行库”，装上以后重启程序再试")
        return False
    report("装好了，现在就能在“调料登记”里拍照识别")
    return True


def pull_model(report):
    """让 Ollama 下载视觉模型。"""
    report("正在连接 Ollama……")
    if not vision_reader.pull(report):
        report("没有下载成功。检查一下网络和硬盘空间，再点一次会接着下载")
        return False
    report("下载好了。拍照时，文字识别和视觉模型会各读一遍，互相核对")
    return True
