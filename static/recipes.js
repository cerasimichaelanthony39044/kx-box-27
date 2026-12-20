// 标准菜谱页面：新建、修改、删除，以及和以前的记录对比

let data = { recipes: [], records: [], seasonings: [] };
let current = null;          // 正在编辑的菜谱名，"" 表示新建，null 表示没选
let totalNumber = 0;         // 第几次计算，用来丢掉过时的结果

async function load(select = current) {
  const result = await getJson("/api/recipes");
  if (!result) return;
  data = result;
  $("empty").hidden = data.recipes.length > 0;
  $("list").replaceChildren(...data.recipes.map((r) => {
    const button = makeButton(r.name, () => open(r.name));
    button.dataset.name = r.name;
    return button;
  }));
  open(select ?? data.recipes[0]?.name ?? null);
}

function open(name) {
  current = name;
  const recipe = data.recipes.find((r) => r.name === name);
  for (const b of $("list").children) b.setAttribute("aria-pressed", b.dataset.name === name);
  $("editor").hidden = name === null;
  $("delete").hidden = !recipe;
  $("recipeName").value = name ?? "";

  // 现在登记的调料，加上菜谱里有但已经换掉的调料
  const amounts = Object.fromEntries((recipe?.items ?? []).map((i) => [i.name, i.used_g]));
  const names = [...new Set([...data.seasonings.map((s) => s.name), ...Object.keys(amounts)])];
  $("amounts").replaceChildren(...names.map((n) => {
    const row = make("div", "form-row");
    const input = make("input");
    input.type = "number";
    input.min = 0;
    input.id = "amount-" + n;
    input.dataset.name = n;
    input.value = amounts[n] ?? 0;
    input.oninput = showTotal;
    const label = make("label", "", n);
    label.prepend(makePicture(n));
    label.htmlFor = input.id;
    row.append(label, input, make("span", "", "克"), make("span", "sodium small"));
    return row;
  }));
  showTotal();
  showHistory(recipe, names);
}

function readAmounts() {
  return Object.fromEntries([...$("amounts").querySelectorAll("input")].map((i) => [i.dataset.name, i.value === "" ? null : Number(i.value)]));
}

// 钠由 Python 计算，这里只负责显示
async function showTotal() {
  const number = ++totalNumber;
  let result;
  try {
    const response = await fetch("/api/recipes/sodium", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(readAmounts()),
    });
    result = await response.json();
  } catch {
    return;
  }
  if (number !== totalNumber) return;         // 已经又改了数字，这个结果过时了
  $("recipeTotal").textContent = format(result.total);
  for (const row of $("amounts").children) {
    const item = result.items.find((i) => i.name === row.querySelector("input").dataset.name);
    row.querySelector(".sodium").textContent = item ? `钠 ${format(item.sodium)} 毫克` : "这种调料已经不在登记里，没有计入";
  }
}

function showHistory(recipe, names) {
  $("history").hidden = !recipe;
  if (!recipe) return;
  const records = data.records.filter((r) => r.name === recipe.name);
  $("historyEmpty").hidden = records.length > 0;
  const head = make("tr");
  head.append(make("th", "", "时间"), ...names.map((n) => make("th", "", n)), make("th", "number", "钠合计（毫克）"));
  $("historyHead").replaceChildren(head);
  $("historyRows").replaceChildren(...records.map((r) => {
    const row = make("tr");
    const time = make("td", "", r.time.slice(0, 16));
    if (r.example) time.append(make("span", "tag", "示例"));
    row.append(time);
    for (const n of names) {
      const used = r.items.find((i) => i.name === n)?.used_g;
      const standard = recipe.items.find((i) => i.name === n)?.used_g;
      const cell = make("td", "", used === undefined ? "—" : `${used} 克`);
      if (used !== undefined && standard !== undefined) cell.append(make("span", "difference", describeDifference(used, standard)));
      row.append(cell);
    }
    row.append(make("td", "number", format(r.total_sodium_mg)));
    return row;
  }));
}

$("newRecipe").onclick = () => { open(""); $("recipeName").focus(); };

$("save").onclick = async () => {
  const name = $("recipeName").value.trim();
  if (name !== current && data.recipes.some((r) => r.name === name) && !confirm(`“${name}”已经有标准菜谱，要替换吗？`)) return;
  if (await post("/api/recipes/save", { name, old_name: current, amounts: readAmounts() })) {
    showMessage("已保存", true);
    load(name);
  }
};

$("delete").onclick = async () => {
  if (!confirm(`删除“${current}”的标准菜谱？以前的做菜记录不会删除。`)) return;
  if (await post("/api/recipes/delete", { name: current })) { current = null; load(); }
};

load();
