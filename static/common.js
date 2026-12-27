// 每个页面都用到的小工具

const $ = (id) => document.getElementById(id);
const format = (number) => Math.round(number).toLocaleString("zh-CN");
let messageTimer = null;

// 导航换行后高度会变。用键盘切换焦点时，给顶部留出位置，避免挡住按钮。
const nav = document.querySelector("main > nav");
if (nav && typeof ResizeObserver !== "undefined") {
  new ResizeObserver(() => {
    document.documentElement.style.scrollPaddingTop = (nav.offsetHeight + 4) + "px";
  }).observe(nav);
}

// ---------- 和程序通信 ----------

async function post(url, data = {}) {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    const result = await response.json();
    if (!result.ok) showMessage(result.problems.join("；"));
    return result.ok;
  } catch {
    showMessage("操作没有成功，请检查程序是否还在运行");
    return false;
  }
}

async function getJson(url) {
  try {
    return await (await fetch(url)).json();
  } catch {
    showMessage("读取数据没有成功，请检查程序是否还在运行");
    return null;
  }
}

// ---------- 提示 ----------

// good 为 true 表示是成功的提示
function showMessage(text, good = false) {
  $("message").textContent = (good ? "√ " : "⚠ ") + text;
  $("message").classList.toggle("is-good", good);
  $("message").hidden = false;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(hideMessage, 8000);
}

function hideMessage() {
  $("message").hidden = true;
}

// ---------- 生成页面元素 ----------

// 创建一个元素，例如 make("p", "small", "文字")
function make(tag, className = "", text = "") {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function makeButton(text, onclick, className = "") {
  const button = make("button", className, text);
  button.onclick = onclick;
  return button;
}

// 调料的小图，在 static/img 文件夹里。按名称里的字来选，都不符合就用普通罐子
const PICTURES = [
  ["salt", ["盐"]],
  ["chicken", ["鸡精", "味精", "鸡粉"]],
  ["oyster", ["蚝油"]],
  ["soy", ["生抽", "老抽", "酱油"]],
];

function pictureUrl(name) {
  const found = PICTURES.find(([, words]) => words.some((word) => name.includes(word)));
  return `/static/img/${found ? found[0] : "other"}.svg`;
}

function makePicture(name, className = "mini") {
  const image = make("img", className);
  image.src = pictureUrl(name);
  image.alt = "";
  return image;
}

// 还没有数据时显示的内容
function showEmpty(container, text) {
  const pictures = make("div", "pictures");
  pictures.append(...["盐", "生抽", "蚝油", "鸡精"].map((name) => makePicture(name, "")));
  container.replaceChildren(pictures, make("p", "", text));
}

// 卡片底部的小字：标签数值从哪来，有没有确认过
function describeLabel(s) {
  const units = { "100g": "100克", "100ml": "100毫升", "serving": s.serving_ml ? `份（每份${s.serving_ml}毫升）` : `份（每份${s.serving_g}克）` };
  let text = `标签：${s.sodium_mg} 毫克/${units[s.unit]}`;
  if (!s.label_confirmed) text += "（测试值）";
  if (s.density) {
    text += `\n密度：${s.density}` + (s.density_measured ? "" : "（默认值，未实测）");
  }
  return text;
}

// 画一组横条。items 里每项有 name 名称、size 长度（0 到 100）、label 末尾的字、title 鼠标放上去显示的字，
// picture 为 true 时在名称前面加调料小图，top 为 true 时用强调色。没写 top 就是第一项用强调色
function drawBars(container, items) {
  container.replaceChildren();
  items.forEach((item, i) => {
    const row = make("div", "bar-row" + (item.top ?? i === 0 ? " is-top" : ""));
    const track = make("div", "bar-track");
    const fill = make("div", "bar-fill");
    fill.style.width = `calc((100% - 5em) * ${item.size / 100})`;
    track.append(fill, make("span", "bar-percent", item.label));
    const name = make("span", "bar-name", item.name);
    if (item.picture) name.prepend(makePicture(item.name));
    row.append(name, track);
    row.title = item.title;
    container.append(row);
  });
}

// 比标准多了还是少了
function describeDifference(used, standard, lessWord = "少") {
  const difference = used - standard;
  if (Math.abs(difference) <= 2) return "和标准差不多";      // 秤本身有一两克误差
  return difference > 0 ? `多 ${format(difference)} 克` : `${lessWord} ${format(-difference)} 克`;
}

// 一条做菜记录：用量写成一句话，调料按钠从多到少排，再做一个“钠最多来自”的表格格子
function describeRecord(r) {
  const used = r.items.filter((i) => i.used_g > 0).map((i) => `${i.name} ${i.used_g}`).join("，") || "—";
  const sorted = [...r.items].sort((a, b) => b.sodium_mg - a.sodium_mg);
  const top = make("td", "", r.total_sodium_mg ? `${sorted[0].name} ${Math.round(sorted[0].percent)}%` : "—");
  if (r.total_sodium_mg) top.prepend(makePicture(sorted[0].name));
  return { used, sorted, top };
}

// 有新版时，在菜单的“设置”旁边点一个红点。厨师屏没有菜单，不显示
async function showUpdateDot() {
  try {
    const s = await (await fetch("/api/update")).json();
    $("hasNew").hidden = !s.news.length;
  } catch { /* 没查到就不显示 */ }
}

if ($("hasNew")) {
  showUpdateDot();
  setTimeout(showUpdateDot, 10000);          // 程序刚启动时还没检查完，过一会儿再看一次
}
