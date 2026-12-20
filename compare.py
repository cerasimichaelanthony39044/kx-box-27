# 做过的菜：小结，和几锅之间的对比。这里只算数、挑出要说的话，怎么显示由网页决定
import statistics

import config

MAX_POTS = 6                # 一次最多对比几锅，再多屏幕上放不下
MAX_ROWS = 60               # 小结里最多列出几锅


def summary(records, names):
    """records 是要看的那几天的记录，最新的在前面。names 是调料名，按秤的顺序。"""
    records = [r for r in records if not r["example"]]      # 示例不是真的做过，不算进来
    used = dict.fromkeys(names, 0)
    for r in records:
        for item in r["items"]:
            used[item["name"]] = used.get(item["name"], 0) + item["used_g"]
    return {
        "pots": len(records),
        "dishes": len({r["name"] for r in records}),
        "used": [{"name": n, "grams": g} for n, g in used.items()],
        "records": records[:MAX_ROWS],
        "last_two": last_two(records),
    }


def last_two(records):
    """最近做过两锅的同一道菜，返回这两锅的编号，先做的在前。没有就返回 None。"""
    seen = {}
    for r in records:
        if r["name"] in seen:
            return {"name": r["name"], "ids": [r["id"], seen[r["name"]]]}
        if r["name"]:
            seen[r["name"]] = r["id"]
    return None


def compare(records):
    """对比几锅菜。同一道菜才比多少；不是同一道菜，只放在一起看。"""
    pots = sorted(records, key=lambda r: (r["time"], r["id"]))
    one_day = len({p["time"][:10] for p in pots}) == 1
    grams = [{i["name"]: i["used_g"] for i in p["items"]} for p in pots]
    sodium = [{i["name"]: i["sodium_mg"] for i in p["items"]} for p in pots]
    names = list(dict.fromkeys(name for g in grams for name in g))
    result = {
        "pots": [{"name": p["name"] or "没写菜名", "time": p["time"][11:16] if one_day else p["time"][5:16],
                  "total": p["total_sodium_mg"], "top": _top(p)} for p in pots],
        # 当时没有登记这种调料的，是 None，不能当成 0
        "rows": [{"name": n, "grams": [g.get(n) for g in grams], "sodium": [s.get(n) for s in sodium]} for n in names],
    }
    same_dish = pots[0]["name"] and len({p["name"] for p in pots}) == 1
    complete = all(None not in row["grams"] for row in result["rows"])
    if not (same_dish and complete):
        result["kind"] = "mixed"
        result["headline"] = "只放在一起看，不比多少"
        result["reason"] = "不是同一道菜，用量本来就不一样。" if not same_dish else "有的调料当时没有记录，合计不能直接比。"
        result["advice"] = ""
    elif len(pots) == 2:
        _compare_two(result)
    else:
        _compare_many(result)
    return result


def _top(pot):
    """这一锅里带入钠最多的调料。"""
    top = max(pot["items"], key=lambda i: i["sodium_mg"], default=None)
    return {"name": top["name"], "percent": top["percent"]} if top and top["sodium_mg"] else None


def _relabeled(row):
    """几锅之间，每克带入的钠不一样，说明中间改过标签上的数。没用这种调料的锅不看。"""
    used = [(g, mg) for g, mg in zip(row["grams"], row["sodium"]) if g]
    # 钠存的是整数，所以留出四舍五入的余地
    return any(abs(mg * used[0][0] - used[0][1] * g) > g + used[0][0] for g, mg in used[1:])


def _ask_label(result, names):
    result["reason"] = f"{'、'.join(names)}每克带入的钠前后不一样，可能是改过标签上的数。"
    result["advice"] = "先到“调料登记”核对标签和单位，再看这些差值。"


def _compare_two(result):
    """两锅：后做的减先做的。主要原因按带入的钠来找，和图上的横条一致。"""
    rows, (first, second) = result["rows"], result["pots"]
    for row in rows:
        row["more_g"] = row["grams"][1] - row["grams"][0]
        row["more_mg"] = row["sodium"][1] - row["sodium"][0]
    rows.sort(key=lambda row: -abs(row["more_mg"]))         # 变化最大的排最前面
    more = second["total"] - first["total"]
    result.update(kind="two", more=more, advice="",
                  headline=f"{'少' if more < 0 else '多'} {abs(more):,} 毫克" if more else "一样多")
    up = [row for row in rows if row["more_mg"] > 0]
    down = [row for row in rows if row["more_mg"] < 0]
    relabeled = [row["name"] for row in rows if _relabeled(row)]
    if relabeled:
        _ask_label(result, relabeled)
        return
    if not up and not down:
        result["reason"] = "两锅的用量一样。"
        return

    def describe(row):
        word = "多" if row["more_mg"] > 0 else "少"
        return f"{row['name']}{word}用了 {abs(row['more_g'])} 克，{word}带入 {abs(row['more_mg']):,} 毫克钠"

    main, other = (down, up) if more < 0 else (up, down)
    if more == 0:
        result["reason"] = "；".join(describe(rows_[0]) for rows_ in (up, down) if rows_) + "，合起来正好抵消。"
        return
    result["reason"] = ("主要是" if len(main) > 1 or other else "") + describe(main[0]) + "。"
    if other:
        result["reason"] += describe(other[0]) + "，抵消了一部分。"

    # 建议：只差一两克的不叫人去调整，可能只是秤的误差
    if abs(main[0]["more_g"]) <= config.SAME_G:
        result["advice"] = f"{main[0]['name']}只差 {abs(main[0]['more_g'])} 克，可能是秤的误差，先不用调整。"
    elif more > 0:
        result["advice"] = f"想和第一锅一样，先核对{main[0]['name']}的用量。"
    elif up and up[0]["more_g"] > config.SAME_G:
        result["advice"] = f"想再少一点，先核对{up[0]['name']}的用量。"
    elif second["top"]:
        result["advice"] = f"想再少一点，可以看看{second['top']['name']}，它现在带入的钠最多。"


def _compare_many(result):
    """三锅以上：哪种调料、哪一锅，带入的钠离中间值最远。只说这几锅，不评价厨师。"""
    result.update(kind="many", farthest=None, advice="", headline="用量都一样", reason="这几锅的用量一样。")
    most = 0
    for row in result["rows"]:
        middle = statistics.median(row["grams"])
        row["middle"] = int(middle) if middle == int(middle) else middle
        middle_mg = statistics.median(row["sodium"])
        away = [mg - middle_mg for mg in row["sodium"]]
        distance = max(map(abs, away))
        if distance <= most:
            continue
        most = distance
        low, high = min(row["grams"]), max(row["grams"])
        pots = [i for i, a in enumerate(away) if abs(a) > distance - 1]
        result["headline"] = f"{row['name']}的差别最大"
        result["reason"] = f"用了 {low} 到 {high} 克，中间值 {row['middle']} 克。"
        # 有两锅离得一样远时，不硬挑一锅
        result["farthest"] = {"name": row["name"], "pot": pots[0] if len(pots) == 1 else None}
        if len(pots) == 1:
            i = pots[0]
            result["reason"] += f"第 {i + 1} 锅用了 {row['grams'][i]} 克，带入的钠比中间值{'多' if away[i] > 0 else '少'} {distance:,.0f} 毫克。"
        result["advice"] = f"想让每锅都差不多，先核对{row['name']}的用量。" if high - low > config.SAME_G else \
            f"{row['name']}只差 {high - low} 克，可能是秤的误差，先不用调整。"
    relabeled = [row["name"] for row in result["rows"] if _relabeled(row)]
    if relabeled:
        _ask_label(result, relabeled)
