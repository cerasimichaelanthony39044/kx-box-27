# 测试小结和几锅对比
import unittest
from unittest.mock import patch

import app
import compare
from simulator import Simulator
from sodium import summarize
from tests.test_platform import TempData

NAMES = ["盐", "鸡精", "生抽", "蚝油"]


class TestPots(TempData):
    def pots(self, *dishes):
        """每项是（菜名, [盐, 鸡精, 生抽, 蚝油] 的克数），按先后做。返回记录。"""
        return [self.book.find_record(self.cook(name, used)) for name, used in dishes]

    def two(self, first, second):
        return compare.compare(self.pots(("青椒肉片", first), ("青椒肉片", second)))

    def test_half_salt(self):
        c = self.two([20, 10, 100, 50], [10, 10, 100, 50])
        self.assertEqual((c["kind"], c["more"], c["headline"]), ("two", -3930, "少 3,930 毫克"))
        self.assertEqual([(r["name"], r["more_g"]) for r in c["rows"]][0], ("盐", -10))
        self.assertEqual([r["more_mg"] for r in c["rows"]], [-3930, 0, 0, 0])
        self.assertEqual(c["reason"], "盐少用了 10 克，少带入 3,930 毫克钠。")
        self.assertIn("生抽", c["advice"])                       # 第二锅里钠最多的

    def test_partly_cancelled(self):
        """盐少了，蚝油多了：两样都要说到，建议核对多出来的那样。"""
        c = self.two([20, 10, 100, 50], [10, 10, 100, 55])
        self.assertEqual(c["more"], -3730)
        self.assertEqual(c["reason"], "主要是盐少用了 10 克，少带入 3,930 毫克钠。蚝油多用了 5 克，多带入 200 毫克钠，抵消了一部分。")
        self.assertIn("蚝油", c["advice"])

    def test_more(self):
        c = self.two([10, 10, 100, 50], [20, 10, 60, 50])
        self.assertTrue(c["headline"].startswith("多"))
        self.assertIn("盐多用了 10 克", c["reason"])
        self.assertIn("生抽少用了 40 克", c["reason"])
        self.assertIn("核对盐", c["advice"])

    def test_small_or_same(self):
        self.assertEqual(self.two([20, 10, 100, 50], [20, 10, 100, 50])["reason"], "两锅的用量一样。")
        self.assertEqual(self.two([0, 0, 0, 0], [0, 0, 0, 0])["headline"], "一样多")
        c = self.two([20, 10, 100, 50], [19, 10, 100, 50])          # 数字照实说，但不叫人去调整
        self.assertEqual((c["reason"], c["advice"]), ("盐少用了 1 克，少带入 393 毫克钠。", "盐只差 1 克，可能是秤的误差，先不用调整。"))

    def test_text_same_as_chart(self):
        """盐只差 2 克，带入的钠却变得最多：文字和图上排第一的要是同一种（Codex 发现的）。"""
        c = self.two([20, 10, 100, 50], [18, 10, 100, 45])
        self.assertEqual((c["more"], c["rows"][0]["name"]), (-986, "盐"))
        self.assertTrue(c["reason"].startswith("主要是盐少用了 2 克，少带入 786 毫克钠"), c["reason"])

    def test_label_changed(self):
        """中间改过标签：提醒核对，不说厨师多放了。少用了反而钠更多时，也不能说反（Codex 发现的）。"""
        for amount in (100, 90, 110):
            self.seasonings[2].update(unit="100g", sodium_mg=5000)
            first = self.pots(("青椒肉片", [20, 10, 100, 50]))
            self.seasonings[2]["sodium_mg"] = 6000
            c = compare.compare(first + self.pots(("青椒肉片", [20, 10, amount, 50])))
            self.assertIn("生抽每克带入的钠前后不一样", c["reason"])
            self.assertNotIn("用了", c["reason"])
            self.assertIn("核对标签", c["advice"])

    def test_rounding_is_not_label(self):
        """钠存的是整数，四舍五入的零头不能当成改过标签。"""
        for used in range(1, 300, 7):
            self.assertNotIn("标签", self.two([used, used, used, used], [300 - used, 1, used + 3, 2])["reason"])

    def many(self, *salts):
        return compare.compare(self.pots(*[("青椒肉片", [salt, 10, 100, 50]) for salt in salts]))

    def test_many(self):
        c = self.many(10, 40, 10)
        self.assertEqual((c["kind"], c["farthest"]), ("many", {"name": "盐", "pot": 1}))
        self.assertEqual(c["reason"], "用了 10 到 40 克，中间值 10 克。第 2 锅用了 40 克，带入的钠比中间值多 11,790 毫克。")
        c = self.many(8, 10, 12)                                    # 两头一样远，不硬挑一锅
        self.assertEqual((c["farthest"]["pot"], c["reason"]), (None, "用了 8 到 12 克，中间值 10 克。"))
        self.assertEqual(self.many(10, 11, 20, 12)["rows"][0]["middle"], 11.5)      # 偶数锅，保留半克
        self.assertIn("秤的误差", self.many(10, 11, 10)["advice"])
        self.assertEqual(self.many(10, 10, 10)["headline"], "用量都一样")

    def test_not_comparable(self):
        """不是同一道菜、没写菜名、当时少登记一种调料，都只放在一起看。"""
        for dishes in ([("番茄炒蛋", [20, 5, 0, 0]), ("青椒肉片", [10, 5, 90, 40])], [("", [20, 5, 0, 0]), ("", [10, 5, 0, 0])]):
            c = compare.compare(self.pots(*dishes))
            self.assertEqual((c["kind"], c["advice"]), ("mixed", ""))
        pots = self.pots(("青椒肉片", [20, 5, 0, 0]), ("青椒肉片", [10, 5, 0, 0]))
        pots[0]["items"].pop()
        c = compare.compare(pots)
        self.assertEqual((c["kind"], c["rows"][3]["grams"]), ("mixed", [None, 0]))

    def test_order(self):
        """不管先点哪一锅，都是后做的减先做的。"""
        first, second = self.pots(("青椒肉片", [20, 0, 0, 0]), ("青椒肉片", [10, 0, 0, 0]))
        self.assertEqual(compare.compare([second, first]), compare.compare([first, second]))

    def test_summary(self):
        self.assertEqual(compare.summary([], NAMES)["last_two"], None)
        first, _, second, _ = self.pots(("青椒肉片", [20, 10, 100, 50]), ("", [1, 0, 0, 0]),
                                        ("青椒肉片", [10, 10, 100, 50]), ("番茄炒蛋", [5, 0, 0, 0]))
        self.book.add_examples(self.seasonings)                     # 示例不算进来
        s = compare.summary(self.book.recent_records(1)[::-1], NAMES)
        self.assertEqual((s["pots"], s["dishes"]), (4, 3))
        self.assertEqual([u["grams"] for u in s["used"]], [36, 20, 200, 100])
        self.assertEqual(s["last_two"], {"name": "青椒肉片", "ids": [first["id"], second["id"]]})

    def test_web(self):
        """网页上能打开，选错了有提示，看的时候不改动任何记录。"""
        first, second = self.pots(("青椒肉片", [20, 10, 100, 50]), ("青椒肉片", [10, 10, 100, 50]))
        recorder = type("R", (), {"seasonings": self.seasonings})()
        before = self.book.list_records()
        with patch.object(app, "book", self.book), patch.object(app, "recorder", recorder), patch.object(app, "simulator", Simulator()):
            web = app.app.test_client()
            self.assertEqual(web.get("/pots").status_code, 200)
            self.assertEqual(web.get("/api/summary?days=1").json["pots"], 2)
            self.assertEqual(web.get(f"/api/compare?ids={first['id']},{second['id']}").json["more"], -3930)
            for ids in ("", first["id"], f"{first['id']},{first['id']}"):
                self.assertIn("请选", web.get("/api/compare?ids=" + ids).json["problem"])
            # 选了三锅，其中一锅刚被删掉：不能拿剩下两锅来比
            self.assertIn("重新选", web.get(f"/api/compare?ids={first['id']},{second['id']},删掉的").json["problem"])
        self.assertEqual(self.book.list_records(), before)


if __name__ == "__main__":
    unittest.main()
