// 瀏覽器版：放在對打網頁最前面。網頁問伺服器的事改問 Worker 裡的 Python（game.mjs），畫面和本機版用同一份。
window.ROOT = new URL("./", location.href).href;
const SITE = (() => {
  const worker = new Worker(`${window.ROOT}game.mjs`, { type: "module" }), waiting = new Map();
  let last = 0, dead = null;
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
  const fail = (why) => {
    dead = why;
    cover.replaceChildren(Object.assign(document.createElement("div"), { textContent: "打不開" }), Object.assign(document.createElement("small"), { textContent: `${why}。請重新整理，或換新版的瀏覽器再試。`, style: "font-weight:400" }));
    if (!cover.isConnected) document.documentElement.append(cover);
    for (const w of waiting.values()) w.reject(new Error(why));
    waiting.clear();
  };
  worker.onerror = (e) => fail(e.message || "程式沒有載入成功");
  worker.onmessage = ({ data }) => {
    if (data.ready) { cover.remove(); return; }
    if (data.failed) { fail(data.failed); return; }
    const w = waiting.get(data.id);
    waiting.delete(data.id);
    if (!w) return;
    if (data.error) w.reject(new Error(data.error)); else w.resolve(data.text);
  };
  const ask = (path, body) => new Promise((resolve, reject) => {
    if (dead) { reject(new Error(dead)); return; }
    const id = ++last;
    waiting.set(id, { resolve, reject });
    worker.postMessage({ id, path, body });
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
