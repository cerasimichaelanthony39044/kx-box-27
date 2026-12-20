// 更新页面：检查新版、更新、退回上一版

const WAIT_SECONDS = 180;        // 重启时最多等多久。新版要装新工具时会慢一些

function render(s) {
  $("current").textContent = s.current.version;
  $("title").textContent = s.news.length ? `有新版 ${s.news[0].version}` : s.checked ? "已经是最新版" : "还没检查过有没有新版";
  // 有新版时写新版改了什么，没有时写现在这一版改了什么
  $("news").replaceChildren(...(s.news.length ? s.news : [s.current]).map((v) => {
    const block = make("div");
    const list = make("ul");
    list.append(...v.news.map((text) => make("li", "", text)));
    block.append(make("p", "", `${v.version} 版（${v.date}）改了什么：`), list);
    return block;
  }));
  $("install").hidden = !s.news.length;
  $("undo").hidden = !s.can_undo;
}

function setBusy(text) {
  for (const id of ["install", "check", "undo"]) $(id).disabled = Boolean(text);
  if (text) $("title").textContent = text;
}

async function load() {
  const s = await getJson("/api/update");
  if (s) render(s);
  return s;
}

async function check() {
  setBusy("正在检查……");
  await post("/api/update/check");
  setBusy("");
  await load();
}

// 程序正在重启，等它回来
async function waitRestart(old) {
  for (let i = 0; i < WAIT_SECONDS; i++) {
    await new Promise((done) => setTimeout(done, 1000));
    try {
      const s = await (await fetch("/api/update")).json();
      if (s.started === old.started) continue;             // 还没关掉，再等等
      sessionStorage.setItem("updated", s.current.version === old.current.version ? "" : s.current.version);
      location.reload();
      return;
    } catch { /* 还没启动好，再等等 */ }
  }
  setBusy("");
  $("title").textContent = "没有自动重启";
  showMessage("请关掉黑色窗口，再双击原来的图标启动");
}

async function change(url, text) {
  const old = await load();
  if (!old) return;
  setBusy(text);
  if (await post(url)) {
    setBusy("正在重启……");
    await waitRestart(old);
  } else {
    setBusy("");
    await load();
  }
}

$("check").onclick = check;
$("install").onclick = () => change("/api/update/install", "正在下载……");
$("undo").onclick = () => {
  if (confirm("退回更新之前的版本？登记的调料和菜品记录不会变。")) change("/api/update/undo", "正在退回……");
};

// 重启之后，说一下结果
const updated = sessionStorage.getItem("updated");
sessionStorage.removeItem("updated");
load().then((s) => {
  if (updated) showMessage(`换好了，现在是 ${updated} 版`, true);
  else if (updated === "") showMessage("新版打不开，已经自动退回原来的版本");
  if (s && !s.checked) check();
});
