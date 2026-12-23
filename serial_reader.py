# 真实串口：从 ESP32 读数据。和 simulator.py 一样提供 lines() 和 status()
import json
import time

import serial
from serial.tools import list_ports

import config

BAUD_RATE = 115200
# ESP32 开发板常用的 USB 芯片厂商编号：乐鑫、CH340、CP210x
# 靠它认出 ESP32，避免连到电脑的蓝牙串口上
USB_VENDORS = (0x303A, 0x1A86, 0x10C4)


def find_port():
    """找到 ESP32 的串口名，例如 COM14。没找到返回 None。"""
    for port in list_ports.comports():
        if port.vid in USB_VENDORS:
            return port.device
    return None


def reorder(line, wiring):
    """ESP32 按针脚的顺序发读数，这里换成通道的顺序（盐、鸡精、生抽、蚝油、油），见 config.WIRING。

    例如 wiring 是 [1, 3, 0, 2, 4]，通道 0 盐就取 ESP32 发来的第 1 个数（从 0 数起）。
    ESP32 自己的统计（成功、失败次数）也一起换。不是 JSON 的行原样返回。
    """
    try:
        data = json.loads(line)
    except ValueError:
        return line
    if not isinstance(data, dict):
        return line

    def pick(values):
        return [values[i] if i < len(values) else None for i in wiring]

    if isinstance(data.get("raw"), list):
        data["raw"] = pick(data["raw"])
    info = data.get("info")
    if isinstance(info, dict):
        for key in ("ok", "bad"):
            if isinstance(info.get(key), list):
                info[key] = pick(info[key])
    return json.dumps(data)


class SerialReader:
    def __init__(self, port=None, wiring=None):
        self.port = port            # None 表示自动查找
        self.wiring = wiring or config.WIRING
        self.ok = False
        self.text = "正在连接 ESP32"

    def status(self):
        """显示在网页右上角。"""
        return {"ok": self.ok, "text": self.text}

    def _set_status(self, ok, text):
        self.ok = ok
        self.text = text

    def lines(self):
        """一直输出收到的每一行。USB 线拔掉再插上，会自动重新连接。"""
        while True:
            port = self.port or find_port()
            if port is None:
                self._set_status(False, "没找到 ESP32，请检查 USB 线")
            else:
                try:
                    with serial.serial_for_url(port, BAUD_RATE, timeout=1) as connection:
                        yield from self._read(connection, port)
                except (serial.SerialException, OSError):
                    self._set_status(False, f"ESP32 连不上或断开了（{port}）")
            time.sleep(1)

    def _read(self, connection, port):
        last_time = time.monotonic()
        while True:
            line = connection.readline().decode("utf-8", "ignore").strip()
            now = time.monotonic()
            if '"raw"' in line:
                last_time = now
                self._set_status(True, f"ESP32 已连接（{port}）")
            elif now - last_time > 2:
                self._set_status(False, "ESP32 插上了，但没有发来读数，请检查是否烧录了程序")
            if line:
                yield reorder(line, self.wiring)
