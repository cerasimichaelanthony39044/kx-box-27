'use strict';
/*
 * 慧安食谱 · 台下工作台（VS Code 插件）
 * 打开的文件里 main() 是空的（每次双击“台下工作台.bat”都重新生成）：
 *   按任意键    正确的代码往下出一两个字；换行时连下一行的缩进一起出，像编辑器自动缩进
 *   改乱了      退格、Tab、粘贴把代码弄乱了，下一次按键先退回到正确的部分，再接着出
 *   Ctrl+Enter  卡住或时间不够：一次补完
 *   全部出完    自动保存；再按键什么也不出，免得乱按把打好的代码弄乱
 * 中文输入法开着时拦下拼音，提示按 Shift 切到英文。
 * 打开时在右边开终端（设置 huianOffstage.terminals）。再双击一次“台下工作台.bat”，这里自动丢掉旧内容、重开终端。
 */
const vscode = require('vscode');
const fs = require('fs');
const path = require('path');

let root = null;            // 打开的文件夹
let cueFile = null;         // 补全清单：哪个文件、main() 的完整代码
let cues = [];
let cueMtime = 0;
let ourEdit = 0;            // 插件自己在改文件时大于 0
let queue = Promise.resolve();
let typeSub = null;
let imeSub = null;
let wantCodeFocus = 0;      // 刚开好终端：窗口第一次到前台时，把焦点放回左边的代码
const myTerms = [];
const revealed = new Set(); // 已经把光标放到打字位置的文件

const cfg = () => vscode.workspace.getConfiguration('huianOffstage');
const keyOf = p => path.resolve(p).toLowerCase();
const sleep = ms => new Promise(r => setTimeout(r, ms));
const docLines = doc => doc.getText().replace(/\r\n/g, '\n').split('\n');

function loadCues() {
  try {
    cueMtime = fs.statSync(cueFile).mtimeMs;
    const data = JSON.parse(fs.readFileSync(cueFile, 'utf8'));
    cues = (data.targets || []).filter(t => t.file && Array.isArray(t.holes) && t.holes.length);
  } catch (e) {
    cues = [];
  }
}

function targetOf(doc) {
  if (!doc || doc.uri.scheme !== 'file' || !root) return null;
  const k = keyOf(doc.fileName);
  return cues.find(t => keyOf(path.join(root, t.file)) === k) || null;
}

// 每一段要补全的代码：after（段前一行，例如 def main():）和 next（段后第一行）之间，就是“已经打出来的部分”。
// 返回 [{start, end, typed, code, ok}]，start、end 是行号（end 不含）；文件里找不到这两行时返回 null
function regions(lines, t) {
  const out = [];
  let from = 0;
  for (const h of t.holes) {
    let i = from;
    while (i < lines.length && lines[i].trim() !== h.after) i++;
    if (i >= lines.length) return null;
    let j = i + 1;
    while (j < lines.length && lines[j].trim() !== h.next) j++;
    if (j >= lines.length) return null;
    let k = j;
    while (k > i + 2 && lines[k - 1] === '') k--;   // 去掉末尾的空行，至少留一行（留好的缩进）
    const typed = lines.slice(i + 1, k).join('\n');
    out.push({ start: i + 1, end: k, typed, code: h.code,
               ok: typed.replace(/\s+$/, '') === h.code.replace(/\s+$/, '') });
    from = j;
  }
  return out;
}

function regionsOf(doc) {
  const t = targetOf(doc);
  return t ? regions(docLines(doc), t) : null;
}

// 已经打出来的 typed → 下一步要插入的字：一般一个字，偶尔两个；换行时连同下一行的缩进和第一个字一起出来
function nextChunk(typed, code) {
  const rest = code.slice(typed.length);
  if (!rest) return '';
  if (rest[0] === '\n') {
    const m = /^\n[ \t]*/.exec(rest)[0];
    return rest.slice(0, m.length + 1);
  }
  return rest.length > 1 && rest[1] !== '\n' && Math.random() < 0.2 ? rest.slice(0, 2) : rest[0];
}

function pending(ed) {      // 这个编辑器里还有没补完的代码吗
  if (!ed) return false;
  const rs = regionsOf(ed.document);
  return !!rs && rs.some(r => !r.ok);
}

async function applyEdit(ed, fn) {
  ourEdit++;
  try {
    return await ed.edit(fn, { undoStopBefore: true, undoStopAfter: true });
  } finally {
    ourEdit--;
  }
}

function enqueue(fn) {      // 按键一个一个处理，不会两个按键同时改文件
  queue = queue.then(fn).catch(e => console.error('[huian-offstage]', e));
  return queue;
}

function endOf(doc, end) {  // 接着往下打的位置：已打部分最后一行的行尾
  return new vscode.Position(end - 1, doc.lineAt(end - 1).text.length);
}

function putCursor(ed, p) {
  ed.selection = new vscode.Selection(p, p);
  ed.revealRange(new vscode.Range(p, p), vscode.TextEditorRevealType.InCenterIfOutsideViewport);
}

function wholeRange(doc, r) {
  return new vscode.Range(r.start, 0, r.end - 1, doc.lineAt(r.end - 1).text.length);
}

async function saveIfDone(ed) {
  const rs = regionsOf(ed.document);
  if (rs && rs.every(r => r.ok) && ed.document.isDirty) await ed.document.save();
}

async function step(ed) {   // 按了一个键：正确的代码往下出一点
  const doc = ed.document;
  const r = (regionsOf(doc) || []).find(x => !x.ok);
  if (!r) { await saveIfDone(ed); return; }
  let typed = r.typed;
  if (!r.code.startsWith(typed)) {     // 被改乱了：退回到和正确代码一样的那部分
    let n = 0;
    while (n < typed.length && typed[n] === r.code[n]) n++;
    typed = r.code.slice(0, n);
    await applyEdit(ed, eb => eb.replace(wholeRange(doc, r), typed));
  }
  const at = endOf(doc, r.start + typed.split('\n').length);
  await applyEdit(ed, eb => eb.insert(at, nextChunk(typed, r.code)));
  const now = (regionsOf(doc) || []).find(x => x.start === r.start) || r;
  if (now.ok) await saveIfDone(ed);
  putCursor(ed, endOf(doc, now.end));
}

async function finishAll(ed) {  // Ctrl+Enter：没补完的一次补完
  const doc = ed.document;
  for (let guard = 0; guard < 50; guard++) {
    const r = (regionsOf(doc) || []).find(x => !x.ok);
    if (!r) break;
    await applyEdit(ed, eb => eb.replace(wholeRange(doc, r), r.code));
  }
  await saveIfDone(ed);
  const rs = regionsOf(doc) || [];
  if (rs.length) putCursor(ed, endOf(doc, rs[rs.length - 1].end));
}

function revealFirst(ed) {  // 第一次切到这个文件时，光标直接停在要打字的地方
  if (!ed || !pending(ed)) return;
  const k = keyOf(ed.document.fileName);
  if (revealed.has(k)) return;
  revealed.add(k);
  const r = regionsOf(ed.document).find(x => !x.ok);
  const p = endOf(ed.document, r.end);
  ed.selection = new vscode.Selection(p, p);
  ed.revealRange(new vscode.Range(Math.max(0, p.line - 8), 0, p.line + 8, 0), vscode.TextEditorRevealType.InCenterIfOutsideViewport);
}

let imeWarned = 0;
function imeWarn() {
  if (Date.now() - imeWarned < 8000) return;
  imeWarned = Date.now();
  vscode.window.showWarningMessage('现在是中文输入法：请按一下 Shift 切到英文，再继续。');
}

const isTarget = ed => !!ed && !!targetOf(ed.document);

function takeTyping(on) {   // 接管打字：在要打的文件里，按任何字符键都只是让正确的代码往下出
  if (on && !typeSub) {
    try {
      typeSub = vscode.commands.registerCommand('type', args => {
        const ed = vscode.window.activeTextEditor;
        if (isTarget(ed)) return enqueue(async () => { await step(ed); updateContext(); });
        return vscode.commands.executeCommand('default:type', args);
      });
    } catch (e) {
      typeSub = null;       // 被别的插件占用了（例如 Vim）：不接管
    }
  } else if (!on && typeSub) {
    typeSub.dispose();
    typeSub = null;
  }
}

function blockIme(on) {     // 中文输入法的按键走“组字”：拦下来，不让拼音进代码。普通按键不拦
  if (on && !imeSub) {
    const subs = [];
    const hook = (name, block) => {
      try {
        subs.push(vscode.commands.registerCommand(name, args => {
          if (isTarget(vscode.window.activeTextEditor)) {
            imeWarn();
            if (block) return;
          }
          return vscode.commands.executeCommand('default:' + name, args).then(() => {}, () => {});
        }));
      } catch (e) { /* 被别的插件占用了：不拦 */ }
    };
    hook('compositionStart', false);
    hook('compositionType', true);
    hook('replacePreviousChar', true);
    hook('compositionEnd', false);
    imeSub = vscode.Disposable.from(...subs);
  } else if (!on && imeSub) {
    imeSub.dispose();
    imeSub = null;
  }
}

function updateContext() {
  const ed = vscode.window.activeTextEditor;
  revealFirst(ed);
  vscode.commands.executeCommand('setContext', 'huianOffstage.active', pending(ed));
  takeTyping(isTarget(ed));
  blockIme(isTarget(ed));
}

function firstPendingFile() {   // 还有代码没补完的第一个文件
  for (const c of cues) {
    const file = path.join(root, c.file);
    let lines = [];
    try { lines = fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n').split('\n'); } catch (e) { continue; }
    const rs = regions(lines, c);
    if (rs && rs.some(r => !r.ok)) return file;
  }
  return cues.length ? path.join(root, cues[0].file) : null;
}

async function focusCode() {    // 终端会抢焦点：把焦点放回左边的代码
  try {
    const left = vscode.window.visibleTextEditors.find(e => e.viewColumn === vscode.ViewColumn.One && targetOf(e.document));
    const file = left ? null : firstPendingFile();
    const uri = left ? left.document.uri : (file && vscode.Uri.file(file));
    if (uri) await vscode.window.showTextDocument(uri, { viewColumn: vscode.ViewColumn.One, preserveFocus: false, preview: false });
    await vscode.commands.executeCommand('workbench.action.focusFirstEditorGroup');
  } catch (e) {
    console.error('[huian-offstage]', e);
  }
  updateContext();
}

async function openTerminals() {   // 终端放在右半边：左边代码、右边终端，各占一半
  const list = cfg().get('terminals') || [];
  if (!list.length) return;
  for (const t of myTerms.splice(0)) t.dispose();
  for (const t of vscode.window.terminals) if (list.some(x => x.name === t.name)) t.dispose();
  for (const t of list) {
    const term = vscode.window.createTerminal({
      name: t.name, shellPath: t.shellPath, shellArgs: t.shellArgs || [], cwd: t.cwd || root, env: t.env,
      location: { viewColumn: vscode.ViewColumn.Two, preserveFocus: true },
    });
    myTerms.push(term);
    await term.processId;
    term.show(true);
    await sleep(500);
  }
  await vscode.commands.executeCommand('workbench.action.evenEditorWidths').then(() => {}, () => {});   // 左右一样宽
  wantCodeFocus = Date.now();
  for (let i = 0; i < 6; i++) {
    await focusCode();
    await sleep(400);
    if (vscode.window.tabGroups.activeTabGroup.viewColumn === vscode.ViewColumn.One) break;
  }
}

function diskText(file) {
  try {
    return fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n');
  } catch (e) {
    return null;
  }
}

// 编辑器里的内容和磁盘上的不一样（文件刚被重新生成、上次打到一半没保存）：丢掉编辑器里的，重新读磁盘
async function revertStale() {
  for (const doc of vscode.workspace.textDocuments) {
    if (!targetOf(doc)) continue;
    const disk = diskText(doc.fileName);
    if (disk === null || doc.getText().replace(/\r\n/g, '\n') === disk) continue;
    await vscode.window.showTextDocument(doc, { viewColumn: vscode.ViewColumn.One, preview: false });
    await vscode.commands.executeCommand('workbench.action.files.revert');
  }
}

async function onCuesChanged() {   // 又双击了一次“台下工作台.bat”：从头开始
  loadCues();
  revealed.clear();
  await revertStale().catch(e => console.error('[huian-offstage]', e));
  await openTerminals().catch(e => console.error('[huian-offstage]', e));
  updateContext();
}

function activate(ctx) {
  const ws = vscode.workspace.workspaceFolders;
  const cf = cfg().get('cueFile');
  if (!ws || !ws.length || !cf) return;
  root = ws[0].uri.fsPath;
  cueFile = path.resolve(root, cf);
  loadCues();
  const reg = (id, fn) => ctx.subscriptions.push(vscode.commands.registerCommand(id, fn));
  reg('huianOffstage.finish', () => enqueue(async () => {
    const ed = vscode.window.activeTextEditor;
    if (ed && targetOf(ed.document)) await finishAll(ed);
    updateContext();
  }));
  reg('huianOffstage.restartTerminals', openTerminals);
  ctx.subscriptions.push(vscode.window.onDidChangeActiveTextEditor(updateContext));
  ctx.subscriptions.push(vscode.window.onDidChangeTextEditorSelection(ev => {
    if (ev.kind === vscode.TextEditorSelectionChangeKind.Mouse) wantCodeFocus = 0;   // 有人用鼠标点过代码，就不再自动改焦点
    updateContext();
  }));
  ctx.subscriptions.push(vscode.window.onDidChangeWindowState(st => {
    // 窗口在后台时设置的焦点不算数：窗口第一次到前台时，焦点回到左边代码（3 分钟内有效）
    if (st.focused && wantCodeFocus && Date.now() - wantCodeFocus < 180000) {
      wantCodeFocus = 0;
      setTimeout(focusCode, 150);
    }
  }));
  ctx.subscriptions.push(vscode.workspace.onDidChangeTextDocument(ev => {
    const t = targetOf(ev.document);
    if (!t) return;
    const ed = vscode.window.activeTextEditor;
    if (ed && ed.document === ev.document && !ourEdit) {
      const rs = regionsOf(ev.document);
      if (rs && rs.every(r => r.ok) && ev.document.isDirty) enqueue(() => saveIfDone(ed));   // 补完了：自动保存
    }
    if (!ourEdit && !ev.document.isDirty) revealed.delete(keyOf(ev.document.fileName));   // 文件被重新读入：重新定位
    updateContext();
  }));
  fs.watchFile(cueFile, { interval: 800 }, cur => {
    if (cur.mtimeMs && cur.mtimeMs !== cueMtime) onCuesChanged();
  });
  ctx.subscriptions.push({ dispose: () => fs.unwatchFile(cueFile) });
  for (const c of ['workbench.action.closeSidebar', 'workbench.action.closeAuxiliaryBar', 'workbench.action.closePanel']) {
    vscode.commands.executeCommand(c).then(() => {}, () => {});   // 收起文件列表、聊天栏、底部面板
  }
  (async () => {
    await revertStale();
    await openTerminals();
  })().catch(e => console.error('[huian-offstage]', e));
  updateContext();
}

function deactivate() {}

module.exports = { activate, deactivate, _test: { regions, nextChunk } };
