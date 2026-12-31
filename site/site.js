// 瀏覽器版：放在對打網頁最前面。網頁問伺服器的事改問 Worker 裡的 Python（game.mjs），畫面和本機版用同一份。
window.ROOT = new URL("./", location.href).href;
const SITE = (() => {
  const waiting = new Map(), RETRY = [1000, 3000];  // 載入失敗後，隔多久（毫秒）再試一次
  let worker = null, last = 0, dead = null, opened = false, tries = 0;
  const cover = document.createElement("div");
  cover.style.cssText = "position:fixed;inset:0;z-index:9999;display:grid;place-content:center;justify-items:center;text-align:center;gap:10px;background:#eef6ff;color:#1c2b4a;font:600 18px/1.6 system-ui,sans-serif;padding:20px";
  // 載入中只放轉圈，不寫在做什麼。打不開時才用文字說明
  const ring = document.createElement("div");
  ring.style.cssText = "width:52px;height:52px;box-sizing:border-box;border:5px solid #cfdcf0;border-top-color:#38bded;border-radius:50%";
  ring.setAttribute("role", "status");
  ring.setAttribute("aria-label", "載入中");
  ring.animate([{ transform: "rotate(0)" }, { transform: "rotate(360deg)" }], { duration: 900, iterations: Infinity });
  cover.append(ring);
  document.documentElement.append(cover);
  const make = (tag, props) => Object.assign(document.createElement(tag), props);
  const say = (text, ...more) => {
    cover.replaceChildren(make("div", { textContent: "打不開", role: "alert" }), make("small", { textContent: text, style: "font-weight:400" }), ...more);
    if (!cover.isConnected) document.documentElement.append(cover);
  };
  const fail = (why) => {  // 再試也沒用，或已經開始用了才壞掉
    dead = why;
    say(`${why}。請重新整理，或換新版的瀏覽器再試。`);
    for (const w of waiting.values()) w.reject(new Error(why));
    waiting.clear();
  };
  function offer(why) {  // 還沒打開過：按了就重新載入，不用重新整理。網頁問到一半的事留著，打開後再回答
    const button = make("button", { type: "button", textContent: "再試一次", style: "min-height:44px;padding:8px 24px;border:0;border-radius:10px;background:#0f6fb0;color:#fff;font:inherit;cursor:pointer" });
    button.onclick = () => {
      button.onclick = null;  // 連按兩下只算一次
      tries = 0;
      cover.replaceChildren(ring);
      start();
    };
    console.warn(why);  // 原因多半是英文，玩家看不懂
    say("有檔案沒有載入成功。請確認網路，再試一次。一直不行的話，換新版的瀏覽器試試。", button);
    button.focus();
  }
  // 網路斷一下就可能少抓到一個檔案。要換新的 Worker 才會重新抓，問到一半的事再問一次。開始用之後才壞掉就不重開，對局在那個 Worker 裡
  function start() {
    const mine = worker = new Worker(`${window.ROOT}game.mjs`, { type: "module" });
    const lost = (why, final) => {  // final：瀏覽器看不懂程式，再試也一樣
      if (mine !== worker) return;
      if (opened) { fail(why); return; }
      mine.terminate();
      worker = null;
      if (final) fail(why); else if (tries < RETRY.length) setTimeout(start, RETRY[tries++]); else offer(why);
    };
    mine.onerror = (e) => lost(e.message || "程式沒有載入成功", /SyntaxError/.test(e.message));
    mine.onmessage = ({ data }) => {
      if (mine !== worker) return;
      if (data.ready) { opened = true; cover.remove(); return; }
      if (data.failed) { lost(data.failed, data.final); return; }
      const w = waiting.get(data.id);
      waiting.delete(data.id);
      if (!w) return;
      if (data.error) w.reject(new Error(data.error)); else w.resolve(data.text);
    };
    for (const [id, { path, body }] of waiting) mine.postMessage({ id, path, body });
  }
  start();
  const ask = (path, body) => new Promise((resolve, reject) => {
    if (dead) { reject(new Error(dead)); return; }
    const id = ++last;
    waiting.set(id, { resolve, reject, path, body });
    if (worker) worker.postMessage({ id, path, body });
  });
  const real = window.fetch.bind(window);
  window.fetch = async (url, opts = {}) => (typeof url === "string" && url.startsWith("/api/")
    ? new Response(await ask(url, opts.body), { headers: { "Content-Type": "application/json" } }) : real(url, opts));
  // 回放：做好的網頁放進新分頁。要先在點下去的當下開好分頁（w），不然會被擋
  async function show(w, url) {
    const [path, hash] = url.split("#"), got = JSON.parse(await ask(path));
    if (got.error) throw new Error(got.error);
    const html = got.html.replace("<head>", () => `<head><script>window.ROOT = ${JSON.stringify(window.ROOT)};</script>`);
    const at = URL.createObjectURL(new Blob([html], { type: "text/html" })) + (hash ? `#${hash}` : "");
    if (w) w.location = at; else location.href = at;
  }
  document.addEventListener("click", (event) => {
    const a = event.target.closest && event.target.closest('a[href^="/replays/"]');
    if (!a) return;
    event.preventDefault();
    const newTab = window.open("about:blank");
    show(newTab, a.getAttribute("href")).catch((x) => { if (newTab) newTab.close(); alert(x.message); });
  });
  return { show };
})();
