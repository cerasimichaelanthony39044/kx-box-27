# 测试校准页面的两步校准和归零
import json
import os
import tempfile
from unittest.mock import patch

import config
import storage
from dishbook import DishBook
from recorder import Recorder
from simulator import FACTOR, RAW0
from tests.test_recorder import OYSTER, SALT, SOY, Kitchen


class TestCalibrate(Kitchen):
    def setUp(self):
        super().setUp()
        # 换成四个都没校准过的秤，和第一次接上真实的秤时一样
        self.rec = Recorder(self.rec.seasonings, [None] * 5, DishBook("test"), "calibration_test.json")
        self.run_for(2)

    def press(self, n, step, grams=None):
        return self.rec.calibrate(n, step, grams, self.now)

    def calibrate(self, n, grams=200):
        self.do("take", n)
        self.assertEqual(self.press(n, "empty"), [])
        self.do("load", n, grams)
        self.assertEqual(self.press(n, "weight", grams), [])

    def weight(self, n):
        return self.rec.calibration_state(self.now)[n]["weight"]

    def test_calibrate_then_cook(self):
        for n in range(4):
            self.assertIsNone(self.weight(n))
            self.calibrate(n, 200 if n < 2 else 500)
            self.assertAlmostEqual(self.weight(n), 200 if n < 2 else 500, delta=2)
            self.do("take", n)
            self.assertAlmostEqual(self.weight(n), 0, delta=2)
        saved = storage.load_json("calibration_test.json")          # 存好了，重启后还在
        for n in range(4):
            self.assertAlmostEqual(saved[n]["factor"] / FACTOR[n], 1, delta=0.01)    # 蚝油的系数是负数也没关系
            self.assertAlmostEqual(saved[n]["raw0"], RAW0[n], delta=abs(FACTOR[n]))
        self.assertIsNone(saved[4])

        self.do("put_all")
        self.start()
        self.do("demo", wait=20)
        self.assertEqual(self.rec.finish(self.now), [])
        self.assertAlmostEqual(self.rec.state(self.now)["total"], 16977, delta=700)

    def test_shared(self):
        """秤只有一套：本机的和跟着程序发来的，每个秤用时间晚的那一份。"""
        old, new = {"raw0": 1, "factor": 1, "time": "2026-12-20 09:59"}, {"raw0": 2, "factor": 2, "time": "2026-12-20 10:00"}
        storage.save_json("calibration_shared.json", [old, new, None, new, None])
        self.assertEqual(storage.load_calibrations("calibration_shared.json", 5), [old, new, None, new, None])  # 没有发来的
        with tempfile.TemporaryDirectory() as folder, patch.object(storage, "DEFAULT_DIR", folder):
            with open(os.path.join(folder, "calibration_shared.json"), "w", encoding="utf-8") as f:
                json.dump([new, old, new, None, None], f)
            self.assertEqual(storage.load_calibrations("calibration_shared.json", 5), [new, new, new, new, None])
            self.assertEqual(storage.load_calibrations("calibration_none.json", 5), [None] * 5)
            storage.save_json("calibration_shared.json", [{"raw0": 3, "factor": 3}] * 5)         # 没写时间的，当作最早
            self.assertEqual([c["raw0"] for c in storage.load_calibrations("calibration_shared.json", 5)], [2, 1, 2, 3, 3])

    def test_order_and_bad_weight(self):
        self.assertIn("第一步", self.press(SALT, "weight", 200)[0])
        self.do("take", SALT)
        self.press(SALT, "empty")
        self.do("load", SALT, 200)
        for grams in (None, 0, -200, 10, 2000, "200", True):
            self.assertNotEqual(self.press(SALT, "weight", grams), [])
        self.assertIsNone(self.rec.calibrations[SALT])

    def test_weight_on_wrong_scale(self):
        self.do("take", SOY)
        self.press(SOY, "empty")
        self.do("load", SALT, 200)                  # 砝码放到了别的秤上
        self.assertIn("几乎没变", self.press(SOY, "weight", 200)[0])

    def test_shaking(self):
        self.do("take", SALT)
        self.do("shake")
        self.press(SALT, "empty")
        self.do("load", SALT, 200)
        self.assertNotEqual(self.press(SALT, "weight", 200), [])

    def test_zero(self):
        self.assertNotEqual(self.press(SALT, "zero"), [])           # 还没校准
        self.calibrate(SALT)
        self.assertIn("200 克", self.press(SALT, "zero")[0])        # 托盘上还有砝码
        drift = config.LIFTED_G * 0.4
        self.do("load", SALT, drift)                                # 当作零点漂了几克
        self.assertEqual(self.press(SALT, "zero"), [])
        self.assertAlmostEqual(self.weight(SALT), 0, delta=1)
        self.do("load", SALT, 200 + drift)
        self.assertAlmostEqual(self.weight(SALT), 200, delta=2)     # 归零不影响系数

    def test_not_while_cooking(self):
        for n in range(4):
            self.calibrate(n)
        self.do("put_all")
        self.start()
        self.assertIn("正在做菜", self.press(OYSTER, "empty")[0])

    def test_no_signal(self):
        self.now += 5
        self.assertIn("没有信号", self.press(SALT, "empty")[0])
