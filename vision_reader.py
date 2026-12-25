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


def models():
    """Ollama 里已经下载的模型名字。Ollama 没装或者没打开时返回 None。"""
    try:
        return [m["name"] for m in call("/api/tags")["models"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


usable = None   # 这台电脑能不能用视觉模型。None 是还不知道，打开“调料登记”页面时 prepare() 会查一次


def prepare():
    """提前把模型装进显卡，这样拍完照不用等。返回电脑上有没有这个模型。"""
    global usable
    usable = config.VISION_MODEL in (models() or [])
    if usable:
        threading.Thread(target=load_model, daemon=True).start()
    return usable


def pull(report):
    """下载模型（约 3.3 GB），边下边用 report("……") 报进度。返回下载成功没有。"""
    content = json.dumps({"model": config.VISION_MODEL}).encode()
    request = urllib.request.Request(config.OLLAMA_URL + "/api/pull", content, {"Content-Type": "application/json"})
    try:
        # Ollama 每下一点就发来一行，例如 {"status": "pulling ...", "total": 3300000000, "completed": 1200000000}
        with opener.open(request, timeout=60) as response:
            for line in response:
                step = json.loads(line)
                if "error" in step:
                    return False
                if step.get("status") == "success":
                    return True
                total, done = step.get("total"), step.get("completed")
                if total and done is not None:
                    report(f"正在下载 {done * 100 // total}%（这一部分共 {total / 1e9:.1f} GB）")
    except (OSError, ValueError, AttributeError):
        return False
    return False


def load_model():
    try:
        call("/api/generate", {"model": config.VISION_MODEL, "keep_alive": config.VISION_KEEP,
                               "options": {"num_ctx": 8192}}, config.VISION_LOAD_TIMEOUT)
    except (OSError, ValueError):
        pass                        # 装不进去也没关系，还有文字识别


def look(image_bytes):
    """看一张照片，返回模型照抄的内容 {"product", "header", "sodium"}。用不了时返回 None。"""
    if usable is False:
        return None     # 已经查过这台电脑用不了（没装 Ollama 时，每连一次都要白等 2 秒）
    question ={"role": "user", "content": PROMPT, "images": [base64.b64encode(image_bytes).decode()]}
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
