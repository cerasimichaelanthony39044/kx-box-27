// 整机测试页面：一道道显示误差。误差由 Python 计算，这里只负责显示

const ROWS = 3;              // 表格里显示最近几道
let shown = -1;              // 已经显示到第几道

const percent = (value) => (value > 0 ? "+" : "") + value.toFixed(2) + "%";

async function refresh() {
  try {
    const response = await fetch("/api/selftest", { signal: AbortSignal.timeout(2000) });
    render(await response.json());
  } catch {
    $("device").textContent = "⚠ 和程序断开了";
  }
  setTimeout(refresh, 300);
}

function render(data) {
  $("start").disabled = data.running;
  $("start").textContent = data.running ? "正在测试……" : data.done ? "再测一次" : "开始测试";
  if (data.done === shown) return;
  shown = data.done;
  $("done").textContent = data.done;
  $("all").textContent = data.total;
  $("average").textContent = data.done ? data.average_error.toFixed(2) + "%" : "—";
  $("max").textContent = data.done ? data.max_error.toFixed(2) + "%" : "—";
  $("topOk").textContent = data.done ? `${data.top_ok} / ${data.done}` : "—";

  // 误差图：上下范围一样大，0 在正中间
  const limit = Math.max(1, Math.ceil(data.max_error));
  $("high").textContent = `+${limit}%`;
  $("low").textContent = `-${limit}%`;
  $("bars").replaceChildren(...data.results.map((r, i) => {
    const bar = make("span", r.error < 0 ? "is-less" : "");
    bar.style.width = `calc(${100 / data.total}% - 2px)`;
    bar.style.height = `${Math.max(1, Math.abs(r.error) / limit * 50)}%`;
    bar.style.left = `${i / data.total * 100}%`;
    bar.title = `第 ${i + 1} 道：误差 ${percent(r.error)}`;
    return bar;
  }));

  $("rows").replaceChildren(...data.results.map((r, i) => [r, i + 1]).slice(-ROWS).reverse().map(([r, number]) => {
    const row = make("tr");
    const top = make("td", "", r.top);
    top.prepend(makePicture(r.top));
    const good = r.top_ok && !r.problems.length;
    row.append(make("td", "", number), make("td", "number", format(r.real)), make("td", "number", format(r.measured)),
      make("td", "number", percent(r.error)), top, make("td", "", good ? "√ 通过" : "⚠ " + (r.problems.join("；") || "最多的调料判断错了")));
    return row;
  }));
}

$("start").onclick = () => post("/api/selftest/start");
refresh();
