# 启动程序，start_sim.bat 和 start_serial.bat 都运行它。
# 在网页里点了“更新”，app.py 会退出，由这里重新启动；新版打不开，就退回原来的版本。
import subprocess
import sys

import update


def works(options):
    """新版能不能正常打开。"""
    return subprocess.run([sys.executable, "app.py", *options, "--check"], cwd=update.ROOT).returncode == 0


def main():
    options = sys.argv[1:]
    while True:
        code = subprocess.run([sys.executable, "app.py", *options], cwd=update.ROOT).returncode
        if code != update.RESTART:
            return
        print("正在重新启动……", flush=True)
        # 用新版的 prepare.py 装新版要用的工具
        ready = subprocess.run([sys.executable, "prepare.py"], cwd=update.ROOT).returncode == 0
        if not (ready and works(options)) and update.backups():
            print("新版打不开，已经退回原来的版本。", flush=True)
            update.undo()
        if "--no-browser" not in options:
            options.append("--no-browser")          # 网页已经开着，不用再打开一个


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
