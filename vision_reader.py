# 用视觉模型看标签照片。模型由 Ollama 在这台电脑上运行，不用联网，照片也不会传出去。
# 模型只负责照抄标签上的字，找数字、认单位还是由 label_reader.py 的规则来做。
# Ollama 没打开、模型没下载或者太慢时返回 None，这时只用文字识别的结果。
import base64
import json
import threading
import urllib.request

import config

PROMPT = """这是一张调料包装的照片。请照抄上面的字，不要猜，不要计算。
product：产品名称，通常是包装上最大的那几个字，在营养成分表外面，例如“特级生抽”“蚝油”“食用盐”。照片上没有就留空。
header：营养成分表的表头那一行，从左到右每一格，例如 ["项目", "每100毫升", "NRV%"]。
sodium：营养成分表里“钠”那一行，从左到右每一格，例如 ["钠", "1234毫克", "62%"]。
看清楚是哪一行，不要抄成别的行，也不要抄配料表里的“谷氨酸钠”。照片里没有营养成分表时，header 和 sodium 都是空的。"""

TEXT = {"type": "string"}
ROW = {"type": "array", "items": TEXT, "maxItems": 5}
ANSWER = {
    "type": "object",
    "properties": {"product": TEXT, "header": ROW, "sodium": ROW},
    "required": ["product", "header", "sodium"],
}

# 直接连本机，不走系统代理
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path, data=None, timeout=5):
    """向 Ollama 发请求，返回它的回答。"""
    content = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(config.OLLAMA_URL + path, content, {"Content-Type": "application/json"})
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def prepare():
    """提前把模型装进显卡，这样拍完照不用等。返回电脑上有没有这个模型。"""
    try:
        names = [m["name"] for m in call("/api/tags")["models"]]
    except (OSError, ValueError, KeyError):
        return False
    if config.VISION_MODEL not in names:
        return False
    threading.Thread(target=load_model, daemon=True).start()
    return True


def load_model():
    try:
        call("/api/generate", {"model": config.VISION_MODEL, "keep_alive": config.VISION_KEEP,
                               "options": {"num_ctx": 8192}}, config.VISION_LOAD_TIMEOUT)
    except (OSError, ValueError):
        pass                        # 装不进去也没关系，还有文字识别


def look(image_bytes):
    """看一张照片，返回模型照抄的内容 {"product", "header", "sodium"}。用不了时返回 None。"""
    question = {"role": "user", "content": PROMPT, "images": [base64.b64encode(image_bytes).decode()]}
    try:
        answer = call("/api/chat", {
            "model": config.VISION_MODEL,
            "messages": [question],
            "format": ANSWER,                                       # 规定回答的格式
            "stream": False,
            "think": False,
            "keep_alive": config.VISION_KEEP,
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 400},
        }, config.VISION_TIMEOUT)
        return json.loads(answer["message"]["content"])
    except (OSError, ValueError, KeyError):
        return None
