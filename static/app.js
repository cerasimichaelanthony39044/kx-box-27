// 称重页面：菜名和按钮。用量和占比的显示在 dish.js 里

let phase = "idle";          // 当前阶段：idle 还没开始，cooking 正在记录，finished 已结束
let nameChanged = false;     // 菜名改了但还没发给程序
let recordId = null;         // 刚存档的那条记录
let hasStandard = false;     // 这道菜有没有标准菜谱

// ---------- 和程序通信 ----------

async function sendName() {
  if (!nameChanged) return;
  nameChanged = false;
  const ok = await post("/api/name", { name: $("dishName").value });
  if (!ok) nameChanged = true;
}

// ---------- 更新页面 ----------

function render(state) {
  phase = state.phase;

  // 菜名：自己正在输入时不要覆盖
  if (!nameChanged && document.activeElement !== $("dishName")) {
    $("dishName").value = state.dish_name;
  }
  $("highSalt").hidden = !state.high_salt;

  $("mainButton").textContent = { idle: "开始", cooking: "结束", finished: "下一道菜" }[phase];
  $("cancelButton").hidden = phase !== "cooking";
  recordId = state.record_id;
  hasStandard = state.has_standard;
  $("standardButton").hidden = !state.can_set_standard;
  $("phase").textContent = { idle: "还没开始", cooking: "正在记录", finished: "已结束并保存" }[phase];
  // 厨师屏上点了“完成”，还在等瓶子放好
  if (state.waiting) $("phase").textContent = state.waiting.problems.join("；");

  renderDevice(state.device);
  renderDish(state, "放好调料瓶，点“开始”");
}

// ---------- 按钮 ----------

$("dishName").oninput = () => { nameChanged = true; };

$("mainButton").onclick = async () => {
  hideMessage();
  await sendName();
  await post({ idle: "/api/start", cooking: "/api/finish", finished: "/api/reset" }[phase]);
};

$("cancelButton").onclick = async () => {
  if (!confirm("这道菜的记录会作废，确定重来吗？")) return;
  hideMessage();
  await post("/api/reset");
};

$("standardButton").onclick = async () => {
  const name = $("dishName").value;
  if (hasStandard && !confirm(`“${name}”已经有标准菜谱，要用这一次替换吗？`)) return;
  await sendName();
  if (await post("/api/recipes/save", { record_id: recordId })) {
    showMessage(`已把这一次设为“${name}”的标准`, true);
    loadRecipeNames();
  }
};

// 菜名输入框的候选：已有的标准菜谱
async function loadRecipeNames() {
  const data = await getJson("/api/recipes");
  if (data) $("recipeNames").replaceChildren(...data.recipes.map((r) => new Option(r.name, r.name)));
}

loadRecipeNames();
refresh(render, sendName);
