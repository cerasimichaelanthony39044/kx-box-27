# 用手机拍标签：手机扫电脑上的二维码，打开一个拍照页，拍好的照片自动传回电脑识别
# 在“调料登记”页面点了“用手机拍”才开始，点“停止接收”就关掉。
# 手机能打开的只有这个拍照页，别的页面还是只有这台电脑能打开
import re
import secrets
import socket
import subprocess
import threading

from flask import Flask, abort, render_template, request
from werkzeug.serving import make_server

import config

CODE = secrets.token_urlsafe(6)         # 链接里的随机码，每次启动程序都不一样，别人猜不到
phone = Flask(__name__, static_folder=None)     # 给手机用的小网页，只有下面两个地址
phone.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
lock = threading.Lock()
# 手机打开过几次拍照页、传来过几张照片，最新的一张照片。只放在内存里，不存文件
latest = {"opened": 0, "number": 0, "photo": None}
server = None                           # 正在等手机连上来的拍照页，没开时是 None

# 网卡名字里有这些字的，是无线网卡（Wi-Fi、手机热点）
WIRELESS = ("无线", "wireless", "wlan", "wi-fi", "wifi")
# 网卡名字里有这些字的，是虚拟网卡（WSL、虚拟机、代理软件等），手机连不上
VIRTUAL = ("vethernet", "wsl", "hyper-v", "vmware", "virtualbox", "docker",
           "tun", "tap", "vpn", "loopback", "zerotier", "tailscale", "wireguard")


# ---------- 找这台电脑在局域网里的地址 ----------

def default_address():
    """上网走的是哪个地址。开着代理软件时，这可能是代理的虚拟网卡，手机连不上。"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 80))        # 不会真的发数据，只是问系统会用哪个地址
            return s.getsockname()[0]
        except OSError:
            return None


def adapter_names():
    """用 Windows 自带的 ipconfig 查每个地址是哪块网卡的，例如 {"192.168.1.12": "无线局域网适配器 WLAN"}。

    中文和英文的 Windows 都能认。查不到就返回空的，只按地址来猜。
    """
    try:
        output = subprocess.run(["ipconfig"], capture_output=True, timeout=5).stdout.decode("oem", "replace")
    except (OSError, subprocess.SubprocessError, LookupError):
        return {}
    names, name = {}, None
    for line in output.splitlines():
        if line and not line[0].isspace() and line.endswith(":"):
            name = line[:-1]                    # 网卡那一行，例如“无线局域网适配器 WLAN:”
        elif name and "IPv4" in line:
            found = re.search(r"\d+\.\d+\.\d+\.\d+", line)
            if found:
                names[found.group()] = name
    return names


def kind(name):
    """0 是无线网卡，1 是看不出来的，2 是虚拟网卡。"""
    lower = name.lower()
    if any(word in lower for word in VIRTUAL):
        return 2
    if any(word in lower for word in WIRELESS):
        return 0
    return 1


def rank(ip):
    """看不出是哪块网卡时，按地址猜。数字越小，越可能是 Wi-Fi 或手机热点的地址。"""
    a, b, c, _ = (int(part) for part in ip.split("."))
    if (a, b) == (192, 168) or (a, b, c) == (172, 20, 10):     # 172.20.10 是苹果手机的热点
        return 0
    if a == 10:
        return 1
    if a == 172 and 16 <= b <= 31:                              # WSL、Docker 常用这一段
        return 2
    return 3


def short(name):
    """网卡名字去掉前面的类型，例如“无线局域网适配器 WLAN”变成“WLAN”。"""
    return re.split(r"适配器|adapter", name)[-1].strip() or name


def addresses():
    """这台电脑在局域网里的地址和网卡名，例如 [("192.168.1.12", "WLAN"), ...]。

    无线网卡排最前面，虚拟网卡排最后面。没连网络时是空列表。
    """
    names = adapter_names()
    found = set(names)
    try:
        found.update(info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    default = default_address()
    if default:
        found.add(default)
    found = [ip for ip in found if not ip.startswith(("127.", "169.254."))]
    found.sort(key=lambda ip: (kind(names.get(ip, "")), rank(ip), ip != default, ip))
    return [(ip, short(names.get(ip, ""))) for ip in found]


def address():
    """最可能用得上的那个地址，没连网络时返回 None。"""
    found = addresses()
    return found[0][0] if found else None


# ---------- 电脑这边用的 ----------

def start():
    """开始等手机连上来。返回 (手机可以打开的 [(地址, 网卡名), ...], 要提示的问题)。"""
    global server
    found = addresses()
    if not found:
        return [], "这台电脑没连网络。请先让电脑连上手机开的热点，再点一次"
    with lock:
        if server is None:
            try:
                server = make_server("0.0.0.0", config.PHONE_PORT, phone, threaded=True)
            except OSError:
                return [], f"端口 {config.PHONE_PORT} 被别的程序占用了，请在 config.py 里换一个 PHONE_PORT"
            threading.Thread(target=server.serve_forever, daemon=True).start()
    return [(f"http://{ip}:{config.PHONE_PORT}/phone/{CODE}", name) for ip, name in found], None


def stop():
    """不用手机拍了：关掉拍照页，手机就连不上这台电脑了。"""
    global server
    with lock:
        old, server = server, None
    if old is not None:
        old.shutdown()
        old.server_close()


def status():
    """拍照页开着没有，手机打开过几次，传来过几张照片。"""
    with lock:
        return {"running": server is not None, "opened": latest["opened"], "number": latest["number"]}


def photo(number):
    """第 number 张照片。已经被更新的照片换掉了，就返回 None。"""
    with lock:
        return latest["photo"] if number == latest["number"] else None


def qr_code(url):
    """把地址画成二维码（SVG）。没装二维码工具时返回空字符串，网页上只显示地址。"""
    try:
        import segno
    except ImportError:
        return ""
    return segno.make(url, error="m").svg_inline(scale=6, border=2)


# ---------- 手机打开的页面 ----------

def check(code):
    """随机码不对，就当没有这个页面。"""
    if not secrets.compare_digest(code, CODE):
        abort(404)


@phone.get("/phone/<code>")
def phone_page(code):
    check(code)
    with lock:
        latest["opened"] += 1                   # 电脑上会显示“手机已打开拍照页”
    return render_template("phone.html", code=code)


@phone.post("/phone/<code>/photo")
def receive(code):
    check(code)
    content = request.get_data()
    if not content:
        return {"ok": False, "text": "没有收到照片，请再拍一次"}
    with lock:
        latest["number"] += 1
        latest["photo"] = content
    return {"ok": True, "text": "电脑已经收到照片，识别结果看电脑屏幕"}
