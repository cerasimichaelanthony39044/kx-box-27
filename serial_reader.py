# 真实串口：从 ESP32 读数据。和 simulator.py 一样提供 lines() 和 status()
import time

import serial
from serial.tools import list_ports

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


class SerialReader:
    def __init__(self, port=None):
        self.port = port            # None 表示自动查找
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
                yield line
