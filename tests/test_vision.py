# 视觉模型部分的测试：只测核对的规则，不用真的运行模型
import unittest
from unittest import mock

import config
import label_reader
import vision_reader


def seen(*columns, nrv="", product="特级生抽"):
    """假装是模型照抄的内容。columns 是每一列的（表头，钠）。"""
    if not columns:
        return {"product": product, "header": [], "sodium": []}
    return {"product": product, "header": ["项目", *(h for h, _ in columns), "NRV%"],
            "sodium": ["钠", *(s for _, s in columns), nrv]}


def text(sodium, basis="100ml", amount=100, percent=None, warning=""):
    return {"sodium_mg": sodium, "basis": basis, "amount": amount, "percent": percent, "line": "", "warning": warning}


class TestVision(unittest.TestCase):
    def test_parse_seen(self):
        r = label_reader.parse_seen(seen(("每份(15毫升)", "988毫克"), ("每100毫升", "6,587毫克"), nrv="329%"))
        self.assertEqual((r["sodium_mg"], r["basis"], r["percent"], r["warning"]), (6587, "100ml", 329, ""))
        self.assertIsNone(label_reader.parse_seen(seen())["sodium_mg"])

    def test_agreed(self):
        r = label_reader.combine(text(6587, percent=329), seen(("每100毫升", "6587毫克"), nrv="329%"))
        self.assertTrue(r["agreed"])
        self.assertEqual((r["sodium_mg"], r["warning"], r["product"]), (6587, "", "特级生抽"))

    def test_different(self):
        """读到的不一样：先填能和百分比对上的那个，并提醒人看清楚。"""
        r = label_reader.combine(text(658, percent=329), seen(("每100毫升", "6587毫克"), nrv="329%"))
        self.assertFalse(r["agreed"])
        self.assertEqual(r["sodium_mg"], 6587)
        self.assertIn("658 毫克", r["warning"])
        r = label_reader.combine(text(6587, percent=329), seen(("每100毫升", "6567毫克"), nrv="329%"))
        self.assertEqual(r["sodium_mg"], 6587)
        self.assertIn("6567 毫克", r["warning"])

    def test_only_one(self):
        r = label_reader.combine(label_reader.failed("没读到"), seen(("每100克", "4000毫克"), nrv="200%"))
        self.assertEqual((r["sodium_mg"], r["basis"], r["agreed"]), (4000, "100g", False))
        self.assertIn("只有视觉模型", r["warning"])
        r = label_reader.combine(text(4000), seen())
        self.assertEqual((r["sodium_mg"], r["agreed"]), (4000, False))

    def test_nothing(self):
        """两种方法都没读到，不能算“读到的一样”。"""
        r = label_reader.combine(label_reader.parse([]), seen(product=""))
        self.assertEqual((r["sodium_mg"], r["agreed"]), (None, False))
        self.assertNotEqual(r["warning"], "")

    def test_no_model(self):
        """Ollama 没打开时，只用文字识别的结果，不报错。"""
        with mock.patch.object(config, "OLLAMA_URL", "http://127.0.0.1:9"):
            self.assertIsNone(vision_reader.look(b"photo"))
            self.assertFalse(vision_reader.prepare())
        r = label_reader.combine(text(4000), None)
        self.assertEqual((r["sodium_mg"], r["warning"], r["agreed"]), (4000, "", False))



@unittest.skipUnless(label_reader.find_spec("rapidocr_onnxruntime"), "这台电脑没装文字识别")
class TestTurnedPhoto(unittest.TestCase):
    """手机横着拍、倒着拍，照片里的字是躺着的，也要能读出钠（label_sample.jpg 是自己画的假标签）"""

    def test_turned(self):
        import cv2
        image = cv2.imread("tests/label_sample.jpg")
        for turn in (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180):
            with self.subTest(turn=turn):
                photo = image if turn is None else cv2.rotate(image, turn)
                result = label_reader.read_photo(cv2.imencode(".jpg", photo)[1].tobytes())
                self.assertEqual((result["sodium_mg"], result["basis"]), (6000, "100ml"))


if __name__ == "__main__":
    unittest.main()
