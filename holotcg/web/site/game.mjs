// 瀏覽器版的 Worker：載入 Python（Pyodide），代替伺服器。名字是 helper 的只幫忙算提示。
import { loadPyodide } from "./py/pyodide.mjs";

const ROOT = new URL("./", import.meta.url).href, HELPER = self.name === "helper", DIR = "/replays";

async function python() {
  const app = fetch(`${ROOT}__APP__`).then((response) => { if (!response.ok) throw new Error(`下載失敗（${response.status}）`); return response.arrayBuffer(); });  // 三樣同時下載，不用一個等一個
  app.catch(() => {});  // Python 先失敗時，這邊的錯誤不用另外報
  // Pyodide 抓不到 wasm 時只印警告，然後永遠等下去；抓不到 numpy 也不會說。兩種都自己檢查，網頁才會重試（site.js）
  const make = WebAssembly.instantiateStreaming;
  const lost = new Promise((_, no) => { if (make) WebAssembly.instantiateStreaming = (...args) => { const made = make.apply(WebAssembly, args); made.catch(no); return made; }; });
  const py = await Promise.race([loadPyodide({ indexURL: `${ROOT}py/`, packages: ["numpy"] }), lost]).finally(() => { WebAssembly.instantiateStreaming = make; });
  try { py.runPython("import numpy"); } catch { throw new Error("下載失敗（numpy）"); }
  const box = await app;
  py.unpackArchive(box, "zip", { extractDir: "__BASE__" });
  py.runPython("import sys; sys.path.insert(0, '/app')");
  return py;
}

// ---- 幫忙算的 Worker：一組 n 個，工作給最閒的那個
let jobs = 0;
const AGAIN = [1000, 3000, 10000, 30000];  // 沒載入成功的，隔多久（毫秒）在背後再試一次
function team(n, patient = false) {  // patient：一個都沒有時，工作等它再載入（覆盤）；不然馬上算失敗，不擋玩家出牌（提示）
  const pool = [], waiting = new Map(), all = new Set(), queue = [];
  let coming = 0, stopped = false;  // coming：幾個正在再試
  const drop = (h, why) => { for (const [id, job] of waiting) if (job.h === h) { waiting.delete(id); job.reject(new Error(why)); } };
  const give = (id, job) => {  // 給最閒的那個
    job.h = pool.reduce((a, b) => (b.load < a.load ? b : a));
    job.h.load += 1;
    waiting.set(id, job);
    job.h.w.postMessage({ id, data: job.data });
  };
  const lose = (h, why, broken = false) => {  // 載入失敗（broken）或算到一半壞了：之後不再給它，手上的工作交給別的。算到壞的每件只換一次，免得同一件把全部都弄壞
    if (!pool.includes(h)) return;
    pool.splice(pool.indexOf(h), 1);
    h.w.terminate();
    for (const [id, job] of [...waiting]) if (job.h === h && pool.length && (broken || !job.moved)) { job.moved ||= !broken; give(id, job); }
    if (patient && broken && coming) for (const [id, job] of waiting) if (job.h === h) { waiting.delete(id); queue.push([id, job]); }
    drop(h, why);
  };
  const giveUp = (why) => { if (!pool.length && !coming) for (const [, job] of queue.splice(0)) job.reject(new Error(why)); };
  function hire(tries = 0) {  // 第一次就先分工作給它；再試的等載入好了才分
    const h = { w: new Worker(import.meta.url, { type: "module", name: "helper" }), load: 0, up: false };
    let over = false;
    const lost = (why, broken = false) => {  // broken：沒載入成功。換一個新的才會重新下載
      if (over) return;
      over = true;
      all.delete(h);
      h.w.terminate();
      if (tries && !h.up) coming -= 1;
      if (broken && tries < AGAIN.length) {
        coming += 1;
        setTimeout(() => {
          if (stopped) return;
          try { hire(tries + 1); } catch (error) { coming -= 1; giveUp(String(error.message || error)); }  // 開不了 Worker
        }, AGAIN[tries]);
      }
      lose(h, why, broken);
      giveUp(why);
    };
    h.w.onmessage = ({ data }) => {
      if (over) return;
      if (data.up) {
        h.up = true;
        if (tries) { coming -= 1; pool.push(h); for (const [id, job] of queue.splice(0)) give(id, job); }
        return;
      }
      if (data.broken) { lost(data.broken, true); return; }
      const job = waiting.get(data.id);
      if (!job) return;
      waiting.delete(data.id);
      h.load -= 1;
      if (data.error) job.reject(new Error(data.error)); else job.resolve(data.out);
    };
    h.w.onerror = (e) => lost(e.message || "計算中斷", !h.up && !e.message);  // 程式檔本身沒抓到時沒有說明
    all.add(h);
    if (!tries) pool.push(h);
  }
  for (let i = 0; i < n; i += 1) hire();
  return {
    n,
    run: (data) => new Promise((resolve, reject) => {
      const job = { resolve, reject, data };
      if (pool.length) give(++jobs, job); else if (patient && coming) queue.push([++jobs, job]); else reject(new Error("沒有可以計算的 Worker"));
    }),
    state: () => (pool.length ? "ok" : coming ? "later" : "gone"),  // later：正在再試；gone：不會有了
    stop: () => {
      stopped = true;
      for (const h of all) { h.w.terminate(); drop(h, "已經停止"); }
      pool.length = coming = 0;
      giveUp("已經停止");
    },
  };
}
const CORES = navigator.hardwareConcurrency || 2, PHONE = /iPhone|iPad|Android|Mobile/i.test(navigator.userAgent);  // 手機記憶體少，iPhone 又不說有多少：幫忙的都只開 1 個
const review = () => team(PHONE ? 1 : Math.max(1, Math.min(__REVIEWERS__, CORES - 2, 2 * (navigator.deviceMemory || 8))), true);  // 每個約用 100～200 MB

// ---- 對局紀錄存在瀏覽器（IndexedDB）：只寫有變的檔案，同時開兩個分頁才不會互相蓋掉
let db = null;
const saved = new Map();
const openDb = () => new Promise((ok, no) => {
  const q = indexedDB.open("holotcg", 1);
  q.onupgradeneeded = () => q.result.createObjectStore("replays");
  q.onsuccess = () => ok(q.result);
  q.onerror = () => no(q.error);
});
async function loadSaved(py) {
  py.FS.mkdirTree(DIR);
  try {
    db = await openDb();
    await new Promise((ok, no) => {
      const q = db.transaction("replays").objectStore("replays").openCursor();
      q.onsuccess = () => {
        const c = q.result;
        if (!c) { ok(); return; }
        py.FS.writeFile(`${DIR}/${c.key}`, c.value);
        saved.set(c.key, c.value);
        c.continue();
      };
      q.onerror = () => no(q.error);
    });
  } catch (error) { db = null; console.warn("這個瀏覽器不能存對局紀錄", error); }  // 例如無痕視窗：照樣能打
}
function save(py) {
  if (!db) return;
  const files = py.FS.readdir(DIR);
  for (const file of [...saved.keys()].filter((name) => !files.includes(name))) {  // 刪掉的對局
    const text = saved.get(file), t = db.transaction("replays", "readwrite");
    saved.delete(file);
    t.objectStore("replays").delete(file);
    t.onabort = () => { saved.set(file, text); console.warn("對局紀錄沒有刪成功", t.error); };
  }
  for (const file of files) {
    if (!file.endsWith(".json")) continue;
    const text = py.FS.readFile(`${DIR}/${file}`, { encoding: "utf8" });
    if (saved.get(file) === text) continue;
    saved.set(file, text);
    const t = db.transaction("replays", "readwrite");
    t.objectStore("replays").put(text, file);
    t.onabort = () => { saved.delete(file); console.warn("對局紀錄沒有存成功", t.error); };
  }
}

const ready = (async () => {
  const py = await python();
  if (HELPER) {
    py.runPython("from holotcg.advice import coach; coach()");
    const mod = py.pyimport("holotcg.parallel");
    postMessage({ up: true });
    return (data) => {
      const bytes = py.toPy(data), got = mod.work(bytes), out = got.toJs();
      got.destroy();
      bytes.destroy();
      return out;
    };
  }
  await loadSaved(py);
  const hints = team(PHONE ? 1 : Math.max(1, Math.min(__HELPERS__, CORES - 1)));
  py.registerJsModule("site_js", { run: hints.run, review, info: await (await fetch(`${ROOT}site.json`)).text() });
  py.runPython(`
import json, site_js
from pyodide.ffi import to_js
from holotcg import web_worker
def _sender(run):
    async def send(data):
        return (await run(to_js(data))).to_bytes()
    return send
def _review():
    t = site_js.review()
    return _sender(t.run), t.stop, t.n
_info = json.loads(site_js.info)
web_worker.boot(${JSON.stringify(ROOT)}, _sender(site_js.run), ${hints.n}, ${JSON.stringify(DIR)}, _info["art"], _info["css"], _review${PHONE ? ", samples=128, share_size=32, search_again=False" : ""})  # 手機只有一個 Worker：模擬少一點，切成小份才能中途停
`);
  const mod = py.pyimport("holotcg.web_worker");
  postMessage({ ready: true });
  return { py, mod, hints };
})();
const OLD = [WebAssembly.CompileError, WebAssembly.LinkError];  // 瀏覽器看不懂 Python 核心：再試也一樣
ready.catch((error) => postMessage({ [HELPER ? "broken" : "failed"]: String(error.message || error), final: OLD.some((kind) => error instanceof kind) }));

self.onmessage = async ({ data }) => {
  try {
    const it = await ready;
    if (HELPER) {
      const out = it(data.data);
      postMessage({ id: data.id, out }, [out.buffer]);
      return;
    }
    let text = await it.mod.request(data.path, data.body || "{}");
    if (data.path === "/api/hint" && it.hints.state() !== "ok" && !JSON.parse(text).hint) text = JSON.stringify({ hint: null, helpers: it.hints.state() });  // 沒有提示是因為沒有 Worker：告訴網頁要不要再等
    save(it.py);
    postMessage({ id: data.id, text });
  } catch (error) { postMessage({ id: data.id, error: String(error.message || error) }); }
};
