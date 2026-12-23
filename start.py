# 启动程序。双击“慧安食谱.bat”、start_sim.bat、start_serial.bat，都是运行它。
# 在网页里点了“更新”，app.py 会退出，由这里重新启动；新版打不开，就退回原来的版本。
# 在“设置”里换了秤，也由这里重新启动。
import subprocess
import sys

import settings
import update


def with_mode(options):
    """启动时写了 --mode 就用写的（例如 start_sim.bat），没写就用“设置”里选的。"""
    if "--mode" in options:
        return options
    return [*options, "--mode", settings.saved_mode()]


def drop_mode(options):
    """去掉启动时写的 --mode。在“设置”里换过秤以后，都用“设置”里选的。"""
    if "--mode" not in options:
        return options
    i = options.index("--mode")
    return options[:i] + options[i + 2:]


def works(options):
    """新版能不能正常打开。"""
    return subprocess.run([sys.executable, "app.py", *options, "--check"], cwd=update.ROOT).returncode == 0


def main():
    options = sys.argv[1:]
    while True:
        code = subprocess.run([sys.executable, "app.py", *with_mode(options)], cwd=update.ROOT).returncode
        if code == settings.SWITCH:
            print("换了秤，正在重新启动……", flush=True)
            options = drop_mode(options)
        elif code == update.RESTART:
            print("正在重新启动……", flush=True)
            # 用新版的 prepare.py 装新版要用的工具
            ready = subprocess.run([sys.executable, "prepare.py"], cwd=update.ROOT).returncode == 0
            if not (ready and works(with_mode(options))) and update.backups():
                print("新版打不开，已经退回原来的版本。", flush=True)
                update.undo()
        else:
            return
        if "--no-browser" not in options:
            options.append("--no-browser")          # 网页已经开着，不用再打开一个


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
