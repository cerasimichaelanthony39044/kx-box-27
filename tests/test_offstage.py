# 台下工作台的测试：脚本能跑、空出的 main() 能原样补回、命令清单按键能敲出来、看不到不该看的文件
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "offstage"))
import workbench  # noqa: E402
import term  # noqa: E402

ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


class TestScripts(unittest.TestCase):
    def test_scripts_run(self):
        """三个人的脚本（完整版）都能跑完，不报错"""
        for role in workbench.ROLES:
            for script in sorted((workbench.HERE / role).glob("*.py")):
                with self.subTest(script=script.name):
                    r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", env=ENV, timeout=120)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertNotIn("Traceback", r.stderr)
                    self.assertTrue(r.stdout.strip())

    def test_split_main(self):
        """要打的文件：main() 里没有中文和空行，空出来以后补回去和完整版一模一样"""
        for role, (_, files) in workbench.ROLES.items():
            for name in files:
                with self.subTest(file=name):
                    full = (workbench.HERE / role / name).read_text(encoding="utf-8")
                    stub, holes = workbench.split_main(full)
                    lines = stub.split("\n")
                    i = lines.index(workbench.HEAD)
                    self.assertEqual(lines[i + 1].strip(), "")          # 只留了缩进
                    rebuilt = lines[:i + 1] + holes[0]["code"].split("\n") + lines[i + 2:]
                    self.assertEqual("\n".join(rebuilt), full)

    def test_prepare(self):
        """生成到 data/offstage 的文件：补全清单里的文件都在，读数也拷过去了"""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(workbench, "WORK", Path(tmp)):
            dst = workbench.prepare("hw", stub=True)
            cue = json.loads((dst / ".vscode" / "offstage.json").read_text(encoding="utf-8"))
            self.assertEqual([t["file"] for t in cue["targets"]], workbench.ROLES["hw"][1])
            self.assertTrue((dst / "esp32_sample.txt").exists())
            self.assertTrue((Path(tmp) / "ui.py").exists())


class TestTerminal(unittest.TestCase):
    def test_cue_commands_exist(self):
        """命令清单里的 python 脚本和要读的文件都真的有"""
        for role, prof in term.PROFILES.items():
            for cue in term.load_cues(workbench.HERE / prof["cues"]):
                argv = cue.split()
                if argv[:2] == ["python", "-m"]:
                    continue
                path = argv[1] if argv[0] == "python" else argv[-1]
                folder, _, rest = path.partition("/")
                found = (workbench.HERE / folder / rest).exists() if rest else (ROOT / path).exists()
                self.assertTrue(found, f"{role}: {cue}")

    def test_typing(self):
        """按任意键出字，没打完回车不算，打完回车执行；敲完一轮从头再来"""
        cues = ["ls", "head -n 1 config.py"]
        keys = list("x\rxxx\r") + ["\t", "\r"] + list("zz\r")
        done = []
        with mock.patch.object(term.msvcrt, "getwch", side_effect=keys), \
                mock.patch.object(term.msvcrt, "kbhit", return_value=False), \
                mock.patch.object(term, "execute", side_effect=lambda line, prof: done.append(line) or True), \
                mock.patch.object(term, "w"), mock.patch.object(term.random, "random", return_value=0.9):
            with self.assertRaises(StopIteration):
                term.loop(term.PROFILES["pm"], cues, [0])
        # 只出了“l”时回车不算；“ls”出完后多按的键不算；Tab 整条补全；敲完一轮又回到“ls”
        self.assertEqual(done, ["ls", "head -n 1 config.py", "ls"])

    def test_cannot_read_secrets(self):
        """命令行窗口看不到 .env 和 data 里的文件，也出不了程序文件夹"""
        for arg in [".env", "../../.env", "data/seasonings.json", "../../config.py", ".gitignore"]:
            with self.subTest(arg=arg):
                self.assertIsNone(term.read_lines(arg))
        self.assertIsNotNone(term.read_lines("config.py"))


if __name__ == "__main__":
    unittest.main()
