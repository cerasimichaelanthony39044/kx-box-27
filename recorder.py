# 称重和记录：校准换算、判断稳定、计算用量、一道菜的开始和结束
# 这个文件不关心读数是模拟的还是真实的，两种情况用的是同一份代码。
import json
import threading
import time
from datetime import datetime

import config
import seasonings as seasoning_store
import storage
from dishbook import is_high_salt
from sodium import calc_sodium, summarize


class Channel:
    """一个秤，上面固定放一种调料。"""

    def __init__(self, number, seasoning, calibration):
        limits = config.SCALE_LIMITS[config.SCALE_TYPES[number]]
        self.number = number
        self.seasoning = seasoning
        self.name = seasoning["name"]
        self.calibration = calibration      # None 表示这个秤还没校准
        self.stable_g = limits["stable_g"]
        self.min_used_g = limits["min_used_g"]
        self.max_g = limits["max_g"]
        self.raws = []              # 最近约 1 秒的原始读数：[(时间, 读数), ...]
        self.readings = []          # 同样的读数，换算成了克
        self.empty = None           # 校准第一步记下的空托盘读数：(平均值, 波动)
        self.last_raw_time = None   # 最近一次收到读数的时间
        self.clear_dish()

    def clear_dish(self):
        """清掉上一道菜的数据。"""
        self.start = None           # 开始时的重量
        self.last_good = None       # 最近一次可信的稳定重量
        self.refill_total = 0       # 中途一共补了多少克
        self.refill_before = None   # 补货前的重量，None 表示没在补货
        self.misplaced = False      # 是否怀疑放错了位置

    # ---------- 重量 ----------

    def add_raw(self, raw, now):
        """收到一个原始读数，换算成克。"""
        self.last_raw_time = now
        self.raws.append((now, raw))
        self.raws = [r for r in self.raws if now - r[0] < config.STABLE_SECONDS]
        self._convert()

    def _convert(self):
        """重量 = (读数 - 空托盘读数) / 系数。没校准就不知道是多少克。"""
        if self.calibration is not None:
            raw0, factor = self.calibration["raw0"], self.calibration["factor"]
            self.readings = [(t, (raw - raw0) / factor) for t, raw in self.raws]

    def has_signal(self, now):
        return self.last_raw_time is not None and now - self.last_raw_time < config.SIGNAL_TIMEOUT

    def weight(self):
        """最新的重量。"""
        return self.readings[-1][1]

    def average(self):
        """最近约 1 秒的平均重量，稳定时用它来计算。"""
        return sum(r[1] for r in self.readings) / len(self.readings)

    def is_lifted(self):
        return self.weight() < config.LIFTED_G

    def is_stable(self):
        if len(self.readings) < config.STABLE_MIN_COUNT:
            return False
        weights = [r[1] for r in self.readings]
        return max(weights) - min(weights) < self.stable_g

    # ---------- 校准 ----------
    # 第一步记空托盘，第二步放上已知重量的砝码。和按钮的函数一样，返回要提示的问题

    def _raw_average(self):
        """最近约 1 秒原始读数的（平均值, 波动）。"""
        values = [r[1] for r in self.raws]
        return sum(values) / len(values), max(values) - min(values)

    def calibrate_empty(self):
        self.empty = self._raw_average()
        return []

    def calibrate_weight(self, grams):
        if self.empty is None:
            return ["请先做第一步：托盘空着的时候点一下"]
        if isinstance(grams, bool) or not isinstance(grams, (int, float)) or not config.MIN_WEIGHT_G <= grams <= self.max_g:
            return [f"砝码的克数要在 {config.MIN_WEIGHT_G} 到 {self.max_g} 之间"]
        raw0, shake0 = self.empty
        raw1, shake1 = self._raw_average()
        factor = (raw1 - raw0) / grams
        # 波动换算成克，超过稳定的标准就不能用。读数没变时 factor 是 0，也会在这里拦住
        if max(shake0, shake1) >= self.stable_g * abs(factor):
            return [f"读数在晃，或者放上砝码后几乎没变。请确认砝码放在{self.name}的秤上，放稳后从第一步重新做"]
        self._set_calibration(raw0, factor)
        self.empty = None
        return []

    def zero(self):
        """归零：只改空托盘的读数，系数不变。托盘上有东西时不让归零。"""
        if self.calibration is None:
            return [f"{self.name}的秤还没校准，请先做两步校准"]
        if not self.is_stable():
            return ["读数还没稳定，请稍等再点一次"]
        if abs(self.average()) > config.LIFTED_G:
            return [f"托盘上好像有 {self.average():.0f} 克的东西，请拿走再归零。如果托盘本来就是空的，请重新校准"]
        self._set_calibration(self._raw_average()[0], self.calibration["factor"])
        return []

    def _set_calibration(self, raw0, factor):
        self.calibration = {"raw0": round(raw0), "factor": round(factor, 4),
                            "time": datetime.now().strftime("%Y-%m-%d %H:%M")}
        self._convert()

    # ---------- 用量 ----------

    def begin(self):
        """一道菜开始，记住现在的重量。"""
        self.clear_dish()
        self.start = self.average()
        self.last_good = self.start

    def update(self):
        """每次收到读数后调用：重量可信时才更新，否则用量保持上一次的值。"""
        if self.is_lifted():
            self.misplaced = False
            return
        if self.refill_before is not None or not self.is_stable():
            return

        weight = self.average()
        expected_max = self.start + self.refill_total
        self.misplaced = weight - expected_max > config.MISPLACED_G
        if not self.misplaced:
            self.last_good = weight

    def used(self):
        """用量 = 开始时的重量 + 中途补货量 - 当前稳定重量"""
        if self.start is None:
            return 0
        grams = self.start + self.refill_total - self.last_good
        if grams < self.min_used_g:
            return 0
        return round(grams)

    # ---------- 补货 ----------

    def refill_begin(self):
        # 用“最近一次可信的重量”，这样先拿起瓶子再按补货也没关系
        self.refill_before = self.last_good

    def refill_end(self):
        added = self.average() - self.refill_before
        self.refill_total += max(0, added)
        self.refill_before = None
        self.update()

    # ---------- 状态 ----------

    def status(self, now, cooking):
        """返回（状态文字, 类型）。类型决定网页上的颜色。"""
        if not self.has_signal(now):
            return "没有信号", "warn"
        if self.calibration is None:
            return "有读数，还没校准", "warn"
        if self.refill_before is not None:
            return "补货中", "busy"
        if self.is_lifted():
            return ("使用中", "busy") if cooking else ("没放瓶子", "busy")
        if self.misplaced:
            return "请检查是否放错位置或补了货", "warn"
        if not self.is_stable():
            return "称量中", "busy"
        return "已放好", "ok"


class Recorder:
    """管理所有的秤，以及一道菜从开始到结束的过程。"""

    def __init__(self, seasonings, calibrations, book, calibration_file=None):
        self.seasonings = sorted(seasonings, key=lambda s: s["channel"])
        self.channels = [
            Channel(s["channel"], s, calibrations[s["channel"]]) for s in self.seasonings
        ]
        self.book = book            # 菜品记录和标准菜谱
        self.calibrations = calibrations
        self.calibration_file = calibration_file    # 校准存到哪个文件，None 表示不存（模拟模式）
        self.phase = "idle"         # idle 还没开始，cooking 正在记录，finished 已结束
        self.dish_name = ""
        self.record_id = None       # 刚保存的那条记录的编号
        # 厨师屏用的
        self.waiting = None         # 点了“完成”或选了菜，正在等瓶子放好。None 表示没在等
        self.last_dish = None       # 上一道菜的结果
        self.moved_used = []        # 上次动调料时的用量
        self.moved_time = 0         # 上次动调料的时间
        self.logged_used = []       # 已经写进“称重流水”的用量
        # 读秤和网页在不同的线程里，用锁避免同时修改
        self.lock = threading.RLock()

    # ---------- 接收读数 ----------

    def add_line(self, line, now=None):
        """处理串口格式的一行，例如 {"t": 12345, "raw": [81234, 79881, 102933, 99120, null]}"""
        now = time.monotonic() if now is None else now
        try:
            raws = json.loads(line)["raw"]
        except (ValueError, KeyError, TypeError):
            return                  # 不完整的行直接跳过
        if not isinstance(raws, list):
            return

        with self.lock:
            for channel in self.channels:
                raw = raws[channel.number] if channel.number < len(raws) else None
                if not isinstance(raw, (int, float)):
                    continue        # null 表示这个通道没读到
                channel.add_raw(raw, now)
                if self.phase == "cooking":
                    channel.update()
            self._check_moved(now)
            self._log_changes()
            self._go_on(now)

    # ---------- 按钮 ----------
    # 每个按钮的函数都返回一个列表，里面是要提示给人看的问题，空列表表示成功

    def _find_problems(self, now, put_text, unstable_text="{name}还没稳定，请稍等再点一次"):
        problems = []
        for c in self.channels:
            if not c.has_signal(now):
                problems.append(f"{c.name}的秤没有信号，请检查接线")
            elif c.calibration is None:
                problems.append(f"{c.name}的秤还没校准")
            elif c.refill_before is not None:
                problems.append(f"{c.name}还在补货，请先点“补好了”")
            elif c.is_lifted():
                problems.append(put_text.format(name=c.name))
            elif c.misplaced:
                problems.append(f"请检查{c.name}是否放错位置或补了货")
            elif not c.is_stable():
                problems.append(unstable_text.format(name=c.name))
        return problems

    def start(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.phase != "idle":
                return ["请先结束上一道菜"]
            problems = self._find_problems(now, "请把{name}放到秤上")
            if not problems:
                self._begin_dish(now)
            return problems

    def _begin_dish(self, now):
        for c in self.channels:
            c.begin()
        self.phase = "cooking"
        self.waiting = None
        self.moved_used = [0] * len(self.channels)
        self.moved_time = now
        self.logged_used = [0] * len(self.channels)

    def finish(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.phase != "cooking":
                return ["还没有开始"]
            problems = self._find_problems(now, "请把{name}放回")
            if not problems:
                self._save_dish()
            return problems

    def _save_dish(self):
        summary = self._summary()
        self.phase = "finished"
        self.waiting = None
        self.record_id = self.book.add_record(self.dish_name, summary)
        self.last_dish = {"name": self.dish_name, "total": summary["total"], "top": summary["top"]}

    def reset(self):
        """做下一道菜，或者把正在记录的这道作废。"""
        with self.lock:
            for c in self.channels:
                c.clear_dish()
            self.phase = "idle"
            self.dish_name = ""
            self.record_id = None
            self.waiting = None
            return []

    def refill(self, number, now=None):
        """补货按钮：第一次按表示开始补货，第二次按表示补好了。"""
        now = time.monotonic() if now is None else now
        with self.lock:
            channel = next((c for c in self.channels if c.number == number), None)
            if channel is None or self.phase != "cooking":
                return ["点了“开始”之后才能补货"]
            if channel.refill_before is None:
                channel.refill_begin()
                return []
            if not channel.has_signal(now) or channel.is_lifted() or not channel.is_stable():
                return [f"请把{channel.name}放回秤上，等稳定后再点“补好了”"]
            channel.refill_end()
            return []

    def set_name(self, name):
        """修改菜名。结束后也能改，已保存的记录会一起改。"""
        with self.lock:
            self.dish_name = name.strip()[:30]
            if self.phase == "finished":
                self.book.rename_record(self.record_id, self.dish_name)
            return []

    # ---------- 厨师屏的按钮 ----------
    # 厨师先选菜再放调料。点“完成”或者选下一道菜，就算这道做完。
    # 如果还有瓶子没放好，就先等着，放好后自动继续，不用再点一次。

    def choose(self, name, now=None):
        """选好一道菜。正在做的那道会先存档。"""
        now = time.monotonic() if now is None else now
        name = name.strip()[:30]
        if not name:
            return ["请先选一道菜"]
        with self.lock:
            self.waiting = {"next": name}
            self._go_on(now)
            return []

    def done(self, now=None):
        """点“完成”。"""
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.phase != "cooking":
                return ["还没有开始"]
            self.waiting = {"next": None}
            self._go_on(now)
            return []

    def cancel_waiting(self):
        """点错了，接着做现在这道。"""
        with self.lock:
            self.waiting = None
            return []

    def still_cooking(self, now=None):
        """厨师说还在做，重新计时。"""
        with self.lock:
            self.moved_time = time.monotonic() if now is None else now
            return []

    def _waiting_problems(self, now):
        text = "请把{name}放回" if self.phase == "cooking" else "请把{name}放到秤上"
        return self._find_problems(now, text, "正在等{name}稳定")

    def _go_on(self, now):
        """瓶子都放好了，就把上一道存档，再开始选好的下一道。每次收到读数都会检查一遍。"""
        if self.waiting is None or self._waiting_problems(now):
            return
        name = self.waiting["next"]
        if self.phase == "cooking":
            if any(c.used() for c in self.channels):
                self._save_dish()
            else:
                self.reset()        # 什么都没放，不用存档
        if name is not None:
            self.reset()
            self.dish_name = name
            self._begin_dish(now)

    def _check_moved(self, now):
        """记住最后一次动调料的时间，太久没动就提醒。"""
        if self.phase != "cooking":
            return
        used = [c.used() for c in self.channels]
        # 读数本身会有一点点波动，变化够大才算动过
        changed = any(abs(a - b) > c.stable_g for a, b, c in zip(used, self.moved_used, self.channels))
        if changed or any(c.readings and c.is_lifted() for c in self.channels):
            self.moved_used = used
            self.moved_time = now

    def _log_changes(self):
        """用量变了就在数据库的“称重流水”里记一行。很小的变化可能是读数波动，先不记。"""
        if self.phase != "cooking":
            return
        for i, c in enumerate(self.channels):
            change = c.used() - self.logged_used[i]
            if abs(change) > c.stable_g:
                self.logged_used[i] = c.used()
                self.book.database.add_log(self.dish_name, c.name, change, calc_sodium(change, c.seasoning))

    def _need_remind(self, now):
        return (self.phase == "cooking" and self.waiting is None and any(c.used() for c in self.channels)
                and now - self.moved_time > config.REMIND_SECONDS)

    def save_seasoning(self, number, form):
        """调料登记页面点“确认并保存”。"""
        with self.lock:
            if self.phase != "idle":
                return ["做菜过程中不能改调料，请先结束，再点“下一道菜”"]
            channel = next((c for c in self.channels if c.number == number), None)
            if channel is None:
                return ["没有这个调料位置"]
            others = [c.name for c in self.channels if c is not channel]
            seasoning, problems = seasoning_store.check(form, others)
            if problems:
                return problems
            channel.seasoning = {"channel": number, **seasoning}
            channel.name = seasoning["name"]
            self.seasonings = [c.seasoning for c in self.channels]
            seasoning_store.save(self.seasonings)
            return []

    # ---------- 校准页面的按钮 ----------

    def calibrate(self, number, step, grams=None, now=None):
        """step 是 "empty" 空托盘、"weight" 放上砝码、"zero" 归零。"""
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.phase == "cooking":
                return ["正在做菜，不能校准。请先点“结束”或“作废重来”"]
            channel = next((c for c in self.channels if c.number == number), None)
            if channel is None:
                return ["没有这个秤"]
            if not channel.has_signal(now):
                return [f"{channel.name}的秤没有信号，请检查接线"]
            if len(channel.raws) < config.STABLE_MIN_COUNT:
                return ["读数还不够，请等一秒再点"]
            if step == "empty":
                return channel.calibrate_empty()
            problems = channel.calibrate_weight(grams) if step == "weight" else channel.zero()
            if not problems:
                self.calibrations[number] = channel.calibration
                if self.calibration_file:
                    storage.save_json(self.calibration_file, self.calibrations)
            return problems

    def weights(self):
        """每个秤现在的重量，没校准的是 None。硬件监测页面画曲线用。"""
        with self.lock:
            return [round(c.weight(), 1) if c.readings else None for c in self.channels]

    def calibration_state(self, now=None):
        """校准页面需要的数据。"""
        now = time.monotonic() if now is None else now
        with self.lock:
            return [{
                "channel": c.number,
                "name": c.name,
                "scale": config.SCALE_TYPES[c.number],
                "raw": c.raws[-1][1] if c.has_signal(now) and c.raws else None,
                "weight": round(c.weight(), 1) if c.has_signal(now) and c.readings else None,
                "empty_done": c.empty is not None,
                "calibrated": c.calibration is not None,
                "time": (c.calibration or {}).get("time", ""),
            } for c in self.channels]

    # ---------- 保存和显示 ----------

    def _summary(self):
        return summarize([c.used() for c in self.channels], self.seasonings)

    def _compare(self, recipe, summary):
        """做完后和标准比：标准用量会带入多少钠，这次少了多少。不能比或者不用比时返回 None。"""
        if self.phase != "finished" or recipe is None or self._is_standard(recipe):
            return None
        standard = {i["name"]: i["used_g"] for i in recipe["items"]}
        # 菜谱里有的调料现在没登记，算不出它的钠，就不比
        if any(grams and name not in [c.name for c in self.channels] for name, grams in standard.items()):
            return None
        total = summarize([standard.get(c.name, 0) for c in self.channels], self.seasonings)["total"]
        return {"total": total, "per_serving": total / config.SERVINGS,
                "less": round(total) - round(summary["total"])}

    def _is_standard(self, recipe):
        """这道菜的用量和标准完全一样，说明它刚被设为标准。"""
        standard = {i["name"]: i["used_g"] for i in recipe["items"]}
        return all(c.used() == standard.get(c.name, 0) for c in self.channels)

    def _suggestion(self, top):
        if self.phase != "finished" or top is None:
            return ""
        text = config.BACKUP_SUGGESTIONS.get(top["name"], config.DEFAULT_SUGGESTION)
        return text.format(name=top["name"])

    def state(self, now=None):
        """网页需要的全部数据。"""
        now = time.monotonic() if now is None else now
        with self.lock:
            summary = self._summary()
            recipe = self.book.find_recipe(self.dish_name)
            standard = {i["name"]: i["used_g"] for i in recipe["items"]} if recipe else {}
            channels = []
            for c, item in zip(self.channels, summary["items"]):
                text, kind = c.status(now, self.phase == "cooking")
                channels.append({
                    "channel": c.number,
                    "name": c.name,
                    "weight": round(c.weight()) if c.has_signal(now) and c.readings else None,
                    "status": text,
                    "status_kind": kind,
                    "lifted": bool(c.has_signal(now) and c.readings and c.is_lifted()),
                    "refilling": c.refill_before is not None,
                    "used": item["used"],
                    "sodium": item["sodium"],
                    "percent": item["percent"],
                    "standard": standard.get(c.name),       # 标准菜谱的用量，没有就是 None
                    "seasoning": c.seasoning,
                })
            return {
                "phase": self.phase,
                "dish_name": self.dish_name,
                "high_salt": is_high_salt(self.dish_name),
                "channels": channels,
                "total": summary["total"],
                "top": summary["top"],
                "servings": config.SERVINGS,
                "per_serving": summary["total"] / config.SERVINGS,
                "compare": self._compare(recipe, summary),
                # 刚存档的这条记录能不能设为标准。已经是标准就不用再设
                "record_id": self.record_id,
                "can_set_standard": bool(self.phase == "finished" and self.dish_name and summary["top"]
                                         and not (recipe and self._is_standard(recipe))),
                "has_standard": recipe is not None,
                # 有瓶子放错位置时，别的调料的用量也会跟着错，要提醒大家先别看数字
                "unsure": any(c.misplaced for c in self.channels),
                "suggestion": self._suggestion(summary["top"]),
                # 下面三项给厨师屏用
                "waiting": None if self.waiting is None else {
                    "next": self.waiting["next"], "problems": self._waiting_problems(now)},
                "last_dish": self.last_dish,
                "remind": self._need_remind(now),
            }
