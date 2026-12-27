"""只用假的识别函数，检查上传、查询和取消时不同照片不会串到一起。"""
import io
import threading
import unittest
from unittest.mock import patch

import app


class TestLabelJobs(unittest.TestCase):
    def setUp(self):
        self.web = app.app.test_client()
        self.release = threading.Event()
        self.vision = patch.object(app.vision_reader, "look", return_value=None)
        self.look = self.vision.start()
        self.addCleanup(self.vision.stop)
        self.addCleanup(self.release.set)
        self.addCleanup(app.label_jobs.clear)

    def submit(self, photo, wait_vision=True):
        response = self.web.post("/api/label", data={"photo": (io.BytesIO(photo), "pic.jpg"), "async": "1"})
        self.assertEqual(response.status_code, 202)
        job = response.json["job"]
        if wait_vision:
            app.label_jobs[job][2].result(timeout=2)
        return "/api/label/" + job, app.label_jobs[job][1]

    def read(self, photo):
        if photo == b"slow":
            self.release.wait(5)
        return {**app.label_reader.parse([]), "sodium_mg": 642 if photo == b"slow" else 707,
                "basis": "serving_ml", "amount": 10, "warning": ""}

    def test_latest_can_finish_first(self):
        with patch.object(app.label_reader, "read_text", self.read):
            old, first = self.submit(b"slow")
            self.assertEqual(self.web.get(old).status_code, 202)
            self.assertEqual(self.web.get("/api/phone/status").status_code, 200)
            new, second = self.submit(b"fast")
            second.result(timeout=2)
            self.assertEqual(self.web.get(new).json["sodium_mg"], 707)
            self.assertEqual(self.web.get(new).status_code, 410)
            self.assertEqual(self.web.delete(old).status_code, 204)
            self.release.set()
            first.result(timeout=2)
            self.assertEqual(self.web.get(old).status_code, 410)
            self.assertFalse(app.label_jobs)

    def test_skip_cancelled_photo_in_queue(self):
        with patch.object(app.label_reader, "read_text", self.read):
            tasks = [self.submit(b"slow") for _ in range(2)]
            waiting, future = self.submit(b"skip")
            self.assertEqual(self.web.delete(waiting).status_code, 204)
            self.assertTrue(future.cancelled())
            self.release.set()
            for url, task in tasks:
                task.result(timeout=2)
                self.assertEqual(self.web.get(url).json["sodium_mg"], 642)

    def slow_model(self, photo):
        self.release.wait(5)
        return {"product": "生抽", "header": ["项目", "每份(10ml)"], "sodium": ["钠", "707mg"]}

    def test_text_first_then_agreement(self):
        self.look.side_effect = self.slow_model
        with patch.object(app.label_reader, "read_text", self.read):
            url, text = self.submit(b"fast", wait_vision=False)
            text.result(timeout=2)
            first = self.web.get(url)
            self.assertEqual(first.status_code, 202)
            self.assertEqual(first.json["partial"]["sodium_mg"], 707)
            self.assertFalse(first.json["partial"]["agreed"])
            self.release.set()
            app.label_jobs[url.split("/")[-1]][2].result(timeout=2)
            self.assertTrue(self.web.get(url).json["agreed"])
            self.assertFalse(app.label_jobs)

    def test_vision_first_then_cancel(self):
        self.look.return_value = {"product": "", "header": ["项目", "每份(10ml)"], "sodium": ["钠", "707mg"]}
        with patch.object(app.label_reader, "read_text", self.read):
            url, text = self.submit(b"slow")
            first = self.web.get(url)
            self.assertEqual(first.status_code, 202)
            self.assertEqual(first.json["partial"]["sodium_mg"], 707)
            self.assertFalse(first.json["partial"]["agreed"])
            self.assertIn("视觉模型", first.json["partial"]["warning"])
            self.assertEqual(self.web.delete(url).status_code, 204)
            self.release.set()
            text.result(timeout=2)
            self.assertEqual(self.web.get(url).status_code, 410)

    def test_model_does_not_block_new_text(self):
        self.look.side_effect = self.slow_model
        with patch.object(app.label_reader, "read_text", self.read):
            tasks = [self.submit(b"fast", wait_vision=False) for _ in range(3)]
            for url, text in tasks:
                text.result(timeout=2)
                self.assertEqual(self.web.get(url).json["partial"]["sodium_mg"], 707)
                self.assertEqual(self.web.delete(url).status_code, 204)
            self.release.set()

    def test_old_page(self):
        with patch.object(app.label_reader, "read_label", self.read):
            result = self.web.post("/api/label", data={"photo": (io.BytesIO(b"fast"), "pic.jpg")})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json["sodium_mg"], 707)
