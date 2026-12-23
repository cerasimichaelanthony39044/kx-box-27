# 测试“设置”：换秤、记住选的秤、看视觉模型的情况、在后台装东西。不联网，也不真的装东西
import io
import json
import tempfile
import threading
import unittest
from unittest.mock import patch

import app
import config
import settings
import start
import storage
import vision_reader


class TestMode(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.patch = patch.object(storage, "DATA_DIR", self.folder.name)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    def test_save(self):
        self.assertEqual(settings.saved_mode(), "sim")              # 没选过时用模拟秤
        self.assertEqual(settings.save_mode("serial"), [])
        self.assertEqual(settings.saved_mode(), "serial")
        self.assertNotEqual(settings.save_mode("abc"), [])
        self.assertEqual(settings.saved_mode(), "serial")           # 不对的不存

    def test_start_options(self):
        settings.save_mode("serial")
        self.assertEqual(start.with_mode([]), ["--mode", "serial"])
        self.assertEqual(start.with_mode(["--mode", "sim"]), ["--mode", "sim"])     # start_sim.bat 写了就用写的
        self.assertEqual(start.drop_mode(["--mode", "sim", "--no-browser"]), ["--no-browser"])
        self.assertEqual(start.drop_mode(["--no-browser"]), ["--no-browser"])


class TestVision(unittest.TestCase):
    def test_state(self):
        cases = [(None, False, "missing"), (None, True, "closed"), ([], True, "no_model"),
                 (["别的模型"], True, "no_model"), ([config.VISION_MODEL], True, "ready")]
        for names, installed, wanted in cases:
            with patch.object(vision_reader, "models", return_value=names), \
                    patch.object(settings, "ollama_installed", return_value=installed):
                self.assertEqual(settings.vision_state(), wanted)

    def pull(self, lines):
        """假装 Ollama 发来这些行，返回下载结果和报过的进度。"""
        reports = []
        body = io.BytesIO("".join(json.dumps(line) + "\n" for line in lines).encode())
        with patch.object(vision_reader.opener, "open", return_value=body):
            return vision_reader.pull(reports.append), reports

    def test_pull(self):
        ok, reports = self.pull([{"status": "pulling manifest"},
                                 {"status": "pulling a", "total": 3000000000, "completed": 1500000000},
                                 {"status": "success"}])
        self.assertTrue(ok)
        self.assertEqual(reports, ["正在下载 50%（这一部分共 3.0 GB）"])
        self.assertFalse(self.pull([{"error": "没有这个模型"}])[0])
        self.assertFalse(self.pull([{"status": "pulling manifest"}])[0])     # 没说完就断了
        with patch.object(vision_reader.opener, "open", side_effect=OSError):
            self.assertFalse(vision_reader.pull(print))


class TestJobs(unittest.TestCase):
    def setUp(self):
        self.patch = patch.dict(settings.jobs, {"ocr": {"running": False, "text": "", "ok": None}})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def test_once(self):
        go = threading.Event()

        def work(report):
            report("装到一半")
            go.wait(5)
            return True

        self.assertEqual(settings.start("ocr", work), [])
        self.assertNotEqual(settings.start("ocr", work), [])         # 正在装，不重复开始
        go.set()
        for _ in range(50):
            if not settings.jobs["ocr"]["running"]:
                break
            threading.Event().wait(0.05)
        self.assertEqual(settings.jobs["ocr"], {"running": False, "text": "装到一半", "ok": True})

    def test_broken(self):
        """装的时候出了意外，也要停下来，不能一直显示“正在装”。"""
        def work(report):
            raise RuntimeError

        settings.jobs["ocr"]["running"] = True
        with self.assertRaises(RuntimeError):
            settings.run("ocr", work)
        self.assertFalse(settings.jobs["ocr"]["running"])
        self.assertFalse(settings.jobs["ocr"]["ok"])


class TestApi(unittest.TestCase):
    def setUp(self):
        self.web = app.app.test_client()

    def test_page(self):
        with patch.object(app, "simulator", None):
            self.assertEqual(self.web.get("/settings").status_code, 200)
        self.assertEqual(self.web.get("/update").headers["Location"], "/settings")       # 以前的地址也能打开

    def test_state(self):
        with patch.object(app, "MODE", "serial"), patch.object(settings, "vision_state", return_value="missing"):
            s = self.web.get("/api/settings").json
        self.assertEqual((s["mode"], s["vision"]), ("serial", "missing"))
        self.assertIn("ocr", s["jobs"])

    def test_switch(self):
        class Fake:
            phase = "cooking"

        with patch.object(app, "recorder", Fake), patch.object(settings, "save_mode", return_value=[]) as save, \
                patch.object(app.threading, "Timer") as timer:
            self.assertIn("正在做菜", self.web.post("/api/settings/mode", json={"mode": "serial"}).json["problems"][0])
            Fake.phase = "idle"
            # 别的电脑、别的网站都不能换
            self.assertFalse(self.web.post("/api/settings/mode", json={"mode": "serial"},
                                           environ_base={"REMOTE_ADDR": "192.168.1.5"}).json["ok"])
            self.assertFalse(self.web.post("/api/settings/mode", data="x").json["ok"])
            save.assert_not_called()
            self.assertTrue(self.web.post("/api/settings/mode", json={"mode": "serial"}).json["ok"])
            save.assert_called_once_with("serial")
            timer.assert_called_once()
            self.assertEqual(timer.call_args.kwargs["args"], (settings.SWITCH,))     # 告诉 start.py 是换秤

    def test_install_only_here(self):
        with patch.object(settings, "start", return_value=[]) as begin:
            for url in ("/api/settings/ocr", "/api/settings/model"):
                self.assertFalse(self.web.post(url, json={}, environ_base={"REMOTE_ADDR": "192.168.1.5"}).json["ok"])
            begin.assert_not_called()
            self.assertTrue(self.web.post("/api/settings/ocr", json={}).json["ok"])
            self.assertEqual(begin.call_args.args, ("ocr", settings.install_ocr))


if __name__ == "__main__":
    unittest.main()
