# 数据库：菜品、用料、标准菜谱和称重流水
# 用的是 Python 自带的 SQLite，一个文件就是一个数据库，不用另外安装。
# 模拟和真实的数据分开存：data/dishes_sim.db 和 data/dishes_serial.db
import os
import sqlite3
import threading
import time
from collections import deque
from contextlib import closing
from datetime import datetime
from pathlib import Path

import storage

TABLES = {
    "菜品": "编号 TEXT PRIMARY KEY, 时间 TEXT, 菜名 TEXT, 示例 INTEGER, 总钠毫克 INTEGER",
    "用料": "菜品编号 TEXT, 调料 TEXT, 用量克 INTEGER, 钠毫克 INTEGER, 占比 REAL",
    "标准菜谱": "菜名 TEXT, 调料 TEXT, 用量克 INTEGER, 更新时间 TEXT",
    "称重流水": "序号 INTEGER PRIMARY KEY AUTOINCREMENT, 时间 TEXT, 菜名 TEXT, 调料 TEXT, 变化克 INTEGER, 钠毫克 INTEGER",
}
MAX_ROWS = 50               # 数据库页面一次最多显示几行
MAX_SECONDS = 2             # 一条查询最多跑几秒


def show_sql(sql, values):
    """把 ? 换成真正写进去的值，给人看。"""
    parts = sql.split("?")
    texts = [str(v) if isinstance(v, (int, float)) else f"'{v}'" for v in values] + [""]
    return "".join(a + b for a, b in zip(parts, texts))


class Database:
    def __init__(self, mode):
        self.path = os.path.join(storage.DATA_DIR, f"dishes_{mode}.db")
        self.lock = threading.RLock()
        self.statements = deque(maxlen=40)      # 最近执行过的写入语句，数据库页面上显示
        self.statement_count = 0
        if not os.path.exists(self.path):
            self.write(*[(f"CREATE TABLE {name} ({columns})", ()) for name, columns in TABLES.items()])
            self._import_json(mode)

    def _import_json(self, mode):
        """第一次用数据库时，把以前存在 JSON 文件里的记录搬进来。原来的文件不动。"""
        for record in storage.load_json(f"records_{mode}.json", []):
            self.add_record(record)
        for recipe in storage.load_json(f"recipes_{mode}.json", []):
            self.save_recipe(recipe)

    # ---------- 写 ----------

    def write(self, *statements):
        """执行一组写入语句，要么全部成功，要么全部不算。每条是（语句, 值）。"""
        with self.lock, closing(sqlite3.connect(self.path)) as connection:
            with connection:
                for sql, values in statements:
                    connection.execute(sql, values)
            for sql, values in statements:
                self.statement_count += 1
                self.statements.append({"n": self.statement_count, "sql": show_sql(sql, values),
                                        "time": datetime.now().strftime("%H:%M:%S")})

    def add_record(self, r):
        self.write(
            ("INSERT INTO 菜品 VALUES (?, ?, ?, ?, ?)",
             (r["id"], r["time"], r["name"], int(r.get("example", False)), r["total_sodium_mg"])),
            *[("INSERT INTO 用料 VALUES (?, ?, ?, ?, ?)",
               (r["id"], i["name"], i["used_g"], i["sodium_mg"], i["percent"])) for i in r["items"]])

    def rename_record(self, record_id, name):
        self.write(("UPDATE 菜品 SET 菜名 = ? WHERE 编号 = ?", (name, record_id)))

    def delete_record(self, record_id):
        self.write(("DELETE FROM 菜品 WHERE 编号 = ?", (record_id,)),
                   ("DELETE FROM 用料 WHERE 菜品编号 = ?", (record_id,)))

    def save_recipe(self, recipe, old_name=""):
        self.write(("DELETE FROM 标准菜谱 WHERE 菜名 IN (?, ?)", (recipe["name"], old_name)),
                   *[("INSERT INTO 标准菜谱 VALUES (?, ?, ?, ?)",
                      (recipe["name"], i["name"], i["used_g"], recipe.get("time", ""))) for i in recipe["items"]])

    def delete_recipe(self, name):
        self.write(("DELETE FROM 标准菜谱 WHERE 菜名 = ?", (name,)))

    def add_log(self, dish, seasoning, grams, sodium):
        """称重流水：每放一次调料记一行。倒回去时是负数。"""
        self.write(("INSERT INTO 称重流水 (时间, 菜名, 调料, 变化克, 钠毫克) VALUES (?, ?, ?, ?, ?)",
                    (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), dish, seasoning, grams, round(sodium))))

    # ---------- 读 ----------

    def _read(self, sql):
        with self.lock, closing(sqlite3.connect(self.path)) as connection:
            connection.row_factory = sqlite3.Row
            return connection.execute(sql).fetchall()

    def load_records(self):
        items = {}
        for i in self._read("SELECT * FROM 用料"):
            items.setdefault(i["菜品编号"], []).append(
                {"name": i["调料"], "used_g": i["用量克"], "sodium_mg": i["钠毫克"], "percent": i["占比"]})
        return [{"id": r["编号"], "time": r["时间"], "name": r["菜名"], "example": bool(r["示例"]),
                 "items": items.get(r["编号"], []), "total_sodium_mg": r["总钠毫克"]}
                for r in self._read("SELECT * FROM 菜品 ORDER BY 时间, 编号")]

    def load_recipes(self):
        recipes = {}
        for i in self._read("SELECT * FROM 标准菜谱"):
            recipe = recipes.setdefault(i["菜名"], {"name": i["菜名"], "items": [], "time": i["更新时间"]})
            recipe["items"].append({"name": i["调料"], "used_g": i["用量克"]})
        return list(recipes.values())

    # ---------- 数据库页面 ----------

    def overview(self):
        """每张表有多少行，最近的称重流水，最近执行过的语句。"""
        return {
            "tables": [{"name": t, "count": self._read(f"SELECT COUNT(*) FROM {t}")[0][0]} for t in TABLES],
            "log": [dict(r) for r in self._read("SELECT * FROM 称重流水 ORDER BY 序号 DESC LIMIT 6")],
            "statements": list(self.statements),
        }

    def query(self, sql):
        """执行人输入的查询。只能查，不能改：以只读方式打开，并且只放行 SELECT。"""
        allowed = (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE)
        begin = time.perf_counter()
        try:
            with closing(sqlite3.connect(Path(self.path).as_uri() + "?mode=ro", uri=True)) as connection:
                connection.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
                # 写错了一直跑不完的查询，到时间就停下
                connection.set_progress_handler(lambda: time.perf_counter() - begin > MAX_SECONDS, 10000)
                cursor = connection.execute(sql)
                rows = cursor.fetchmany(MAX_ROWS)
                columns = [c[0] for c in cursor.description or []]
        except (sqlite3.Error, sqlite3.Warning) as error:
            text = "这里只能查询，不能修改数据" if "not authorized" in str(error) else f"这句查询有问题：{error}"
            return {"problem": text, "columns": [], "rows": [], "ms": 0}
        return {"problem": "", "columns": columns, "rows": [list(r) for r in rows],
                "ms": round((time.perf_counter() - begin) * 1000, 1)}
