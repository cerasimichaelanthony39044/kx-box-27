# 测试数据库、硬件监测和整机测试
import time
import unittest
from datetime import datetime

import storage
from database import Database
from dishbook import DishBook
from monitor import Monitor
from selftest import SelfTest, cook_once
from tests.test_platform import TempData
from tests.test_recorder import MSG, SALT, SOY, Kitchen


class TestDatabase(TempData):
    def test_saved_and_loaded(self):
        first = self.cook("青椒肉片", [20, 10, 100, 50])
        self.cook("番茄炒蛋", [5, 0, 10, 0])
        self.book.rename_record(first, "青椒'肉片")           # 菜名里有引号也没关系
        self.book.save_recipe_from_record(first)
        again = DishBook("test")
        self.assertEqual(again.records, self.book.records)
        self.assertEqual(again.recipes, self.book.recipes)
        self.book.delete_record(first)
        self.book.delete_recipe("青椒'肉片")
        self.assertEqual([t["count"] for t in self.book.database.overview()["tables"]], [1, 4, 0, 0])

    def test_import_old_json(self):
        old = [self.book._make_record("以前的菜", {"items": [{"name": "盐", "used": 20, "sodium": 7860, "percent": 100}], "total": 7860},
                                      datetime(2026, 12, 1))]
        storage.save_json("records_old.json", old)
        storage.save_json("recipes_old.json", [{"name": "以前的菜", "items": [{"name": "盐", "used_g": 20}], "time": "2026-12-01"}])
        for _ in range(2):                                  # 第二次打开不会重复导入
            book = DishBook("old")
            self.assertEqual(book.records, old)
            self.assertEqual(book.find_recipe("以前的菜")["items"], [{"name": "盐", "used_g": 20}])
        self.assertEqual(storage.load_json("records_old.json"), old)      # 原来的文件没动

    def test_query(self):
        self.cook("青椒肉片", [20, 10, 100, 50])
        result = self.book.database.query("SELECT 调料, SUM(钠毫克) AS 钠 FROM 用料 GROUP BY 调料 ORDER BY 钠 DESC")
        self.assertEqual(result["columns"], ["调料", "钠"])
        self.assertEqual(result["rows"][0], ["盐", 7860])

    def test_query_cannot_change_data(self):
        self.cook("青椒肉片", [20, 10, 100, 50])
        for sql in ("DELETE FROM 菜品", "DROP TABLE 用料", "UPDATE 菜品 SET 菜名 = 'x'", "ATTACH 'other.db' AS x",
                    "PRAGMA writable_schema = 1", "SELECT 1; DELETE FROM 菜品", "乱写的", ""):
            result = self.book.database.query(sql)
            self.assertTrue(result["problem"] or not result["rows"], sql)
        self.assertEqual(len(Database("test").load_records()), 1)

    def test_endless_query_stops(self):
        begin = time.monotonic()
        result = self.book.database.query("WITH RECURSIVE t(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM t) SELECT MAX(x) FROM t")
        self.assertTrue(result["problem"])
        self.assertLess(time.monotonic() - begin, 5)


class TestLog(Kitchen):
    def log(self):
        return [(r["调料"], r["变化克"]) for r in reversed(self.rec.book.database.overview()["log"])]

    def test_one_line_each_time(self):
        self.do("pour", SOY, 50)                            # 还没选菜，不记
        self.rec.choose("青椒肉片", self.now)
        self.do("pour", SOY, 100)
        self.do("pour_back", SOY, 30)
        self.do("take", SALT)
        self.do("put", SALT)                                # 拿起又放回，没有用，不记
        self.do("pour", MSG, 10)
        names, grams = zip(*self.log())
        self.assertEqual(names, ("生抽", "生抽", "鸡精"))
        for got, want in zip(grams, (100, -30, 10)):
            self.assertAlmostEqual(got, want, delta=3)


class TestMonitor(unittest.TestCase):
    def test_lines(self):
        monitor = Monitor()
        monitor.add("ESP-ROM:esp32s3", [], 0)               # 开机文字不算
        for i in range(50):
            monitor.add(f'{{"t": {i}, "raw": [1]}}', [1.0], i / 10)
        state = monitor.state(after=48, now=5.0)
        self.assertEqual(state["count"], 50)
        self.assertEqual([x["n"] for x in state["lines"]], [49, 50])
        self.assertAlmostEqual(state["rate"], 10, delta=0.5)


class TestSelfTest(unittest.TestCase):
    def setUp(self):
        self.seasonings = storage.load_json("seasonings.json")
        self.calibrations = storage.load_json("calibration_sim.json")

    def test_accuracy(self):
        for _ in range(20):
            result = cook_once(self.seasonings, self.calibrations)
            self.assertEqual(result["problems"], [])
            self.assertLess(abs(result["error"]), 10)

    def test_finds_wrong_calibration(self):
        wrong = [dict(self.calibrations[0], factor=self.calibrations[0]["factor"] * 1.5), *self.calibrations[1:]]
        errors = [cook_once(self.seasonings, wrong)["error"] for _ in range(5)]
        self.assertLess(sum(errors) / 5, -5)                # 校准错了，误差会明显变大

    def test_runs_in_background(self):
        test = SelfTest()
        self.assertEqual(test.start(self.seasonings, self.calibrations, dishes=3, pause=0.05), [])
        self.assertNotEqual(test.start(self.seasonings, self.calibrations), [])     # 正在测，不能再开一个
        end = time.monotonic() + 20
        while test.state()["running"] and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(test.state()["done"], 3)


if __name__ == "__main__":
    unittest.main()
