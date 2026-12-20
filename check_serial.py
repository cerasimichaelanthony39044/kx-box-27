# 检查 ESP32 发来的数据稳不稳（第 2 阶段用）。运行前先关掉网页程序。
# 运行方法：python check_serial.py 10      （检查 10 分钟，不写就是 1 分钟）
import json
import sys
import time

from serial_reader import SerialReader

CHANNEL_COUNT = 5


def main():
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 1
    reader = SerialReader()
    values = [[] for _ in range(CHANNEL_COUNT)]
    good_lines = bad_lines = 0
    longest_gap = 0             # 两行之间最长隔了多少秒
    info = None                 # ESP32 自己统计的成功和失败次数
    last_time = None

    print(f"开始检查，共 {minutes:g} 分钟……")
    start = time.monotonic()
    for line in reader.lines():
        now = time.monotonic()
        try:
            data = json.loads(line)
        except ValueError:
            bad_lines += 1
            data = {}
        if "info" in data:
            info = data["info"]
        if "raw" in data:
            good_lines += 1
            if last_time is not None:
                longest_gap = max(longest_gap, now - last_time)
            last_time = now
            for channel, raw in enumerate(data["raw"][:CHANNEL_COUNT]):
                if raw is not None:
                    values[channel].append(raw)
        if now - start > minutes * 60:
            break

    print(f"收到 {good_lines} 行，格式不对的 {bad_lines} 行，最长间隔 {longest_gap:.2f} 秒")
    for channel, raws in enumerate(values):
        if not raws:
            print(f"通道 {channel}：没有读数")
            continue
        biggest_jump = max((abs(b - a) for a, b in zip(raws, raws[1:])), default=0)
        print(f"通道 {channel}：{len(raws)} 个读数，最小 {min(raws)}，最大 {max(raws)}，"
              f"相邻两次最多差 {biggest_jump}")
    if info:
        print("ESP32 统计：成功", info["ok"], "失败", info["bad"])


if __name__ == "__main__":
    main()
