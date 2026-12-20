// 硬件监测页面：四条重量曲线和原始读数。曲线显示最近约 30 秒

const POINTS = 300;          // 曲线上最多几个点
const SHOWN_LINES = 40;      // 右边显示最近几行原始读数
const W = 600, H = 100;      // 曲线图内部的坐标大小

const charts = [];           // 每个秤一张图
let after = 0;               // 已经收到第几行
let lines = [];

function createChart(name) {
  const panel = make("div", "panel chart-panel");
  const head = make("p", "chart-head");
  const value = make("strong", "big-number");
  const title = make("span", "", name);
  title.prepend(makePicture(name));
  head.append(title, value);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("preserveAspectRatio", "none");
  const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  svg.append(line);
  const range = make("div", "chart-range");
  const high = make("span"), low = make("span");
  range.append(high, low);
  const body = make("div", "chart-body");
  const plot = make("div", "chart-plot");
  plot.append(svg);
  body.append(range, plot);
  panel.append(head, body);
  $("charts").append(panel);
  return { value, line, high, low, points: [] };
}

function drawChart(chart, unit) {
  if (!chart.points.length) return;
  // 上下范围跟着数据走，但至少留 20 的高度，免得把微小波动放得太大
  let low = Math.min(...chart.points), high = Math.max(...chart.points);
  const extra = Math.max(0, 20 - (high - low)) / 2 + (high - low) * 0.08;
  low -= extra;
  high += extra;
  const step = W / (POINTS - 1), start = POINTS - chart.points.length;
  chart.line.setAttribute("points", chart.points.map((v, i) => `${((start + i) * step).toFixed(1)},${(H - (v - low) / (high - low) * H).toFixed(1)}`).join(" "));
  chart.value.textContent = format(chart.points.at(-1)) + unit;
  chart.high.textContent = format(high);
  chart.low.textContent = format(low);
}

async function refresh() {
  try {
    const response = await fetch("/api/hardware?after=" + after, { signal: AbortSignal.timeout(2000) });
    render(await response.json());
    document.body.classList.remove("offline");
  } catch {
    $("device").textContent = "⚠ 和程序断开了";
    document.body.classList.add("offline");
  }
  setTimeout(refresh, 200);
}

function render(data) {
  $("device").textContent = (data.device.ok ? "" : "⚠ ") + data.device.text;
  $("device").classList.toggle("is-warn", !data.device.ok);
  $("rate").textContent = data.rate;
  $("count").textContent = format(data.count);
  if (data.count < after) { location.reload(); return; }      // 程序重启过，重新开始
  if (!charts.length) charts.push(...data.names.map(createChart));
  if (!data.lines.length) return;

  after = data.lines.at(-1).n;
  lines = [...lines, ...data.lines.map((x) => x.line)].slice(-SHOWN_LINES);
  $("lines").textContent = lines.join("\n");
  $("lines").scrollTop = $("lines").scrollHeight;             // 最新的一行在最下面
  charts.forEach((chart, i) => {
    // 还没校准时没有克数，先画原始读数
    const calibrated = data.lines.at(-1).weights[i] !== null;
    for (const x of data.lines) {
      const value = calibrated ? x.weights[i] : JSON.parse(x.line).raw[i];
      if (typeof value === "number") chart.points.push(value);
    }
    if (chart.calibrated !== calibrated) chart.points = chart.points.slice(-1);      // 刚校准完，单位变了
    chart.calibrated = calibrated;
    chart.points = chart.points.slice(-POINTS);
    drawChart(chart, calibrated ? " 克" : "");
  });
}

refresh();
