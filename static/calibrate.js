// 校准页面：每个秤一张卡片。系数由 Python 计算，这里只负责显示和按钮

const scales = {};           // 每个通道的卡片

async function step(name, s, grams) {
  const texts = { empty: "空托盘记好了，请放上砝码做第二步", weight: "校准好了，请看重量和砝码是不是一样", zero: "已归零" };
  if (await post("/api/calibrate/" + name, { channel: s.channel, grams })) showMessage(`${s.name}：${texts[name]}`, true);
}

function createScale(s) {
  const card = make("article", "card");
  const title = make("h2", "", s.name);
  title.prepend(makePicture(s.name));
  title.append(make("span", "tag", s.scale === "1kg" ? "1 公斤秤" : "5 公斤秤"));
  const weight = make("p", "scale-weight");
  const info = make("p", "small");

  const empty = makeButton("① 记下空托盘", () => step("empty", s));
  const row = make("div", "form-row");
  const grams = make("input");
  grams.type = "number";
  grams.min = 1;
  grams.value = 200;
  grams.setAttribute("aria-label", s.name + "用的砝码克数");
  row.append(make("span", "", "砝码"), grams, make("span", "", "克"));
  const load = makeButton("② 记下砝码", () => step("weight", s, Number(grams.value)));
  const zero = makeButton("归零", () => step("zero", s));

  card.append(title, weight, info, empty, row, load, zero);
  $("scales").append(card);
  return { card, weight, info, empty, load, zero };
}

async function refresh() {
  try {
    const response = await fetch("/api/calibration", { signal: AbortSignal.timeout(2000) });
    render(await response.json());
  } catch {
    $("device").textContent = "⚠ 和程序断开了";
  }
  setTimeout(refresh, 300);
}

function render(data) {
  $("device").textContent = (data.device.ok ? "" : "⚠ ") + data.device.text;
  $("device").classList.toggle("is-warn", !data.device.ok);
  for (const s of data.scales) {
    const card = scales[s.channel] ??= createScale(s);
    const silent = s.raw === null;
    card.card.classList.toggle("is-warn", silent || !s.calibrated);
    card.weight.textContent = silent ? "没有信号" : s.calibrated ? `${s.weight.toFixed(1)} 克` : "还没校准";
    card.info.textContent = `原始读数 ${s.raw ?? "—"}\n` + (s.time ? `上次校准 ${s.time}` : "");
    // 做完第一步，再突出第二步的按钮
    card.empty.classList.toggle("primary", !s.empty_done);
    card.empty.textContent = s.empty_done ? "① 空托盘 √（可重做）" : "① 记下空托盘";
    card.load.classList.toggle("primary", s.empty_done);
    card.load.disabled = !s.empty_done;
    card.zero.disabled = !s.calibrated;
  }
}

refresh();
