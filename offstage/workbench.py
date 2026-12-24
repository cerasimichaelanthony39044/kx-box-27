# 台下工作台：别人在台上讲的时候，自己在台下的电脑上敲代码、跑命令
#   双击“台下工作台.bat”，选自己是谁（也可以写在后面：台下工作台.bat pm / hw / dev）
#   项目负责人      命令行窗口：按任意键出命令，回车真的运行
#   硬件、程序两位  VS Code 窗口：左边按任意键把 main() 打出来，右边的终端里运行
#                   这台电脑没装 VS Code 时，也用命令行窗口，脚本直接是写好的
# 每次打开都从头开始。每条命令做什么，见 offstage/台下工作台说明.txt
import hashlib
import os
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent         # offstage：完整的脚本、命令清单、插件源码
ROOT = HERE.parent                             # 程序文件夹
WORK = ROOT / "data" / "offstage"              # 每次打开时生成到这里，命令在这里执行
VSCODE = WORK / ".vscode-home"                 # 台下专用的 VS Code 设置和插件，不碰自己平时用的 VS Code

# 角色：(名字, 在 VS Code 里要打出来的文件)。没有要打的文件就只开命令行窗口
ROLES = {
    "pm": ("项目负责人", []),
    "hw": ("硬件与结构专员", ["weight_check.py", "signal_check.py"]),
    "dev": ("程序与测试专员", ["calc_check.py", "selftest_run.py"]),
}
TERMINAL_NAMES = {"hw": "台下 · 硬件", "dev": "台下 · 程序"}
HEAD, TAIL = "def main():", 'if __name__ == "__main__":'
NO_WINDOW = 0x08000000                         # 运行 code.cmd 时不弹黑窗口


def choose_role():
    """选自己是谁，记住这次选的，下次直接回车就行"""
    if len(sys.argv) > 1 and sys.argv[1] in ROLES:
        return sys.argv[1]
    saved = WORK / ".role"
    last = saved.read_text(encoding="utf-8").strip() if saved.exists() else ""
    keys = list(ROLES)
    print("台下工作台：你是谁？")
    for i, key in enumerate(keys, 1):
        print(f"  {i}  {ROLES[key][0]}" + ("（上次选的）" if key == last else ""))
    while True:
        answer = input("输入数字后按回车" + ("，直接回车就是上次选的" if last in ROLES else "") + "：").strip()
        if not answer and last in ROLES:
            role = last
            break
        if answer in [str(i) for i in range(1, len(keys) + 1)]:
            role = keys[int(answer) - 1]
            break
    WORK.mkdir(parents=True, exist_ok=True)
    saved.write_text(role, encoding="utf-8")
    return role


def write(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def split_main(text):
    """完整的脚本 → (main() 空着的版本, 补全清单)。main() 里只留第一行的缩进，其余从头打出来。

    打出来的字不能有中文（按键打出中文一看就是假的），中文都放在上面的 MSG 里；
    main() 里也不能有空行（插件靠“已经打出来的部分”找位置，空行会让它认错）。
    """
    lines = text.replace("\r\n", "\n").split("\n")
    a = next(i for i, line in enumerate(lines) if line.strip() == HEAD) + 1
    b = next(i for i, line in enumerate(lines) if line.strip() == TAIL)
    j = b
    while j > a and not lines[j - 1].strip():
        j -= 1
    block = lines[a:j]
    for line in block:
        if not line.strip():
            raise SystemExit("main() 里不能有空行")
        if not line.isascii():
            raise SystemExit(f"main() 里不能有中文，放到上面的 MSG 里：{line.strip()}")
    indent = block[0][:len(block[0]) - len(block[0].lstrip())]
    stub = lines[:a] + [indent] + lines[j:]
    return "\n".join(stub), [{"after": HEAD, "next": TAIL, "code": "\n".join(block)}]


def prepare(role, stub):
    """把这个角色的文件放到 data/offstage/角色/。stub 为 True 时空出 main()，生成补全清单"""
    dst = WORK / role
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "ui.py", WORK / "ui.py")
    typing = ROLES[role][1] if stub else []
    targets = []
    for src in sorted((HERE / role).iterdir()):
        if not src.is_file() or src.name.startswith((".", "_")):
            continue
        if src.name in typing:
            text, holes = split_main(src.read_text(encoding="utf-8"))
            write(dst / src.name, text)
            targets.append({"file": src.name, "holes": holes})
        else:
            shutil.copy(src, dst / src.name)
    if typing:
        targets.sort(key=lambda t: typing.index(t["file"]))
        (dst / ".vscode").mkdir(exist_ok=True)
        # 最后写补全清单：VS Code 开着时，插件看到它变了，就丢掉旧内容、从头开始
        write(dst / ".vscode" / "offstage.json", json.dumps({"targets": targets}, ensure_ascii=False, indent=2))
    return dst


# ---------- VS Code ----------

def find_code():
    """VS Code 的命令行（code.cmd）。没装返回 None"""
    found = shutil.which("code")
    if found:
        return found
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")):
        for sub in (r"Programs\Microsoft VS Code\bin\code.cmd", r"Microsoft VS Code\bin\code.cmd"):
            if base and (Path(base) / sub).exists():
                return str(Path(base) / sub)
    return None


def code_command(args):
    """调用 code.cmd 的命令行，用台下专用的设置和插件文件夹。
    路径里有空格时 cmd /c 会去掉整行的首尾引号，所以用 /s 并在外面再包一层引号"""
    parts = [find_code(), "--user-data-dir", VSCODE / "user", "--extensions-dir", VSCODE / "extensions"] + list(args)
    return 'cmd /s /c "' + subprocess.list2cmdline([str(p) for p in parts]) + '"'


def install_plugin():
    """把 offstage/vscode 打包成插件装进台下专用的 VS Code。插件代码没变就不重装。成功返回 True"""
    src = HERE / "vscode"
    pkg = json.loads((src / "package.json").read_text(encoding="utf-8"))
    digest = hashlib.sha1(b"".join((src / f).read_bytes() for f in ("package.json", "extension.js"))).hexdigest()
    mark = VSCODE / "plugin.txt"
    if mark.exists() and mark.read_text(encoding="utf-8") == digest:
        return True
    VSCODE.mkdir(parents=True, exist_ok=True)
    vsix = VSCODE / f"{pkg['name']}.vsix"
    manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
  <Metadata>
    <Identity Language="en-US" Id="{pkg['name']}" Version="{pkg['version']}" Publisher="{pkg['publisher']}" />
    <DisplayName>{escape(pkg['displayName'])}</DisplayName>
    <Description xml:space="preserve">{escape(pkg['description'])}</Description>
    <Properties>
      <Property Id="Microsoft.VisualStudio.Code.Engine" Value="{pkg['engines']['vscode']}" />
    </Properties>
  </Metadata>
  <Installation>
    <InstallationTarget Id="Microsoft.VisualStudio.Code" />
  </Installation>
  <Dependencies />
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true" />
  </Assets>
</PackageManifest>
"""
    types = """<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension=".json" ContentType="application/json" />
  <Default Extension=".js" ContentType="application/javascript" />
  <Default Extension=".vsixmanifest" ContentType="text/xml" />
</Types>
"""
    with zipfile.ZipFile(vsix, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("extension.vsixmanifest", manifest)
        z.writestr("[Content_Types].xml", types)
        for f in ("package.json", "extension.js"):
            z.write(src / f, f"extension/{f}")
    try:
        r = subprocess.run(code_command(["--install-extension", vsix, "--force"]), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180, creationflags=NO_WINDOW)
    except Exception as e:
        print(f"  VS Code 插件装不上（{type(e).__name__}）")
        return False
    if r.returncode != 0:
        print("  VS Code 插件装不上：" + ((r.stdout or "") + (r.stderr or "")).strip()[-200:])
        return False
    mark.write_text(digest, encoding="utf-8")
    return True


# 台下专用 VS Code 的设置：不弹欢迎页、信任提示、推荐插件、AI 聊天，不自动更新；不弹补全建议，不自动补括号
USER_SETTINGS = {
    "workbench.startupEditor": "none",
    "workbench.welcomePage.walkthroughs.openOnInstall": False,
    "workbench.tips.enabled": False,
    "workbench.enableExperiments": False,
    "workbench.editor.enablePreview": False,
    "workbench.secondarySideBar.defaultVisibility": "hidden",
    "security.workspace.trust.enabled": False,
    "files.hotExit": "off",
    "files.autoSave": "off",
    "files.exclude": {"**/.vscode": True, "**/__pycache__": True},
    "window.restoreWindows": "none",
    "update.mode": "none",
    "telemetry.telemetryLevel": "off",
    "extensions.ignoreRecommendations": True,
    "extensions.autoCheckUpdates": False,
    "extensions.autoUpdate": False,
    "chat.disableAIFeatures": True,
    "chat.commandCenter.enabled": False,
    "github.copilot.enable": {"*": False},
    "git.enabled": False,
    "editor.fontSize": 17,
    "editor.wordWrap": "on",
    "editor.minimap.enabled": False,
    "editor.inlineSuggest.enabled": False,
    "editor.quickSuggestions": {"other": False, "comments": False, "strings": False},
    "editor.suggestOnTriggerCharacters": False,
    "editor.wordBasedSuggestions": "off",
    "editor.parameterHints.enabled": False,
    "editor.acceptSuggestionOnEnter": "off",
    "editor.autoClosingBrackets": "never",
    "editor.autoClosingQuotes": "never",
    "editor.autoSurround": "never",
    "editor.trimAutoWhitespace": False,
    "editor.unicodeHighlight.ambiguousCharacters": False,     # 中文的逗号、括号不加黄框
    "editor.stickyScroll.enabled": False,
    "breadcrumbs.enabled": False,
    "terminal.integrated.fontSize": 15,
    "terminal.integrated.enablePersistentSessions": False,
}


def write_settings(role, dst):
    """台下专用 VS Code 的设置，和这个文件夹的设置：插件读哪份补全清单、右边开什么终端"""
    user = VSCODE / "user" / "User"
    user.mkdir(parents=True, exist_ok=True)
    write(user / "settings.json", json.dumps(USER_SETTINGS, ensure_ascii=False, indent=2))
    terminal = {"name": TERMINAL_NAMES[role], "shellPath": sys.executable,
                "shellArgs": [str(HERE / "term.py"), role], "cwd": str(WORK), "env": {"PYTHONNOUSERSITE": "1"}}
    write(dst / ".vscode" / "settings.json", json.dumps(
        {"huianOffstage.cueFile": ".vscode/offstage.json", "huianOffstage.terminals": [terminal]},
        ensure_ascii=False, indent=2))


def open_vscode(role, dst):
    """写设置、装插件、打开 VS Code。成功返回 True"""
    write_settings(role, dst)
    if not install_plugin():
        return False
    files = [dst / f for f in ROLES[role][1]]                 # 第一个文件显示在最前面
    subprocess.Popen(code_command(["-r", dst] + files), creationflags=NO_WINDOW)
    return True


def main():
    role = choose_role()
    name, typing = ROLES[role]
    print(f"\n台下工作台 · {name}")
    if typing and find_code():
        dst = prepare(role, stub=True)
        if open_vscode(role, dst):
            print("  VS Code 正在打开（单独一个窗口，和自己平时用的 VS Code 分开）：")
            print(f"  左边 {'、'.join(typing)}：点一下代码，按任意字母键把 main() 打出来；卡住了按 Ctrl+Enter 一次补完")
            print(f"  右边“{TERMINAL_NAMES[role]}”终端：按任意键出命令，回车运行")
            print("  输入法要是中文，按一下 Shift 切到英文")
            time.sleep(8)
            return 0
        print("  改用命令行窗口")
    elif typing:
        print("  这台电脑没装 VS Code，改用命令行窗口，脚本直接是写好的")
    prepare(role, stub=False)
    print("  按任意键出命令（Tab 整条补全），回车运行，敲完一轮从头再来。每条命令做什么见 offstage\\台下工作台说明.txt\n")
    time.sleep(2)
    return subprocess.call([sys.executable, str(HERE / "term.py"), role], cwd=str(WORK))


if __name__ == "__main__":
    sys.exit(main())
