// 對打的所有操作都在卡桌上：點或拖卡片；桌上沒有的卡（牌組、存檔區……）和是非題攤在「托盤」，結束步驟、不選放在中線的按鈕。
// 只把「目前的合法選項」對應到畫面上的東西，規則全部由引擎決定；對不上的選項一律進托盤，不會不見。
// 選項和桌上的東西怎麼對應，寫在 gesture.js。
const MOUSE = { moves: [], picked: null, el: null /* 點到的是哪一張：同一種卡可能有好幾張 */, drag: null, tray: null, folded: "" };  // folded: 哪一個選擇的托盤被收起來； moves: [{i, text, src, dst}]；picked: 選起來的 src
const mouseOn = () => !busy && !PLAY && !(THINK && THINK.wait) && MOUSE.moves.length > 0;
// 放開的時候比看起來寬一點：上場放到自己這半邊的空位也算
const hitEls = (dst) => (dst === "back" ? dstEls("mat") : dstEls(dst));

// 每次重畫之後呼叫：整理目前的選項，擺好托盤和中線的按鈕，標出能拿的卡
function wireMouse() {
  MOUSE.moves = [];
  MOUSE.picked = null;
  MOUSE.tray = null;
  dropGhost();
  closeMenu();
  $("board").classList.remove("lose");
  const game = STATE && STATE.game, decision = game && game.decision;
  const seeing = game && (PLAY ? PLAY.snap : game.snap).looking;
  if (seeing && seeing.player === game.me && (PLAY || busy)) lookTray(PLAY ? PLAY.snap : game.snap);  // 動畫中、等回應時視窗也留在原地
  if (game && PLAY) addDock([`<button id="skip">跳過動畫</button>`]);
  else if (game && game.result) openTray(resultHtml());
  else if (decision && !busy) {
    const rest = [], trayCards = [];
    for (const option of decision.options) {
      const move = gesture(option.action, decision);
      const fromTray = move && move.src && move.src.startsWith("t:");
      if (!move || (move.src && !fromTray && !srcEls(move.src).length) || (move.dst && !dstEls(move.dst).length)) { rest.push(option); continue; }
      MOUSE.moves.push({ i: option.i, text: option.text, ...move, lose: lossOf(option.action, decision) });
      if (fromTray && !trayCards.includes(option.action[1])) trayCards.push(option.action[1]);
      // 翻開的吶喊：可以直接點成員，也可以拿起來拖過去
      if (option.action[0] === "send_cheer" && srcEls("held").length) MOUSE.moves.push({ i: option.i, text: option.text, src: "held", dst: move.dst });
    }
    if (trayCards.length === 1) MOUSE.moves.filter((move) => move.src && move.src.startsWith("t:")).forEach((move) => MOUSE.moves.push({ ...move, src: null }));  // 只有一種卡：直接點成員也可以
    const inTray = trayCards.length > 0 || rest.some((option) => !(option.action[0] in DOCK));
    const cards = PHONE.matches && (trayCards.length > 0 || rest.some(cardOfOption));  // 手機選牌：「不選」和「選這張」一起放在最下面一條，位置留給卡片
    const docked = rest.filter((option) => ALWAYS_DOCK.includes(option.action[0]) || ((!inTray || cards) && option.action[0] in DOCK));
    if (inTray) openTray(trayHtml(decision, trayCards, rest.filter((o) => !docked.includes(o))));
    if (!inTray && putting()) openTray(putHtml());  // 從手牌選的：托盤只列已經選好的
    addDock(docked.map((option) => `<button data-opt="${option.i}" title="${escapeHtml(option.text)}" class="${decision.options.length === 1 ? "only" : ""}"><b class="pct"></b>${DOCK[option.action[0]]}</button>`));
    for (const option of rest) {
      const card = !docked.includes(option) && cardOfOption(option);
      MOUSE.moves.push({ i: option.i, text: option.text, ...(card ? { src: `o:${option.i}`, dst: "mine", tap: true } : { src: null, dst: `o:${option.i}` }) });
    }
  }
  lossBar(decision);
  if (decision && !busy && !PLAY && revealed()) addDock([`<button id="keepmine">照我選的</button><button id="takebest">改用AI選擇</button>`]);
  paintMouse();
}

// 要失去卡的選擇：桌子上寫清楚，能選的卡改成紅框、標「丟掉」；點了先問一次才算數。直接拖到目的地的不問
function lossBar(decision) {
  const list = MOUSE.moves.filter((move) => move.lose), info = boardAll(".hand.mine")[0];
  if (!decision || busy || PLAY || !list.length || !info) return;
  const board = $("board"), base = board.getBoundingClientRect(), box = info.getBoundingClientRect(), el = document.createElement("div"), hand = list.some((move) => move.src);
  board.classList.add("lose");
  board.style.setProperty("--tag", `"${list[0].lose}"`);
  el.className = "lossbar";
  el.textContent = `${hand ? "選 1 張手牌" : "選成員身上的卡"}，${list[0].lose}`;
  board.appendChild(el);
  // 可以不付的：「不選」跟著放在旁邊，不然在中線太遠，會以為一定要選
  const no = PHONE.matches ? [] : decision.options.filter((o) => o.action[0] === "skip").flatMap((o) => boardAll(`.dock [data-opt="${o.i}"]`));
  if (no.length) {
    const from = no[0].parentElement, dock = document.createElement("div");
    dock.className = "dock";
    dock.append(...no);
    el.appendChild(dock);
    if (!from.children.length) from.remove();
  }
  Object.assign(el.style, { left: `${box.left + box.width / 2 - base.left}px`, top: `${box.top - 24 - base.top}px` });
}
// 點一下就算數。手機要先看效果，再按「選這張」（phone.js）；視窗裡照順序放回牌組的可以重選，照樣一直點下去
const oneTap = (move) => !!move.tap && (!PHONE.matches || (move.src.startsWith("o:") && PUT_ASKS.includes(STATE.game.decision.kind)));
// 連續放好幾張回牌組的（標號碼的那種）不逐張問，最後一張還有得選才問（放下去就不能重選了）
const askLoss = (move) => { const decision = STATE.game.decision; return move.lose && !(PUT_ASKS.includes(decision.kind) && (decision.left > 1 || (putting() && decision.options.length === 1))); };
function openLoss(move, el, x, y) {
  closeMenu();
  const box = document.createElement("div"), card = el && (el.dataset.card ? el : el.querySelector("[data-card]")), bounds = el ? el.getBoundingClientRect() : { left: x, width: 0, top: y };
  box.id = "movemenu";
  box.className = "loss";
  box.innerHTML = `<b>${move.src && card ? escapeHtml(CARDS[baseNo(card.dataset.card)].name) : escapeHtml(move.text)}</b><button data-yes>${move.lose}${move.src ? "這張" : ""}</button><button data-no>取消</button>`;
  document.body.appendChild(box);
  box.style.left = `${Math.max(8, Math.min(bounds.left + bounds.width / 2 - box.offsetWidth / 2, innerWidth - box.offsetWidth - 8))}px`;
  box.style.top = `${Math.max(8, bounds.top - box.offsetHeight - 12)}px`;  // 在卡片上方，連點兩下不會按到
  if (el) el.classList.add("losing");
  box.querySelector("[data-yes]").onclick = () => { closeMenu(); if (mouseOn()) { MOUSE.el = el; doMove(move); } };
  box.querySelector("[data-no]").onclick = () => closeMenu();
}

// ---- 托盤：攤在對手那半邊上面，自己的場地和手牌都看得到；可以收起來看對手的場面
const cardOfOption = (option) => option.card || (option.action[0] === "trigger" && CARDS[String(option.action[1]).split(":")[0]] ? String(option.action[1]).split(":")[0] : null);
const faceAt = (option, i = 0) => (option.faces || [])[i] || cardOfOption(option) || option.action[1];  // 同卡號混放幾種版本時，每張各自的圖
function trayHtml(decision, cards, opts) {
  const name = cardLabelHtml;
  const item = (attr, number, text) => `<div class="titem" ${attr}><b class="pct"></b>${cardFace(number)}<div class="tname">${text}</div></div>`;
  // 同一種卡有幾張就擺幾張，不合併寫張數。擺不下由 placeTray 縮小卡片。手機的由 phone.js 的 mergeSame 合併
  const many = (k, html) => Array.from({ length: k || 1 }, (_, i) => html(i));
  const look = lookNow(STATE.game.snap), slotted = look ? look.cards.map(baseNo) : [];
  const inLook = (number) => slotted.includes(number);  // 看牌組上面幾張：每張留在原本的位置，不能選的變淡、拿走的留空格、選好順序的標號碼
  const faces = (look ? lookItems(look, decision) : []).concat(cards.filter((number) => !inLook(number)).flatMap((number) => { const option = decision.options.find((v) => v.action[1] === number); return many(option.copies, (i) => item(`data-tray="${number}"`, faceAt(option, i), name(number))); }))
    .concat(opts.filter((o) => cardOfOption(o) && !inLook(cardOfOption(o))).flatMap((option) => many(option.copies, (i) => item(`data-opt="${option.i}"`, faceAt(option, i), ["choose_card", "trigger"].includes(option.action[0]) ? name(cardOfOption(option)) : escapeHtml(option.text)))));
  const buttons = opts.filter((o) => !cardOfOption(o)).map((option) => `<button data-opt="${option.i}"><b class="pct"></b>${bold(escapeHtml(option.text))}</button>`);
  if (look && STATE.game.redo) buttons.push(REDO);
  return `${look ? "" : putHtml()}<div class="ttitle">${look && look.numbered ? `<small>已選 ${look.order.length} 張，還要選 ${look.cards.length - look.order.length} 張</small>　` : ""}${escapeHtml(decision.prompt)}</div>${decision.about ? `<div class="tabout">${escapeHtml(decision.about)}</div>` : ""}
    ${faces.length ? `<div class="tcards" ${look ? 'data-z="look"' : ""}>${faces.join("")}</div>` : ""}${buttons.length || look ? `<div class="tbtns">${buttons.join("")}</div>` : ""}`;
}
// 看牌組上面幾張的視窗。從開始看到放回去為止都是同一批格子，大小和位置不變（不然突然縮小）
const cardLabelHtml = (number) => `${escapeHtml(CARDS[number] ? CARDS[number].name : number)}<i>${baseNo(number)}</i>`;
// 正在排順序時，用開始排之前的場面（選過的還在原位），order 是依序選了 cards 的第幾張
function lookNow(snap) {
  const looking = snap.looking;
  if (!looking) return null;
  if (!PLAY && putting() && PUTS.start.looking) return { ...PUTS.start.looking, order: PUTS.order.concat(PICKING ? [PICKING.k] : []), numbered: true };
  return PLAY || !PICKING ? looking : { ...looking, order: [PICKING.k], numbered: PICKING.put };
}
function lookItems(k, decision) {
  let i = 0;
  return (k.slots || k.cards).map((number) => {
    if (number === null) return `<div class="titem gone"><div class="hole"></div></div>`;
    const at = i++, no = k.numbered ? (k.order || []).indexOf(at) + 1 : 0, option = !no && decision && decision.options.find((option) => option.action.includes(baseNo(number)));
    const move = option && gesture(option.action, decision), attr = !option ? "" : move && move.src === `t:${baseNo(number)}` ? `data-tray="${baseNo(number)}"` : `data-opt="${option.i}"`;
    return `<div class="titem ${decision && !option && !no ? "off" : ""}" data-k="${at}" ${attr}>${no ? `<i class="no">${no}</i>` : ""}<b class="pct"></b>${cardFace(number)}<div class="tname">${CARDS[number] ? cardLabelHtml(number) : ""}</div></div>`;
  });
}
function lookTray(snap) {
  const k = lookNow(snap);
  openTray(`<div class="ttitle">${lookTitle(k)}</div><div class="tcards" data-z="look">${lookItems(k, null).join("")}</div><div class="tbtns"></div>`);
  MOUSE.tray.querySelector(".tfold").style.visibility = "hidden";  // 動畫中不能收起來（會重畫）
}
// 送出選擇時，記下點的是哪一格：同名的卡有好幾張，號碼要標在點的那張上
let PICKING = null;  // {k 第幾張（looking.cards 或開始排之前的）, put 是不是在排順序}
function notePick(i) {
  PICKING = null;
  const game = STATE.game, decision = game && game.decision, look = game && lookNow(game.snap), option = decision && decision.options.find((option) => option.i === i);
  if (!look || !option) return;
  const used = look.numbered ? look.order || [] : [], ok = (k) => option.action.includes(baseNo(look.cards[k])) && !used.includes(k);
  const hit = MOUSE.el && MOUSE.el.dataset && MOUSE.el.dataset.k !== undefined ? Number(MOUSE.el.dataset.k) : -1;
  const k = ok(hit) ? hit : look.cards.findIndex((_, x) => ok(x));
  if (k >= 0) PICKING = { k, put: PUT_ASKS.includes(decision.kind) };
}
// 送出選擇時，記下點的是視窗裡的哪張卡。攤開來看的從那一格出發，其他的從牌組或存檔區出發；自己拖過去的從放開的地方接著飛。一次要選好幾張的會累積
let TAKEN = [];
function noteTaken(i) {
  const game = STATE.game, decision = game && game.decision, option = decision && decision.options.find((option) => option.i === i), drop = MOUSE.drop;
  MOUSE.drop = null;
  TAKEN = TAKEN.filter((t) => decision && !t.used && t.record === game.record && t.kind === decision.kind);
  if (!ANIM.speed || !option || option.action[0] === "trigger" || PUT_ASKS.includes(decision.kind) || !MOUSE.tray) return;
  const els = MOUSE.moves.filter((move) => move.i === i && move.src && /^[ot]:/.test(move.src)).flatMap((move) => srcEls(move.src));
  const at = els.includes(MOUSE.el) ? MOUSE.el : els[0], card = at && at.querySelector("[data-card]");
  if (!card) return;
  const look = !!lookNow(game.snap) && at.dataset.k !== undefined, r = centerOf(card);
  TAKEN.push({ n: card.dataset.card, look, g: !look && drop ? { ...r, ...drop } : null, record: game.record, kind: decision.kind });
}
const REDO = `<button data-redo title="順序全部重選">重選</button>`;
// 照順序放回牌組：已經選好的列在托盤最上面，全部選完再一起放
function putHtml() {
  const cards = putting();
  if (!cards) return "";
  const left = STATE.game.decision.left;
  return `<div class="puts"><b>已選 ${cards.length} 張${left ? `，還要選 ${left} 張` : ""}</b><div class="tcards">${cards.map((number, i) => `<div class="titem"><i class="no">${i + 1}</i>${cardFace(number)}</div>`).join("")}</div>${STATE.game.redo ? REDO : ""}</div>`;
}
function openTray(html) {
  const folded = MOUSE.folded === hintKey();
  const el = document.createElement("div");
  el.className = `tray${folded ? " folded" : ""}${html.includes('data-z="look"') ? " look" : ""}`;
  el.innerHTML = `<button class="tfold">收起，看場面</button>${html}`;
  $("board").appendChild(el);
  boardAll(".looking").forEach((x) => x.remove());  // 看到的牌改列在托盤裡
  MOUSE.tray = el;
  el.querySelector(".tfold").onclick = () => foldTray(true);
  const redo = el.querySelector("[data-redo]");
  if (redo) redo.onclick = () => { if (!busy && !PLAY) post("/api/redo"); };
  placeTray();
  if (folded) addDock([`<button id="unfold">打開選單</button>`]);
}
function foldTray(on) { MOUSE.folded = on ? hintKey() : ""; render(); }
function placeTray() {
  const line = boardAll(".centerline")[0], mat = boardAll(".mat.theirs")[0];
  if (!MOUSE.tray || !line || !mat) return;
  if (PHONE.matches) { placePhoneTray(MOUSE.tray); return; }
  const base = $("board").getBoundingClientRect(), list = line.getBoundingClientRect(), m = mat.getBoundingClientRect();
  const el = MOUSE.tray, hand = boardAll(".hand.mine")[0], n = el.querySelectorAll(".titem").length;
  el.classList.toggle("many", n > 7 && !el.classList.contains("look"));
  // 寬版：左右可以用到兩側說明欄的邊，卡才能大
  const box = (s) => { const x = document.querySelector(s); return x && x.getBoundingClientRect(); }, a = box("main > .inspect"), b = box("main .side");
  const wide = ANIM.wide && a && b && b.left - a.right > m.width + 16, left = wide ? a.right + 8 : m.left, width = wide ? b.left - a.right - 16 : m.width;
  const put = (bottom, h) => {
    el.style.setProperty("--tch", `${h}px`);
    Object.assign(el.style, { left: `${left - base.left}px`, width: `${width}px`, bottom: `${base.bottom - bottom + 2}px`, maxHeight: `${bottom - base.top - 8}px` });
    return el.scrollHeight <= el.clientHeight + 1;
  };
  // 卡片盡量大：對手場地放得下 160 以上就放那裡，不然往下用到手牌上緣；卡太多才縮小，不用在視窗裡捲
  const low = hand ? Math.max(list.bottom, hand.getBoundingClientRect().top) : list.top;
  if (el.classList.contains("look")) {  // 看牌組上面幾張：只照張數算，標題和按鈕變了大小也不變
    const fits = (h, bottom) => Math.ceil(n / Math.max(1, Math.floor((width - 40) / (h * 0.7156 + 26)))) * (h + 64) + 150 <= bottom - base.top - 8;
    for (const [bottom, least] of [[list.top, 160], [low, 56]]) for (let h = 220; h >= least; h -= 6) if (fits(h, bottom)) { put(bottom, h); return; }
  }
  for (let h = 220; h >= 160; h -= 10) if (put(list.top, h)) return;
  for (let h = 220; h >= 56; h -= 6) if (put(low, h)) return;
}
function addDock(buttons) {
  const line = PHONE.matches ? $("board") : boardAll(".centerline")[0];  // 手機的按鈕放在最下面一條
  if (!line || !buttons.length) return;
  let el = line.querySelector(".dock");
  if (!el) { el = document.createElement("div"); el.className = "dock"; line.appendChild(el); }
  el.insertAdjacentHTML("beforeend", buttons.join(""));
  const on = (id, f) => { const b = $(id); if (b) b.onclick = f; };
  on("skip", cancelAnimation);
  on("unfold", () => foldTray(false));
  on("keepmine", () => play(THINK.body));
  on("takebest", () => play({ i: THINK.h.best }));
}
$("board").addEventListener("click", (event) => {  // 用鍵盤按（Tab 選、Enter）；滑鼠由 pointerup 處理
  const b = event.detail === 0 && event.target.closest("button[data-opt]");
  if (b && mouseOn()) play({ i: Number(b.dataset.opt) });
});

const pickedEls = () => { const all = srcEls(MOUSE.picked); return all.includes(MOUSE.el) ? [MOUSE.el] : all; };
// 做第 i 個選項；從手牌拿的，附上是第幾張
function doMove(move) {
  const k = move.src && move.src.startsWith("h:") ? boardAll(`[data-z="hand-${STATE.game.me}"] .card`).indexOf(MOUSE.el) : -1;
  const el = MOUSE.el && (MOUSE.el.dataset.card ? MOUSE.el : MOUSE.el.querySelector("[data-card]"));  // 點的是哪個版本
  play({ i: move.i, hand: k >= 0 ? k : null, face: el ? el.dataset.card : null });
}

function paintMouse() {
  boardAll(".can-pick, .picked, .can-drop").forEach((el) => el.classList.remove("can-pick", "picked", "can-drop"));
  for (const move of MOUSE.moves) {
    if (!move.src) { if (!move.dst.startsWith("o:")) dstEls(move.dst).forEach((el) => el.classList.add("can-drop")); }
    else srcEls(move.src).forEach((el) => el.classList.add("can-pick"));
    if (move.src && move.src === MOUSE.picked && move.dst) dstEls(move.dst).forEach((el) => el.classList.add("can-drop"));
  }
  if (MOUSE.picked) pickedEls().forEach((el) => el.classList.add("picked"));
  const tip = $("mousetip");
  if (tip) {
    const has = (test) => MOUSE.moves.some(test);
    tip.textContent = !MOUSE.moves.length ? "" : srcEls("held").length ? "把翻開的吶喊拖到藍色發亮的成員，或直接點成員。" : MOUSE.picked ? "放到藍色發亮的地方；點別的地方取消。"
      : has((move) => move.src && move.src.startsWith("t:")) ? "先點托盤裡的卡，再點藍色發亮的成員，也可以直接拖過去。"
      : has((move) => move.src && move.src.startsWith("o:")) ? "點托盤裡的卡就選好了，也可以拖到自己這邊。"
      : has((move) => move.lose) ? "點紅框的卡，再按一次確認。" : has((m) => m.tap) ? "點綠色發亮的卡就選好了。"
      : has((move) => move.src) ? "綠色發亮的卡可以拖曳，或點一下再點目標。"
      : has((move) => !move.dst.startsWith("o:")) ? "直接點藍色發亮的成員。" : "按卡桌上的按鈕。";
  }
  paintHints();
  paintPhone();
}

// ---- AI 提示直接標在桌上：每張能動的卡標勝率，最推薦的一個一律加黃框，勝率一樣也只挑一個；拿起一張後改標可以放的位置
// 和整體最推薦的差不多的（advise_steps() 算好的 close）加細黃框，同一種卡有好幾張就每張都加（最推薦的那種，第一張粗框、其餘細框）；玩家選擇的藍框優先
// 蓋在最上面的一層，不擋滑鼠，也不會跟著橫放的卡一起轉
const nearBest = (i) => !!(hint && hint.close && hint.close[i]) && i !== hint.best;
function paintHints() {
  boardAll(".hintlayer, .hc > .hintbox").forEach((el) => el.remove());
  boardAll(".hc.front").forEach((el) => el.classList.remove("front"));
  boardAll(".tray .best, .dock .best, .tray .mine, .dock .mine, .tray .near, .dock .near").forEach((el) => el.classList.remove("best", "mine", "near"));
  boardAll(".pct").forEach((el) => (el.textContent = ""));
  if (!hint || !mouseReady()) return;
  const was = revealed(), mine = new Set();  // 先想再看：玩家選擇標藍框
  const spots = new Map();  // 代號 → 這張卡（或位置）能做的選項裡，勝率最高的那個
  for (const move of MOUSE.moves) {
    const own = move.src && (/^[ot]:/.test(move.src) || (move.tap && PHONE.matches)) ? move.src : !move.src && move.dst.startsWith("o:") ? move.dst : null;  // 托盤和按鈕：拿起別張時也留著
    const key = own && (move.src !== MOUSE.picked || move.tap) ? own : MOUSE.picked ? (move.src === MOUSE.picked ? move.dst : null) : move.src || move.dst;
    if (!key || key === "held" || key === "mine") continue;
    if (was && move.i === was.body.i) mine.add(key);
    const old = spots.get(key);
    if (old === undefined || hint.rates[move.i] > hint.rates[old]) spots.set(key, move.i);
  }
  const layer = document.createElement("div");
  layer.className = "hintlayer";
  // 最推薦的那個在桌上的位置；拿起的卡裡沒有它時，框這張卡最好的放法
  const top = [...spots.keys()].find((key) => spots.get(key) === hint.best) ?? [...spots.keys()].reduce((a, key) => (a === null || hint.rates[spots.get(key)] > hint.rates[spots.get(a)] ? key : a), null);
  const base = $("board").getBoundingClientRect();
  const pct = (i) => (hint.only ? "" : `${Math.round(100 * hint.rates[i])}%`);  // 只有一個選項、勝率還沒算好：先只框
  for (const [key, most] of spots) {
    const i = mine.has(key) && key !== top ? was.body.i : most;  // 藍框標的是玩家選擇那個做法，和右欄相同
    const close = nearBest(i) || (!hint.only && i === hint.best), near = (k) => close && !(k === 0 && (key === top || mine.has(key)));
    if (/^[ot]:/.test(key)) {
      srcEls(key).forEach((el, k) => {
        el.querySelector(".pct").textContent = pct(i);
        el.classList.toggle("best", key === top && k === 0);  // 同一種卡有好幾張：只框第一張
        el.classList.toggle("mine", mine.has(key) && k === 0);
        el.classList.toggle("near", near(k));
      });
      continue;
    }
    for (const [k, el] of (isSrc(key) || /^h:/.test(key) ? srcEls(key) : dstEls(key)).entries()) {
      const bounds = el.getBoundingClientRect(), box = document.createElement("div");
      box.className = `hintbox${key === top && k === 0 ? " best" : ""}${mine.has(key) && k === 0 ? " mine" : ""}${near(k) ? " near" : ""}`;
      Object.assign(box.style, { left: `${bounds.left - base.left}px`, top: `${bounds.top - base.top}px`, width: `${bounds.width}px`, height: `${bounds.height}px` });
      box.innerHTML = pct(i) && `<span>${pct(i)}</span>`;
      const slot = el.closest(".hand.mine .hc");
      if (slot) {  // 手牌：框貼在卡上，指著時一起往上；最推薦的疊到最前面，不會被旁邊的卡蓋住
        const next = slot.nextElementSibling, front = k === 0 && (key === top || mine.has(key));
        Object.assign(box.style, { left: `${el.offsetLeft}px`, top: `${el.offsetTop}px`, width: `${el.offsetWidth}px`, height: `${el.offsetHeight}px` });
        if (next && box.firstChild) box.firstChild.style.left = `${Math.min(el.offsetWidth, next.offsetLeft - slot.offsetLeft) / 2}px`;  // 數字標在原本露出來的部分，才不會和旁邊的疊在一起
        slot.classList.toggle("front", front);
        slot.appendChild(box);
        continue;
      }
      layer.appendChild(box);
    }
  }
  $("board").appendChild(layer);
}
const mouseReady = () => !busy && !PLAY && STATE && STATE.game && STATE.game.decision;
const isSrc = (key) => MOUSE.moves.some((move) => move.src === key) && !MOUSE.picked;
addEventListener("resize", () => {
  placeTray();
  paintHints();
  const bar = boardAll(".lossbar")[0];
  if (bar) { bar.remove(); lossBar(STATE.game.decision); }
});

const srcAt = (el) => [...new Set(MOUSE.moves.map((move) => move.src))].find((s) => s && srcEls(s).some((x) => x.contains(el))) || null;

// 這個點上、從 src 出發的選項。成員比整個區域優先（Bloom 疊到後台的成員，不會被當成上場）
function movesAt(src, x, y) {
  let els = document.elementsFromPoint(x, y);
  const cover = els[0] && els[0].closest(".tray, .dock");
  if (cover) els = els.filter((el) => cover.contains(el));  // 托盤底下的成員點不到
  const hit = MOUSE.moves.filter((move) => move.src === src && move.dst && hitEls(move.dst).some((t) => els.includes(t)));
  const onMember = hit.filter((move) => move.dst.startsWith("m:"));
  return onMember.length ? onMember : hit;
}

function perform(moves, x, y, el = null, dropped = false) {
  if (moves.length === 1 && !dropped && askLoss(moves[0])) { openLoss(moves[0], el || dstEls(moves[0].dst)[0], x, y); return; }
  if (moves.length === 1) { closeMenu(); doMove(moves[0]); return; }
  openMenu(moves, x, y);
}

// 同一個手勢有好幾種做法（哪個藝能、用哪些吶喊付交棒費用、哪個推し技能）：跳出小選單
const whyOf = (i) => { const option = STATE.game.decision.options.find((option) => option.i === i); return option && option.why ? `<span class="why">${bold(escapeHtml(option.why))}</span>` : ""; };
function openMenu(moves, x, y) {
  closeMenu();
  const el = document.createElement("div");
  el.id = "movemenu";
  const top = hint && (moves.find((move) => move.i === hint.best) || moves.reduce((a, move) => (hint.rates[move.i] > hint.rates[a.i] ? move : a)));
  el.innerHTML = moves.map((move) => `<button data-i="${move.i}" class="${move === top ? "best" : ""}">${hint ? `<b class="rate">${Math.round(100 * hint.rates[move.i])}%</b> ${nearBest(move.i) ? `<small class="near">差不多</small> ` : ""}` : ""}${bold(escapeHtml(move.text))}${whyOf(move.i)}</button>`).join("") + `<button data-i="">取消</button>`;
  document.body.appendChild(el);
  el.style.left = `${Math.max(8, Math.min(x, innerWidth - el.offsetWidth - 8))}px`;
  el.style.top = `${Math.max(8, Math.min(y, innerHeight - el.offsetHeight - 8))}px`;
  el.querySelectorAll("button").forEach((b) => (b.onclick = () => {
    closeMenu();
    if (b.dataset.i !== "" && mouseOn()) doMove(moves.find((move) => move.i === Number(b.dataset.i)));
    else pick(null);
  }));
}
function closeMenu() { const el = $("movemenu"); if (el) el.remove(); boardAll(".losing").forEach((x) => x.classList.remove("losing")); }
function pick(src, el = null) { MOUSE.picked = src; MOUSE.el = el; paintMouse(); }
function dropGhost() { if (MOUSE.drag && MOUSE.drag.ghost) MOUSE.drag.ghost.remove(); MOUSE.drag = null; }

function startGhost(drag) {
  const box = drag.el.getBoundingClientRect();
  const g = drag.el.cloneNode(true);
  g.classList.remove("can-pick", "picked", "can-drop", "new", "hit");
  g.classList.add("ghost");
  g.style.setProperty("--ch", `${drag.el.offsetHeight}px`);
  g.style.left = `${box.left + box.width / 2}px`;
  g.style.top = `${box.top + box.height / 2}px`;
  drag.dx = box.left + box.width / 2 - drag.x;
  drag.dy = box.top + box.height / 2 - drag.y;
  document.body.appendChild(g);
  drag.ghost = g;
}

$("board").addEventListener("pointerdown", (event) => {
  if (!mouseOn() || event.button !== 0 || !event.isPrimary) return;
  MOUSE.drop = null;
  closeMenu();
  const src = srcAt(event.target);
  // 已經選了一張，這一下點在目標上：等放開時當成「點目標」，不要改拿目標那張
  const onTarget = MOUSE.picked && movesAt(MOUSE.picked, event.clientX, event.clientY).length > 0;
  MOUSE.drag = { id: event.pointerId, x: event.clientX, y: event.clientY, src, was: MOUSE.picked, onTarget,
                 el: src && srcEls(src).find((x) => x.contains(event.target)), ghost: null };
});

document.addEventListener("pointermove", (event) => {
  const drag = MOUSE.drag;
  if (!drag || event.pointerId !== drag.id || !drag.src || (PHONE.matches && drag.src.startsWith("o:"))) return;
  if (!drag.ghost) {
    if (PHONE.matches && swipeHand(drag, event)) return;
    if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 8) return;
    startGhost(drag);
    pick(drag.src, drag.el);
  }
  drag.ghost.style.left = `${event.clientX + drag.dx}px`;
  drag.ghost.style.top = `${event.clientY + drag.dy}px`;
});

document.addEventListener("pointerup", (event) => {
  const drag = MOUSE.drag;
  if (!drag || event.pointerId !== drag.id) return;
  const dragged = !!drag.ghost;
  dropGhost();
  if (!mouseOn() || drag.swipe) return;
  const { clientX: x, clientY: y } = event;
  if (dragged) {
    const hit = movesAt(drag.src, x, y);
    MOUSE.drop = { x: x + drag.dx, y: y + drag.dy };  // 拖過去的從放開的地方接著飛
    if (hit.length) perform(hit, x, y, null, true); else pick(null);  // 放到不行的地方：回到原位
    return;
  }
  if (drag.onTarget) { perform(movesAt(drag.was, x, y), x, y); return; }
  const direct = movesAt(null, x, y);
  if (direct.length) { perform(direct, x, y); return; }
  const tap = MOUSE.moves.filter((move) => move.src && move.src === drag.src && oneTap(move));
  if (tap.length) { MOUSE.el = drag.el; perform(tap, x, y, drag.el); return; }
  if (!drag.src || (drag.src === drag.was && drag.el === MOUSE.el)) { pick(null); return; }  // 再點一次同一張：放下
  pick(drag.src, drag.el);
  const now = MOUSE.moves.filter((move) => move.src === drag.src && !move.dst);  // 推し技能、起動贈禮：沒有目標，跳選單確認
  if (now.length && !PHONE.matches) openMenu(now, x, y);
});

document.addEventListener("pointercancel", () => { const dragged = MOUSE.drag && MOUSE.drag.ghost; dropGhost(); if (mouseOn() && (dragged || !PHONE.matches)) pick(null); });  // 手機捲動視窗也會進來：選著的卡留著
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && mouseOn()) { dropGhost(); closeMenu(); pick(null); } });
document.addEventListener("pointerdown", (event) => {  // 點桌子以外的地方：取消
  if (mouseOn() && (MOUSE.picked || $("movemenu")) && !event.target.closest(PHONE.matches ? "#board, #movemenu, #mid, .inspect, .zoom, .zoombar" : "#board, #movemenu")) { closeMenu(); pick(null); }
});
