# 测试钠的计算，数值来自 CLAUDE.md 第 6 节
import unittest

from sodium import calc_sodium, summarize

SALT = {"name": "盐", "sodium_mg": 39300, "unit": "100g"}
SOY = {"name": "生抽", "sodium_mg": 6000, "unit": "100ml", "density": 1.15}
OYSTER = {"name": "蚝油", "sodium_mg": 4000, "unit": "100g"}
MSG = {"name": "鸡精", "sodium_mg": 19000, "unit": "100g"}


class TestSodium(unittest.TestCase):
    def test_table(self):
        result = summarize([20, 100, 50, 10], [SALT, SOY, OYSTER, MSG])
        sodium = [round(item["sodium"]) for item in result["items"]]
        percent = [round(item["percent"], 1) for item in result["items"]]
        self.assertEqual(sodium, [7860, 5217, 2000, 1900])
        self.assertEqual(percent, [46.3, 30.7, 11.8, 11.2])
        self.assertEqual(round(result["total"]), 16977)
        self.assertEqual(result["top"]["name"], "盐")

    def test_serving(self):
        # 每份 10 克含钠 500 毫克，用了 30 克，就是 3 份
        seasoning = {"name": "酱", "sodium_mg": 500, "unit": "serving", "serving_g": 10}
        self.assertEqual(calc_sodium(30, seasoning), 1500)

    def test_nothing_used(self):
        result = summarize([0, 0], [SALT, SOY])
        self.assertEqual(result["total"], 0)
        self.assertIsNone(result["top"])

    def test_unknown_unit(self):
        with self.assertRaises(ValueError):
            calc_sodium(10, {"sodium_mg": 1, "unit": "勺"})


if __name__ == "__main__":
    unittest.main()
