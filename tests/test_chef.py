# 测试厨师屏的流程：选菜、完成、选下一道菜。时间是假的，所以很快就能跑完
import unittest

import config
from dishbook import DishBook
from tests.test_recorder import MSG, OYSTER, SALT, SOY, Kitchen


class TestChef(Kitchen):
    def choose(self, name):
        self.assertEqual(self.rec.choose(name, self.now), [])

    def state(self):
        return self.rec.state(self.now)

    def saved(self):
        return [(r["name"], r["total_sodium_mg"]) for r in DishBook("test").records]

    def test_choose_then_done(self):
        self.choose("青椒肉片")
        self.assertEqual(self.state()["phase"], "cooking")
        self.do("demo", wait=20)
        self.assertEqual(self.rec.done(self.now), [])
        self.assertEqual(self.state()["phase"], "finished")
        self.assertEqual(self.saved()[0][0], "青椒肉片")
        self.assertAlmostEqual(self.saved()[0][1], 16977, delta=700)
        self.assertEqual(self.state()["last_dish"]["top"]["name"], "盐")

    def test_same_dish_with_less_salt(self):
        """完整的流程：做一遍，设为标准，盐减半再做一遍，看钠少了多少。"""
        for salt in (20, 10):
            self.choose("青椒肉片")
            self.do("pour", SOY, 100)
            self.do("scoop", SALT, salt)
            self.do("pour", OYSTER, 40)
            self.do("pour", OYSTER, 10)           # 分两次加，会累加
            self.do("scoop", MSG, 10)
            self.assertIsNone(self.state()["compare"])      # 还没做完，先不比
            self.rec.done(self.now)
            state = self.state()
            self.assertAlmostEqual(self.used(OYSTER), 50, delta=3)
            self.assertAlmostEqual(state["per_serving"], state["total"] / config.SERVINGS)
            self.assertTrue(state["can_set_standard"])
            if salt == 20:
                self.assertIsNone(state["compare"])         # 还没有标准
                first = state["total"]
                self.rec.book.save_recipe_from_record(state["record_id"])
                self.assertFalse(self.state()["can_set_standard"])
                self.assertIsNone(self.state()["compare"])  # 自己就是标准，不用比
        self.assertAlmostEqual(state["compare"]["total"], first)
        self.assertAlmostEqual(state["compare"]["less"], 3930, delta=600)      # 10 克盐含钠 3930 毫克
        self.assertEqual(state["top"]["name"], "生抽")

    def test_standard_with_unknown_seasoning(self):
        self.rec.book.save_recipe("青椒肉片", {"盐": 20, "老抽": 30})      # 老抽没有登记，算不出钠
        self.choose("青椒肉片")
        self.do("scoop", SALT, 10)
        self.rec.done(self.now)
        self.assertIsNone(self.state()["compare"])

    def test_next_dish_saves_last_one(self):
        self.choose("青椒肉片")
        self.do("pour", SOY, 100)
        self.choose("番茄炒蛋")                   # 没点完成，直接选下一道
        self.assertEqual(self.state()["phase"], "cooking")
        self.assertEqual(self.state()["dish_name"], "番茄炒蛋")
        self.assertEqual(self.used(SOY), 0)       # 下一道从零开始
        self.do("scoop", SALT, 10)
        self.rec.done(self.now)
        self.assertEqual([name for name, _ in self.saved()], ["青椒肉片", "番茄炒蛋"])

    def test_same_dish_twice(self):
        for _ in range(2):
            self.choose("青椒肉片")
            self.do("scoop", SALT, 20)
        self.rec.done(self.now)
        self.assertEqual(len(self.saved()), 2)

    def test_wait_for_bottle(self):
        self.choose("青椒肉片")
        self.do("pour", OYSTER, 50)
        self.do("take", OYSTER)
        self.rec.done(self.now)
        self.assertEqual(self.state()["waiting"]["problems"], ["请把蚝油放回"])
        self.assertEqual(self.state()["phase"], "cooking")
        self.do("put", OYSTER)                    # 放回后自动完成，不用再点
        self.assertIsNone(self.state()["waiting"])
        self.assertEqual(self.state()["phase"], "finished")
        self.assertAlmostEqual(self.used(OYSTER), 50, delta=3)

    def test_wait_then_next_dish(self):
        self.choose("青椒肉片")
        self.do("scoop", SALT, 20)
        self.do("take", SOY)
        self.choose("番茄炒蛋")
        self.run_for(3)
        self.assertEqual(self.state()["dish_name"], "青椒肉片")   # 没放回就不切换
        self.do("put", SOY)
        self.assertEqual(self.state()["dish_name"], "番茄炒蛋")
        self.assertEqual(len(self.saved()), 1)

    def test_wait_before_start(self):
        self.do("take", MSG)
        self.choose("青椒肉片")
        self.assertEqual(self.state()["phase"], "idle")
        self.assertEqual(self.state()["waiting"]["problems"], ["请把鸡精放到秤上"])
        self.do("put", MSG)
        self.assertEqual(self.state()["phase"], "cooking")

    def test_cancel_waiting(self):
        self.choose("青椒肉片")
        self.do("take", SOY)
        self.rec.done(self.now)
        self.rec.cancel_waiting()
        self.do("put", SOY)
        self.assertEqual(self.state()["phase"], "cooking")

    def test_nothing_used_is_not_saved(self):
        self.choose("青椒肉片")
        self.run_for(2)
        self.choose("番茄炒蛋")                   # 选错了，马上换一道
        self.assertEqual(self.state()["phase"], "cooking")
        self.rec.done(self.now)
        self.assertEqual(self.state()["phase"], "idle")
        self.assertEqual(self.saved(), [])

    def test_remind(self):
        self.choose("青椒肉片")
        self.run_for(config.REMIND_SECONDS + 5)
        self.assertFalse(self.state()["remind"])  # 还没放调料，不提醒
        self.do("scoop", SALT, 20)
        self.run_for(config.REMIND_SECONDS - 20)
        self.assertFalse(self.state()["remind"])
        self.run_for(30)
        self.assertTrue(self.state()["remind"])
        self.rec.still_cooking(self.now)
        self.assertFalse(self.state()["remind"])

    def test_menu(self):
        self.rec.book.save_recipe("青椒肉片", {"盐": 20})
        menu = self.rec.book.menu()
        self.assertEqual(menu[0]["standard"], [{"name": "盐", "used_g": 20}])
        self.assertEqual([d["name"] for d in menu].count("青椒肉片"), 1)     # 不重复
        self.assertTrue(next(d for d in menu if d["name"] == "干笋炒腊肉")["high_salt"])


if __name__ == "__main__":
    unittest.main()
