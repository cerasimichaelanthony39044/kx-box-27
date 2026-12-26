# 从标签照片里读出钠含量，不需要联网。
# 文字识别工具 RapidOCR 和视觉模型（vision_reader.py）各读一遍，两个结果互相核对。
# 识别结果只是帮忙填表，一定要给人确认之后才保存。
import json
import math
import os
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec

import vision_reader

TIMEOUT = 60      # 最多等多少秒
MAX_SIDE = 1600   # 照片的长边超过这么多像素，先缩小再识别

worker = None                    # 一直开着的文字识别程序，见 start_worker
worker_lock = threading.Lock()   # 一次只交给它一张照片

NUMBER = r"(\d+(?:\.\d+)?)"
GRAM = r"(?:克|[gG9])"
ML = r"(?:毫升|[mM][lLI1])"


def open_photo(image_bytes):
    """打开照片，太大的缩小一些，识别更快。打不开时返回 None。"""
    import cv2
    import numpy
    if not image_bytes:
        return None
    image = cv2.imdecode(numpy.frombuffer(image_bytes, numpy.uint8), cv2.IMREAD_COLOR)
    # 用手机拍的真标签试过：长边 1600 像素读得最准，比 2000 快三成；再小，小字就认不清了
    if image is not None and max(image.shape[:2]) > MAX_SIDE:
        scale = MAX_SIDE / max(image.shape[:2])
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return image


def remove_pattern(image):
    """每个点取红绿蓝里最亮的一个，这样彩色花纹会变浅，黑字还是黑的。"""
    import cv2
    return cv2.cvtColor(image.max(axis=2), cv2.COLOR_GRAY2BGR)


def find_texts(engine, image):
    """识别照片里的文字，返回 [{"text", "x", "y", "height", "width"}, ...]，已把倾斜扶正。"""
    result, _ = engine(image)
    if not result:
        return []

    # 用最长的几行文字估计照片歪了多少度
    angles = []
    for box, _, _ in result:
        (x0, y0), (x1, y1) = box[0], box[1]
        angles.append((math.hypot(x1 - x0, y1 - y0), math.atan2(y1 - y0, x1 - x0)))
    angles = sorted(angles, reverse=True)[:5]
    angle = sorted(a for _, a in angles)[len(angles) // 2]

    texts = []
    for box, text, _ in result:
        cx = sum(p[0] for p in box) / 4
        cy = sum(p[1] for p in box) / 4
        texts.append({
            "text": text,
            "x": cx * math.cos(angle) + cy * math.sin(angle),
            "y": cy * math.cos(angle) - cx * math.sin(angle),
            "height": math.hypot(box[3][0] - box[0][0], box[3][1] - box[0][1]),
            "width": math.hypot(box[1][0] - box[0][0], box[1][1] - box[0][1]),
        })
    return texts


def lying(texts):
    """照片里的字是不是竖着的（手机横着拍，或者照片没转正）：竖长条的字比横长条的多。"""
    tall = sum(t["height"] > t["width"] * 1.5 for t in texts)
    wide = sum(t["width"] > t["height"] * 1.5 for t in texts)
    return tall > wide


def clean(text):
    """统一写法：去掉空格和数字里的逗号，全角换成半角。"""
    text = text.replace("（", "(").replace("）", ")").replace("％", "%").replace("亳", "毫").replace(" ", "")
    return re.sub(r"(?<=\d)[,，](?=\d{3})", "", text)


def find_basis(texts):
    """找出标签是按每 100 克、每 100 毫升还是每份标的。返回 (单位, 每份多少, 位置)。"""
    found = []
    for t in texts:
        for pattern, kind in ((ML, "ml"), (GRAM, "g")):
            match = re.search(r"每(?:份|一份)?(?:食用量|含量)?[:：(]?" + NUMBER + pattern, clean(t["text"]))
            if match:
                amount = float(match.group(1))
                found.append(("100" + kind if amount == 100 else "serving_" + kind, amount, t["x"]))
                break
    # 两种都有时，优先用每 100 克（毫升）的那一列
    found.sort(key=lambda f: not f[0].startswith("100"))
    return found[0] if found else (None, None, None)


def find_header(texts):
    """找到表头那一行。瓶子是圆的，拍出来每一行都是弯的，表头弯了多少，“钠”那一行也弯了差不多多少。"""
    first = next((t for t in texts if clean(t["text"]).startswith("项目")), None)
    if first is None:
        return []
    cells = [t for t in texts if t is first or re.search("每|NRV|参考值", clean(t["text"]))]
    cells = [(t["x"], t["y"] - first["y"], t["height"]) for t in cells]
    return [(x, shift) for x, shift, height in cells if abs(shift) < height * 1.2]


def find_row(texts, head):
    """找出和“钠”在同一行的文字，从左到右排好。"""
    header = find_header(texts)
    row = []
    for t in texts:
        # 用最近的一格表头，估计这个位置的文字偏了多少
        shift = min(header, key=lambda h: abs(h[0] - t["x"]))[1] if header else 0
        if t["x"] >= head["x"] and abs(t["y"] - shift - head["y"]) < head["height"] * 0.6:
            row.append(t)
    if head not in row:
        row.append(head)
    return sorted(row, key=lambda t: t["x"])


def parse(texts):
    """从识别出的文字里找到钠那一行，区分毫克数和百分比。"""
    basis, amount, column = find_basis(texts)
    result = {"sodium_mg": None, "basis": basis, "amount": amount, "percent": None,
              "line": "", "inferred": False, "warning": ""}

    # 找“钠”字开头的那一格。配料表里的“谷氨酸钠”等不算。“钠”常被认成“纳”“钢”，营养成分表里不会有这两个字
    heads = [t for t in texts if re.match(r"^[^\u4e00-\u9fff\d]*[钠纳钢](?![\u4e00-\u9fff])", clean(t["text"]))]
    for head in heads:
        row = find_row(texts, head)
        values, percents = [], []
        for t in row:
            for number, unit in re.findall(NUMBER + r"(毫克|毫|[mM][gG9q]|%|克|[gG]|千焦|[kK][jJ])?", clean(t["text"])):
                if unit == "%":
                    percents.append(float(number))
                elif unit in ("克", "g", "G") or unit.lower() in ("千焦", "kj"):
                    continue                # 钠一定是毫克，带别的单位的是其他行的数字
                else:
                    values.append((float(number), unit != "", t["x"]))
        if not values:
            continue
        # 优先用写着“毫克”的数；有好几列时，用和“每 100 克”对齐的那一列
        marked = [v for v in values if v[1]] or values
        best = min(marked, key=lambda v: abs(v[2] - column)) if column is not None else marked[0]
        result["sodium_mg"] = best[0]
        result["percent"] = percents[0] if percents else None
        result["line"] = " ".join(t["text"] for t in row)
        if not best[1]:
            result["warning"] = "没看清数字后面的单位，请仔细核对"
        break

    if result["sodium_mg"] is None:
        only_mg(texts, result)
    if result["sodium_mg"] is None:
        result["warning"] = "没有找到钠含量，请正对着标签重拍一张，或者手动输入"
    elif basis is None:
        result["warning"] = "没看清是每 100 克、每 100 毫升还是每份，请自己选择"
    elif result["percent"] is not None and abs(result["sodium_mg"] / 20 - result["percent"]) > 1.5:
        # 标签上的百分比 = 钠 ÷ 2000 毫克，可以用来检查有没有认错
        result["warning"] = "毫克数和旁边的百分比对不上，可能认错了，请仔细核对"
    return result


def only_mg(texts, result):
    """没认出“钠”字时，表里唯一的毫克数可以先填入，留给人核对。"""
    found = [(float(number), t) for t in texts
             for number in re.findall(NUMBER + r"(?:毫克|[mM][gG9q])", clean(t["text"]))]
    if len(found) != 1:
        return
    value, cell = found[0]
    # 同一行右边写着百分比的，是营养素参考值
    same_row = [t for t in texts if t["x"] > cell["x"] and abs(t["y"] - cell["y"]) < cell["height"] * 0.6]
    row = [cell, *same_row]  # 毫克数和百分比也可能被识别成同一段文字
    percents = [float(p) for t in row for p in re.findall(NUMBER + "%", clean(t["text"]))]
    result.update(sodium_mg=value, percent=percents[0] if percents else None,
                  line=" ".join(t["text"] for t in row), inferred=True)


def needs_retry(result):
    """只按毫克数推测时，页面不用标黄，但仍要再读一次，优先用看清了行名的结果。"""
    return result["inferred"] or bool(result["warning"])


def read_photo(image_bytes, engine=None):
    """识别一张照片。字是竖着的，先把照片转正；没读好，再去掉彩色花纹试一次。"""
    import cv2
    from rapidocr_onnxruntime import RapidOCR
    image = open_photo(image_bytes)
    if image is None:
        return failed("这张图片打不开，请用 JPG 或 PNG 格式")
    engine = engine or RapidOCR()
    texts = find_texts(engine, image)
    # 手机横着拍，或者照片没转正时，字是竖着的，认不出来。往两边各转一次，看哪边读得好
    if lying(texts):
        choices = []
        for turn in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
            turned = cv2.rotate(image, turn)
            turned_texts = find_texts(engine, turned)
            found = parse(turned_texts)
            if not needs_retry(found):
                return found                                # 转对了，读得清清楚楚
            choices.append((found["sodium_mg"] is not None, turned, turned_texts))
        ok, turned, turned_texts = max(choices, key=lambda c: c[0])
        if ok:
            image, texts = turned, turned_texts
    result = parse(texts)
    if needs_retry(result):
        second = parse(find_texts(engine, remove_pattern(image)))
        if not needs_retry(second) or result["sodium_mg"] is None:
            result = second
    return result


def failed(reason):
    """没读出来时返回的结果，格式和读出来时一样。"""
    return {**parse([]), "warning": reason}


def parse_seen(seen):
    """视觉模型照抄的内容，排成和照片一样的行和列，用同一套规则找钠。"""
    texts = [{"text": cell, "x": column * 200, "y": row * 50, "height": 30}
             for row, cells in enumerate((seen["header"], seen["sodium"])) for column, cell in enumerate(cells)]
    return parse(texts)


def percent_fits(result):
    """毫克数和旁边的百分比对不对得上。"""
    return result["percent"] is not None and abs(result["sodium_mg"] / 20 - result["percent"]) <= 1.5


def describe(result):
    """把结果写成一句话，例如“每 100 毫升 6000 毫克”。"""
    units = {"100g": "每 100 克", "100ml": "每 100 毫升", None: "单位没看清，"}
    amount = result["amount"]
    unit = units.get(result["basis"]) or f"每份 {amount:g} {'毫升' if result['basis'] == 'serving_ml' else '克'}"
    return f"{unit} {result['sodium_mg']:g} 毫克"


def combine(text, seen):
    """核对两个结果。text 是文字识别的，seen 是视觉模型的（None 表示模型没运行）。"""
    if seen is None:
        return {**text, "product": "", "agreed": False}
    eye = parse_seen(seen)
    same = all(text[k] == eye[k] for k in ("sodium_mg", "basis", "amount"))
    result = {**text, "product": seen["product"].strip()[:20], "agreed": same and text["sodium_mg"] is not None}
    if same or eye["sodium_mg"] is None:
        return result
    if text["sodium_mg"] is None:
        result.update(eye, warning="照片不够清楚，只有视觉模型读到了，可能会认错一位数字。最好重拍一张，或者对着瓶子逐个数字核对")
        return result
    if percent_fits(eye) and not percent_fits(text):
        result.update(eye)
    result["warning"] = f"两种方法读到的不一样，请看清楚照片。文字识别：{describe(text)}；视觉模型：{describe(eye)}"
    return result


def read_label(image_bytes):
    """网页用的是这个函数：两种方法同时读，再互相核对。"""
    with ThreadPoolExecutor() as pool:
        text = pool.submit(read_text, image_bytes)
        seen = pool.submit(vision_reader.look, image_bytes)
        return combine(text.result(), seen.result())


def start_worker():
    """开好文字识别程序，让它先把识别工具装进内存。没装文字识别时返回 False。

    程序启动时和打开“调料登记”页面时调用，拍完照就不用再等它启动（配置低的电脑要好几秒）。
    识别工具在有些电脑上会直接崩溃，所以单独开一个程序运行它（就是运行本文件），
    这样它崩溃了，称重也不受影响。
    """
    global worker
    if find_spec("rapidocr_onnxruntime") is None:
        return False
    with worker_lock:
        if worker is None or worker.poll() is not None:
            worker = subprocess.Popen([sys.executable, os.path.abspath(__file__)], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return True


def read_text(image_bytes):
    """用文字识别工具读：交给一直开着的识别程序，最多等 TIMEOUT 秒。"""
    global worker
    if not start_worker():
        return failed("这台电脑没装文字识别，请手动输入。想用的话，关掉程序，双击 install_ocr.bat")
    with worker_lock:
        program, answer = worker, []

        def ask():
            try:
                program.stdin.write(len(image_bytes).to_bytes(4, "big") + image_bytes)
                program.stdin.flush()
                for line in program.stdout:         # 识别工具自己也可能打印几行，只认结果那一行
                    if line.startswith(b"{"):
                        answer.append(json.loads(line))
                        return
            except (OSError, ValueError):
                pass

        thread = threading.Thread(target=ask, daemon=True)
        thread.start()
        thread.join(TIMEOUT)
        if answer:
            return answer[0]
        program.kill()                              # 卡住或者崩溃了：关掉，下次重新开一个
        worker = None
    return failed("文字识别工具没有正常运行，请手动输入")


def serve():
    """识别程序本身：一直开着，一张一张地收照片、识别、交回结果。主程序关了，它也跟着结束。"""
    import cv2
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    # 识别工具第一次读照片要多花一两秒。开好后先读一遍测试用的假标签（自己画的），
    # 放大成手机竖拍照片缩小后的大小（宽:高 = 3:4），等真拍照时就快了
    practice = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "label_sample.jpg")
    try:
        with open(practice, "rb") as f:
            engine(cv2.resize(open_photo(f.read()), (MAX_SIDE * 3 // 4, MAX_SIDE)))
    except Exception:
        pass                                        # 热身没成功也没关系，只是第一张慢一点
    received, sent = sys.stdin.buffer, sys.stdout.buffer
    while True:
        head = received.read(4)                     # 前 4 个字节是照片有多大
        if len(head) < 4:
            return
        image_bytes = received.read(int.from_bytes(head, "big"))
        try:
            result = read_photo(image_bytes, engine)
        except Exception:                           # 这一张出了错，下一张照样识别
            result = failed("这张照片识别时出错了，请重拍一张，或者手动输入")
        sent.write(json.dumps(result).encode() + b"\n")
        sent.flush()


if __name__ == "__main__":
    serve()
