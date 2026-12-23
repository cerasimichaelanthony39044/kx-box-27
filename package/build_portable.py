# 做便携版：压缩包里自带 Python 和基本工具，别人解压后双击“慧安食谱.bat”就能用，不用自己装 Python。
# 用 bat 不用 exe：Windows 11 的“智能应用控制”会直接拦下没有数字签名的 exe，bat 它不管。
# 只在写程序的这台电脑上运行，在项目文件夹里打开终端，输入：
#     .venv\Scripts\python.exe package\build_portable.py
# 做好的压缩包在 dist 文件夹里（dist 不上传到仓库）。便携版只要做一次，以后在网页的“设置”里更新就行。
# 程序文件取的是 git 里登记过的版本（git add 过的），没登记的改动不会打进去。
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
NAME = "慧安食谱"
PYTHON = "3.10.11"          # 和写程序用的 .venv 同一个版本，测过的就是它
PYTHON_URL = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
SOURCES = ["https://pypi.tuna.tsinghua.edu.cn/simple", "https://pypi.org/simple"]     # 先用国内的，快一些


def run(command, cwd=ROOT):
    """运行一个命令，返回成功没有。"""
    return subprocess.run(command, cwd=cwd).returncode == 0


def download_python():
    """下载官方的嵌入版 Python（约 8 MB）。下过一次就留在 dist 里，下次不用再下。"""
    path = os.path.join(DIST, os.path.basename(PYTHON_URL))
    if not os.path.exists(path):
        print("正在下载 Python……", flush=True)
        with urllib.request.urlopen(PYTHON_URL, timeout=60) as response:
            content = response.read()
        with open(path + ".tmp", "wb") as f:
            f.write(content)
        os.replace(path + ".tmp", path)
    return path


def copy_program(folder):
    """把程序文件放进去，换行和 GitHub 上下载的一样，以后更新时不会把每个文件都当成改过。"""
    prefix = folder.replace("\\", "/") + "/"
    return run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "checkout-index", "-a", "--prefix=" + prefix])


def add_python(folder):
    """放进 Python，再装上基本的工具（requirements.txt 里的）和 pip。以后在“设置”里装识别，要用到 pip。"""
    python = os.path.join(folder, "python")
    zipfile.ZipFile(download_python()).extractall(python)
    # 告诉这个 Python 去哪里找东西：自带的库、装的工具、上一层的程序文件
    with open(os.path.join(python, "python310._pth"), "w", encoding="utf-8") as f:
        f.write("python310.zip\n.\nLib\\site-packages\n..\nimport site\n")
    target = os.path.join(python, "Lib", "site-packages")
    for source in SOURCES:
        command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--target", target,
                   "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.10",
                   "--implementation", "cp", "-i", source, "-r", os.path.join(ROOT, "requirements.txt"), "pip"]
        if run(command):
            return True
    return False


def make_zip(folder, path):
    """压缩成一个文件，最外面一层是“慧安食谱”文件夹。"""
    with zipfile.ZipFile(path + ".tmp", "w", zipfile.ZIP_DEFLATED) as package:
        for here, _, files in os.walk(folder):
            for name in files:
                full = os.path.join(here, name)
                package.write(full, os.path.join(NAME, os.path.relpath(full, folder)))
    os.replace(path + ".tmp", path)


def main():
    with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
        version = json.load(f)[0]["version"]
    folder = os.path.join(DIST, NAME)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    steps = [("放程序文件", copy_program), ("放 Python 和基本工具", add_python)]
    for text, step in steps:
        print(f"--- {text}", flush=True)
        if not step(folder):
            sys.exit(f"“{text}”没有成功，看看上面的提示，检查网络后再试")
    path = os.path.join(DIST, f"{NAME}_便携版_{version}.zip")
    make_zip(folder, path)
    print(f"做好了：{path}（{os.path.getsize(path) / 1e6:.0f} MB）")


if __name__ == "__main__":
    main()
