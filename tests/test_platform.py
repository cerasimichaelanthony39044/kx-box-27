# 测试菜品记录、标准菜谱、统计、调料登记和标签识别
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta

import label_reader
import seasonings
import storage
from dishbook import DishBook
from recorder import Recorder
from sodium import calc_sodium, summarize
from tests.test_recorder import fixed_seasonings


class TempData(unittest.TestCase):
    """测试用的数据存到临时文件夹，不影响真正的数据。"""

    def setUp(self):
        self.seasonings = fixed_seasonings()
        self.old_dir = storage.DATA_DIR
        storage.DATA_DIR = tempfile.mkdtemp()
        seasonings.save(self.seasonings)
        self.book = DishBook("test")

    def tearDown(self):
        shutil.rmtree(storage.DATA_DIR)
        storage.DATA_DIR = self.old_dir

    def cook(self, name, used):
        return self.book.add_record(name, summarize(used, self.seasonings))


class TestDishBook(TempData):
    def test_records(self):
        first = self.cook("青椒炒肉", [20, 10, 100, 50])
        second = self.cook("", [10, 0, 0, 0])
        self.assertEqual(self.book.rename_record(second, "咸鱼茄子"), [])
        self.assertEqual(self.book.delete_record(first), [])
        self.assertNotEqual(self.book.delete_record(first), [])     # 已经删掉了

        again = DishBook("test").list_records()                      # 重新打开程序，数据还在
        self.assertEqual([r["name"] for r in again], ["咸鱼茄子"])
        self.assertTrue(again[0]["high_salt"])

    def test_recipe(self):
        record = self.cook("青椒炒肉", [20, 10, 100, 50])
        self.assertEqual(self.book.save_recipe_from_record(record), [])
        self.assertEqual(self.book.find_recipe("青椒炒肉")["items"][0], {"name": "盐", "used_g": 20})

        # 同名的替换，改名后旧的不再保留
        self.book.save_recipe("青椒炒肉", {"盐": 15})
        self.book.save_recipe("青椒肉丝", {"盐": 15}, old_name="青椒炒肉")
        self.assertEqual([r["name"] for r in DishBook("test").recipes], ["青椒肉丝"])
        self.assertEqual(self.book.delete_recipe("青椒肉丝"), [])

    def test_bad_recipe(self):
        self.assertNotEqual(self.book.save_recipe(" ", {"盐": 1}), [])
        for bad in (-1, None, "20", float("nan"), 99999, True):
            self.assertNotEqual(self.book.save_recipe("菜", {"盐": bad}), [], bad)
        self.assertNotEqual(self.book.save_recipe_from_record(self.cook("", [1, 1, 1, 1])), [])   # 没写菜名
        self.assertEqual(self.book.recipes, [])

    def test_stats(self):
        self.assertEqual(self.book.stats(7)["count"], 0)
        self.cook("A", [20, 10, 100, 50])
        self.cook("A", [0, 0, 0, 0])
        self.cook("B", [20, 0, 0, 0])
        s = self.book.stats(7)
        self.assertEqual((s["count"], s["total"]), (3, 16977 + 7860))
        self.assertEqual(s["seasonings"][0]["name"], "盐")
        self.assertAlmostEqual(sum(x["percent"] for x in s["seasonings"]), 100)
        self.assertEqual([d["name"] for d in s["dishes"]], ["A", "B"])     # 平均 8489 和 7860

    def test_recent(self):
        for i in range(6):
            self.cook(f"第{i}道", [i + 1, 0, 0, 0])
        self.assertEqual([r["name"] for r in self.book.stats(7)["recent"]], ["第5道", "第4道", "第3道"])
        self.assertEqual(DishBook("empty").stats(7)["recent"], [])

    def test_stats_days(self):
        self.cook("今天", [20, 0, 0, 0])
        for days_ago, name in ((6, "六天前"), (7, "七天前")):
            self.cook(name, [20, 0, 0, 0])
            self.book.records[-1]["time"] = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d 00:00:01")
        self.assertEqual({d["name"] for d in self.book.stats(7)["dishes"]}, {"今天", "六天前"})
        self.assertEqual(self.book.stats(0)["count"], 3)

    def test_examples(self):
        self.cook("真的", [20, 0, 0, 0])
        self.book.add_examples(self.seasonings)
        self.assertEqual(self.book.stats(0)["examples"], 24)
        self.book.delete_examples()                                  # 只删示例，不删真的
        self.assertEqual([r["name"] for r in self.book.records], ["真的"])


class TestSeasonings(TempData):
    FORM = {"name": "生抽", "sodium_mg": "6000", "unit": "100ml", "density": "1.15"}

    def problems(self, **changes):
        return seasonings.check({**self.FORM, **changes}, ["盐"])[1]

    def test_check(self):
        self.assertEqual(self.problems(), [])
        for bad in ({"name": ""}, {"name": "盐"}, {"sodium_mg": ""}, {"sodium_mg": "-5"}, {"sodium_mg": "nan"},
                    {"unit": "x"}, {"density": ""}, {"density": "115"}, {"unit": "serving"}, {"sodium_mg": "60000"}):
            self.assertNotEqual(self.problems(**bad), [], bad)

    def test_serving_ml(self):
        """每份 15 毫升含 900 毫克，等于每 100 毫升 6000 毫克，算出来应该一样。"""
        by_100, _ = seasonings.check(self.FORM, [])
        by_serving, _ = seasonings.check({**self.FORM, "unit": "serving", "sodium_mg": 900, "serving_ml": 15}, [])
        self.assertAlmostEqual(calc_sodium(100, by_serving), calc_sodium(100, by_100))
        self.assertAlmostEqual(calc_sodium(100, by_100), 5217, delta=1)

    def test_soy_demo_serving_ml(self):
        recorder = Recorder(self.seasonings, [None] * 5, self.book)
        form = {**self.FORM, "unit": "serving", "sodium_mg": "707", "serving_ml": "10", "serving_g": None}
        self.assertEqual(recorder.save_seasoning(2, form), [])
        soy = seasonings.load()[2]
        self.assertEqual((soy["unit"], soy["serving_ml"], soy["serving_g"]), ("serving", 10, None))
        self.assertAlmostEqual(calc_sodium(11.5, soy), 707)

    def test_save(self):
        recorder = Recorder(self.seasonings, [None] * 5, self.book)
        form = {"name": "味精", "sodium_mg": 12000, "unit": "100g"}
        self.assertEqual(recorder.save_seasoning(1, form), [])
        self.assertEqual(seasonings.load()[1]["name"], "味精")
        self.assertTrue(seasonings.load()[1]["label_confirmed"])
        self.assertEqual(recorder.state(0)["channels"][1]["name"], "味精")

        recorder.phase = "cooking"                                   # 做菜过程中不能改
        self.assertNotEqual(recorder.save_seasoning(1, form), [])


class TestLabel(unittest.TestCase):
    """只测试怎么从文字里找钠，不测试文字识别本身。"""

    def read(self, *rows):
        texts = [{"text": t, "x": x * 200, "y": y * 50, "height": 30}
                 for y, row in enumerate(rows) for x, t in enumerate(row)]
        r = label_reader.parse(texts)
        return r["sodium_mg"], r["basis"], r["amount"], bool(r["warning"])

    def test_normal(self):
        self.assertEqual(self.read(["项目", "每100毫升", "NRV%"], ["钠", "6000毫克", "300%"]), (6000, "100ml", 100, False))
        self.assertEqual(self.read(["项目", "每100g", "NRV%"], ["钠", "19,360 mg", "968%"]), (19360, "100g", 100, False))
        self.assertEqual(self.read(["项目", "每份(15毫升)", "NRV%"], ["钠", "967毫克", "48%"]), (967, "serving_ml", 15, False))

    def test_one_piece(self):
        """整行被认成一段文字。"""
        self.assertEqual(self.read(["每100克"], ["钠 4375毫克 219%"]), (4375, "100g", 100, False))

    def test_not_confused(self):
        rows = (["配料：谷氨酸钠 5克"], ["项目", "每100克"], ["碳水化合物", "20克", "7%"], ["钠", "4000毫克", "200%"])
        self.assertEqual(self.read(*rows), (4000, "100g", 100, False))

    def test_curved(self):
        """圆瓶上的标签是弯的：“钠”和它的数字不在同一高度，差不多错开一行。"""
        texts = [("项目", 0, 0), ("每100克", 200, 45), ("NRV%", 400, 20), ("-糖", 0, 50), ("5.8克", 200, 95),
                 ("钠", 0, 100), ("4000毫克", 200, 147), ("200%", 400, 122), ("钙", 0, 150), ("100毫克", 200, 196), ("13%", 400, 171)]
        r = label_reader.parse([{"text": t, "x": x, "y": y, "height": 45} for t, x, y in texts])
        self.assertEqual((r["sodium_mg"], r["percent"], r["warning"]), (4000, 200, ""))

    def test_gram_is_not_sodium(self):
        self.assertEqual(self.read(["每100克"], ["钠", "5.8克"]), (None, "100g", 100, True))

    def test_bad_photo(self):
        for photo in (b"", b"not an image"):
            self.assertIsNone(label_reader.read_text(photo)["sodium_mg"])

    def test_warning(self):
        self.assertEqual(self.read(["每100克"], ["钠", "400毫克", "200%"]), (400, "100g", 100, True))   # 少认了一个 0
        self.assertEqual(self.read(["钠", "4000毫克", "200%"]), (4000, None, None, True))             # 没有单位
        self.assertEqual(self.read(["每100克"], ["钠", "200%"]), (None, "100g", 100, True))           # 只看到百分比


if __name__ == "__main__":
    unittest.main()
