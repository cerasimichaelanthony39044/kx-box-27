# 调料登记：检查网页填的内容对不对，然后保存
import storage

SEASONINGS_FILE = "seasonings.json"
# 纯食盐每 100 克约含钠 39300 毫克，不会有调料比它还高
MAX_SODIUM_PER_100 = 40000


def load():
    return sorted(storage.load_json(SEASONINGS_FILE), key=lambda s: s["channel"])


def save(seasonings):
    storage.save_json(SEASONINGS_FILE, seasonings)


def to_number(value):
    """把网页填的内容变成数，不是数或者是负数就返回 None。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number < 1e6 else None


def check(form, others):
    """检查表单。返回（整理好的调料, 问题列表）。others 是其他调料的名称。"""
    name = str(form.get("name") or "").strip()[:10]
    unit = form.get("unit")
    sodium = to_number(form.get("sodium_mg"))
    density = to_number(form.get("density"))
    serving_g = to_number(form.get("serving_g")) or None
    serving_ml = to_number(form.get("serving_ml")) or None

    problems = []
    if not name:
        problems.append("请填写调料名称")
    elif name in others:
        problems.append(f"已经有叫“{name}”的调料了")
    if sodium is None:
        problems.append("请填写钠含量")
    if unit not in ("100g", "100ml", "serving"):
        problems.append("请选择标签单位")
    if unit == "serving" and not serving_g and not serving_ml:
        problems.append("请填写每份是多少")

    uses_ml = unit == "100ml" or (unit == "serving" and serving_ml is not None)
    if uses_ml and (density is None or not 0.5 <= density <= 2):
        problems.append("按毫升标注的调料要填密度，一般在 0.8 到 1.5 之间")
    if problems:
        return None, problems

    amount = 100 if unit != "serving" else (serving_ml or serving_g)
    if sodium / amount * 100 > MAX_SODIUM_PER_100:
        return None, ["钠含量比纯食盐还高，请检查数字和单位有没有填错"]

    return {
        "name": name,
        "sodium_mg": sodium,
        "unit": unit,
        "density": density if uses_ml else None,
        "density_measured": bool(form.get("density_measured")) if uses_ml else False,
        "serving_g": serving_g if unit == "serving" and serving_ml is None else None,
        "serving_ml": serving_ml if unit == "serving" else None,
        "label_confirmed": True,
    }, []
