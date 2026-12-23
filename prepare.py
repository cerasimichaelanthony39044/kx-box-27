# 准备运行环境：对照清单，缺什么装什么。每次启动和更新时都会先运行它，都装好了就马上结束。
# 文字识别比较大（约 320 MB），配置低的电脑可以不装，所以只有双击 install_ocr.bat 才会装。
import subprocess
import sys
from importlib import metadata

BASIC = "requirements.txt"
OCR = "requirements-ocr.txt"
SOURCES = ["https://pypi.tuna.tsinghua.edu.cn/simple", "https://pypi.org/simple"]     # 先用国内的，快一些
OPTIONAL = {"segno"}      # 没装上也能用的：segno 是画二维码的，没有它网页上只显示地址


def version(name):
    """装的是哪个版本。没装时返回 None。"""
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def read_list(filename):
    """读清单，返回 [(名字, 版本), ...]。"""
    with open(filename, encoding="utf-8") as f:
        return [tuple(line.strip().split("==")) for line in f if line.strip()]


def install(filename):
    """装好清单里的东西，返回有没有成功。"""
    if all(version(name) == wanted for name, wanted in read_list(filename)):
        return True
    print("正在安装需要的工具，请等一会儿，不要关掉窗口……", flush=True)
    for source in SOURCES:
        command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-i", source, "-r", filename]
        if subprocess.run(command).returncode == 0:
            return True
    return False


def main():
    if not install(BASIC):
        print("没有安装成功，请检查网络，再试一次。")
        # 只是版本旧了一点，或者只缺了可有可无的，照样能用，不耽误启动
        return 0 if all(version(name) for name, _ in read_list(BASIC) if name not in OPTIONAL) else 1

    asked = "ocr" in sys.argv                       # 双击了 install_ocr.bat
    if asked or version("rapidocr-onnxruntime"):    # 以前装过的，也跟着清单更新
        if not install(OCR):
            print("拍标签识别没有安装成功。其他功能不受影响，标签可以手动输入。")
            return 1 if asked else 0
        if asked:
            print("拍标签识别已经装好。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
