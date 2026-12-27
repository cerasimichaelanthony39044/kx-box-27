# 程序入口：启动网页，并在后台不停地读秤
# 运行方法：python app.py                  （模拟秤）
#           python app.py --mode serial    （真实的秤，通过 ESP32）
import argparse
import logging
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, jsonify, redirect, render_template, request

import compare
import config
import label_reader
import phone
import seasonings
import settings
import storage
import update
import vision_reader
from dishbook import DishBook
from monitor import Monitor
from recorder import Recorder
from selftest import SelfTest
from serial_reader import SerialReader
from simulator import Simulator
from sodium import summarize

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024     # 上传的照片最大 20 MB
recorder = None     # 下面 main() 里创建
book = None         # 菜品记录和标准菜谱
source = None       # 读数从哪里来：模拟秤或 ESP32
simulator = None    # 只有模拟模式才有
MODE = "sim"        # 现在用的是哪种秤，main() 里按启动参数改
monitor = Monitor()         # 硬件监测页面用
selftest = SelfTest()       # 整机测试页面用
STARTED = time.time()       # 什么时候启动的。更新页面用它判断有没有重启好


def read_scales():
    """在后台线程里运行：读到一行就交给 recorder。"""
    for line in source.lines():
        recorder.add_line(line)
        monitor.add(line, recorder.weights())


def answer(problems):
    """统一的返回格式：problems 是要提示的问题，空列表表示成功。"""
    return jsonify({"ok": not problems, "problems": problems})


def body():
    """网页发来的数据。"""
    return request.get_json(silent=True) or {}


# ---------- 页面 ----------

def page(name):
    return render_template(name + ".html", page=name, simulating=simulator is not None)


@app.get("/")
def index():
    return page("index")


@app.get("/chef")
def chef_page():
    return page("chef")


@app.get("/records")
def records_page():
    return page("records")


@app.get("/recipes")
def recipes_page():
    return page("recipes")


@app.get("/stats")
def stats_page():
    return page("stats")


@app.get("/pots")
def pots_page():
    return page("pots")


@app.get("/seasonings")
def seasonings_page():
    return page("seasonings")


@app.get("/calibrate")
def calibrate_page():
    return page("calibrate")


@app.get("/settings")
def settings_page():
    return page("settings")


@app.get("/update")
def update_page():
    return redirect("/settings")        # 以前的“更新”页面，现在在“设置”里


# 三个工位：台上讲解时，台下各自操作的页面
@app.get("/stations")
def stations_page():
    return page("stations")


@app.get("/hardware")
def hardware_page():
    return page("hardware")


@app.get("/database")
def database_page():
    return page("database")


@app.get("/selftest")
def selftest_page():
    return page("selftest")


# ---------- 主页面用的接口 ----------

@app.get("/api/state")
def api_state():
    state = recorder.state()
    state["device"] = source.status()
    return jsonify(state)


@app.post("/api/name")
def api_name():
    return answer(recorder.set_name(str(body().get("name", ""))))


@app.post("/api/start")
def api_start():
    device = source.status()
    if not device["ok"]:
        return answer([device["text"]])
    return answer(recorder.start())


@app.post("/api/finish")
def api_finish():
    return answer(recorder.finish())


@app.post("/api/reset")
def api_reset():
    return answer(recorder.reset())


@app.post("/api/refill")
def api_refill():
    return answer(recorder.refill(body().get("channel")))


# ---------- 厨师屏用的接口 ----------

@app.get("/api/menu")
def api_menu():
    return jsonify(book.menu())


@app.post("/api/chef/choose")
def api_choose():
    device = source.status()
    if not device["ok"]:
        return answer([device["text"]])
    return answer(recorder.choose(str(body().get("name", ""))))


@app.post("/api/chef/done")
def api_done():
    return answer(recorder.done())


@app.post("/api/chef/cancel")
def api_cancel():
    return answer(recorder.cancel_waiting())


@app.post("/api/chef/still")
def api_still():
    return answer(recorder.still_cooking())


# ---------- 菜品记录、标准菜谱、统计用的接口 ----------

@app.get("/api/records")
def api_records():
    return jsonify(book.list_records())


@app.post("/api/records/rename")
def api_rename_record():
    return answer(book.rename_record(body().get("id"), str(body().get("name", "")).strip()[:30]))


@app.post("/api/records/delete")
def api_delete_record():
    return answer(book.delete_record(body().get("id")))


@app.post("/api/records/examples")
def api_examples():
    if simulator is None:
        return answer(["只有模拟模式才能生成示例"])
    if body().get("delete"):
        return answer(book.delete_examples())
    return answer(book.add_examples(recorder.seasonings))


@app.get("/api/recipes")
def api_recipes():
    return jsonify({"recipes": book.recipes, "records": book.list_records(), "seasonings": recorder.seasonings})


@app.post("/api/recipes/save")
def api_save_recipe():
    if body().get("record_id"):
        return answer(book.save_recipe_from_record(body()["record_id"]))
    amounts = body().get("amounts")
    if not isinstance(amounts, dict):
        return answer(["没有收到用量"])
    return answer(book.save_recipe(str(body().get("name", "")), amounts, str(body().get("old_name", ""))))


@app.post("/api/recipes/sodium")
def api_recipe_sodium():
    """编辑标准菜谱时，按现在登记的调料算出钠。"""
    used = [seasonings.to_number(body().get(s["name"])) or 0 for s in recorder.seasonings]
    return jsonify(summarize(used, recorder.seasonings))


@app.post("/api/recipes/delete")
def api_delete_recipe():
    return answer(book.delete_recipe(body().get("name")))


@app.get("/api/stats")
def api_stats():
    days = request.args.get("days", 0, type=int)
    return jsonify(book.stats(min(max(days, 0), 3650)))


@app.get("/api/summary")
def api_summary():
    """做过的菜：每一锅的用量。days 是看最近几天，0 表示全部。"""
    days = min(max(request.args.get("days", 1, type=int), 0), 3650)
    return jsonify(compare.summary(book.recent_records(days)[::-1], [s["name"] for s in recorder.seasonings]))


@app.get("/api/compare")
def api_compare():
    """对比选中的几锅。ids 是用逗号隔开的编号。"""
    ids = list(dict.fromkeys(request.args.get("ids", "").split(",")))
    if not 2 <= len(ids) <= compare.MAX_POTS:
        return jsonify({"problem": f"请选 2 到 {compare.MAX_POTS} 锅"})
    records = [book.find_record(i) for i in ids]
    if None in records:             # 别的网页刚删掉了其中一锅，剩下的不能当成全部来比
        return jsonify({"problem": "有一锅的记录已经删掉了，请重新选"})
    return jsonify(compare.compare(records))


# ---------- 调料登记用的接口 ----------

@app.get("/api/seasonings")
def api_seasonings():
    return jsonify(recorder.seasonings)


@app.post("/api/seasonings/save")
def api_save_seasoning():
    return answer(recorder.save_seasoning(body().get("channel"), body()))


@app.post("/api/label/prepare")
def api_label_prepare():
    """打开调料登记页面时先准备好文字识别和视觉模型，拍完就不用等那么久。"""
    return jsonify({"ocr": label_reader.start_worker(), "vision": vision_reader.prepare()})


# 两种识别分开排队。上一张照片的模型还在跑时，新照片也能先做文字识别。
label_pool = ThreadPoolExecutor(max_workers=2)
vision_pool = ThreadPoolExecutor(max_workers=1)
label_lock = threading.Lock()
label_jobs = {}     # 只放在内存里，按随机编号领取一次，关掉网页时未领取的结果也有上限


def cancel_label(job):
    """在 label_lock 内调用。还没开始的直接跳过，正在运行的结果不再接收。"""
    _, text, vision = label_jobs.pop(job)
    text.cancel()
    vision.cancel()


@app.post("/api/label")
def api_label():
    """识别标签照片。只返回结果给人确认，不保存照片，也不直接修改调料。"""
    photo = request.files.get("photo")
    if photo is None:
        return jsonify({"sodium_mg": None, "warning": "没有收到照片"})
    content = photo.read()
    if request.form.get("async") != "1":        # 兼容还没刷新的旧网页
        return jsonify(label_reader.read_label(content))
    job = secrets.token_urlsafe(16)
    with label_lock:
        # 网页被关掉时不会再取结果，清掉过期任务，避免堆积。
        now = time.monotonic()
        for key, (created, _, _) in list(label_jobs.items()):
            if now - created > 180:
                cancel_label(key)
        if len(label_jobs) >= 8:
            cancel_label(next(iter(label_jobs)))
        text = label_pool.submit(label_reader.read_text, content)
        vision = vision_pool.submit(vision_reader.look, content)
        label_jobs[job] = (now, text, vision)
    return jsonify(job=job), 202


@app.route("/api/label/<job>", methods=["GET", "DELETE"])
def api_label_result(job):
    """取消时丢弃结果，尚未开始识别的照片直接从等待队列跳过。"""
    with label_lock:
        task = label_jobs.get(job)
        if task is None:
            return jsonify(label_reader.failed("识别已结束，请重新选照片")), 410
        _, text, vision = task
        if request.method == "DELETE":
            cancel_label(job)
            return "", 204
        text_ready, vision_ready = text.done(), vision.done()
        if not text_ready and not vision_ready:
            return jsonify(job=job), 202
        finished = text_ready and vision_ready
        if finished:
            del label_jobs[job]

    # 先把已读到的结果交给网页暂存。另一种也完成后，按原来的规则核对。
    words = label_reader.failed("还没有读到钠含量，请重拍或手动输入")
    if text_ready:
        try:
            words = text.result()
        except Exception:
            app.logger.exception("标签文字识别失败")
    try:
        result = label_reader.combine(words, vision.result() if vision_ready else None)
    except Exception:
        app.logger.exception("标签视觉识别失败")
        result = label_reader.combine(words, None)
    if finished:
        return jsonify(result)
    if result["sodium_mg"] is not None:
        if not text_ready:
            result["warning"] = "只收到了视觉模型的结果，请对照标签核对数字和单位"
        return jsonify(job=job, partial=result), 202
    return jsonify(job=job), 202


# ---------- 用手机拍标签，见 phone.py ----------

@app.post("/api/phone/start")
def api_phone_start():
    """在调料登记页面点了“用手机拍”：开始等手机连上来，返回给手机扫的二维码。"""
    urls, problem = [], None
    problems = local_only()
    if not problems:
        urls, problem = phone.start()
    if problems or problem:
        return answer(problems or [problem])
    # 电脑可能有好几个地址（Wi-Fi、虚拟网卡……），每个都画好二维码，手机打不开时在网页上换一个
    choices = [{"url": url, "name": name, "qr": phone.qr_code(url)} for url, name in urls]
    return jsonify({"ok": True, "problems": [], "choices": choices, **phone.status()})


@app.post("/api/phone/stop")
def api_phone_stop():
    """点了“停止接收”：关掉拍照页，手机再拍也传不过来。"""
    problems = local_only()
    if not problems:
        phone.stop()
    return answer(problems)


@app.get("/api/phone/status")
def api_phone_status():
    """手机打开拍照页没有、传来几张照片了。调料登记页面每秒问一次，照片多了就去拿新的那张。"""
    return jsonify(phone.status())


@app.get("/api/phone/photo/<int:number>")
def api_phone_photo(number):
    content = phone.photo(number)
    if content is None:
        return "", 404
    return content, 200, {"Content-Type": "image/jpeg", "Cache-Control": "no-store"}


# ---------- 校准用的接口 ----------

@app.get("/api/calibration")
def api_calibration():
    return jsonify({"device": source.status(), "scales": recorder.calibration_state()})


@app.post("/api/calibrate/<step>")
def api_calibrate(step):
    if step not in ("empty", "weight", "zero"):
        return answer(["没有这个步骤"])
    return answer(recorder.calibrate(body().get("channel"), step, body().get("grams")))


# ---------- 三个工位用的接口 ----------

@app.get("/api/hardware")
def api_hardware():
    state = monitor.state(request.args.get("after", 0, type=int))
    state["device"] = source.status()
    state["names"] = [c.name for c in recorder.channels]
    return jsonify(state)


@app.get("/api/database")
def api_database():
    return jsonify(book.database.overview())


@app.post("/api/database/query")
def api_query():
    return jsonify(book.database.query(str(body().get("sql", ""))))


@app.get("/api/selftest")
def api_selftest():
    return jsonify(selftest.state())


@app.post("/api/selftest/start")
def api_selftest_start():
    # 测试用的是模拟秤，所以用模拟秤的校准值
    calibrations = storage.load_json("calibration_sim.json")
    return answer(selftest.start(recorder.seasonings, calibrations))


# ---------- 模拟控制台用的接口 ----------

@app.post("/api/sim/<action>")
def api_sim(action):
    if simulator is None:
        return answer(["现在不是模拟模式"])
    channel = body().get("channel", 0)
    grams = body().get("grams", 0)
    if channel not in (0, 1, 2, 3) or not isinstance(grams, (int, float)):
        return answer(["通道或克数不对"])
    return answer(simulator.do(action, channel, grams))


# ---------- 更新用的接口 ----------

@app.get("/api/update")
def api_update():
    return jsonify({**update.state(), "started": STARTED})


@app.post("/api/update/check")
def api_update_check():
    return answer(update.check())


def local_only():
    """更新、换秤、装东西，只能在运行程序的这台电脑上点。返回要提示的问题。"""
    if request.remote_addr != "127.0.0.1" or not request.is_json:
        return ["只能在运行程序的这台电脑上改"]
    return []


def change_version(action):
    """更新或者退回。成功后过半秒退出，由 start.py 重新启动。"""
    if local_only():
        return answer(local_only())
    if recorder.phase == "cooking":
        return answer(["正在做菜，请做完这一道再更新"])
    problems = action()
    if not problems:
        threading.Timer(0.5, os._exit, args=(update.RESTART,)).start()
    return answer(problems)


@app.post("/api/update/install")
def api_update_install():
    return change_version(update.install)


@app.post("/api/update/undo")
def api_update_undo():
    return change_version(update.undo)


# ---------- 设置用的接口 ----------

@app.get("/api/settings")
def api_settings():
    return jsonify({"mode": MODE, "modes": settings.MODES, "ocr": settings.ocr_ready(),
                    "vision": settings.vision_state(), "jobs": settings.jobs})


@app.post("/api/settings/mode")
def api_settings_mode():
    """换秤。记住选的，过半秒退出，由 start.py 用新的秤重新启动。"""
    problems = local_only()
    if not problems and recorder.phase == "cooking":
        problems = ["正在做菜，请做完这一道再换"]
    problems = problems or settings.save_mode(body().get("mode"))
    if not problems:
        threading.Timer(0.5, os._exit, args=(settings.SWITCH,)).start()
    return answer(problems)


@app.post("/api/settings/ocr")
def api_settings_ocr():
    return answer(local_only() or settings.start("ocr", settings.install_ocr))


@app.post("/api/settings/model")
def api_settings_model():
    return answer(local_only() or settings.start("model", settings.pull_model))


# ---------- 启动 ----------

def already_running():
    """端口有人在用，说明程序已经开着了。"""
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", config.WEB_PORT)) == 0


def lan_address():
    """这台电脑在局域网里的地址，别的电脑用它打开网页。"""
    return phone.address() or "127.0.0.1"


def main():
    global recorder, book, source, simulator, MODE

    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["sim", "serial"], default="sim",
                        help="sim 用模拟秤，serial 用真实的秤")
    parser.add_argument("--port", help="ESP32 的串口名，例如 COM14。不写就自动查找")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    parser.add_argument("--lan", action="store_true", help="让同一个热点里的其他电脑也能打开网页")
    parser.add_argument("--check", action="store_true", help="只试一遍能不能打开，不启动。更新后用")
    args = parser.parse_args()

    if not args.check and already_running():
        print(f"端口 {config.WEB_PORT} 已被占用，程序可能已经开着了。")
        print("请先关掉之前的黑色窗口，再重新启动。")
        return

    MODE = args.mode
    if args.mode == "sim":
        source = simulator = Simulator()
    else:
        source = SerialReader(args.port)
    # 模拟和真实的校准、记录分开存，互不影响
    # 模拟模式下校准只是练习，不存文件，重启就恢复
    book = DishBook(args.mode)
    calibration_file = f"calibration_{args.mode}.json"
    recorder = Recorder(
        seasonings.load(),
        storage.load_calibrations(calibration_file, len(config.SCALE_TYPES)),
        book,
        calibration_file if args.mode == "serial" else None,
    )
    if args.check:
        web = app.test_client()
        sys.exit(0 if all(web.get(url).status_code == 200 for url in ("/", "/chef", "/pots", "/stats", "/settings")) else 1)

    threading.Thread(target=read_scales, daemon=True).start()
    threading.Thread(target=update.check, daemon=True).start()      # 悄悄看一眼有没有新版，断网也没关系
    label_reader.start_worker()     # 先把文字识别开好，到拍标签时就不用等它启动

    url = f"http://127.0.0.1:{config.WEB_PORT}"
    print("程序已启动，网页地址：" + url)
    if args.lan:
        print(f"其他电脑连同一个热点，打开：http://{lan_address()}:{config.WEB_PORT}/stations")
    print("关掉这个窗口就会停止程序。")
    if not args.no_browser:
        threading.Timer(1, webbrowser.open, args=(url,)).start()

    # 网页每秒刷新好几次，不打印每次访问的记录
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    app.run(host="0.0.0.0" if args.lan else "127.0.0.1", port=config.WEB_PORT, threaded=True)


if __name__ == "__main__":
    main()
