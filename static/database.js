// 数据库页面：看数据写进数据库，也可以现场写 SQL 查询。只能查，不能改

// 准备好的查询，点一下就填进输入框。也可以照着自己敲
const PRESETS = [
  ["哪种调料带入的钠最多", "SELECT 调料, SUM(用量克) AS 克, SUM(钠毫克) AS 钠 FROM 用料 GROUP BY 调料 ORDER BY 钠 DESC"],
  ["每道菜的钠", "SELECT 时间, 菜名, 总钠毫克 FROM 菜品 ORDER BY 时间 DESC LIMIT 5"],
  ["盐只占钠的多少", "SELECT 菜名, 用量克 AS 盐克数, 钠毫克 AS 盐带入的钠, 占比 FROM 用料 JOIN 菜品 ON 编号 = 菜品编号 WHERE 调料 = '盐' ORDER BY 时间 DESC LIMIT 5"],
  ["标准菜谱", "SELECT 菜名, 调料, 用量克 FROM 标准菜谱"],
];

let lastLog = null;          // 上次看到的最后一条流水，新来的行闪一下
let lastStatement = 0;

async function refresh() {
  try {
    const response = await fetch("/api/database", { signal: AbortSignal.timeout(2000) });
    render(await response.json());
  } catch {
    $("device").textContent = "⚠ 和程序断开了";
  }
  setTimeout(refresh, 400);
}

function render(data) {
  $("tables").replaceChildren(...data.tables.map((t) => {
    const tag = make("span", "table-count", t.name + " ");
    tag.append(make("strong", "big-number", t.count), " 行");
    return tag;
  }));

  const newest = data.log[0]?.序号 ?? 0;
  if (newest !== lastLog) {
    $("logEmpty").hidden = data.log.length > 0;
    $("log").replaceChildren(...data.log.map((r) => {
      const row = make("tr", lastLog !== null && r.序号 > lastLog ? "is-new" : "");
      const name = make("td", "", r.调料);
      name.prepend(makePicture(r.调料));
      row.append(make("td", "", r.序号), make("td", "", r.时间.slice(11)), make("td", "", r.菜名), name,
        make("td", "number", (r.变化克 > 0 ? "+" : "") + r.变化克), make("td", "number", (r.钠毫克 > 0 ? "+" : "") + format(r.钠毫克)));
      return row;
    }));
    lastLog = newest;
  }

  const newestStatement = data.statements.at(-1)?.n ?? 0;
  if (newestStatement !== lastStatement) {
    $("statements").textContent = data.statements.map((s) => `${s.time}  ${s.sql};`).join("\n");
    $("statements").scrollTop = $("statements").scrollHeight;
    lastStatement = newestStatement;
  }
}

async function runQuery() {
  let result;
  try {
    const response = await fetch("/api/database/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sql: $("sql").value }),
    });
    result = await response.json();
  } catch {
    showMessage("查询没有成功，请检查程序是否还在运行");
    return;
  }
  $("queryInfo").textContent = result.problem ? "⚠ " + result.problem : `查到 ${result.rows.length} 行，用时 ${result.ms} 毫秒`;
  const head = make("tr");
  head.append(...result.columns.map((c) => make("th", "", c)));
  $("resultHead").replaceChildren(head);
  $("resultRows").replaceChildren(...result.rows.map((r) => {
    const row = make("tr");
    row.append(...r.map((v) => make("td", "", v ?? "—")));
    return row;
  }));
}

$("queryInfo").before(...PRESETS.map(([name, sql]) => makeButton(name, () => { $("sql").value = sql; runQuery(); })));
$("run").onclick = runQuery;
$("sql").onkeydown = (event) => { if (event.ctrlKey && event.key === "Enter") runQuery(); };
refresh();
