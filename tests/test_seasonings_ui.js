// Node 22+，运行 node --test tests/test_seasonings_ui.js。无需摄像头、照片或服务器。
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const vm = require("node:vm");
const tick = () => new Promise(resolve => setImmediate(resolve));
const response = (data, status = 200) => ({ ok: true, status, json: async () => data });

class Element extends EventTarget {
  children = [];
  classList = Object.assign(new Set(), {
    toggle(key, on) { if (on) this.add(key); else this.delete(key); },
    remove(...keys) { keys.forEach(k => this.delete(k)); },
  });
  set value(v) { this.text = String(v); }
  get value() { return this.text ?? ""; }
  setAttribute(key, value) { this[key] = value; }
  removeAttribute(key) { delete this[key]; }
  replaceChildren(...items) { this.children = items; }
  prepend(item) { this.children.unshift(item); }
  append(item) { this.children.push(item); }
  getContext() { return { drawImage: image => { this.image = image; } }; }
  async toBlob(done) {
    await this.image.encode.promise;
    done(new Blob([this.image.id], { type: "image/jpeg" }));
  }
}

// 分别控制解码、压缩和服务器返回的先后顺序，即使浏览器取消了请求，也模拟旧结果迟到。
async function page(route = () => undefined) {
  const elements = {}, photos = new Map();
  const window = new EventTarget();
  const get = id => elements[id] ??= new Element();
  const document = {
    getElementById: id => id === "hasNew" ? null : get(id),
    querySelector: get, createElement: () => new Element(),
  };
  const seasonings = [
    { channel: 0, name: "盐", unit: "100g", sodium_mg: 39000 },
    { channel: 1, name: "鸡精", unit: "100g", sodium_mg: 19000 },
    { channel: 2, name: "生抽", unit: "100ml", sodium_mg: 6000, density: 1.15, density_measured: true },
    { channel: 3, name: "蚝油", unit: "100g", sodium_mg: 4000 },
  ];
  async function fetch(url, options = {}) {
    if (url !== "/api/label") return route(url, options) ?? response(url === "/api/seasonings" ? seasonings : {});
    const id = await options.body.get("photo").text();
    const photo = photos.get(id);
    photo.sent = true;
    photo.async = options.body.get("async");
    const result = await photo.reply.promise;
    return response(result, result.job ? 202 : 200);
  }
  // 使用可控的时钟，区分 100 毫秒轮询、手机查询和每张照片独立的 3 秒计时。
  let now = 0;
  const timers = new Map();
  const cancel = fn => timers.delete(fn);
  async function advance(ms) {
    const end = now + ms;
    await tick();
    while (timers.size) {
      const [fn, timer] = [...timers].sort((a, b) => a[1].at - b[1].at)[0];
      if (timer.at > end) break;
      now = timer.at;
      if (timer.repeat) timer.at += timer.repeat;
      else cancel(fn);
      fn();
      await tick();
    }
    now = end;
  }
  const context = vm.createContext({
    window, document, fetch, FormData, URL, AbortController, clearTimeout: cancel, clearInterval: cancel,
    setTimeout(fn, ms) { timers.set(fn, { at: now + ms }); return fn; },
    setInterval(fn, ms) { timers.set(fn, { at: now + ms, repeat: ms }); return fn; },
    createImageBitmap: async photo => { await photo.decode.promise; return photo; },
  });
  for (const script of ["common.js", "seasonings.js"]) {
    vm.runInContext(readFileSync(join(__dirname, "../static", script), "utf8"), context, { filename: script });
  }
  await tick();
  function picture(id, pause) {
    const photo = { id, width: 40, height: 50, close() {}, reply: Promise.withResolvers() };
    for (const stage of ["decode", "encode"]) {
      photo[stage] = Promise.withResolvers();
      if (stage !== pause) photo[stage].resolve();
    }
    photos.set(id, photo);
    return photo;
  }
  function select(id, pause) {
    const photo = picture(id, pause);
    elements.photo.files = [photo];
    elements.photo.onchange();
    return photo;
  }
  function changeMode(mode) {
    elements.photoMode.value = mode;
    elements.photoMode.onchange();
  }
  return { select, picture, advance, changeMode, window, el: elements };
}

async function ocrPage(route) {
  const p = await page(route);
  p.changeMode("ocr");
  return p;
}

const result = sodium_mg => ({ sodium_mg, line: String(sodium_mg), basis: "serving_ml", amount: 15 });

function fields(el) {
  return [el.sodium.value, el.unit.value, el.serving.value, el.servingUnit.value];
}

test("进入和后退都按名称选中生抽，传图前不改已存数据", async () => {
  const { el, window, advance, changeMode } = await page();
  await advance(5000);
  assert.equal(el.name.value, "生抽");
  assert.equal(el.tabs.children[2]["aria-pressed"], true);
  assert.deepEqual(fields(el), ["6000", "100ml", "", "g"]);
  changeMode("ocr");
  el.tabs.children[0].onclick();
  window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
  assert.equal(el.name.value, "生抽");
  assert.equal(el.photoMode.value, "demo");
  assert.equal(el.photoMode.hidden, false);
});

test("生抽演示从图片就绪计时，满 3 秒才填每份 10 毫升、钠 707 毫克，只在确认时保存", async () => {
  let saved;
  const { el, select, advance } = await page((url, options) => {
    if (url === "/api/seasonings/save") {
      saved = JSON.parse(options.body);
      return response({ ok: true });
    }
  });
  const a = select("A", "decode");
  await advance(4000);
  assert.deepEqual(fields(el), ["", "", "", "g"]);
  a.decode.resolve();
  await advance(2999);
  assert.ok(!a.sent && !el.preview.hidden && el.save.disabled);
  assert.equal(el.sodium.value, "");
  await advance(1);
  assert.deepEqual(fields(el), ["707", "serving", "10", "ml"]);
  assert.ok(!el.servingRow.hidden && !el.densityRows.hidden && !el.save.disabled);
  assert.ok(!el.found && el.message.hidden && !saved);
  await el.save.onclick();
  assert.deepEqual(saved, { channel: 2, name: "生抽", sodium_mg: "707", unit: "serving",
    serving_g: null, serving_ml: "10", density: "1.15", density_measured: true });
});

test("演示换图清空旧值并重新计时，手填、切换模式或调料都取消旧任务", async () => {
  const { select, el, advance, changeMode } = await page();
  select("A");
  await advance(3000);
  select("B");
  assert.deepEqual(fields(el), ["", "", "", "g"]);
  await advance(2800);
  select("C");
  await advance(2999);
  assert.ok(el.save.disabled && el.sodium.value === "");
  el.sodium.value = "369";
  el.sodium.dispatchEvent(new Event("input"));
  await advance(1);
  assert.equal(el.sodium.value, "369");
  select("D");
  await advance(100);
  changeMode("ocr");
  await advance(3000);
  assert.equal(el.sodium.value, "6000");
  changeMode("demo");
  select("E");
  await advance(100);
  el.tabs.children[0].onclick();
  assert.ok(el.photoMode.hidden);
  const salt = select("salt");
  salt.reply.resolve({ sodium_mg: 39300, basis: "100g" });
  await advance(3000);
  assert.ok(salt.sent);
  assert.deepEqual(fields(el), ["39300", "100g", "", "g"]);
});

test("手机传图和摄像头拍照走同一个生抽预设，沿用密度，无密度时给默认值", async () => {
  let number = 0;
  const { el, picture, advance } = await page(url => {
    if (url === "/api/seasonings") return response([{ name: "海天生抽", unit: "100g", sodium_mg: 50 }]);
    if (url === "/api/phone/status") return response({ running: true, opened: 1, number });
    if (url === "/api/phone/photo/1") return { ok: true, blob: async () => phone };
  });
  const phone = picture("phone-demo");
  number++;
  await advance(3999);
  assert.ok(!phone.sent && el.save.disabled && !el.sodium.value);
  await advance(1);
  assert.deepEqual(fields(el), ["707", "serving", "10", "ml"]);
  assert.ok(el.density.value === "1.15" && !el.measured.checked);
  el.video = Object.assign(picture("camera-demo"), { videoWidth: 1280, videoHeight: 720 });
  el.shoot.onclick();
  await advance(2999);
  assert.ok(!el.video.sent && el.save.disabled && !el.sodium.value);
  await advance(1);
  assert.deepEqual(fields(el), ["707", "serving", "10", "ml"]);
});

test("没有生抽或把生抽改名为其他调料时，取照片里的数据", async () => {
  const noSoy = await page(url => {
    if (url === "/api/seasonings") return response([{ name: "盐", unit: "100g", sodium_mg: 39000 }]);
  });
  const renamed = await page();
  renamed.el.name.value = "老抽";
  renamed.el.name.dispatchEvent(new Event("input"));
  for (const { el, select, advance } of [noSoy, renamed]) {
    assert.ok(el.photoMode.hidden);
    const photo = select("label");
    photo.reply.resolve({ sodium_mg: 3721, basis: "100g" });
    await advance(3000);
    assert.ok(photo.sent);
    assert.deepEqual(fields(el), ["3721", "100g", "", "g"]);
  }
});

test("损坏的图片不能触发演示填表", async () => {
  const { select, advance, el } = await page();
  select("bad", "decode").decode.reject(new Error("图片损坏"));
  await advance(5000);
  assert.deepEqual(fields(el), ["", "", "", "g"]);
  assert.ok(!el.save.disabled && el.preview.hidden && !el.found && el.message.hidden);
});

test("选新照片立即清空上次的数字，保留名称和实测密度，识别全程没有提示", async () => {
  const { select, advance, el } = await ocrPage();
  select("A").reply.resolve({ ...result(700), warning: "上次的警告" });
  await advance(3000);
  assert.equal(el.sodium.value, "700");
  assert.equal(el.found, undefined);
  const b = select("B", "decode");
  assert.deepEqual([el.sodium.value, el.unit.value, el.serving.value], ["", "", ""]);
  assert.ok(el.preview.hidden && el.save.disabled);
  assert.deepEqual([el.name.value, el.density.value, el.measured.checked], ["生抽", "1.15", true]);
  b.decode.resolve();
  b.reply.resolve({ ...result(800), inferred: true });
  await advance(3000);
  assert.equal(el.sodium.value, "800");
  assert.ok(!el.save.disabled && !el.found && el.message.hidden);
});

for (const stage of ["decode", "encode", "reply", "error"]) {
  test(`旧照片迟到不覆盖新照片（${stage}）`, async () => {
    const { select, advance, el } = await ocrPage();
    const a = select("A", stage);
    await tick();
    if (stage === "reply" || stage === "error") assert.ok(a.sent);
    select("B").reply.resolve(result(800));
    await advance(3000);
    assert.equal(el.sodium.value, "800");
    const preview = el.preview.src;
    a.decode.resolve();
    a.encode.resolve();
    if (stage === "error") a.reply.reject(new Error("旧请求失败"));
    else a.reply.resolve(result(700));
    await tick();
    assert.equal(el.sodium.value, "800");
    assert.equal(el.preview.src, preview);
    assert.equal(el.save.disabled, false);
  });
}

test("新照片还在解码时旧结果不能填回，新照片损坏也不能恢复旧值", async () => {
  const { select, advance, el } = await ocrPage();
  const a = select("A");
  await tick();
  assert.ok(a.sent);
  const b = select("B", "decode");
  a.reply.resolve(result(700));
  await tick();
  assert.ok(el.save.disabled && !el.found);
  assert.equal(el.sodium.value, "");
  b.decode.reject(new Error("图片损坏"));
  await advance(3000);
  assert.deepEqual([el.sodium.value, el.unit.value, el.serving.value], ["", "", ""]);
  assert.ok(!el.save.disabled && !el.found && el.message.hidden);
});

test("解码中改手填，照片不能覆盖手填值", async () => {
  const { select, advance, el } = await ocrPage();
  const a = select("A", "decode");
  el.sodium.value = "321";
  el.sodium.dispatchEvent(new Event("input"));
  a.decode.resolve();
  a.reply.resolve(result(700));
  await advance(3100);
  assert.equal(el.sodium.value, "321");
  assert.equal(el.save.disabled, false);
});

test("切换调料后，旧请求不能修改当前调料", async () => {
  const { select, advance, el } = await ocrPage();
  const a = select("A");
  await tick();
  assert.ok(a.sent);
  el.tabs.children[0].onclick();
  a.reply.resolve(result(700));
  await advance(3100);
  assert.deepEqual([el.name.value, el.sodium.value, el.unit.value], ["盐", "39000", "100g"]);
  assert.ok(!el.found && el.preview.hidden && !el.save.disabled);
});

test("异步识别先返回任务，处理中保持空白，结束后才可保存", async () => {
  let polls = 0;
  const { select, advance, el } = await ocrPage((url, options) => {
    if (url === "/api/label/abc" && (options.method ?? "GET") === "GET") {
      return ++polls === 1 ? response({ job: "abc" }, 202) : response(result(707));
    }
  });
  const a = select("A");
  a.reply.resolve({ job: "abc" });
  await tick();
  assert.equal(a.async, "1");
  await advance(100);
  assert.equal(polls, 1);
  assert.ok(el.save.disabled && el.sodium.value === "");
  await advance(2899);
  assert.equal(polls, 2);
  assert.ok(el.save.disabled && el.sodium.value === "" && !el.found);
  await advance(1);
  assert.ok(!el.save.disabled && el.sodium.value === "707");
});

test("手机照片下载中选本地照片，手机结果晚到不得覆盖本地照片", async () => {
  const download = Promise.withResolvers();
  let number = 0, requested = false;
  const { select, picture, advance, el } = await ocrPage(url => {
    if (url === "/api/phone/status") return response({ running: true, opened: 1, number });
    if (url === "/api/phone/photo/1") { requested = true; return download.promise; }
  });
  number++;
  await advance(1000);
  assert.ok(requested && el.save.disabled && el.sodium.value === "");
  select("local").reply.resolve(result(800));
  await tick();
  const phone = picture("phone");
  phone.reply.resolve(result(700));
  download.resolve({ ok: true, blob: async () => phone });
  await advance(3000);
  assert.ok(el.sodium.value === "800" && !el.save.disabled && !phone.sent);
});

test("解码、上传和识别都算在 3 秒里，换图从零开始", async () => {
  const { select, el, advance } = await ocrPage();
  select("A").reply.resolve(result(100));
  await advance(2600);
  const b = select("B", "decode");
  await advance(2300);
  assert.ok(!el.found && el.save.disabled && !b.sent);
  b.decode.resolve();
  await advance(500);
  b.reply.resolve(result(700));
  await advance(199);
  assert.ok(el.save.disabled && el.sodium.value === "");
  await advance(1);
  assert.equal(el.sodium.value, "700");
  assert.equal(el.save.disabled, false);
});

test("3 秒时只用已完成的结果，取消仍在等待的任务", async () => {
  let cancelled = 0;
  const { select, el, advance } = await ocrPage((url, options) => {
    if (url !== "/api/label/abc") return;
    if (options.method === "DELETE") cancelled++;
    return response({ job: "abc", partial: result(642) }, 202);
  });
  select("A").reply.resolve({ job: "abc" });
  await advance(2999);
  assert.ok(!el.found && el.save.disabled);
  await advance(1);
  assert.equal(el.sodium.value, "642");
  assert.equal(el.save.disabled, false);
  assert.equal(cancelled, 1);
});

test("两种结果都及时返回时，只填核对后的数值，不显示识别提示", async () => {
  let polls = 0;
  const { select, el, advance } = await ocrPage(url => {
    if (url === "/api/label/abc") return ++polls === 1
      ? response({ job: "abc", partial: result(642) }, 202)
      : response({ ...result(707), warning: "请核对" });
  });
  select("A").reply.resolve({ job: "abc" });
  await advance(3000);
  assert.equal(el.sodium.value, "707");
  assert.ok(!el.found && el.message.hidden);
});

test("3 秒超时后留空，迟到的回复不能覆盖手填值", async () => {
  const { select, el, advance } = await ocrPage();
  const a = select("A");
  await advance(3000);
  assert.deepEqual([el.sodium.value, el.unit.value, el.serving.value], ["", "", ""]);
  assert.ok(!el.save.disabled && !el.found && el.message.hidden);
  assert.equal(el.reading.textContent, "换一张照片");
  el.sodium.value = "321";
  el.sodium.dispatchEvent(new Event("input"));
  a.reply.resolve(result(700));
  await advance(4000);
  assert.equal(el.sodium.value, "321");
});

test("已收到结果但还没满 3 秒，手填后也不能回填", async () => {
  const { select, el, advance } = await ocrPage();
  select("A").reply.resolve(result(700));
  await advance(2999);
  el.sodium.value = "512";
  el.sodium.dispatchEvent(new Event("input"));
  await advance(2000);
  assert.equal(el.sodium.value, "512");
  assert.equal(el.save.disabled, false);
});

test("打开二维码不计时，从接收手机新照片起满 3 秒才填入", async () => {
  let running = false, number = 0, phone;
  const { picture, el, advance } = await ocrPage(url => {
    if (url === "/api/phone/start") {
      running = true;
      return response({ ok: true, number, opened: 0, choices: [{ url: "http://localhost/", name: "", qr: "" }] });
    }
    if (url === "/api/phone/status") return response({ running, opened: 0, number });
    if (url === "/api/phone/photo/1") return { ok: true, blob: async () => phone };
  });
  await el.usePhone.onclick();
  await advance(5000);
  assert.ok(!el.save.disabled && !el.found);
  phone = picture("phone");
  phone.reply.resolve(result(707));
  number++;
  await advance(1000);
  assert.ok(phone.sent && el.save.disabled && el.sodium.value === "");
  await advance(2999);
  assert.equal(el.sodium.value, "");
  await advance(1);
  assert.equal(el.sodium.value, "707");
  assert.equal(el.save.disabled, false);
});
