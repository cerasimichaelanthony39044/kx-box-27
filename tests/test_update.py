# 测试更新：下载、替换、退回。用临时文件夹和假的网络，不会动真正的程序
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import app
import storage
import update


def version_file(*versions):
    return json.dumps([{"version": v, "date": "2026-12-20", "news": ["改了 " + v]} for v in versions])


def package(files):
    """做一个和 GitHub 上下载的一样的压缩包，最外面多一层文件夹。"""
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as z:
        for name, text in files.items():
            z.writestr("repo-main/" + name, text)
    return memory.getvalue()


class TestUpdate(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.patches = [patch.object(update, "ROOT", self.root), patch.object(update, "latest", []),
                        patch.object(update, "BACKUP_DIR", os.path.join(self.root, "data", "更新前的文件"))]
        for p in self.patches:
            p.start()
        self.put("app.py", "旧程序")
        self.put("same.py", "没变")
        self.put("version.json", version_file("1.9"))
        self.put("data/records.db", "我的记录")
        self.new = package({"app.py": "新程序", "same.py": "没变", "static/new.js": "新文件",
                            "version.json": version_file("1.10", "1.9"), "data/records.db": "别人的记录"})

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.root)

    def put(self, name, text):
        update.write(os.path.join(self.root, *name.split("/")), text.encode())

    def text(self, name):
        content = update.read(os.path.join(self.root, *name.split("/")))
        return content.decode() if content is not None else None

    def install(self, content):
        with patch.object(update, "fetch", return_value=content):
            return update.install()

    def test_check(self):
        with patch.object(update, "fetch", return_value=version_file("1.10", "1.9", "1.8").encode()):
            self.assertEqual(update.check(), [])
        self.assertEqual([v["version"] for v in update.news()], ["1.10"])       # 1.10 比 1.9 新
        with patch.object(update, "fetch", side_effect=OSError):
            self.assertNotEqual(update.check(), [])
        for bad in (b"", b"<html>", b"[]", b"{}", b'[{"version": "abc"}]'):
            with patch.object(update, "fetch", return_value=bad):
                self.assertNotEqual(update.check(), [], bad)

    def test_install_and_undo(self):
        self.assertEqual(self.install(self.new), [])
        self.assertEqual(self.text("app.py"), "新程序")
        self.assertEqual(self.text("static/new.js"), "新文件")
        self.assertEqual(self.text("data/records.db"), "我的记录")               # 自己的数据没动
        self.assertEqual(update.undo(), [])
        self.assertEqual(self.text("app.py"), "旧程序")
        self.assertEqual(update.history()[0]["version"], "1.9")
        self.assertEqual(self.text("data/records.db"), "我的记录")
        self.assertNotEqual(update.undo(), [])                                  # 没有更早的了

    def test_bad_package(self):
        half = self.new[:len(self.new) // 2]                                    # 只下载了一半
        for bad in (b"", b"<html>", half, package({"other.py": "别的程序"})):
            self.assertNotEqual(self.install(bad), [])
        with patch.object(update, "fetch", side_effect=OSError):
            self.assertNotEqual(update.install(), [])
        self.assertEqual(self.text("app.py"), "旧程序")
        self.assertEqual(update.backups(), [])

    def test_cannot_write(self):
        real = update.write

        def write(path, content):
            if path.endswith("version.json") and "更新前的文件" not in path:
                raise PermissionError
            real(path, content)

        with patch.object(update, "write", write):
            self.assertIn("写不进去", self.install(self.new)[0])
        self.assertEqual(self.text("app.py"), "旧程序")                          # 换了一半的也退回来

    def test_stay_inside(self):
        files = update.unpack(package({"app.py": "", "version.json": "", "../evil.py": "坏", "a/../../evil.py": "坏"}))
        self.assertEqual(set(files), {"app.py", "version.json"})

    def test_developer_computer(self):
        os.mkdir(os.path.join(self.root, ".git"))
        self.assertNotEqual(self.install(self.new), [])
        self.assertEqual(self.text("app.py"), "旧程序")

    def test_second_address(self):
        """第一个地址连不上，换第二个。"""
        used = []

        def urlopen(request, timeout):
            used.append(request.full_url)
            if len(used) == 1:
                raise OSError
            return io.BytesIO(b"ok")

        with patch("urllib.request.urlopen", urlopen):
            self.assertEqual(update.fetch(["http://a", "http://b"], 1), b"ok")

    def test_not_while_cooking(self):
        web = app.app.test_client()

        class Fake:
            phase = "cooking"

        with patch.object(app, "recorder", Fake), patch.object(update, "install") as install, patch("os._exit"):
            self.assertIn("正在做菜", web.post("/api/update/install", json={}).json["problems"][0])
            Fake.phase = "idle"
            # 别的电脑、别的网站都不能让它更新
            self.assertFalse(web.post("/api/update/install", json={}, environ_base={"REMOTE_ADDR": "192.168.1.5"}).json["ok"])
            self.assertFalse(web.post("/api/update/install", data="x").json["ok"])
            install.assert_not_called()


class TestOpen(unittest.TestCase):
    def test_both_modes(self):
        """刚下载好的程序，用模拟秤和真实的秤都能打开。"""
        for mode in ("sim", "serial"):
            with tempfile.TemporaryDirectory() as folder, patch.object(storage, "DATA_DIR", folder), \
                    patch.object(sys, "argv", ["app.py", "--mode", mode, "--check"]):
                shutil.copytree(storage.DEFAULT_DIR, folder, dirs_exist_ok=True)
                with self.assertRaises(SystemExit) as result:
                    app.main()
                self.assertEqual(result.exception.code, 0, mode)


if __name__ == "__main__":
    unittest.main()
