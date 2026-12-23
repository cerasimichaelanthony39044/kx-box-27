// 设置页面：换秤、安装拍标签识别、下载视觉模型。更新那一块在 update.js

const VISION_TEXT = {
  ready: "已经装好，可以用了。",
  no_model: "Ollama 已经打开，还差视觉模型没下载。要联网，多占约 3.3 GB 硬盘。",
  closed: "Ollama 装了，但是没打开。在开始菜单里打开 Ollama，再回到这一页。",
  missing: "还没装 Ollama。要装的话，先点下面的按钮下载 Ollama 并安装，装好后回到这一页下载模型。",
};
let polling = null;      // 后台在装东西时，每 2 秒问一次进度

function showSettings(s) {
  const other = s.mode === "sim" ? "serial" : "sim";
  $("modeText").textContent = s.mode === "sim"
    ? "现在用的是模拟秤：没接秤也能试，数字是程序模拟出来的。"
    : "现在用的是真秤：读 ESP32 发来的数字。";
  $("switchMode").textContent = `换成${s.modes[other]}`;
  $("switchMode").dataset.mode = other;
  $("switchMode").hidden = false;

  // 正在装时显示进度；装完后，没装好的显示原因，装好的显示现在的情况
  const ocr = s.jobs.ocr;
  $("ocrText").textContent = ocr.running || ocr.ok === false ? ocr.text
    : s.ocr ? "已经装好，可以在“调料登记”里拍照识别。"
    : "还没装。装好后拍一张标签照片，就能读出钠含量。要联网，多占约 320 MB 硬盘，不用显卡。";
  $("installOcr").hidden = s.ocr || ocr.running;

  const model = s.jobs.model;
  $("visionText").textContent = model.running || model.ok === false ? model.text : VISION_TEXT[s.vision];
  $("getOllama").hidden = s.vision !== "missing";
  $("pullModel").hidden = s.vision !== "no_model" || model.running;

  const busy = ocr.running || model.running;
  if (busy && !polling) polling = setInterval(loadSettings, 2000);
  if (!busy && polling) {
    clearInterval(polling);
    polling = null;
  }
}

async function loadSettings() {
  const s = await getJson("/api/settings");
  if (s) showSettings(s);
}

// 换秤以后程序会重启，等它回来再刷新
async function switchMode() {
  const old = await getJson("/api/update");
  if (!old || !(await post("/api/settings/mode", { mode: $("switchMode").dataset.mode }))) return;
  $("switchMode").disabled = true;
  $("modeText").textContent = "正在重启……";
  for (let i = 0; i < 60; i++) {
    await new Promise((done) => setTimeout(done, 1000));
    try {
      const s = await (await fetch("/api/update")).json();
      if (s.started !== old.started) {
        location.reload();
        return;
      }
    } catch { /* 还没启动好，再等等 */ }
  }
  $("modeText").textContent = "没有自动重启。请关掉黑色窗口，再双击“慧安食谱”启动";
}

async function startJob(url) {
  if (await post(url)) loadSettings();
}

$("switchMode").onclick = switchMode;
$("installOcr").onclick = () => startJob("/api/settings/ocr");
$("pullModel").onclick = () => startJob("/api/settings/model");
$("getOllama").onclick = () => window.open("https://ollama.com/download", "_blank");
window.addEventListener("focus", loadSettings);       // 装完 Ollama 回到这一页时，马上看看
loadSettings();
