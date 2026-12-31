// 手機直著拿的對戰畫面（只有對打網頁用；樣式在 phone.css）。點卡片先看效果，要做什麼再按讀卡區下面的按鈕；拖曳照舊。
const PHONE = matchMedia("(max-width: 700px) and (orientation: portrait)");

// 選起來的卡能做的事：動作 → 按鈕上的字。沒列的都是從托盤或手牌選卡
const VERBS = { setup_center: "放到中心", setup_back: "放到後台", place: "上場", bloom: "Bloom", support: "使用", collab: "聯動", baton: "交棒", to_center: "移到中心", arts: "攻擊", move_cheer: "移動吶喊", activate: "使用贈禮", oshi_skill: "推し技能", send_cheer: "送吶喊", cheer_to: "付給成員", attach: "付給成員" };
// 同一種動作合成一個按鈕。可以放的地方超過一個的（aim），要自己點藍框選，不給按鈕
function phoneVerbs(picked, moves, kindOf) {
  const groups = new Map();
  for (const move of picked === null ? [] : moves.filter((m) => m.src === picked)) {
    const label = VERBS[kindOf(move.i)] || "選這張";
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(move);
  }
  return [...groups].map(([label, list]) => ({ label, moves: list, aim: new Set(list.map((m) => m.dst)).size > 1 }));
}
// ---- 按鈕
function drawVerbs() {
  boardAll(".verbs").forEach((el) => el.remove());
  if (!MOUSE.picked || !mouseOn()) return;
  const options = STATE.game.decision.options, list = phoneVerbs(MOUSE.picked, MOUSE.moves, (i) => options.find((o) => o.i === i).action[0]);
  const box = document.createElement("div"), aims = list.filter((v) => v.aim), acts = list.filter((v) => !v.aim);
  const rate = (v) => (hint && !hint.only ? v.moves.reduce((a, m) => (hint.rates[m.i] > hint.rates[a] ? m.i : a), v.moves[0].i) : null);
  const word = ({ label, moves: [{ lose }] }) => (!lose ? label : lose.length < 3 ? `${lose}這張` : lose);
  const mark = (v, i) => (i === null ? "" : v.moves.some((m) => m.i === hint.best) ? "best" : nearBest(i) ? "near" : "");
  box.className = "verbs";
  box.innerHTML = `${aims.length ? `<span>${aims.map((v) => v.label).join("、")}：點藍框</span>` : ""}<button class="quiet" data-verb="">取消</button>${acts.map((v, k) => { const i = rate(v); return `<button data-verb="${k}" class="${v.moves[0].lose ? "lose " : ""}${mark(v, i)}">${i === null ? "" : `<b class="pct">${Math.round(100 * hint.rates[i])}%</b>`}${word(v)}</button>`; }).join("")}`;
  box.addEventListener("pointerdown", (event) => event.stopPropagation());  // 不然會被當成點到空的地方，卡先被放下
  box.addEventListener("click", (event) => {
    const b = event.target.closest("[data-verb]");
    if (!b || !mouseOn()) return;
    event.stopPropagation();
    if (b.dataset.verb === "") { pick(null); setReading(false); return; }
    const { moves } = acts[Number(b.dataset.verb)];
    if (moves.length === 1) { closeMenu(); doMove(moves[0]); } else openMenu(moves, 0, innerHeight);
  });
  $("board").appendChild(box);
}
function phoneTip() {
  const has = (test) => MOUSE.moves.some(test);
  if (!MOUSE.moves.length) return "";
  if (srcEls("held").length) return "點藍框的成員，把翻開的吶喊送過去。長按卡片可以先看效果。";
  if (has((m) => m.src && m.src.startsWith("t:"))) return "先點上面的卡，再點藍框的成員。";
  if (has((m) => m.src && m.src.startsWith("o:"))) return "點上面的卡看效果，再按「選這張」。";
  if (has((m) => m.lose && m.src)) return "點紅框的卡看效果，再按下面的按鈕確認。";
  if (has((m) => m.src)) return "點卡片，效果會寫在這裡。綠框是現在能動的卡。";
  return has((m) => !m.dst.startsWith("o:")) ? "點藍框的成員就選好了。長按卡片可以先看效果。" : "";
}

// ---- 讀卡區
const READ = { key: "", el: null, list: [], at: 0, box: "inspect", handX: 0 };  // key: 換了選擇就回到「現在要做什麼」；el: 最後點的卡；list、at: 放大時左右翻的卡
const setReading = (on) => document.body.classList.toggle("reading", on);
// 每次重畫桌子、選起或放下卡片之後（mouse.js 的 paintMouse）
function paintPhone() {
  if (!PHONE.matches || !STATE || !STATE.game) return;
  const key = `${hintKey()}${PLAY ? "p" : ""}${THINK ? (THINK.wait ? "w" : "r") : ""}`, hand = boardAll(".hand.mine")[0];
  if (READ.key !== key) { READ.key = key; setReading(false); }
  if (hand) hand.scrollLeft = READ.handX;
  const tip = $("mousetip");
  if (tip) tip.textContent = phoneTip();
  drawVerbs();
}
$("board").addEventListener("scroll", (event) => { if (event.target.matches(".hand.mine")) READ.handX = event.target.scrollLeft; }, true);
document.addEventListener("pointerdown", (event) => { const el = event.target.closest("#board [data-card], #zonepop [data-card]"); if (el) READ.el = el; }, true);
document.addEventListener("click", (event) => {
  if (!PHONE.matches || LOBBY) return;
  if (event.target.closest('[data-zone="archive"]')) setReading(false);
  else if (event.target.closest("#board [data-card], #zonepop [data-card]")) setReading(true);
  else if (event.target.closest("#board") && !event.target.closest("button")) setReading(false);
});

// 手牌太多張時，左右滑是捲動，往上是拿起來拖。已經當成捲動的，放開也不算點選
function swipeHand(drag, event) {
  const hand = drag.el && drag.el.closest(".hand.mine"), dx = event.clientX - drag.x, dy = event.clientY - drag.y;
  if (!hand || hand.scrollWidth <= hand.clientWidth) return false;
  if (!drag.swipe && Math.abs(dx) > 8 && Math.abs(dx) > 2 * Math.abs(dy)) Object.assign(drag, { swipe: true, from: hand.scrollLeft + dx });
  if (drag.swipe) hand.scrollLeft = drag.from - dx;
  return !!drag.swipe;
}

// 托盤：大小照張數算，一排 4 張（6 張以下 3 張），擺不下才捲。要點成員的只蓋住對手場地
function placePhoneTray(el) {
  const half = MOUSE.moves.some((m) => m.src && m.src.startsWith("t:")) || (!mouseOn() && el.classList.contains("half"));
  const n = el.querySelectorAll(".titem").length, cols = n > 6 ? 4 : 3, mat = boardAll(".mat.theirs")[0].getBoundingClientRect();
  const high = (half ? mat.bottom : innerHeight - $("mid").offsetHeight) - 44;
  el.classList.toggle("half", half);
  el.classList.toggle("small", !n && !el.querySelector(".outcome"));  // 只有按鈕的（要不要重抽……）：自己的場地和手牌要看得到
  el.style.height = half ? `${high + 4}px` : "";
  el.style.setProperty("--tch", `${Math.max(64, Math.min(150, ((innerWidth - 20) / cols - 14) / 0.7156, (high - 130) / Math.ceil(n / cols) - 24))}px`);
}

// ---- 放大
const outer = (el) => { const up = el.parentElement && el.parentElement.closest("[data-card]"); return up ? outer(up) : el; };  // 牌組裡一格和格子裡的卡圖都有卡號：一格只算一張
const nextOf = (n, i, d) => (i + d + n) % n;
const zoomBox = (el) => (!el ? "inspect" : el.closest("#deckpop") ? "deckinspect" : el.closest("#lobby") ? "pickinspect" : "inspect");  // 卡片在哪個視窗，就用那個視窗的說明區
function closeZoom() {
  document.body.classList.remove("sheet", "deckzoom");
  document.querySelectorAll(".inspect.zoomed").forEach((el) => el.classList.remove("zoomed"));
}
function openZoom(el = READ.el) {  // 翻的是同一區的卡：手牌、視窗裡的卡、同一邊場上的成員
  const zone = el && el.closest(".hand, .tcards, .zcards, .mat, .deckview");
  if (zone && zone.matches(".deckview")) el = outer(el);
  READ.list = zone ? [...zone.querySelectorAll("[data-card]")].filter((x) => x.dataset.card !== "?" && !x.closest(".pile, .used, .held") && !(zone.matches(".deckview") && outer(x) !== x)) : [];
  if (el && !READ.list.includes(el)) READ.list = [el];
  READ.at = Math.max(0, READ.list.indexOf(el));
  READ.box = zoomBox(el);
  if (READ.box === "inspect") document.body.classList.add("sheet");
  else { document.body.classList.add("deckzoom"); $(READ.box).classList.add("zoomed"); }
  turnZoom(0);
}
function turnZoom(d) {
  const list = READ.list, bar = document.querySelector(".zoombar"), keep = INSPECT;
  bar.classList.toggle("one", list.length < 2);
  if (!list.length) return;
  READ.at = nextOf(list.length, READ.at, d);
  const { card, uid } = list[READ.at].dataset;
  INSPECT = READ.box;
  inspect(card, uid === undefined ? undefined : Number(uid));
  INSPECT = keep;
  $(READ.box).scrollTop = 0;
  bar.querySelector("span").textContent = `${READ.at + 1}／${list.length}`;
}
document.querySelector(".zoom").addEventListener("click", (event) => { if (event.target.closest("[data-zoom]")) openZoom(); else setReading(false); });
document.querySelector(".zoombar").addEventListener("click", (event) => {
  const b = event.target.closest("button");
  if (b && b.dataset.turn) turnZoom(Number(b.dataset.turn));
  else if (b) closeZoom();
});
// 牌組內容（視窗和換牌組）：點卡片就放大。關掉後清單沒有重畫，還在原本的位置
document.addEventListener("click", (event) => {
  const el = PHONE.matches && !event.target.closest("button, a") && event.target.closest(".deckview [data-card]");
  if (el) openZoom(el);
});

// ---- 選單
$("menubtn").addEventListener("click", () => document.body.classList.add("menu"));
$("phonemenu").addEventListener("click", (event) => { if (event.target.id === "phonemenu" || event.target.closest("button")) document.body.classList.remove("menu"); });
PHONE.addEventListener("change", () => { document.body.classList.remove("menu"); closeZoom(); render(); });
