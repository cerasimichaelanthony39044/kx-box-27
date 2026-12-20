// 一道菜的用量、钠和占比。称重页面和厨师屏共用
// 数字都由 Python 程序算好，这里只负责显示

const cards = {};            // 每个通道的卡片
const bars = {};             // 每个通道的横条

// 每 0.3 秒向程序要一次数据，交给 render 更新页面。before 是每次之前要先做的事
async function refresh(render, before = async () => {}) {
  try {
    await before();
    // 超过 2 秒没有回应，也当作断开，避免一直显示旧数字
    const response = await fetch("/api/state", { signal: AbortSignal.timeout(2000) });
    render(await response.json());
    document.body.classList.remove("offline");
  } catch {
    document.body.classList.add("offline");
    $("phase").textContent = "和程序断开了，数字已停止更新";
  }
  setTimeout(refresh, 300, render, before);
}

// 右上角：模拟数据，或者 ESP32 的连接状态
function renderDevice(device) {
  $("device").textContent = (device.ok ? "" : "⚠ ") + device.text;
  $("device").classList.toggle("is-warn", !device.ok);
}

// ---------- 生成页面元素 ----------

// 一行“名称 + 数字 + 单位”，返回数字所在的元素
function addRow(card, label, unit, className = "") {
  const row = make("p", "row " + className);
  const value = make("strong", "", "—");
  row.append(make("span", "", label), value, make("span", "unit", unit));
  card.append(row);
  return value;
}

function createCard(c) {
  const card = make("article", "card");
  const head = make("div", "card-head");
  const scale = make("div", "on-scale");
  scale.append(makePicture(c.name, ""));
  const title = make("div", "card-title");
  const status = make("p", "status");
  const readout = make("p", "readout");
  const weight = make("strong");
  readout.append("当前 ", weight, " 克");
  title.append(make("h2", "", c.name), status, readout);
  head.append(scale, title);
  card.append(head);

  const parts = { card, status, weight };
  parts.used = addRow(card, "本道菜用量", "克");
  parts.sodium = addRow(card, "带入的钠", "毫克");

  parts.standard = make("p", "standard");
  card.append(parts.standard);

  parts.label = make("p", "small");
  parts.refill = make("button", "", "补货");
  parts.refill.onclick = () => post("/api/refill", { channel: c.channel });
  card.append(parts.label, parts.refill);

  $("cards").append(card);
  return parts;
}

function createBar(c) {
  const row = make("div", "bar-row");
  const track = make("div", "bar-track");
  const fill = make("div", "bar-fill");
  const percent = make("span", "bar-percent");
  track.append(fill, percent);
  row.append(make("span", "bar-name", c.name), track);
  $("bars").append(row);
  return { row, fill, percent };
}

// ---------- 更新页面 ----------

// idleText 是还没开始时显示的大字
function renderDish(state, idleText) {
  const phase = state.phase;
  const started = phase !== "idle";

  // 最醒目的一行
  const top = state.top;
  let label = idleText;
  if (started) label = top ? "钠最多来自" : "正在等待放调料";
  if (state.unsure) label = "⚠ 数字不准，请检查瓶子";
  $("topLabel").textContent = label;
  document.body.classList.toggle("unsure", state.unsure);
  $("topPicture").hidden = !top;
  if (top) $("topPicture").src = pictureUrl(top.name);
  $("topLabel").classList.toggle("is-big", !top);       // 还没有结果时，把提示放大
  $("topText").hidden = !top;
  $("topText").textContent = top ? `${top.name} ${Math.round(top.percent)}%` : "";
  $("total").textContent = format(state.total);
  $("serving").hidden = !top;
  $("servings").textContent = state.servings;
  $("perServing").textContent = format(state.per_serving);

  // 横条按占比从大到小排
  const sorted = [...state.channels].sort((a, b) => b.percent - a.percent);

  for (const c of state.channels) {
    cards[c.channel] ??= createCard(c);
    bars[c.channel] ??= createBar(c);
    const isTop = top !== null && c.name === top.name;

    const card = cards[c.channel];
    card.card.classList.toggle("is-top", isTop);
    card.card.classList.toggle("is-warn", c.status_kind === "warn");
    card.card.classList.toggle("is-lifted", c.lifted);
    card.status.textContent = { ok: "● ", busy: "○ ", warn: "⚠ " }[c.status_kind] + c.status;
    card.weight.textContent = c.weight === null ? "—" : format(c.weight);
    card.used.textContent = started ? format(c.used) : "—";
    card.sodium.textContent = started ? format(c.sodium) : "—";
    card.label.textContent = describeLabel(c.seasoning);
    card.standard.hidden = c.standard === null;
    if (c.standard !== null) {
      const compare = started ? "，" + describeDifference(c.used, c.standard, phase === "cooking" ? "还差" : "少") : "";
      card.standard.textContent = `标准 ${c.standard} 克${compare}`;
    }
    card.refill.hidden = phase !== "cooking";
    card.refill.textContent = c.refilling ? "补好了" : "补货";
    card.refill.classList.toggle("primary", c.refilling);

    const bar = bars[c.channel];
    bar.row.style.order = sorted.indexOf(c);
    bar.row.classList.toggle("is-top", isTop);
    bar.row.title = `${c.name}：${format(c.sodium)} 毫克，占 ${c.percent.toFixed(1)}%`;
    bar.fill.style.width = `calc((100% - 4em) * ${c.percent / 100})`;
    bar.percent.textContent = Math.round(c.percent) + "%";
  }

  // 和标准比，例如“16,977 → 13,047”
  const compare = state.compare;
  $("compare").hidden = !compare;
  if (compare) {
    const { less } = compare;
    $("compareTotal").textContent = `${format(compare.total)} → ${format(state.total)}`;
    $("compareText").textContent = (less < 0 ? `多了 ${format(-less)}` : `少了 ${format(less)}`)
      + ` 毫克，每份 ${format(compare.per_serving)} → ${format(state.per_serving)} 毫克`;
  }

  $("suggestion").hidden = !state.suggestion;
  $("suggestionText").textContent = state.suggestion;
}
