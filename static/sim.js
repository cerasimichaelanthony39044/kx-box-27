// 模拟控制台：只在模拟模式加载，用按钮代替真实的动作

const SIM_SEASONINGS = [
  { channel: 2, name: "生抽", grams: 100 },
  { channel: 0, name: "盐", grams: 20 },
  { channel: 3, name: "蚝油", grams: 50 },
  { channel: 1, name: "鸡精", grams: 10 },
];

// 校准页面上练习的是空托盘和砝码，其他页面练习的是放调料
const CALIBRATING = document.body.classList.contains("page-calibrate");
const SIM_ACTIONS = CALIBRATING ? [
  ["take", "托盘清空"],
  ["load", "放上砝码"],
  ["put", "放回瓶子"],
] : [
  ["pour", "倒出"],
  ["scoop", "勺舀"],
  ["pour_back", "倒回/加货"],
  ["take", "拿起"],
  ["put", "放回"],
];

function createSimRow(s) {
  const row = make("div", "sim-row");
  const grams = document.createElement("input");
  grams.type = "number";
  grams.min = 1;
  grams.value = CALIBRATING ? 200 : s.grams;
  grams.setAttribute("aria-label", s.name + "的克数");

  const title = make("div", "sim-title");
  title.append(make("strong", "", s.name), grams, make("span", "", "克"));
  row.append(title);

  for (const [action, text] of SIM_ACTIONS) {
    const button = make("button", "", text);
    button.onclick = () => post("/api/sim/" + action, {
      channel: s.channel,
      grams: Number(grams.value),
    });
    row.append(button);
  }
  $("simRows").append(row);
}

// 名称用“调料登记”里的，这样改了名称，这里也跟着变
async function createSimRows() {
  const seasonings = await getJson("/api/seasonings") ?? [];
  for (const s of SIM_SEASONINGS) {
    s.name = seasonings.find((x) => x.channel === s.channel)?.name ?? s.name;
    createSimRow(s);
  }
}

createSimRows();

for (const button of document.querySelectorAll("#sim > button")) {
  button.onclick = () => post("/api/sim/" + button.dataset.action);
}
