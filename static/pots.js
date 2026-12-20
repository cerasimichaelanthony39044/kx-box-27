// 今天小结和几锅对比。“小结对比”页面和厨师屏共用
// 数字和要说的话都由 Python 程序（compare.py）算好，这里只负责显示

const MAX_PICKED = 6;        // 一次最多选几锅，和 compare.py 里的一样
let potRange = 1;            // 看最近几天，0 表示全部
let potSummary = null;       // 程序发来的小结
let picked = [];             // 选中了哪几锅
let closePots = null;        // 在厨师屏上，点“返回”时要做的事
const RANGE_NAMES = { 1: "今天", 7: "最近 7 天", 0: "全部记录" };

// 厨师屏顶上写的标题
const potTitle = () => (!$("potCompare").hidden ? "几锅对比" : potRange === 1 ? "今天小结" : RANGE_NAMES[potRange]);

// ---------- 小结 ----------

async function openPots(close = null) {
  closePots = close;
  picked = [];
  showPotList();
  await loadPots(1);
}

async function loadPots(range) {
  const summary = await getJson("/api/summary?days=" + range);
  if (!summary) return;
  potRange = range;
  potSummary = summary;
  picked = picked.filter((id) => summary.records.some((r) => r.id === id));
  for (const b of document.querySelectorAll("[data-range]")) b.setAttribute("aria-pressed", Number(b.dataset.range) === range);

  $("potCount").textContent = summary.pots ? `${RANGE_NAMES[range]}：${summary.pots} 锅，${summary.dishes} 道菜` +
    (summary.pots > summary.records.length ? `，下面只列最近 ${summary.records.length} 锅` : "") + "。点一下就选中，选两锅以上可以对比" : "";
  $("potEmpty").hidden = summary.pots > 0;
  $("potUsed").hidden = $("potTable").hidden = summary.pots === 0;
  if (!summary.pots) showEmpty($("potEmpty"), range === 1 ? "今天还没有做完的菜，可以看最近 7 天的" : "这段时间还没有记录");

  $("potUsed").replaceChildren(...summary.used.map((u) => {
    const tile = make("div", "panel");
    const text = make("p");
    text.append(make("strong", "", format(u.grams)), " 克");
    tile.append(makePicture(u.name, ""), make("span", "", u.name + "一共"), text);
    return tile;
  }));
  renderPotRows();
}

function renderPotRows() {
  const { used, records } = potSummary;
  const head = make("tr");
  head.append(make("th", "pot-check"), make("th", "", "时间"), make("th", "", "菜名"),
    ...used.map((u) => make("th", "", u.name + "（克）")), make("th", "", "钠合计（毫克）"));
  $("potNames").replaceChildren(head);

  const gramsOf = (r, name) => r.items.find((i) => i.name === name)?.used_g;
  // 每一列各自比长短：这一列里最多的那锅占满
  const most = used.map((u) => Math.max(1, ...records.map((r) => gramsOf(r, u.name) ?? 0)));
  const mostTotal = Math.max(1, ...records.map((r) => r.total_sodium_mg));
  $("potRows").replaceChildren(...records.map((r) => {
    const row = make("tr");
    const button = makeButton("", () => pickPot(r.id), "pot-pick");
    button.setAttribute("aria-label", `选中 ${r.time.slice(5, 16)} 的${r.name || "没写菜名"}`);
    const check = make("td", "pot-check");
    check.append(button);
    row.append(check, make("td", "", potRange === 1 ? r.time.slice(11, 16) : r.time.slice(5, 16)), make("td", "pot-name", r.name || "没写菜名"),
      ...used.map((u, i) => makeBarCell(gramsOf(r, u.name), most[i])), makeBarCell(r.total_sodium_mg, mostTotal));
    row.dataset.id = r.id;
    row.onclick = (event) => { if (event.target !== button) pickPot(r.id); };
    return row;
  }));
  renderPicked();
}

// 表格里的一格：数字，下面一条细横条
function makeBarCell(value, most) {
  const cell = make("td", "pot-cell", value === undefined ? "未记录" : format(value));
  const bar = make("span", "pot-bar");
  bar.style.width = (value ?? 0) / most * 100 + "%";
  cell.append(bar);
  return cell;
}

function pickPot(id) {
  if (picked.includes(id)) picked = picked.filter((x) => x !== id);
  else if (picked.length < MAX_PICKED) picked.push(id);
  else showMessage(`一次最多对比 ${MAX_PICKED} 锅`);
  renderPicked();
}

function renderPicked() {
  for (const row of $("potRows").children) {
    const on = picked.includes(row.dataset.id);
    row.classList.toggle("is-picked", on);
    row.querySelector(".pot-pick").textContent = on ? "√" : "";
    row.querySelector(".pot-pick").setAttribute("aria-pressed", on);
  }
  const last = potSummary?.last_two;
  $("potClear").hidden = picked.length === 0;
  $("potGo").hidden = !potSummary?.pots;
  $("potGo").disabled = picked.length === 1 || (picked.length === 0 && !last);
  if (picked.length === 1) $("potGo").textContent = "再选一锅，就能对比";
  else if (picked.length) $("potGo").textContent = `对比选中的 ${picked.length} 锅`;
  else $("potGo").textContent = last ? `对比最近两锅${last.name}` : "选两锅，就能对比";
}

// ---------- 对比 ----------

async function comparePots() {
  const ids = picked.length ? picked : potSummary.last_two.ids;
  const c = await getJson("/api/compare?ids=" + ids.join(","));
  if (!c) return;
  if (c.problem) {
    await loadPots(potRange);
    return showMessage(c.problem);
  }

  const { pots, kind } = c;
  const two = kind === "two", mixed = kind === "mixed";
  $("potLabel").textContent = two ? `${pots[0].name}：第二锅比第一锅，调料带入的钠` : mixed ? `选中的 ${pots.length} 锅` : `${pots[0].name}，${pots.length} 锅`;
  $("potHeadline").textContent = c.headline;
  $("potHeadline").classList.toggle("is-long", !two);
  $("potReason").textContent = c.reason;

  // 右上：同一道菜比钠合计；不是同一道菜，只看各自的钠最多来自哪种
  const shortNames = pots.map((p, i) => (two ? ["第一锅", "第二锅"][i] : mixed ? p.name : `第 ${i + 1} 锅`));
  const names = pots.map((p, i) => shortNames[i] + " " + p.time);
  const mostTotal = Math.max(1, ...pots.map((p) => p.total));
  $("potTotalsTitle").textContent = mixed ? "每一锅的钠最多来自" : "调料带入的钠合计（毫克）";
  drawBars($("potTotals"), pots.map((p, i) => ({
    name: names[i], top: false, size: mixed ? p.top?.percent ?? 0 : p.total / mostTotal * 100,
    label: mixed ? (p.top ? `${p.top.name} ${Math.round(p.top.percent)}%` : "—") : format(p.total),
    title: `${names[i]}：钠合计 ${format(p.total)} 毫克`,
  })));

  $("potChanges").hidden = !two;
  $("potPanels").hidden = two;
  $("potCompare").classList.toggle("is-many", pots.length > 4);      // 锅数多时，字小一点才放得下
  if (two) drawChanges(c.rows);
  else drawPanels(c, shortNames);
  $("potAdvice").hidden = !c.advice;
  $("potAdviceText").textContent = c.advice;
  $("potNote").textContent = mixed ? "" : "每锅分量差不多才能这样比。分量不一样，合计不能直接比";

  $("potList").hidden = true;
  $("potCompare").hidden = false;
  $("potClear").hidden = $("potGo").hidden = true;
  $("potBack").hidden = false;
}

// 两锅：中间一条线，少了往左，多了往右，长短是钠的毫克数
function drawChanges(rows) {
  const most = Math.max(1, ...rows.map((r) => Math.abs(r.more_mg)));
  const head = make("div", "change-row change-head");
  head.append(make("span", "", "用量（克）"), make("span", "", "← 第二锅少带入的钠"), make("span", "", "第二锅多带入的钠 →"));
  $("potChanges").replaceChildren(head, ...rows.map((r, i) => {
    const row = make("div", "change-row" + (i === 0 && r.more_mg ? " is-top" : ""));
    const name = make("span", "change-name", r.name);
    name.prepend(makePicture(r.name));
    const grams = make("span", "change-grams", `${format(r.grams[0])} → ${format(r.grams[1])}`);
    const less = make("span", "change-side is-less"), more = make("span", "change-side");
    const bar = make("span", "bar-fill");
    bar.style.width = `calc((100% - 8em) * ${Math.abs(r.more_mg) / most})`;
    const text = make("span", "bar-percent", r.more_mg ? `${r.more_mg < 0 ? "少" : "多"} ${format(Math.abs(r.more_mg))} 毫克` : "没变");
    (r.more_mg < 0 ? less : more).append(...(r.more_mg ? [bar, text] : [text]));
    row.append(name, grams, less, more);
    row.title = `${r.name}：${r.grams[0]} 克 → ${r.grams[1]} 克，钠 ${format(r.sodium[0])} → ${format(r.sodium[1])} 毫克`;
    return row;
  }));
}

// 三锅以上，或者不是同一道菜：每种调料一块，里面每锅一条
function drawPanels(c, names) {
  $("potPanels").replaceChildren(...c.rows.map((r) => {
    const panel = make("div", "panel");
    const title = make("h2", "", `${r.name}（克）`);
    title.prepend(makePicture(r.name));
    if (r.middle !== undefined) title.append(make("span", "small", ` 中间值 ${r.middle}`));
    const most = Math.max(1, ...r.grams.map((g) => g ?? 0));
    const barBox = make("div", "bars");
    drawBars(barBox, r.grams.map((g, i) => ({
      name: names[i], size: (g ?? 0) / most * 100, label: g === null ? "未记录" : format(g),
      top: c.farthest?.name === r.name && c.farthest.pot === i,
      title: `${names[i]}：${r.name} ${g === null ? "未记录" : g + " 克"}`,
    })));
    panel.append(title, barBox);
    return panel;
  }));
}

// ---------- 按钮 ----------

function showPotList() {
  $("potCompare").hidden = true;
  $("potList").hidden = false;
  $("potBack").hidden = !closePots;
  renderPicked();
}

$("potBack").onclick = () => ($("potList").hidden ? showPotList() : closePots());
$("potClear").onclick = () => { picked = []; renderPicked(); };
$("potGo").onclick = comparePots;
// 电脑上这一页可能早就开着，切回来时重新读一次，才看得到刚做完的菜
window.addEventListener("focus", () => { if (potSummary && !$("potList").hidden) loadPots(potRange); });
for (const b of document.querySelectorAll("[data-range]")) b.onclick = () => loadPots(Number(b.dataset.range));
