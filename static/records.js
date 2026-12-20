// 菜品记录页面：查看、搜索、改名、设为标准、删除

let records = [];
let recipeNames = [];

async function load() {
  const data = await getJson("/api/recipes");
  if (!data) return;
  records = data.records;
  recipeNames = data.recipes.map((r) => r.name);
  render();
}

function render() {
  const word = $("search").value.trim();
  const shown = records.filter((r) => r.name.includes(word));
  $("count").textContent = `共 ${shown.length} 条`;
  $("empty").hidden = shown.length > 0;
  $("table").hidden = shown.length === 0;
  showEmpty($("empty"), records.length ? "没有找到这个菜名" : "还没有记录。在“称重”页面做完一道菜，点“结束”就会保存到这里。");
  if ($("deleteExamples")) $("deleteExamples").hidden = !records.some((r) => r.example);
  $("rows").replaceChildren(...shown.flatMap(createRows));
}

// 每条记录两行：一行是概要，一行是点“详情”才显示的占比图
function createRows(r) {
  const row = make("tr");
  const name = make("td", "", r.name || "没写菜名");
  if (r.example) name.append(make("span", "tag", "示例"));
  if (r.high_salt) name.append(make("span", "tag tag-warn", "⚠ 含高盐食材"));

  const { used, sorted, top } = describeRecord(r);

  const detail = make("tr", "detail");
  detail.hidden = true;
  const cell = make("td");
  cell.colSpan = 6;
  const bars = make("div", "detail-bars");
  drawBars(bars, sorted.map((i) => ({
    name: i.name, picture: true, size: i.percent, label: Math.round(i.percent) + "%",
    title: `${i.name}：用了 ${i.used_g} 克，带入钠 ${format(i.sodium_mg)} 毫克`,
  })));
  cell.append(bars);
  detail.append(cell);

  const actions = make("td", "actions");
  actions.append(
    makeButton("详情", () => { detail.hidden = !detail.hidden; }),
    makeButton("改名", () => rename(r)),
    makeButton("设为标准", () => setStandard(r)),
    makeButton("删除", () => remove(r)),
  );
  row.append(make("td", "", r.time.slice(0, 16)), name, make("td", "", used),
    make("td", "number", format(r.total_sodium_mg)), top, actions);
  return [row, detail];
}

async function rename(r) {
  const name = prompt("菜名：", r.name);
  if (name !== null && await post("/api/records/rename", { id: r.id, name })) load();
}

async function setStandard(r) {
  if (recipeNames.includes(r.name) && !confirm(`“${r.name}”已经有标准菜谱，要用这条记录替换吗？`)) return;
  if (await post("/api/recipes/save", { record_id: r.id })) {
    showMessage(`已把这条记录设为“${r.name}”的标准`, true);
    load();
  }
}

async function remove(r) {
  if (!confirm(`删除 ${r.time.slice(0, 16)} 的“${r.name || "没写菜名"}”？删除后不能恢复。`)) return;
  if (await post("/api/records/delete", { id: r.id })) load();
}

$("search").oninput = render;
if ($("addExamples")) {
  $("addExamples").onclick = async () => { if (await post("/api/records/examples")) load(); };
  $("deleteExamples").onclick = async () => { if (await post("/api/records/examples", { delete: true })) load(); };
}
load();
