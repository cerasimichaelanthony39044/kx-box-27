// 统计页面。数字都由 Python 算好，这里只负责显示

const MAX_DISHES = 5;        // 最多显示几道菜

async function load(days) {
  for (const b of document.querySelectorAll("[data-days]")) b.setAttribute("aria-pressed", Number(b.dataset.days) === days);
  const s = await getJson("/api/stats?days=" + days);
  if (!s) return;
  $("empty").hidden = s.count > 0;
  $("content").hidden = s.count === 0;
  $("exampleNote").textContent = s.examples ? `其中 ${s.examples} 条是示例，不是真的做过的菜` : "";
  if (!s.count) {
    showEmpty($("empty"), "这段时间还没有记录");
    return;
  }

  $("count").textContent = s.count;
  $("average").textContent = format(s.average);
  const top = s.seasonings[0];
  $("topPicture").src = pictureUrl(top.name);
  $("top").textContent = s.total ? `${top.name} ${Math.round(top.percent)}%` : "—";

  drawBars($("seasoningBars"), s.seasonings.map((x) => ({
    name: x.name, picture: true, size: x.percent, label: Math.round(x.percent) + "%",
    title: `${x.name}：一共带入钠 ${format(x.sodium)} 毫克，占 ${x.percent.toFixed(1)}%`,
  })));
  const most = s.dishes[0].average || 1;
  drawBars($("dishBars"), s.dishes.slice(0, MAX_DISHES).map((x) => ({
    name: x.name, size: x.average / most * 100, label: format(x.average),
    title: `${x.name}：做过 ${x.count} 次，平均每次 ${format(x.average)} 毫克`,
  })));

  $("recent").replaceChildren(...s.recent.map((r) => {
    const row = make("tr");
    const { used, top } = describeRecord(r);
    const name = make("td", "", r.name || "没写菜名");
    if (r.example) name.append(make("span", "tag", "示例"));
    row.append(make("td", "", r.time.slice(0, 16)), name, make("td", "", used),
      make("td", "number", format(r.total_sodium_mg)), top);
    return row;
  }));
}

for (const b of document.querySelectorAll("[data-days]")) b.onclick = () => load(Number(b.dataset.days));
load(7);
