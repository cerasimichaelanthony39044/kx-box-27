# 菜品记录和标准菜谱：保存、查找、对比、统计
import random
import threading
from datetime import datetime, timedelta

import config
from database import Database
from sodium import summarize

ID_FORMAT = "%Y%m%d-%H%M%S-%f"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
RECENT_COUNT = 3            # 统计页面列出最近几道菜


def is_high_salt(name):
    """菜名里有没有高盐食材。"""
    return any(word in name for word in config.HIGH_SALT_WORDS)


class DishBook:
    def __init__(self, mode):
        # 模拟和真实的数据分开存，互不影响
        # 开始时全部读进来，之后每次修改都同时写进数据库
        self.database = Database(mode)
        self.records = self.database.load_records()
        self.recipes = self.database.load_recipes()
        self.lock = threading.RLock()       # 避免两个网页同时修改

    # ---------- 菜品记录 ----------

    def _make_record(self, name, summary, time, example=False):
        # 编号用时间生成。同一瞬间存两条会重复，就往后挪 1 微秒，直到不重复
        while self.find_record(time.strftime(ID_FORMAT)):
            time += timedelta(microseconds=1)
        return {
            "id": time.strftime(ID_FORMAT),
            "time": time.strftime(TIME_FORMAT),
            "name": name,
            "example": example,             # True 表示是示例，不是真的做过
            "items": [{
                "name": item["name"],
                "used_g": item["used"],
                "sodium_mg": round(item["sodium"]),
                "percent": round(item["percent"], 1),
            } for item in summary["items"]],
            "total_sodium_mg": round(summary["total"]),
        }

    def _add(self, record):
        self.records.append(record)
        self.records.sort(key=lambda r: r["time"])
        self.database.add_record(record)

    def add_record(self, name, summary):
        with self.lock:
            record = self._make_record(name, summary, datetime.now())
            self._add(record)
            return record["id"]

    def find_record(self, record_id):
        return next((r for r in self.records if r["id"] == record_id), None)

    def rename_record(self, record_id, name):
        with self.lock:
            record = self.find_record(record_id)
            if record is None:
                return ["没有找到这条记录"]
            if record["name"] != name:
                record["name"] = name
                self.database.rename_record(record_id, name)
            return []

    def delete_record(self, record_id):
        with self.lock:
            if self.find_record(record_id) is None:
                return ["没有找到这条记录"]
            self.records = [r for r in self.records if r["id"] != record_id]
            self.database.delete_record(record_id)
            return []

    def list_records(self):
        """所有记录，最新的在前面。"""
        with self.lock:
            return [{**r, "high_salt": is_high_salt(r["name"])} for r in reversed(self.records)]

    # ---------- 标准菜谱 ----------

    def find_recipe(self, name):
        return next((r for r in self.recipes if r["name"] == name), None) if name else None

    def menu(self):
        """厨师屏上可以选的菜：先是有标准菜谱的，再是配置文件里写的。"""
        names = [r["name"] for r in self.recipes]
        names += [name for name in config.MENU if name not in names]
        dishes = []
        for name in names:
            recipe = self.find_recipe(name)
            dishes.append({"name": name, "high_salt": is_high_salt(name),
                           "standard": recipe["items"] if recipe else []})
        return dishes

    def save_recipe(self, name, amounts, old_name=""):
        """amounts 是 {"盐": 20, "生抽": 100} 这样的用量。同名的会被替换。"""
        name = name.strip()[:30]
        if not name:
            return ["请先写菜名"]
        items = []
        for seasoning, grams in amounts.items():
            if isinstance(grams, bool) or not isinstance(grams, (int, float)) or not 0 <= grams <= 5000:
                return [f"{seasoning}的用量要填 0 到 5000 之间的数"]
            items.append({"name": seasoning, "used_g": round(grams)})
        with self.lock:
            self.recipes = [r for r in self.recipes if r["name"] not in (name, old_name)]
            recipe = {"name": name, "items": items, "time": datetime.now().strftime(TIME_FORMAT)}
            self.recipes.append(recipe)
            self.database.save_recipe(recipe, old_name)
            return []

    def save_recipe_from_record(self, record_id):
        with self.lock:
            record = self.find_record(record_id)
            if record is None:
                return ["没有找到这条记录"]
            return self.save_recipe(record["name"], {i["name"]: i["used_g"] for i in record["items"]})

    def delete_recipe(self, name):
        with self.lock:
            if self.find_recipe(name) is None:
                return ["没有找到这个标准菜谱"]
            self.recipes = [r for r in self.recipes if r["name"] != name]
            self.database.delete_recipe(name)
            return []

    # ---------- 统计 ----------

    def recent_records(self, days):
        """最近 days 天的记录，先做的在前面。days 为 0 表示全部。"""
        with self.lock:
            records = list(self.records)
        if days:
            # 从 days-1 天前的零点开始算，这样“最近 7 天”包括今天
            first_day = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
            records = [r for r in records if r["time"] >= first_day]
        return records

    def stats(self, days):
        """最近 days 天的统计，days 为 0 表示全部。"""
        records = self.recent_records(days)

        seasonings, dishes = {}, {}
        for r in records:
            for item in r["items"]:
                seasonings[item["name"]] = seasonings.get(item["name"], 0) + item["sodium_mg"]
            dishes.setdefault(r["name"] or "没写菜名", []).append(r["total_sodium_mg"])

        total = sum(seasonings.values())
        return {
            "count": len(records),
            "examples": sum(1 for r in records if r.get("example")),
            "total": total,
            "average": total / len(records) if records else 0,
            "recent": records[:-RECENT_COUNT - 1:-1],       # 最近做的几道，最新的在前面
            "seasonings": sorted(
                [{"name": n, "sodium": s, "percent": s / total * 100 if total else 0}
                 for n, s in seasonings.items()], key=lambda x: -x["sodium"]),
            "dishes": sorted(
                [{"name": n, "count": len(v), "average": sum(v) / len(v)}
                 for n, v in dishes.items()], key=lambda x: -x["average"]),
        }

    # ---------- 示例（只在模拟模式使用）----------

    def add_examples(self, seasonings):
        """随机生成一个月的示例记录，用来看看各个页面的样子。"""
        # 每道菜大概的用量，顺序是通道 0–3：盐、鸡精、生抽、蚝油
        dishes = {"青椒炒肉": (18, 8, 90, 40), "番茄炒蛋": (25, 6, 20, 0), "红烧茄子": (15, 8, 150, 60),
                  "干笋炒腊肉": (10, 8, 60, 20), "清炒白菜": (28, 10, 0, 40), "麻婆豆腐": (16, 10, 110, 30)}
        with self.lock:
            for _ in range(24):
                name, amounts = random.choice(list(dishes.items()))
                used = [round(a * random.uniform(0.8, 1.25)) for a in amounts]
                time = datetime.now() - timedelta(days=random.randint(0, 29), seconds=random.randint(0, 30000),
                                                  microseconds=random.randint(0, 999999))
                self._add(self._make_record(name, summarize(used, seasonings), time, example=True))
            return []

    def delete_examples(self):
        with self.lock:
            for r in [r for r in self.records if r.get("example")]:
                self.delete_record(r["id"])
            return []
