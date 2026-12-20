// 厨师屏：先选菜，确认后放调料，点“完成”或者选下一道菜就存档
// 存档、等瓶子放好、计时提醒都由 Python 程序做，这里只负责显示和按钮

let state = null;            // 程序最近一次发来的数据
let picking = "";            // 正在选菜的原因："next" 选下一道，"rename" 改菜名，"" 没在选
let chosen = "";             // 等待确认的菜名，"" 表示要自己输入
let lookingPots = false;     // 正在看小结和对比

// ---------- 更新页面 ----------

function render(newState) {
  state = newState;
  const { phase, waiting } = state;
  if (phase === "cooking" || waiting) lookingPots = false;      // 开始做菜了，马上回到做菜的画面
  const showMenu = !lookingPots && (picking !== "" || (phase === "idle" && !waiting));
  if (showMenu && $("menuView").hidden) loadMenu();     // 刚切换到选菜，重新读一次菜单
  $("menuView").hidden = !showMenu;
  $("potsView").hidden = !lookingPots;
  $("dishView").hidden = showMenu || lookingPots;

  $("title").textContent = lookingPots ? potTitle() : showMenu
    ? { next: "选下一道菜", rename: "改成哪道菜？", "": "先选一道菜" }[picking]
    : state.dish_name || waiting?.next || "没写菜名";
  $("phase").textContent = lookingPots ? "" : showMenu
    ? { next: phase === "cooking" ? `选好后，“${state.dish_name}”会自动存档` : "", rename: "已经称好的用量会保留", "": "" }[picking]
    : { idle: "准备开始", cooking: "正在记录", finished: "做完了，已存档" }[phase];
  renderDevice(state.device);

  // 选菜页面
  const last = state.last_dish;
  $("lastDish").hidden = !last || phase === "cooking";
  if (last) $("lastDish").textContent = describeLastDish(last);
  $("back").hidden = picking === "";
  $("back").textContent = phase === "finished" ? "返回，看结果" : "返回，接着做";
  $("menuPots").hidden = phase === "cooking";
  const lifted = state.channels.filter((c) => c.lifted).map((c) => c.name);
  $("notChosen").hidden = phase === "cooking" || lifted.length === 0;
  $("notChosen").textContent = `还没选菜。请先把${lifted.join("、")}放回秤上，选好菜再放调料`;

  // 看结果、看小结时拿起瓶子：这时没在记录，在最上面提醒，不打断正在看的内容
  const notRecording = lifted.length > 0 && phase !== "cooking" && !waiting && !showMenu;
  $("notRecording").hidden = !notRecording;
  $("notRecording").textContent = `⚠ 现在没有记录用量，请先放回${lifted.join("、")}`;

  // 放调料和看结果的页面
  renderDish(state, "马上开始");
  $("highSalt").hidden = showMenu || lookingPots || notRecording || !state.high_salt;
  $("waiting").hidden = !waiting;
  $("dishButtons").hidden = Boolean(waiting);
  if (waiting) {
    $("waitingText").textContent = waiting.problems.join("；") || "马上就好";
    $("waitingNext").textContent = waiting.next ? `放好后自动开始“${waiting.next}”` : "放好后自动完成";
  }
  $("done").hidden = $("rename").hidden = phase !== "cooking";
  $("dishPots").hidden = phase !== "finished";
  $("next").classList.toggle("primary", phase === "finished");

  // 提醒：已经弹出别的窗口时先不打扰
  if (state.remind && !showMenu && !$("remindDialog").open) $("remindDialog").showModal();
  if (!state.remind && $("remindDialog").open) $("remindDialog").close();
}

function describeLastDish(last) {
  const top = last.top ? `，最多来自${last.top.name}，占 ${Math.round(last.top.percent)}%` : "";
  return `上一道：${last.name || "没写菜名"}，调料带入的钠 ${format(last.total)} 毫克${top}`;
}

// ---------- 选菜 ----------

async function loadMenu() {
  const dishes = await getJson("/api/menu");
  if (!dishes) return;
  const buttons = dishes.map((dish) => {
    const button = makeButton("", () => askConfirm(dish));
    button.append(make("strong", "", dish.name));
    if (dish.high_salt) button.append(make("span", "", "⚠ 含高盐食材"));
    else if (dish.standard.length) button.append(make("span", "", "有标准用量"));
    return button;
  });
  buttons.push(makeButton("＋ 菜单里没有", () => askConfirm({ name: "", high_salt: false, standard: [] }), "other"));
  $("menu").replaceChildren(...buttons);
}

function askConfirm(dish) {
  chosen = dish.name;
  $("confirmName").textContent = chosen || "写上菜名";
  $("otherName").hidden = chosen !== "";
  $("otherName").value = "";
  $("confirmSalt").hidden = !dish.high_salt;
  const standard = dish.standard.filter((i) => i.used_g > 0).map((i) => `${i.name} ${i.used_g} 克`).join("，");
  $("confirmText").textContent = standard ? "标准用量：" + standard : "";
  $("confirmOk").textContent = picking === "rename" ? "改成这道菜" : "确认，开始放调料";
  $("confirmDialog").showModal();
}

$("confirmOk").onclick = async () => {
  const name = chosen || $("otherName").value.trim();
  if (!name) return $("otherName").focus();
  $("confirmDialog").close();
  hideMessage();
  if (await post(picking === "rename" ? "/api/name" : "/api/chef/choose", { name })) picking = "";
};

$("confirmBack").onclick = () => $("confirmDialog").close();
$("back").onclick = () => { picking = ""; };

// ---------- 放调料 ----------

$("next").onclick = () => { picking = "next"; };
$("rename").onclick = () => { picking = "rename"; };
for (const b of document.querySelectorAll(".open-pots")) b.onclick = () => {
  lookingPots = true;
  openPots(() => { lookingPots = false; });
};
$("done").onclick = () => post("/api/chef/done");
$("cancelWaiting").onclick = () => post("/api/chef/cancel");
$("stillCooking").onclick = () => post("/api/chef/still");
$("remindDone").onclick = () => post("/api/chef/done");
$("remindDialog").oncancel = (event) => event.preventDefault();     // 必须选一个，不能按 Esc 关掉

$("fullscreen").onclick = () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen();
};

refresh(render);
