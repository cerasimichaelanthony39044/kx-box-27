# 用模拟秤测试称重规则（CLAUDE.md 第 5 节）。时间是假的，所以几秒钟就能跑完。
import json
import os
import random
import shutil
import tempfile
import unittest

import storage
from dishbook import DishBook
from recorder import Recorder
from simulator import Simulator

SALT, MSG, SOY, OYSTER = 0, 1, 2, 3


def fixed_seasonings():
    """固定的标签值。不读本机登记的，登记了真实标签，测试也不会跟着变。"""
    with open(os.path.join(os.path.dirname(__file__), "seasonings.json"), encoding="utf-8") as f:
        return json.load(f)


class Kitchen(unittest.TestCase):
    """四个模拟秤和一个假的时钟，别的测试文件也用它。"""

    def setUp(self):
        random.seed(1)                      # 让每次测试的随机波动都一样
        seasonings = fixed_seasonings()
        calibrations = storage.load_json("calibration_sim.json")

        # 测试产生的记录存到临时文件夹，不影响真正的数据
        self.old_dir = storage.DATA_DIR
        storage.DATA_DIR = tempfile.mkdtemp()

        self.sim = Simulator()
        self.rec = Recorder(seasonings, calibrations, DishBook("test"))
        self.now = 100.0
        self.run_for(2)

    def tearDown(self):
        shutil.rmtree(storage.DATA_DIR)
        storage.DATA_DIR = self.old_dir

    def run_for(self, seconds):
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            self.rec.add_line(self.sim.next_line(self.now), self.now)

    def do(self, action, n=0, grams=0, wait=4):
        self.assertEqual(self.sim.do(action, n, grams), [])
        self.run_for(wait)

    def used(self, n):
        return self.rec.state(self.now)["channels"][n]["used"]

    def status(self, n):
        return self.rec.state(self.now)["channels"][n]["status"]

    def start(self):
        self.assertEqual(self.rec.start(self.now), [])


class TestRecorder(Kitchen):

    # ---------- 完整流程 ----------

    def test_full_dish(self):
        self.rec.set_name("干笋炒腊肉")
        self.start()
        self.do("demo", wait=20)
        self.assertEqual(self.rec.finish(self.now), [])

        state = self.rec.state(self.now)
        self.assertAlmostEqual(state["channels"][SALT]["used"], 20, delta=1)
        self.assertAlmostEqual(state["channels"][SOY]["used"], 100, delta=2)
        self.assertAlmostEqual(state["channels"][OYSTER]["used"], 50, delta=2)
        self.assertAlmostEqual(state["channels"][MSG]["used"], 10, delta=1)
        self.assertEqual(state["top"]["name"], "盐")
        self.assertTrue(state["high_salt"])
        self.assertIn("盐", state["suggestion"])

        records = DishBook("test").records          # 重新从数据库里读
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["name"], "干笋炒腊肉")

    def test_rename_after_finish(self):
        # 演示流程里，菜名是在结束之后才输入的
        self.start()
        self.do("pour", SALT, 20)
        self.assertEqual(self.rec.finish(self.now), [])
        self.assertFalse(self.rec.state(self.now)["high_salt"])
        self.rec.set_name("干笋炒腊肉")
        self.assertTrue(self.rec.state(self.now)["high_salt"])
        self.assertEqual(DishBook("test").records[0]["name"], "干笋炒腊肉")

    def test_result_frozen_after_finish(self):
        self.start()
        self.do("pour", SALT, 20)
        self.assertEqual(self.rec.finish(self.now), [])
        before = self.used(SALT)
        self.do("pour", SALT, 50)
        self.assertEqual(self.used(SALT), before)

    def test_next_dish_starts_from_zero(self):
        self.start()
        self.do("pour", SALT, 20)
        self.rec.finish(self.now)
        self.rec.reset()
        self.start()
        self.run_for(1)
        self.assertEqual(self.used(SALT), 0)

    # ---------- 用量 ----------

    def test_nothing_used(self):
        self.start()
        self.run_for(30)
        self.assertEqual([self.used(n) for n in range(4)], [0, 0, 0, 0])

    def test_lift_keeps_used(self):
        self.start()
        self.do("pour", SOY, 100)
        before = self.used(SOY)
        self.do("take", SOY)
        self.assertEqual(self.status(SOY), "使用中")
        self.assertEqual(self.used(SOY), before)
        self.do("put", SOY)
        self.assertAlmostEqual(self.used(SOY), 100, delta=2)

    def test_scoop(self):
        self.start()
        self.do("scoop", SALT, 20)
        self.assertAlmostEqual(self.used(SALT), 20, delta=1)

    def test_pour_back(self):
        self.start()
        self.do("pour", SOY, 100)
        self.do("pour_back", SOY, 30)
        self.assertAlmostEqual(self.used(SOY), 70, delta=2)

    def test_shaking_keeps_used(self):
        self.start()
        self.do("pour", SALT, 20)
        before = self.used(SALT)
        self.do("shake", wait=10)
        self.assertEqual(self.status(SALT), "称量中")
        self.assertEqual(self.used(SALT), before)
        self.assertNotEqual(self.rec.finish(self.now), [])

    # ---------- 补货 ----------

    def test_refill(self):
        self.start()
        self.do("pour", SALT, 20)
        self.assertEqual(self.rec.refill(SALT, self.now), [])
        self.assertEqual(self.status(SALT), "补货中")
        self.do("pour_back", SALT, 200)
        self.assertNotEqual(self.rec.finish(self.now), [])      # 没点“补好了”不能结束
        self.assertEqual(self.rec.refill(SALT, self.now), [])
        self.assertAlmostEqual(self.used(SALT), 20, delta=1)
        self.do("pour", SALT, 10)
        self.assertAlmostEqual(self.used(SALT), 30, delta=1)

    def test_refill_without_button(self):
        # 忘了按“补货”：先提示，用量不变；这时再按一次补货也能补记
        self.start()
        self.do("pour", SALT, 20)
        self.do("pour_back", SALT, 200)
        self.assertIn("请检查", self.status(SALT))
        self.assertAlmostEqual(self.used(SALT), 20, delta=1)
        self.rec.refill(SALT, self.now)
        self.assertEqual(self.rec.refill(SALT, self.now), [])
        self.run_for(1)
        self.assertEqual(self.status(SALT), "已放好")
        self.assertAlmostEqual(self.used(SALT), 20, delta=1)

    # ---------- 提示 ----------

    def test_start_needs_all_bottles(self):
        self.do("take", OYSTER)
        self.assertEqual(self.rec.start(self.now), ["请把蚝油放到秤上"])

    def test_finish_needs_all_bottles(self):
        self.start()
        self.do("take", SOY)
        self.assertEqual(self.rec.finish(self.now), ["请把生抽放回"])

    def test_wrong_place(self):
        self.start()
        self.do("pour", SALT, 20)
        self.do("swap")
        self.assertIn("请检查", self.status(MSG))
        self.assertNotEqual(self.rec.finish(self.now), [])
        self.assertTrue(self.rec.state(self.now)["unsure"])
        # 放回正确的位置后，用量自动恢复
        self.do("put_all")
        self.assertAlmostEqual(self.used(SALT), 20, delta=1)
        self.assertEqual(self.used(MSG), 0)
        self.assertFalse(self.rec.state(self.now)["unsure"])
        self.assertEqual(self.rec.finish(self.now), [])

    def test_no_signal(self):
        self.now += 5                       # 5 秒没有任何读数
        self.assertEqual(self.status(SALT), "没有信号")
        self.assertEqual(len(self.rec.start(self.now)), 4)

    def test_bad_lines_are_skipped(self):
        for line in ["", "ets Jun  8 2016", '{"t": 1, "raw": [812', "[]", "5", '{"raw": null}', '{"raw": ["a"]}']:
            self.rec.add_line(line, self.now)
        self.assertEqual(self.status(SALT), "已放好")


if __name__ == "__main__":
    unittest.main()
