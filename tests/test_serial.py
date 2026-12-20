# 测试真实串口的部分。用一个假的 ESP32（网络连接）代替真的板子。
import shutil
import socket
import tempfile
import threading
import time
import unittest

import storage
from dishbook import DishBook
from recorder import Recorder
from serial_reader import SerialReader
from simulator import Simulator


class TestSerial(unittest.TestCase):
    def setUp(self):
        self.server = socket.create_server(("127.0.0.1", 0))
        self.reader = SerialReader(f"socket://127.0.0.1:{self.server.getsockname()[1]}")
        self.received = []
        threading.Thread(target=self.read, daemon=True).start()
        self.board, _ = self.server.accept()

    def tearDown(self):
        self.board.close()
        self.server.close()

    def read(self):
        for line in self.reader.lines():
            self.received.append(line)

    def send_until_ok(self, line):
        # 刚连上时 pyserial 会清空缓冲区，第一行可能丢掉，所以像真板子一样一直发
        def send():
            self.board.sendall(line)
            time.sleep(0.05)
            return self.reader.ok
        self.wait_until(send)

    def wait_until(self, condition, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if condition():
                return
            time.sleep(0.02)
        self.fail("等太久了，状态是：" + self.reader.text)

    def test_connect_silent_and_reconnect(self):
        self.send_until_ok(b'{"t": 1, "raw": [1, null, null, null, null]}\r\n')
        self.assertEqual(self.received[-1], '{"t": 1, "raw": [1, null, null, null, null]}')

        # 连着但不发数据
        self.wait_until(lambda: "没有发来读数" in self.reader.text)
        self.assertFalse(self.reader.ok)

        # 断开，再重新连上
        self.board.close()
        self.wait_until(lambda: "断开" in self.reader.text)
        self.board, _ = self.server.accept()
        self.send_until_ok(b'{"t": 2, "raw": [2, null, null, null, null]}\r\n')


class TestNotCalibrated(unittest.TestCase):
    def setUp(self):
        self.seasonings = storage.load_json("seasonings.json")
        self.old_dir = storage.DATA_DIR
        storage.DATA_DIR = tempfile.mkdtemp()           # 不影响真正的数据

    def tearDown(self):
        shutil.rmtree(storage.DATA_DIR)
        storage.DATA_DIR = self.old_dir

    def test_not_calibrated(self):
        recorder = Recorder(self.seasonings, [None] * 5, DishBook("test"))
        simulator = Simulator()
        for i in range(20):
            recorder.add_line(simulator.next_line(i / 10), i / 10)
        channel = recorder.state(2.0)["channels"][0]
        self.assertEqual(channel["status"], "有读数，还没校准")
        self.assertIsNone(channel["weight"])
        self.assertIn("盐的秤还没校准", recorder.start(2.0))


if __name__ == "__main__":
    unittest.main()
