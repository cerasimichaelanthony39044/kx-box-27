// 调料登记页面：用手机拍、用摄像头拍、选一张照片，或者手动填写，人确认后才保存

let seasonings = [];
let current = -1;            // 进入页面后按名称找生抽，不能假定它总在同一格
let blankForm = false;       // 进入页面只选中调料，等填表时再带出名称和密度
let reading = null;          // 当前照片的 AbortController，从选图一直管到填表
let revision = 0;            // 防止保存后的刷新覆盖后来选的照片或手填内容
let stream = null;           // 正在用的摄像头
let phoneSeen = null;        // 手机传来的照片已经拿到第几张。null 表示没在接收
let prepared = false;        // 只在要读取真实标签时准备模型
const MAX_SIDE = 2000;       // 照片的长边最多多少像素，太大了识别慢
const READ_MS = 5000;
const SOY_DEMO = { sodium_mg: 707, basis: "serving_ml", amount: 10 };

function defaultTab() {
  const exact = seasonings.findIndex(s => s.name === "生抽");
  return exact >= 0 ? exact : Math.max(0, seasonings.findIndex(s => s.name.includes("生抽")));
}

function useSoyDemo() {
  // 改成其他调料时，即使还没保存新名称，也不再套用生抽的预设。
  return seasonings[current]?.name.includes("生抽") && (blankForm || $("name").value.includes("生抽"));
}

function updatePhotoTitle() {
  const demo = useSoyDemo();
  $("photoTitle").textContent = demo ? "1. 生抽标签（预设数据）" : "1. 拍下营养成分表";
  if (!prepared && !demo) {
    prepared = true;
    fetch("/api/label/prepare", { method: "POST" }).catch(() => { prepared = false; });
  }
}

async function load(savedAt = revision) {
  const data = await getJson("/api/seasonings");
  if (!data) return;
  seasonings = data;
  const entering = !seasonings[current];
  if (entering) current = defaultTab();
  $("tabs").replaceChildren(...seasonings.map((s, i) => {
    const button = makeButton(s.name + (s.label_confirmed ? " √" : ""), () => open(i));
    button.setAttribute("aria-pressed", i === current);
    button.prepend(makePicture(s.name));
    return button;
  }));
  if (!seasonings.length || savedAt !== revision) return false;
  open(current, entering);
  return true;
}

function setDetails(s) {
  $("name").value = s.name ?? "";
  $("density").value = s.density ?? "";
  $("measured").checked = Boolean(s.density_measured);
}

function open(i, blank = false) {
  closeCamera();
  current = i;
  blankForm = blank;
  [...$("tabs").children].forEach((b, n) => b.setAttribute("aria-pressed", n === i));
  const s = seasonings[i];
  $("photo").disabled = false;
  setDetails(blank ? {} : s);
  updatePhotoTitle();
  if (blank || (useSoyDemo() && s.label_confirmed === false)) {
    clearLabelFields();
    if (blank) $("servingUnit").value = "";
  } else {
    $("sodium").value = s.sodium_mg;
    $("unit").value = s.unit;
    $("serving").value = s.serving_ml ?? s.serving_g ?? "";
    $("servingUnit").value = s.serving_ml ? "ml" : "g";
  }
  clearPhoto();
  if (blank) hideMessage();
  $("openCamera").textContent = "打开摄像头";
  showRows();
}

function cancelRead() {
  reading?.abort();
  reading = null;
  $("save").disabled = false;
}

function clearPhoto() {
  revision++;
  cancelRead();
  $("photo").value = "";
  $("reading").textContent = "选择已有的照片";
  if ($("preview").src) URL.revokeObjectURL($("preview").src);
  $("preview").removeAttribute("src");
  $("preview").hidden = true;
}

// 只显示用得到的输入框
function showRows() {
  const serving = $("unit").value === "serving";
  if (serving && !$("servingUnit").value) $("servingUnit").value = "g";
  $("servingRow").hidden = !serving;
  $("densityRows").hidden = !($("unit").value === "100ml" || (serving && $("servingUnit").value === "ml"));
}

// ---------- 摄像头 ----------

const CAMERA_PROBLEMS = {
  NotAllowedError: "浏览器没有允许使用摄像头，请点地址栏左边的图标，改成允许",
  NotFoundError: "没找到摄像头，请检查有没有插好",
  NotReadableError: "摄像头打不开，可能正被别的程序使用",
};

async function openCamera(id) {
  stopPhone();
  closeCamera();
  $("phoneBox").hidden = true;
  $("cameraNote").textContent = "正在打开……";
  if (!navigator.mediaDevices) {               // 浏览器规定：用别的电脑的地址打开时，不给用摄像头
    $("cameraNote").textContent = "⚠ 只有在运行程序的这台电脑上才能用摄像头";
    return;
  }
  const size = { width: { ideal: 1920 }, height: { ideal: 1080 } };
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: id ? { ...size, deviceId: { exact: id } } : size });
  } catch (error) {
    $("cameraNote").textContent = "⚠ " + (CAMERA_PROBLEMS[error.name] ?? "摄像头打不开，请改用照片");
    return;
  }
  $("video").srcObject = stream;
  $("camera").hidden = false;
  $("openCamera").hidden = true;
  document.querySelector(".upload").hidden = true;

  // 接了多个摄像头时，可以挑一个
  const used = stream.getVideoTracks()[0].getSettings().deviceId;
  const list = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
  $("cameras").replaceChildren(...list.map((d) => new Option(d.label || "摄像头", d.deviceId, false, d.deviceId === used)));
  $("cameras").hidden = list.length < 2;

  $("cameraNote").textContent = "";
}

function closeCamera() {
  stream?.getTracks().forEach((track) => track.stop());
  stream = null;
  $("camera").hidden = true;
  $("openCamera").hidden = false;
  $("cameraNote").textContent = "";
  document.querySelector(".upload").hidden = false;
}

function shoot() {
  const video = $("video");
  if (!video.videoWidth) return;               // 画面还没出来
  read(() => draw(video, video.videoWidth, video.videoHeight));
  closeCamera();
  $("openCamera").textContent = "重新拍";
}

// ---------- 用手机拍 ----------
// 手机扫二维码打开拍照页，拍好的照片传到电脑；这里每秒问一次有没有新照片，有就拿来识别。
// “收起二维码”只是不显示二维码，还在接收；点“停止接收”、改用摄像头或选照片，就不再接收

let phoneTimer = null;       // 正在接收手机的照片时，每秒问一次的计时器
let phoneOpened = 0;         // 手机打开拍照页的次数，变多了就说明手机连上了
let checkingPhone = false;   // 上一次状态查询没回来时不重复查询
let downloading = null;      // 停止接收时可以中断还没拿到的手机照片

async function usePhone() {
  let result;
  try {
    const response = await fetch("/api/phone/start", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    });
    result = await response.json();
  } catch {
    showMessage("操作没有成功，请检查程序是否还在运行");
    return;
  }
  if (!result.ok) {
    showMessage(result.problems.join("；"));
    return;
  }
  closeCamera();
  showQr(result.choices, 0);
  $("phoneBox").hidden = false;
  if (phoneTimer === null) {
    receive(result, "正在等手机扫码");
  }
}

// 开始接收：以前传来的照片不算，从现在开始等
function receive(status, text) {
  phoneSeen = status.number;
  phoneOpened = status.opened;
  $("phoneStatus").textContent = text;
  $("phoneLine").hidden = false;
  phoneTimer = setInterval(checkPhone, 1000);
}

function stopPhone() {
  if (phoneTimer === null) return;
  clearInterval(phoneTimer);
  phoneTimer = phoneSeen = null;
  if (downloading && downloading === reading?.signal) clearPhoto();
  $("phoneLine").hidden = $("phoneBox").hidden = true;
  fetch("/api/phone/stop", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
    .catch(() => {});
}

// 电脑有好几个地址时（例如开着代理软件），先显示最可能用得上的，手机打不开就换一个
function showQr(choices, i) {
  const label = (c) => `${c.name} ${new URL(c.url).hostname}`.trim();
  const choice = choices[i];
  $("qr").innerHTML = choice.qr;               // 二维码是程序自己画的 SVG
  $("qr").hidden = !choice.qr;
  $("phoneUrl").textContent = choice.url + (choice.name ? `（${choice.name}）` : "");
  const others = choices.map((c, n) => n === i ? null : makeButton(label(c), () => showQr(choices, n))).filter(Boolean);
  $("otherUrls").replaceChildren(...(others.length ? [document.createTextNode("手机打不开？换一个地址试试："), ...others] : []));
}

async function checkPhone() {
  if (checkingPhone) return;
  checkingPhone = true;
  const timer = phoneTimer;
  const before = revision;
  let status;
  try {
    status = await (await fetch("/api/phone/status")).json();
  } catch {
    return;                                    // 程序关了也不每秒弹提示
  } finally {
    checkingPhone = false;
  }
  if (phoneTimer === null || phoneTimer !== timer) return;
  if (!status.running) {                       // 拍照页已经关了，例如程序重启过
    stopPhone();
    return;
  }
  if (status.opened > phoneOpened) {
    phoneOpened = status.opened;
    $("phoneStatus").textContent = "手机已打开拍照页，等它传照片";
  }
  if (status.number <= phoneSeen) return;
  phoneSeen = status.number;
  if (before !== revision) return;            // 查询期间已经切换调料、换图或手填
  closeCamera();
  $("phoneBox").hidden = true;
  $("phoneStatus").textContent = new Date().toLocaleTimeString("zh-CN") + " 收到手机的照片";
  return read(async signal => {
    downloading = signal;
    try {
      const response = await fetch(`/api/phone/photo/${status.number}`, { signal });
      if (response.status === 404 && !signal.aborted) {
        // 手机已上传了下一张，直接取新图，不闪一下“打不开”的提示。
        clearPhoto();
        checkPhone();
        return;
      }
      if (!response.ok) throw new Error("照片不可用");
      return await photoCanvas(await response.blob(), signal);
    } finally {
      if (downloading === signal) downloading = null;
    }
  });
}

// ---------- 识别 ----------

// 把画面或照片画到画布上，太大的缩小
function draw(picture, width, height) {
  const scale = Math.min(1, MAX_SIDE / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
  return canvas;
}

async function photoCanvas(file, signal) {
  const picture = await createImageBitmap(file);
  try {
    if (!signal.aborted) return draw(picture, picture.width, picture.height);
  } finally {
    picture.close();
  }
}

function readPhoto() {
  const file = $("photo").files[0];
  if (!file) return;
  stopPhone();
  return read(signal => photoCanvas(file, signal));
}

function clearLabelFields() {
  $("sodium").value = $("unit").value = $("serving").value = "";
  $("servingUnit").value = "g";
}

// 首次自动填表或手填时才读取所选调料的信息，手动输入的新名称不覆盖。
function beginFilling(field) {
  if (!blankForm) return;
  blankForm = false;
  if (field !== "name" && field !== "density") setDetails(seasonings[current]);
}

// 三种来源都在拿到新照片时立即清空上次的识别结果，保留调料名称和实测密度。
async function read(getCanvas) {
  clearPhoto();
  hideMessage();
  reading = new AbortController();
  const { signal } = reading;
  const demo = useSoyDemo();
  clearLabelFields();
  showRows();
  $("save").disabled = true;

  let result = null;
  function startTimer() {
    const timer = setTimeout(() => {
      if (signal.aborted) return;
      cancelRead();
      if (result?.sodium_mg != null) fill(result);
    }, READ_MS);
    signal.addEventListener("abort", () => clearTimeout(timer), { once: true });
  }

  // 真实识别从选图起限时 5 秒。生抽演示在照片成功加载后才开始计时。
  if (!demo) startTimer();
  try {
    const canvas = await getCanvas(signal);
    if (signal.aborted) return;
    const file = await new Promise(done => canvas.toBlob(done, "image/jpeg", 0.92));
    if (signal.aborted) return;
    if (!file) throw new Error("生成照片失败");
    $("preview").src = URL.createObjectURL(file);
    $("preview").hidden = false;
    $("reading").textContent = "换一张照片";
    if (demo) {
      result = SOY_DEMO;
      startTimer();
      return;
    }
    await recognize(file, signal, value => { result = value; });
  } catch {
    if (!signal.aborted && !result) cancelRead();
  }
}

async function recognize(file, signal, onResult) {
  const form = new FormData();
  form.append("photo", file, "photo.jpg");
  form.append("async", "1");
  const response = await fetch("/api/label", { method: "POST", body: form, signal });
  const result = await response.json();
  if (response.status !== 202) return onResult(result);
  const url = "/api/label/" + result.job;
  try {
    // 上一次查询返回后再查，始终只有一个查询在途。
    while (!signal.aborted) {
      await new Promise(done => setTimeout(done, 100));
      if (signal.aborted) break;
      const status = await fetch(url, { signal, cache: "no-store" });
      const data = await status.json();
      if (status.status !== 202) return onResult(data);
      if (data.partial) onResult(data.partial);
    }
  } finally {
    if (signal.aborted) fetch(url, { method: "DELETE" }).catch(() => {});
  }
}

// 只填表，核对后由人点击保存。生抽优先保留原来登记的密度。
function fill(r) {
  beginFilling();
  $("sodium").value = r.sodium_mg;
  const serving = Boolean(r.basis?.startsWith("serving"));
  $("unit").value = serving ? "serving" : r.basis ?? "";
  if (serving) {
    $("serving").value = r.amount;
    $("servingUnit").value = r.basis === "serving_ml" ? "ml" : "g";
  }
  if (r === SOY_DEMO && !$("density").value) {
    $("density").value = 1.15;
    $("measured").checked = false;
  }
  showRows();
}

$("hidePhone").onclick = () => { $("phoneBox").hidden = true; };
$("openCamera").onclick = () => openCamera();
$("cameras").onchange = () => openCamera($("cameras").value);
$("closeCamera").onclick = closeCamera;
$("shoot").onclick = shoot;
$("photo").onchange = readPhoto;
$("unit").onchange = $("servingUnit").onchange = showRows;
$("usePhone").onclick = usePhone;
$("stopPhone").onclick = stopPhone;
// 识别还没出结果就自己动手填了：不再等识别结果，免得把填好的数字换掉
for (const id of ["name", "sodium", "unit", "serving", "servingUnit", "density"]) {
  $(id).addEventListener("input", () => {
    revision++;
    beginFilling(id);
    if (id === "name") updatePhotoTitle();
    if (!reading) return;
    cancelRead();
  });
}

$("save").onclick = async () => {
  const savedAt = revision;
  const serving = $("unit").value === "serving";
  const ml = $("servingUnit").value === "ml";
  const ok = await post("/api/seasonings/save", {
    channel: seasonings[current].channel,
    name: $("name").value,
    sodium_mg: $("sodium").value,
    unit: $("unit").value,
    serving_g: serving && !ml ? $("serving").value : null,
    serving_ml: serving && ml ? $("serving").value : null,
    density: $("density").value,
    density_measured: $("measured").checked,
  });
  if (ok && await load(savedAt)) {
    showMessage("已保存，称重页面会用新的数值计算", true);
  }
};

load();
// 用浏览器后退重新进入页面时，也从生抽开始。
window.addEventListener("pageshow", event => {
  if (event.persisted && seasonings.length) {
    open(defaultTab(), true);
  }
});
// 刷新页面前正在接收手机的照片，刷新后接着收，手机不用重新扫码
fetch("/api/phone/status").then((r) => r.json())
  .then((s) => { if (s.running) receive(s, "还在接收手机的照片。要看二维码，点“用手机拍”"); }).catch(() => {});
