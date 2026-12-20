# 钠的计算：只有公式，不涉及秤和网页


def calc_sodium(used_g, seasoning):
    """根据用量（克）和标签，算出带入的钠（毫克）。"""
    label = seasoning["sodium_mg"]
    unit = seasoning["unit"]

    if unit == "100g":       # 标签写的是每 100 克
        return used_g * label / 100
    if unit == "100ml":      # 标签写的是每 100 毫升，要先用密度把克换成毫升
        return used_g / seasoning["density"] * label / 100
    if unit == "serving":    # 标签写的是每份。每份写的是毫升时，也要先用密度换成克
        serving_g = seasoning.get("serving_g") or seasoning["serving_ml"] * seasoning["density"]
        return used_g / serving_g * label

    raise ValueError("不认识的标签单位：" + str(unit))


def summarize(used_list, seasonings):
    """算出每种调料的钠和占比、合计，以及钠最多的是哪一种。

    used_list 和 seasonings 的顺序要一致。
    """
    items = []
    for used_g, seasoning in zip(used_list, seasonings):
        items.append({
            "name": seasoning["name"],
            "used": used_g,
            "sodium": calc_sodium(used_g, seasoning),
        })

    total = sum(item["sodium"] for item in items)
    for item in items:
        item["percent"] = item["sodium"] / total * 100 if total > 0 else 0

    # 一点钠都没有时，没有“最多的”
    top = max(items, key=lambda item: item["sodium"]) if total > 0 else None
    return {"items": items, "total": total, "top": top}
