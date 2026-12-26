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
  const get = id => elements[id] ??= new Element();
  const document = {
    getElementById: id => id === "hasNew" ? null : get(id),
    querySelector: get, createElement: () => new Element(),
  };
  const seasonings = [
    { name: "生抽", unit: "100ml", sodium_mg: 6000, density: 1.15, density_measured: true },
    { name: "盐", unit: "100g", sodium_mg: 39000 },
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
  // 每次推进一轮轮询，不依赖实际网速和计时器精度。
  const timers = new Map();
  const cancel = fn => timers.delete(fn);
  async function advance() {
    for (const [fn, repeat] of [...timers]) {
      if (!repeat) cancel(fn);
      fn();
    }
    await tick();
  }
  const context = vm.createContext({
    document, fetch, FormData, URL, AbortController, clearTimeout: cancel, clearInterval: cancel,
    setTimeout(fn) { timers.set(fn, false); return fn; },
    setInterval(fn) { timers.set(fn, true); return fn; },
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
  return { select, picture, advance, el: elements };
}

const result = sodium_mg => ({ sodium_mg, line: String(sodium_mg), basis: "serving_ml", amount: 15 });

test("选新照片立即清空上次的数字和提示，保留名称和实测密度", async () => {
  const { select, el } = await page();
  select("A").reply.resolve({ ...result(700), warning: "上次的警告" });
  await tick();
  assert.equal(el.sodium.value, "700");
  assert.equal(el.found.hidden, false);
  const b = select("B", "decode");
  assert.deepEqual([el.sodium.value, el.unit.value, el.serving.value], ["", "", ""]);
  assert.ok(el.found.hidden && el.preview.hidden && el.save.disabled);
  assert.deepEqual([el.name.value, el.density.value, el.measured.checked], ["生抽", "1.15", true]);
  b.decode.resolve();
  b.reply.resolve({ ...result(800), inferred: true });
  await tick();
  assert.equal(el.sodium.value, "800");
  assert.ok(!el.save.disabled && !el.found.classList.has("is-warn"));
});

for (const stage of ["decode", "encode", "reply", "error"]) {
  test(`旧照片迟到不覆盖新照片（${stage}）`, async () => {
    const { select, el } = await page();
    const a = select("A", stage);
    await tick();
    if (stage === "reply" || stage === "error") assert.ok(a.sent);
    select("B").reply.resolve(result(800));
    await tick();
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
  const { select, el } = await page();
  const a = select("A");
  await tick();
  assert.ok(a.sent);
  const b = select("B", "decode");
  a.reply.resolve(result(700));
  await tick();
  assert.ok(el.save.disabled && el.found.hidden);
  assert.equal(el.sodium.value, "");
  b.decode.reject(new Error("图片损坏"));
  await tick();
  assert.deepEqual([el.sodium.value, el.unit.value, el.serving.value], ["", "", ""]);
  assert.ok(!el.save.disabled && !el.found.hidden);
});

test("解码中改手填，照片不能覆盖手填值", async () => {
  const { select, el } = await page();
  const a = select("A", "decode");
  el.sodium.value = "321";
  el.sodium.dispatchEvent(new Event("input"));
  a.decode.resolve();
  a.reply.resolve(result(700));
  await tick();
  assert.equal(el.sodium.value, "321");
  assert.equal(el.save.disabled, false);
});

test("切换调料后，旧请求不能修改当前调料", async () => {
  const { select, el } = await page();
  const a = select("A");
  await tick();
  assert.ok(a.sent);
  el.tabs.children[1].onclick();
  a.reply.resolve(result(700));
  await tick();
  assert.deepEqual([el.name.value, el.sodium.value, el.unit.value], ["盐", "39000", "100g"]);
  assert.ok(el.found.hidden && el.preview.hidden && !el.save.disabled);
});

test("异步识别先返回任务，处理中保持空白，结束后才可保存", async () => {
  let polls = 0;
  const { select, advance, el } = await page((url, options) => {
    if (url === "/api/label/abc" && (options.method ?? "GET") === "GET") {
      return ++polls === 1 ? response({ job: "abc" }, 202) : response(result(707));
    }
  });
  const a = select("A");
  a.reply.resolve({ job: "abc" });
  await tick();
  assert.equal(a.async, "1");
  if (!polls) await advance();
  assert.equal(polls, 1);
  assert.ok(el.save.disabled && el.sodium.value === "");
  await advance();
  assert.equal(polls, 2);
  assert.ok(!el.save.disabled && el.sodium.value === "707");
});

test("手机照片下载中选本地照片，手机结果晚到不得覆盖本地照片", async () => {
  const download = Promise.withResolvers();
  let number = 0, requested = false;
  const { select, picture, advance, el } = await page(url => {
    if (url === "/api/phone/status") return response({ running: true, opened: 1, number });
    if (url === "/api/phone/photo/1") { requested = true; return download.promise; }
  });
  number++;
  await advance();
  assert.ok(requested && el.save.disabled && el.sodium.value === "");
  select("local").reply.resolve(result(800));
  await tick();
  const phone = picture("phone");
  phone.reply.resolve(result(700));
  download.resolve({ ok: true, blob: async () => phone });
  await tick();
  assert.ok(el.sodium.value === "800" && !el.save.disabled && !phone.sent);
});
