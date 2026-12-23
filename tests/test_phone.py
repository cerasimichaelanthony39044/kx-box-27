# 测试用手机拍标签。不真的开网络端口，免得 Windows 弹出防火墙的提示
import unittest
from unittest.mock import MagicMock, patch

import app
import phone

# 中文 Windows 上 ipconfig 的样子：开着代理软件，还装了 WSL
IPCONFIG_CN = """
Windows IP 配置


未知适配器 proxy_tun:

   IPv4 地址 . . . . . . . . . . . . : 172.18.0.1
   默认网关. . . . . . . . . . . . . : 172.18.0.2

以太网适配器 vEthernet (WSL):

   IPv4 地址 . . . . . . . . . . . . : 172.29.240.1

无线局域网适配器 本地连接* 9:

   媒体状态  . . . . . . . . . . . . : 媒体已断开连接

无线局域网适配器 WLAN:

   IPv6 地址 . . . . . . . . . . . . : 2001:db8::5
   IPv4 地址 . . . . . . . . . . . . : 192.168.1.12
   默认网关. . . . . . . . . . . . . : fe80::1%5
                                       192.168.1.1
"""

# 英文 Windows：同时连着有线网和手机热点
IPCONFIG_EN = """
Windows IP Configuration

Ethernet adapter Ethernet:

   IPv4 Address. . . . . . . . . . . : 192.168.0.20(Preferred)

Wireless LAN adapter Wi-Fi:

   IPv4 Address. . . . . . . . . . . : 10.122.5.7(Preferred)
"""


def ipconfig(text):
    """假装运行了 ipconfig，输出是 text。"""
    return patch.object(phone.subprocess, "run", return_value=MagicMock(stdout=text.encode("oem")))


def no_other_addresses():
    """不让测试读到这台电脑真实的地址。"""
    return patch.object(phone.socket, "getaddrinfo", return_value=[])


class TestAddresses(unittest.TestCase):
    def test_chinese_windows(self):
        # 上网走的是代理的虚拟网卡 172.18.0.1，手机连不上；无线网卡的 192.168.1.12 要排最前面
        with ipconfig(IPCONFIG_CN), no_other_addresses(), patch.object(phone, "default_address", return_value="172.18.0.1"):
            self.assertEqual(phone.adapter_names()["192.168.1.12"], "无线局域网适配器 WLAN")
            self.assertEqual(phone.addresses(),
                             [("192.168.1.12", "WLAN"), ("172.18.0.1", "proxy_tun"), ("172.29.240.1", "vEthernet (WSL)")])
            self.assertEqual(phone.address(), "192.168.1.12")

    def test_english_windows(self):
        # 无线网卡排在有线网前面，地址后面的“(Preferred)”不算
        with ipconfig(IPCONFIG_EN), no_other_addresses(), patch.object(phone, "default_address", return_value="192.168.0.20"):
            self.assertEqual(phone.addresses(), [("10.122.5.7", "Wi-Fi"), ("192.168.0.20", "Ethernet")])

    def test_without_ipconfig(self):
        # 查不到网卡名字，就按地址猜：192.168、苹果热点 172.20.10 排前面
        found = [(2, 1, 0, "", (ip, 0)) for ip in ["172.17.0.1", "10.0.0.8", "172.20.10.3", "127.0.0.1"]]
        with patch.object(phone.subprocess, "run", side_effect=OSError), \
                patch.object(phone.socket, "getaddrinfo", return_value=found), \
                patch.object(phone, "default_address", return_value=None):
            self.assertEqual([ip for ip, _ in phone.addresses()], ["172.20.10.3", "10.0.0.8", "172.17.0.1"])
        with patch.object(phone.subprocess, "run", side_effect=OSError), \
                patch.object(phone.socket, "getaddrinfo", side_effect=OSError), \
                patch.object(phone, "default_address", return_value=None):
            self.assertEqual(phone.addresses(), [])


class TestPhonePage(unittest.TestCase):
    def setUp(self):
        self.web = phone.phone.test_client()
        phone.latest.update(opened=0, number=0, photo=None)

    def test_code(self):
        # 随机码不对，就当没有这个页面
        self.assertEqual(self.web.get("/phone/abc").status_code, 404)
        self.assertEqual(self.web.post("/phone/abc/photo", data=b"x").status_code, 404)
        self.assertEqual(phone.status()["opened"], 0)
        page = self.web.get(f"/phone/{phone.CODE}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("拍标签", page.get_data(as_text=True))
        self.assertEqual(phone.status()["opened"], 1)      # 电脑上会显示“手机已打开拍照页”
        # 手机只能打开拍照页，别的页面都没有
        self.assertEqual(self.web.get("/").status_code, 404)
        self.assertEqual(self.web.get("/static/style.css").status_code, 404)

    def test_photo(self):
        self.assertFalse(self.web.post(f"/phone/{phone.CODE}/photo").json["ok"])
        self.assertTrue(self.web.post(f"/phone/{phone.CODE}/photo", data=b"first").json["ok"])
        self.assertTrue(self.web.post(f"/phone/{phone.CODE}/photo", data=b"second").json["ok"])
        self.assertEqual(phone.status()["number"], 2)
        self.assertEqual(phone.photo(2), b"second")
        self.assertIsNone(phone.photo(1))                  # 只留最新的一张


class TestComputer(unittest.TestCase):
    def setUp(self):
        self.web = app.app.test_client()
        phone.latest.update(opened=0, number=0, photo=None)

    def test_no_network(self):
        with patch.object(phone, "addresses", return_value=[]):
            result = self.web.post("/api/phone/start", json={}).json
        self.assertFalse(result["ok"])
        self.assertIn("热点", result["problems"][0])

    def test_start_and_stop(self):
        found = [("192.168.43.5", "WLAN"), ("172.18.0.1", "proxy_tun")]
        with patch.object(phone, "addresses", return_value=found), \
                patch.object(phone, "make_server") as make, patch.object(phone, "server", None):
            # 别的电脑不能开，也不能关
            self.assertFalse(self.web.post("/api/phone/start", json={},
                                           environ_base={"REMOTE_ADDR": "192.168.43.9"}).json["ok"])
            make.assert_not_called()
            result = self.web.post("/api/phone/start", json={}).json
            self.web.post("/api/phone/start", json={})        # 再点一次，不会再开一个
            make.assert_called_once()
            self.assertEqual(make.call_args.args[:2], ("0.0.0.0", 5001))
            self.assertTrue(self.web.get("/api/phone/status").json["running"])

            self.assertFalse(self.web.post("/api/phone/stop", json={},
                                           environ_base={"REMOTE_ADDR": "192.168.43.9"}).json["ok"])
            self.assertTrue(self.web.post("/api/phone/stop", json={}).json["ok"])
            make.return_value.shutdown.assert_called_once()
            self.assertFalse(self.web.get("/api/phone/status").json["running"])
        self.assertTrue(result["ok"])
        self.assertEqual([(c["url"], c["name"]) for c in result["choices"]],
                         [(f"http://192.168.43.5:5001/phone/{phone.CODE}", "WLAN"),
                          (f"http://172.18.0.1:5001/phone/{phone.CODE}", "proxy_tun")])
        self.assertIn("<svg", result["choices"][0]["qr"])

    def test_get_photo(self):
        self.assertEqual(self.web.get("/api/phone/status").json["number"], 0)
        phone.phone.test_client().post(f"/phone/{phone.CODE}/photo", data=b"jpeg")
        self.assertEqual(self.web.get("/api/phone/status").json["number"], 1)
        self.assertEqual(self.web.get("/api/phone/photo/1").data, b"jpeg")
        self.assertEqual(self.web.get("/api/phone/photo/7").status_code, 404)


if __name__ == "__main__":
    unittest.main()
