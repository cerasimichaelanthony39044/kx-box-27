// 调料登记页面：用摄像头拍、选一张照片，或者手动填写，人确认后才保存

let seasonings = [];
let current = 0;             // 正在登记第几种调料
let readingNumber = 0;       // 第几次识别，用来丢掉过时的结果
let stream = null;           // 正在用的摄像头
let hasVision = false;       // 电脑上有没有视觉模型
const MAX_SIDE = 2000;       // 照片的长边最多多少像素，太大了识别慢

async function load() {
  seasonings = await getJson("/api/seasonings") ?? [];
  $("tabs").replaceChildren(...seasonings.map((s, i) => {
    const button = makeButton(s.name + (s.label_confirmed ? " √" : ""), () => open(i));
    button.prepend(makePicture(s.name));
    return button;
  }));
  if (seasonings.length) open(current);
}

function open(i) {
  closeCamera();
  current = i;
  [...$("tabs").children].forEach((b, n) => b.setAttribute("aria-pressed", n === i));
  const s = seasonings[i];
  $("name").value = s.name;
  $("sodium").value = s.sodium_mg;
  $("unit").value = s.unit;
  $("serving").value = s.serving_ml ?? s.serving_g ?? "";
  $("servingUnit").value = s.serving_ml ? "ml" : "g";
  $("density").value = s.density ?? "";
  $("measured").checked = s.density_measured;
  $("status").textContent = s.label_confirmed ? "已按标签确认过" : "现在是测试值，还没按实物标签确认";
  clearPhoto();
  showRows();
}

function clearPhoto() {
  readingNumber++;
  $("photo").value = "";
  $("reading").textContent = "选择已有的照片";
  $("openCamera").textContent = "打开摄像头";
  $("preview").hidden = $("found").hidden = true;
  $("photoHint").hidden = false;
}

// 只显示用得到的输入框
function showRows() {
  const serving = $("unit").value === "serving";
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
  closeCamera();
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

  $("cameraNote").textContent = "把营养成分表放正，尽量占满画面，别反光" + (hasVision ? "" : "（视觉模型没打开，只用文字识别）");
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
  const canvas = draw(video, video.videoWidth, video.videoHeight);
  closeCamera();
  $("openCamera").textContent = "重新拍";
  read(canvas);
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

async function readPhoto() {
  const file = $("photo").files[0];
  if (!file) return;
  try {
    const picture = await createImageBitmap(file);
    read(draw(picture, picture.width, picture.height));
  } catch {
    fill({ sodium_mg: null, warning: "这张图片打不开，请用 JPG 或 PNG 格式" });
  }
  $("photo").value = "";                       // 这样再选同一张照片也会重新识别
}

async function read(canvas) {
  const file = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.92));
  const number = ++readingNumber;
  $("preview").src = URL.createObjectURL(file);
  $("preview").hidden = false;
  $("photoHint").hidden = $("found").hidden = true;
  $("reading").textContent = "正在识别……";

  const form = new FormData();
  form.append("photo", file, "photo.jpg");
  let result;
  try {
    const response = await fetch("/api/label", { method: "POST", body: form });
    result = await response.json();
  } catch {
    result = { sodium_mg: null, warning: "识别没有成功，请手动输入" };
  }
  if (number !== readingNumber) return;       // 已经换了调料或换了照片
  $("reading").textContent = "换一张照片";
  fill(result);
}

// 把识别结果填进表单，等人核对
function fill(r) {
  const found = $("found");
  found.replaceChildren();
  found.hidden = false;
  found.classList.toggle("is-warn", Boolean(r.warning));
  // 没读到的就留空，让人自己填，避免把旧数字当成照片上的
  $("sodium").value = r.sodium_mg ?? "";
  const serving = Boolean(r.basis?.startsWith("serving"));
  $("unit").value = serving ? "serving" : r.basis ?? "";
  if (serving) {
    $("serving").value = r.amount;
    $("servingUnit").value = r.basis === "serving_ml" ? "ml" : "g";
  }
  showRows();
  if (r.sodium_mg !== null) found.append(make("p", "", "照片上读到：" + r.line));
  if (r.product) {
    const name = seasonings[current].name;
    const same = r.product.includes(name);
    if (!same) found.classList.add("is-warn");
    found.append(make("p", "", same ? `包装上写的是：${r.product}` : `⚠ 包装上写的是“${r.product}”，现在登记的是“${name}”，请确认没拿错`));
  }
  const agreed = r.agreed ? "文字识别和视觉模型读到的一样。" : "";
  found.append(make("p", "", r.warning ? "⚠ " + r.warning : agreed + "请和照片核对一遍，没问题再保存"));
}

$("openCamera").onclick = () => openCamera();
$("cameras").onchange = () => openCamera($("cameras").value);
$("closeCamera").onclick = closeCamera;
$("shoot").onclick = shoot;
$("photo").onchange = readPhoto;
$("unit").onchange = $("servingUnit").onchange = showRows;

$("save").onclick = async () => {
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
  if (ok) {
    await load();
    showMessage("已保存，称重页面会用新的数值计算", true);
  }
};

load();
// 一打开页面就让电脑准备好视觉模型，拍的时候就不用等
fetch("/api/label/prepare", { method: "POST" }).then((r) => r.json()).then((r) => { hasVision = r.vision; }).catch(() => {});
