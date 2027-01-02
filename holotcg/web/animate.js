// 兩格場面之間的動畫：比較前後場面，推算哪張卡從哪一區到哪一區，再讓卡片飛過去。重播和對打共用。
// 呼叫 animateStep(前, 後, 重畫函式, 這一步的資料)。
// 只看送到畫面的場面資料；遮住的卡（"?"）用卡背飛，不會洩漏對手的手牌。

const ANIM = {
  speed: Number(localStorage.getItem("animSpeed") ?? (matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1)),
  token: 0,
  wide: false,  // 寬版畫面（對戰頁設定）：卡片飛久一點
  stay: [],  // 停在畫面上等下一段動畫的卡：打出去、還沒離開的支援卡
  attack: null,  // 宣告了、還沒打中的藝能：{args, turn, tally}
  soft: false,  // 正在放的是裝飾用的特效（softly）
  pickHand: false,  // 猜拳時讓人選出什麼（對戰頁設定；重播不問）
  panel: null,  // 寫著傷害算式的那塊牌子
  settle: [],  // 動畫中暫時顯示舊數字的地方：中斷時改成新的
};

// 節奏：全部動畫用同一個拍子。一拍是一張卡從一區到另一區的時間：抽牌、上場、指派吶喊、衝出去打中都是一拍。
// 要看清楚的演兩拍（展示、放回牌組、蓄力、傷害數字、擊倒），效果的名牌兩拍半，要讀字的布條和 Bloom 的光三拍。新的動畫也從這裡挑，不要另外寫毫秒
const BEAT = 480, WIDE_TIME = 1.15;  // 寬版的卡飛得比較遠，一拍久一點
const TEMPO = { go: 1, show: 2, effect: 2.5, banner: 3, big: 4 };
const beats = (k) => (k * BEAT * (ANIM.wide ? WIDE_TIME : 1)) / (ANIM.speed || 1);

// 音效：檔案和授權在 web/sounds/，由 play_server 提供，瀏覽器版放在網站的 sounds/（window.ROOT）；直接開檔案的重播沒有聲音。
// 每種：[檔名（好幾個就隨機挑）, 音量, 最多放幾毫秒]。提示音的檔案比卡片聲大很多，所以音量調低，聽起來才差不多
const SFX = {
  slide: [["slide2", "slide3"], 0.8], place: [["place2"], 1], tuck: [["tuck2"], 0.9], shuffle: [["shuffle"], 1, 1300], dice: [["dice"], 1],
  charge: [["charge"], 0.5], hit: [["hit"], 1], heavy: [["heavy"], 0.8], down: [["down"], 0.7], life: [["life"], 0.5],
  bloom: [["bloom"], 0.35], collab: [["collab"], 0.25], effect: [["effect"], 0.22], heal: [["heal"], 0.22], oshi: [["oshi"], 0.45], turn: [["turn"], 0.4], win: [["win"], 0.35], lose: [["lose"], 0.45],
};
const SOUND = { vol: Number(localStorage.getItem("sound") ?? 0.35), last: {} };
function playSound(name, delay = 0) {
  if (!SOUND.vol || !ANIM.speed || typeof Audio === "undefined" || !(window.ROOT || /^http/.test(location.protocol))) return;
  const token = ANIM.token;
  setTimeout(() => {
    const now = performance.now(), [files, gain, max] = SFX[name];
    if (token !== ANIM.token || now - (SOUND.last[name] || -99) < 60) return;  // 被中斷的不放；同時好幾張只響一次
    SOUND.last[name] = now;
    const a = new Audio(`${window.ROOT || "/"}sounds/${files[Math.floor(Math.random() * files.length)]}.ogg`);
    a.volume = Math.min(1, SOUND.vol * gain);
    if (max) setTimeout(() => a.pause(), max / ANIM.speed);
    a.play().catch(() => {});  // 瀏覽器還不准出聲（沒點過頁面）、沒有檔案：不出聲就好
  }, delay);
}

function animSpeedSelect() {
  const opts = [[0.6, "慢"], [1, "正常"], [2, "快"], [0, "關"]];
  return `<label class="imgtoggle">動畫 <select id="animSpeed">${opts.map(([v, t]) => `<option value="${v}" ${v === ANIM.speed ? "selected" : ""}>${t}</option>`).join("")}</select></label>${volumeSelect()}`;
}
const volumeSelect = () => `<label class="imgtoggle">音效 <select id="soundVol">${[[0, "關"], [0.35, "小"], [0.65, "中"], [1, "大"]].map(([v, t]) => `<option value="${v}" ${v === SOUND.vol ? "selected" : ""}>${t}</option>`).join("")}</select></label>`;
document.addEventListener("change", (event) => {
  if (event.target.id === "soundVol") {
    SOUND.vol = Number(event.target.value);
    localStorage.setItem("sound", SOUND.vol);
    playSound("place");  // 試聽
    return;
  }
  if (event.target.id !== "animSpeed") return;
  ANIM.speed = Number(event.target.value);
  localStorage.setItem("animSpeed", ANIM.speed);
  if (!ANIM.speed) cancelAnimation();
});

function reveal(el) { el.style.visibility = ""; el.removeAttribute("data-hidden"); }
function conceal(el) { el.style.visibility = "hidden"; el.setAttribute("data-hidden", "1"); }

// 停掉正在播的動畫，畫面直接到位。next：上一步正常演完、接著演下一步，裝飾用的光（soft）讓它自己演完
function cancelAnimation(next = false) {
  ANIM.token++;
  const b = $("board");
  b.getAnimations({ subtree: true }).forEach((a) => a.cancel());
  document.querySelectorAll(next ? ".fly:not(.soft), .fly-dmg" : ".fly, .fly-dmg").forEach((el) => { el.getAnimations().forEach((a) => a.cancel()); el.remove(); });
  b.querySelectorAll("[data-hidden]").forEach(reveal);
  ANIM.settle.splice(0).forEach((run) => run());
  b.classList.remove("animating");
  ANIM.stay = [];
  ANIM.panel = null;
}

const zoneEl = (zone) => document.querySelector(`#board [data-z="${zone}"]`);
const uidEl = (uid) => document.querySelector(`#board [data-uid="${uid}"]`);
const handEl = (player, i) => document.querySelectorAll(`#board [data-z="hand-${player}"] .card`)[i];
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const untilFinished = (a) => a.finished.then(() => true, () => false);

// 元素的中心點，和沒有旋轉時的大小
function centerOf(el) {
  if (!el) return null;
  const box = el.getBoundingClientRect();
  return { x: box.left + box.width / 2, y: box.top + box.height / 2, w: el.offsetWidth, h: el.offsetHeight };
}
const sizeOf = (rect) => Math.max(rect.w, rect.h);
const membersOf = (playerState) => [playerState.center, playerState.collab, ...playerState.back].filter(Boolean);

// b 比 a 多出來的位置（同一種卡視為先出現的留著）
function addedIndexes(a, b) {
  const left = new Map();
  for (const n of a) left.set(n, (left.get(n) || 0) + 1);
  const out = [];
  b.forEach((number, i) => { const k = left.get(number) || 0; if (k) left.set(number, k - 1); else out.push(i); });
  return out;
}
const added = (a, b) => addedIndexes(a, b).map((i) => b[i]);
function removeOne(list, number) { const k = list.indexOf(number); if (k < 0) return false; list.splice(k, 1); return true; }

// 推算這一步有哪些卡移動，依 phase 順序播放：
// （從成員身上拿掉的卡 lift：平常在 2，送吶喊那一步在 4.5）
// -1 付代價（交棒的吶喊、推し技能的 Holo 能量）、0 打出到舞台、1 放進 Holo 能量、2 進存檔區、3 進手牌、4 吶喊送到成員身上、5 翻開吶喊、3.5 看牌組上面幾張（攤在桌子中央）、6 用完的支援卡進存檔區（10.7.2.5.1.1：最後才進去）。
// from／to：區域名稱（"deck-0"；"play-0" 是桌面中央，"used-0" 是使用中的支援卡停的位置）、["uid", 成員]、["hand", 玩家, 第幾張]、["held", 玩家]（翻開的吶喊）、["look", 玩家, 第幾張]（正在看的牌）
// step 是這一步的動作：打出去的那張手牌要先認出來，不然同一步又抽到同一種卡時，前後手牌看起來一樣，會配錯
function planMoves(prev, next, step = {}) {
  const moves = [];
  const resolving = (s, player) => (s.resolving || []).filter((x) => x.player === player).map((x) => x.card);
  for (const player of [0, 1]) {
    const a = prev.players[player], b = next.players[player];
    const before = new Map(membersOf(a).map((member) => [member.uid, member]));
    const after = new Map(membersOf(b).map((member) => [member.uid, member]));
    const toArchive = added(a.archive, b.archive), fromArchive = added(b.archive, a.archive);
    const n0 = (step.actor ?? 0) === player ? step.card : null;
    const attached = n0 && [...after.values()].some((member) => member.stack && added((before.get(member.uid) || {}).attached || [], member.attached).includes(n0));
    const left = n0 && (step.kind === "place" || step.kind === "bloom"
      || (step.kind === "support" && (attached || toArchive.includes(n0) || resolving(next, player).includes(n0))));
    const spot = (step.actor ?? 0) === player ? step.hand ?? null : null;  // 人打出的是畫面上的第幾張
    const hi = spot !== null ? spot : left ? (a.hand.includes(n0) ? a.hand.indexOf(n0) : a.hand.lastIndexOf("?")) : -1;  // 打出去的是第幾張
    // 手牌全部洗回牌組再抽（重抽、hBP07-094）：同名的卡也不算留在手上，全部飛回去再重抽
    const reset = (b.hand_resets || 0) > (a.hand_resets || 0);
    const rest = a.hand.map((_, i) => i).filter((i) => i !== hi), kept = reset ? [] : rest.map((i) => a.hand[i]);
    const gone = reset ? rest.slice() : addedIndexes(b.hand, kept).map((k) => rest[k]), come = reset ? b.hand.map((_, i) => i) : addedIndexes(kept, b.hand);
    // 引擎說了從成員身上回手牌的卡（hBP10-099）：同一步也丟了手牌，張數或卡名看起來沒變時，補上丟的和回來的那一張
    const returned = new Map();
    for (const x of next.placed || []) if (x.player === player && x.zone === "hand") {
      const free = (i) => !returned.has(i), face = (i) => b.hand[i] === "?" || baseNo(b.hand[i]) === x.number;  // 自己的手牌寫成「卡號__版本」
      let i = come.find((k) => free(k) && face(k));
      if (i === undefined) {
        i = b.hand.map((_, k) => k).filter((k) => free(k) && face(k)).pop();
        const lost = rest.filter((k) => !gone.includes(k) && (a.hand[k] === "?" || a.hand[k] === b.hand[i])).pop();
        if (i === undefined || lost === undefined) continue;
        come.push(i);
        gone.push(lost);
      }
      returned.set(i, x);
    }
    if (hi >= 0) gone.unshift(hi);
    const out = { deck: a.deck - b.deck + (reset ? gone.length - (hi >= 0 ? 1 : 0) : 0), life: a.life.length - b.life.length,
                  cheer: a.cheer_deck - b.cheer_deck, holo: a.holopower - b.holopower };
    const draw = (zone) => (out[zone] > 0 ? (out[zone]--, `${zone}-${player}`) : null);
    const fromHand = (number) => {
      let k = gone.findIndex((i) => a.hand[i] === number);
      if (k < 0) k = gone.findIndex((i) => a.hand[i] === "?");
      return k < 0 ? null : ["hand", player, gone.splice(k, 1)[0]];
    };
    // 正在看的牌組上面幾張：這一步離開的（拿走、放回去）從攤開的位置出發。any：認不出是哪張時，剩下的隨便一張
    const lookA = prev.looking && prev.looking.player === player ? prev.looking.cards.slice() : [], lookB = next.looking && next.looking.player === player ? next.looking.cards : [];
    let leave = lookA.length - lookB.length;
    const order = ((prev.looking && prev.looking.player === player && prev.looking.order) || []).slice();  // 人點的是第幾張（同名的卡有好幾張時）
    const fromLook = (number, any = false) => {
      if (leave <= 0) return null;
      let k = order.find((i) => lookA[i] === number) ?? lookA.indexOf(number);
      if (k < 0) k = lookA.indexOf("?");
      if (k < 0 && any) k = lookA.findIndex(Boolean);
      if (k < 0) return null;
      const card = lookA[k];
      lookA[k] = null;
      leave--;
      return { from: ["look", player, k], card };
    };
    const arc = (number) => (removeOne(fromArchive, number) ? `archive-${player}` : null);
    // 從還在舞台上的成員身上（吶喊、道具、底下疊的卡）拿掉的卡：先抽出來給人看，再飛走。
    // 送吶喊那一步順便發生的，等吶喊送完再演
    const pulled = [], pullPhase = step.kind === "send_cheer" ? 4.5 : step.kind === "baton" && (step.actor ?? 0) === player ? -1 : 2;  // 交棒先付吶喊、再交換（8.7）
    for (const oldMember of before.values()) {
      const member = after.get(oldMember.uid);
      if (oldMember.stack && member && member.stack) for (const number of added([...member.stack, ...member.attached], [...oldMember.stack, ...oldMember.attached])) pulled.push({ uid: oldMember.uid, n: number });
    }
    const pull = (number) => { const i = pulled.findIndex((pull) => pull.n === number); return i < 0 ? null : ["uid", pulled.splice(i, 1)[0].uid]; };
    const add = (phase, from, to, card, more) => { if (from) moves.push({ phase, from, to, card, ...more }); };

    for (const member of after.values()) {
      const oldMember = before.get(member.uid), to = ["uid", member.uid];
      if (!member.stack) { if (!oldMember) add(0, fromHand("?") || `deck-${player}`, to, "?", { hide: true }); continue; }
      if (oldMember && !oldMember.stack) continue;  // 背面朝上的成員翻開
      for (const number of oldMember ? added(oldMember.stack, member.stack) : member.stack.slice(-1)) {
        add(0, fromHand(number) || arc(number) || draw("deck"), to, member.face_down ? "?" : number, { hide: !oldMember });
      }
      for (const number of added(oldMember ? oldMember.attached : [], member.attached)) {
        if (CARDS[number].type !== "cheer") {
          const own = attached && number === n0;  // 剛打出去的那張：已經在桌子中央放大過，從那裡付上去
          add(0, (own && fromHand(number) && `play-${player}`) || fromHand(number) || arc(number) || draw("deck"), to, number, { shrink: true });
        }
      }
    }
    for (let k = b.holopower - a.holopower, i = 0; k > 0; k--, i++) {  // late：聯動本身放的那張以外，都是效果造成的，等效果演完
      add(1, draw("deck") || (gone.length ? ["hand", player, gone.pop()] : null), `holo-${player}`, "?", { late: i > 0 || step.kind !== "collab" });
    }
    // 效果處理完的支援卡：從桌面中央進存檔區
    const done = added(resolving(next, player), resolving(prev, player));
    if (left && step.kind === "support" && !attached) {
      gone.shift();
      if (!resolving(next, player).includes(n0)) done.push(n0);
    }
    for (const number of done) if (removeOne(toArchive, number)) add(6, `used-${player}`, `archive-${player}`, number);
    for (const number of toArchive) {
      let from = fromHand(number);
      const out1 = from ? null : pull(number);
      if (out1) { add(pullPhase, out1, `archive-${player}`, number, { lift: true }); continue; }
      if (!from) {  // 離開舞台的成員和身上的卡
        const oldMember = [...before.values()].find((theMember) => {
          if (!theMember.stack) return false;
          const member = after.get(theMember.uid);
          return added(member && member.stack ? [...member.stack, ...member.attached] : [], [...theMember.stack, ...theMember.attached]).includes(number);
        });
        if (oldMember) from = ["uid", oldMember.uid];
      }
      const cost = !from && step.kind === "oshi_skill" && (step.actor ?? 0) === player ? draw("holo") : null;  // 推し技能先付 Holo 能量，再處理效果（12.1.3、10.7.2.4）
      if (cost) { add(-1, cost, `archive-${player}`, number, { flip: false }); continue; }
      add(2, from || (CARDS[number].type === "cheer" ? draw("life") || draw("cheer") : draw("holo") || draw("deck")), `archive-${player}`, number);
    }
    for (const i of come) {
      const home = returned.get(i);
      if (home) { add(3, ["uid", home.uid], ["hand", player, i], home.number, { hide: true }); continue; }
      const number = b.hand[i], eye = fromLook(number, number === "?");
      if (eye) { add(3, eye.from, ["hand", player, i], number === "?" ? eye.card : number, { hide: true, flip: number === "?" && eye.card !== "?" }); continue; }
      const under = number !== "?" ? pull(number) : out.deck <= 0 && !fromArchive.length && pulled.some((pull) => CARDS[pull.n].type !== "cheer") ? pull(pulled.find((pull) => CARDS[pull.n].type !== "cheer").n) : null;
      if (under) { add(3, under, ["hand", player, i], number, { hide: true, lift: true }); continue; }  // 疊在底下的成員回手牌
      const open = number === "?" ? (fromArchive.length && out.deck <= 0 ? (fromArchive.shift(), `archive-${player}`) : null) : arc(number);
      add(3, open || draw("deck") || draw("holo"), ["hand", player, i], open ? number : "?", { hide: true, flip: !open && number !== "?" });
    }
    if (lookB.length && !(prev.looking && prev.looking.player === player)) {
      if (next.looking.stage) lookB.forEach((number, i) => {  // 從成員身上拿下來、要排順序的吶喊（hBP09-014）
        const j = pulled.findIndex((pull) => (number === "?" ? CARDS[pull.n].type === "cheer" : pull.n === number));
        if (j < 0) return;
        const [pull] = pulled.splice(j, 1);
        add(3.5, ["uid", pull.uid], ["look", player, i], pull.n, { hide: true, flip: number === "?", lift: true, fan: [i, lookB.length] });
      });
      else lookB.forEach((number, i) => add(3.5, draw(next.looking.zone) || `${next.looking.zone}-${player}`, ["look", player, i], "?", { hide: true, flip: number !== "?", cheer: next.looking.zone === "cheer" }));
    }
    let sent = prev.held && prev.held.player === player ? prev.held.card : null;  // 上一步翻開、這一步送出去的吶喊
    if (b.deck > a.deck || reset) for (const i of gone) add(1, ["hand", player, i], `deck-${player}`, "?");
    for (const theMember of after.values()) {
      if (!theMember.stack) continue;
      const oldMember = before.get(theMember.uid);
      for (const number of added(oldMember && oldMember.attached ? oldMember.attached : [], theMember.attached)) {
        if (CARDS[number].type !== "cheer") continue;
        if (number === sent) { add(4, ["held", player], ["uid", theMember.uid], number, { shrink: true }); sent = null; continue; }
        const eye = fromLook(number);
        if (eye) { add(4, eye.from, ["uid", theMember.uid], number, { shrink: true }); continue; }
        const giver = [...before.values()].find((member) => member.stack && member.uid !== theMember.uid
          && added((after.get(member.uid) || {}).attached || [], member.attached).includes(number));
        // 都不是的話：上一步已經翻開、這一步才送出。吶喊步驟是應援牌組翻的，其他是失去的生命
        const top = draw("life") || draw("cheer");
        const gift = String(top).startsWith("cheer") && (step.actor ?? 0) !== player && ["choose_holomem", "oshi_skill"].includes(step.kind);  // 對方送來的：先送，對方才抽牌（hBP10-006）
        if (top) { add(gift ? 2.5 : 4, top, ["uid", theMember.uid], number, { shrink: true, show: true }); continue; }  // 翻開就直接送的：先停一下給人看
        const old = arc(number), i = old || !giver ? -1 : pulled.findIndex((pull) => pull.uid === giver.uid && pull.n === number);
        if (i >= 0) pulled.splice(i, 1);  // 換給別人的，不是放回牌組
        add(4, old || (giver ? ["uid", giver.uid] : `${prev.step === "cheer" ? "cheer" : "life"}-${player}`), ["uid", theMember.uid], number, { shrink: true });
      }
    }
    // 從應援牌組（或失去的生命）翻開一張，等玩家決定送給誰
    if (next.held && next.held.player === player && !(prev.held && sent)) {
      const top = draw("life") || draw("cheer"), number = next.held.card;
      add(5, top || arc(number) || pull(number), ["held", player], top ? "?" : number, { hide: true, flip: !!top, cheer: true });
    }
    // 剩下的都是放回牌組的：吶喊回應援牌組，其他回主牌組
    // 吶喊拿下來了、還在排放回去的順序（hBP09-014）：應援牌組還沒變多，先停在桌子中央，之後一張一張放
    let back = b.cheer_deck - a.cheer_deck;
    for (const pull of pulled) {
      const cheer = CARDS[pull.n].type === "cheer";
      add(pullPhase, ["uid", pull.uid], !cheer ? `deck-${player}` : back-- > 0 ? `cheer-${player}` : `play-${player}`, pull.n, { lift: true });
    }
    // 引擎說了是放到牌組頂還是底：對到剛才推算的移動，沒有的補上（從存檔區，或攤開來看的那幾張，在桌子中央）
    const seen = typeof step.card === "string" && (step.actor ?? 0) === player && canSee(player) ? step.card : "?";
    for (const [put, x] of (next.placed || []).entries()) {
      if (x.player !== player || x.zone === "hand") continue;
      const known = x.card || null;  // 一次放好幾張時，自己放的每一張都知道是哪張
      const to = `${x.zone}-${player}`, move = moves.find((y) => y.to === to && !y.at && (!known || (y.card === "?" ? Array.isArray(y.from) && a.hand[y.from[2]] === known : y.card === known)));
      if (move) { move.at = x.at; move.put = put; if (move.card === "?" && Array.isArray(move.from) && canSee(player)) move.card = a.hand[move.from[2]] || "?"; continue; }
      const eye = fromLook(known || seen, true);
      if (eye) { add(2, eye.from, to, known || (eye.card === "?" ? seen : eye.card), { put, at: x.at, cheer: x.zone === "cheer" }); continue; }
      const number = fromArchive.find((c) => (CARDS[c].type === "cheer") === (x.zone === "cheer"));
      if (number) removeOne(fromArchive, number);
      add(2, number ? `archive-${player}` : `play-${player}`, to, number || known || seen, { put, at: x.at, cheer: x.zone === "cheer" });
    }
    // 存檔區洗回牌組的（hBP10-071）：沒有放頂或放底，一張接一張飛回去，都到了再洗牌
    for (const x of next.shuffled || []) if (x.player === player) for (const number of fromArchive.slice()) {
      if ((CARDS[number].type === "cheer") === (x.zone === "cheer") && removeOne(fromArchive, number)) add(2, `archive-${player}`, `${x.zone}-${player}`, number, { back: true });
    }
  }
  return moves.sort((x, y) => x.phase - y.phase || (y.put ?? 0) - (x.put ?? 0));  // 放回牌組的：先選的比較上面，所以最後才畫，疊在其他張上面
}
// 同一步放回同一個牌組的卡排成一組：i 第幾個畫，n 共幾張，no 選的順序（卡上的號碼，1 在最上面）
function numberPuts(moves) {
  const puts = {};
  for (const move of moves) if (move.at) (puts[move.to + move.at] ||= []).push(move);
  for (const list of Object.values(puts)) list.forEach((move, i) => Object.assign(move, { i, n: list.length, no: list.length - i }));
}

// 從牌組（或攤開來看的那幾張）、Holo 能量公開的卡（shown），對到這一步把它拿走的那個移動：展示完就從桌子中央接著飛，不再從牌組飛一次。
// 展示項目的 moves[i] 是第 i 張的移動（沒有就是 undefined，展示完消失）；認領的移動 open 設成 []，放停在桌上的那張
function joinShown(moves, shown, next) {
  const hand = (t) => next.players[t[1]].hand[t[2]];
  for (const x of shown) {
    const from = `${x.zone}-${x.player}`;
    x.moves = x.cards.map((number) => {
      if (!/^(deck|holo)-/.test(from)) return undefined;
      const eye = (move) => move.from[0] === "look" && move.from[1] === x.player;  // 從攤開的幾張裡公開的
      const can = moves.filter((move) => !move.open && !move.at && (move.from === from || eye(move))), toHand = (move) => Array.isArray(move.to) && move.to[0] === "hand";
      const move = can.find((y) => y.card === number || (toHand(y) && hand(y.to) === number)) || can.find((y) => toHand(y) && hand(y.to) === "?");
      if (move) Object.assign(move, { open: [], card: number, flip: toHand(move) && hand(move.to) === "?" });
      return move;
    });
  }
  return moves.sort((a, b) => a.phase - b.phase || !!a.open - !!b.open);  // 同一段裡，展示過的排在後面
}

// 自己在視窗裡點的卡：從它真正在的地方（牌組、存檔區……）直接飛到目的地，不用先放到桌子中央給自己看（不然點了會忽然跑到中央）。
// taken：[{n 卡號, g 自己拖到哪裡放開（用點的沒有）, look 是不是攤開來看的那幾張}]，對到的移動記在 m.taken
function matchTaken(moves, next, taken) {
  const face = (move) => (move.card !== "?" ? move.card : !Array.isArray(move.to) ? "?" : move.to[0] === "hand" ? next.players[move.to[1]].hand[move.to[2]] : move.to[0] === "held" ? next.held.card : "?");
  for (const t of taken) {
    const can = moves.filter((move) => !move.taken && !move.at && (t.look ? move.from[0] === "look" : typeof move.from === "string" && /^(deck|archive|cheer|holo)-/.test(move.from)) && baseNo(face(move)) === baseNo(t.n));
    const m = can.find((x) => face(x) === t.n) || can[0];
    if (!m) continue;
    Object.assign(m, { card: face(m), flip: false, cheer: false, show: false, taken: t });
    if (t.g) m.g0 = t.g;
    t.used = true;
  }
}
function holdCard(number, rect) {  // 停在原地等著飛的卡
  const el = flyCard(cardFace(number), rect);
  el.style.transform = "translate(-50%, -50%)";
  return el;
}

const placeEl = (t) => (Array.isArray(t) ? (t[0] === "uid" ? uidEl(t[1]) : t[0] === "held" ? document.querySelector(`#board [data-z="held-${t[1]}"] .card`) : t[0] === "look" ? document.querySelectorAll('#board [data-z="look"] .card')[t[2]] : handEl(t[1], t[2])) : null);
function placeGeo(t) {
  if (t[0] === "look") return centerOf(placeEl(t)) || placeGeo(`play-${t[1]}`);
  if (Array.isArray(t)) return centerOf(placeEl(t) || (t[0] === "hand" ? zoneEl(`hand-${t[1]}`) : null));
  if (t.startsWith("play-")) {
    const tableBox = centerOf(document.querySelector("#board .table")), c = placeGeo(t.replace("play", "archive"));
    return tableBox && c && { ...c, x: tableBox.x, y: tableBox.y };
  }
  const z = zoneEl(t);
  if (!z) return null;
  const cards = z.querySelectorAll(".card, .empty");
  return centerOf(cards[cards.length - 1] || z);
}

// 飛行中的卡：放在 body 上，大小和起點的卡一樣
function flyCard(html, rect) {
  const el = document.createElement("div");
  el.className = "fly";
  el.style.setProperty("--ch", `${sizeOf(rect)}px`);
  el.style.left = `${rect.x}px`;
  el.style.top = `${rect.y}px`;
  el.innerHTML = html;
  document.body.appendChild(el);
  return el;
}
const pose = (origin, x, y, scale, rot = 0) => `translate(${x - origin.x}px, ${y - origin.y}px) translate(-50%, -50%) rotate(${rot}deg) scale(${scale})`;
const turned = (zone) => (typeof zone === "string" && /^(holo|life)/.test(zone) ? -90 : 0);  // 這兩區的卡橫放，往左倒（和橫的卡背圖同方向，放下去才不會突然轉半圈）

const putTime = (move) => (move.n > 1 && !move.lift ? 3.4 : 2);  // 放回牌組要多久（幾倍 dur）。太慢會拖住流程
// 放回牌組：先放大停在牌組旁邊，翻成卡背。放到最底下的，整疊牌組抬起來，卡從旁邊塞進底下，牌組再壓下來；
// 放到最上面的從上面疊上去。一次放好幾張的，先攤成一排（1 號在最上面，每張都露出號碼），
// 各自在原位翻成卡背，再收攏、整疊一起放。不能疊好才一起翻：真的牌那樣翻，1 號會跑到最底下。
// 對手從成員身上放回去的，順序不公開（4.1.5.1），不疊給人看。牌組發金光，旁邊寫出放在哪裡（不然不明顯）
async function runPlace(move, from, to, delay, dur) {
  let out = null;
  if (move.lift) {  // 還在成員身上的：先從成員底下抽出來
    const token = ANIM.token;
    if (delay) await wait(delay);
    if (token !== ANIM.token) return;
    delay = 0;
    out = coverMember(move.from[1]);
    if (out) { from = out.g; setTimeout(() => out.el.remove(), dur * putTime(move) * 0.2); }
  }
  const cheer = move.cheer || (typeof move.to === "string" && move.to.startsWith("cheer")), back = backCard(cheer ? "cheer" : ""), bottom = move.at === "bottom";
  const n = move.n || 1, i = move.i || 0;  // 一次放好幾張：第 i 張，共 n 張
  const known = move.card !== "?", pack = n > 1 && !move.lift, face = known ? cardFace(move.card) : back;
  const numbered = (html) => (pack && known ? `<div class="fly-num pack"><i class="no">${move.no}</i>${html}</div>` : html);
  const el = flyCard(numbered(face), from), scale = sizeOf(to) / sizeOf(from);
  const all = dur * putTime(move), left = to.x > innerWidth / 2 ? -1 : 1;
  const at = (x, y, zone) => ({ transform: pose(from, x, y, scale * zone) }), fan = move.lift ? i - (n - 1) / 2 : 0, side = at(to.x + left * to.w * (1.35 + fan * 0.3), to.y - (bottom ? 0 : to.h * 0.35), 1.3);
  el.style.opacity = 0;
  if (pack) { el.style.opacity = 1; el.style.transform = pose(from, from.x, from.y, 1); }  // 輪到之前先攤在原地
  // 疊成一疊：號碼大的往下錯開；整疊不能超出畫面
  const h = to.h * 1.3, step = h * Math.min(0.28, 1.2 / Math.max(1, n - 1)), half = (h + step * (n - 1)) / 2;
  const mid = Math.max(half + 8, Math.min(innerHeight - half - 8, to.y - (bottom ? 0 : to.h * 0.35))), spread = (k) => at(to.x + left * to.w * 1.35, mid + (move.no - (n + 1) / 2) * step * k, 1.3), row = spread(1), near = spread(0.35);
  const time = pack ? { turn: 0.4, open: 0.6, up: 0.68, go: 0.72, over: 0.82, there: 0.92 } : { turn: 0.48, open: 0.5, up: 0.6, go: 0.62, over: 0.78, there: 0.88 };
  const flip = known ? setTimeout(() => { el.innerHTML = numbered(back); }, delay + all * time.turn) : 0;  // 看不到是哪張的本來就是卡背，不用翻
  playSound("tuck", delay + all * time.over);
  const jobs = [untilFinished(el.animate([
    ...(out ? liftFrames(out, fan).map((x, j) => ({ ...x, offset: [0, 0.1, 0.17][j] })) : [{ transform: pose(from, from.x, from.y, 1), offset: 0 }]), ...(pack ? [{ ...row, offset: 0.14 }, { ...row, offset: 0.36 }, ...(known ? [{ transform: `${row.transform} scaleX(0)`, offset: time.turn }] : []), { ...row, offset: 0.44 }, { ...row, offset: 0.6 }, { ...near, offset: 0.68 }, { ...near, offset: time.go }] : [{ ...side, offset: out ? 0.3 : 0.24 }, { ...side, offset: 0.42 }]),
    ...(pack ? [] : [{ transform: known ? `${side.transform} scaleX(0)` : side.transform, offset: time.turn }, { ...side, offset: time.turn + 0.05 }, { ...side, offset: time.go }]),
    ...(bottom ? [] : [{ ...at(to.x, to.y - to.h * 0.4, 1.15), offset: time.over }]), { ...at(to.x, to.y, 1), offset: time.there }, { ...at(to.x, to.y, 1), offset: 1 },
  ].map((x) => ({ opacity: 1, ...x })), { duration: all, delay, easing: "linear" })).then(() => el.remove())];
  const made = [el];
  let pileCard = null;
  if (!i) {  // 牌組和說明整組只有一個，由第一張負責
    const tag = document.createElement("div");
    tag.className = "fly fly-where";
    tag.textContent = `放到${cheer ? "應援牌組" : "牌組"}${bottom ? "最底下" : "最上面"}${n > 1 ? `（${n} 張${known && !move.lift ? "，1 號在上面" : ""}）` : ""}`;
    document.body.appendChild(tag);
    const over = to.y - to.h * 1.05;
    tag.style.left = `${to.x + left * to.w * 0.7}px`;
    tag.style.top = `${pack ? (mid - half > 40 ? mid - half - 22 : mid + half + 22) : over > 20 ? over : to.y + to.h * 1.05}px`;  // 不擋到疊起來的卡
    tag.style.opacity = 0;
    jobs.push(untilFinished(tag.animate([[0, 0], [1, 0.08], [1, 0.95], [0, 1]].map(([opacity, offset]) => ({ opacity, offset, transform: "translate(-50%, -50%)" })), { duration: all, delay })));
    made.push(tag);
    if (bottom) {
      const cover = flyCard(back, to), z = zoneEl(move.to), down = time.there;
      cover.classList.add("fly-cover", "fly-deck");
      cover.style.opacity = 0;
      made.push(cover);
      const home = pose(to, to.x, to.y, 1), up = pose(to, to.x - left * to.w * 0.1, to.y - to.h * 0.34, 1.04, -left * 5);
      jobs.push(untilFinished(cover.animate([[home, 0], [home, time.open], [up, time.up], [up, down], [pose(to, to.x, to.y + 3, 0.97), 1 - (1 - down) * 0.35], [home, 1]].map(([transform, offset]) => ({ transform, offset, opacity: 1 })), { duration: all, delay })));
      // 真的那疊先藏起來，抬起來的時候底下才是空的
      pileCard = z && z.querySelector(".card");
      if (pileCard) setTimeout(() => { if (cover.isConnected) conceal(pileCard); }, delay);
    }
  }
  await Promise.all(jobs);
  clearTimeout(flip);
  for (const x of made) x.remove();
  if (pileCard) reveal(pileCard);
}

// 吶喊、裝備（道具、吉祥物、粉絲）付給成員：飛到成員旁邊（靠自己那側），再塞到成員卡底下。
// 成員卡複製一張蓋在上面，看起來才會在底下
const isTuck = (move) => !move.at && Array.isArray(move.to) && move.to[0] === "uid" && !!move.shrink;
const tuckTime = (move, dur) => dur * (move.show ? 2 : 1);  // 自己付的一拍，和抽牌一樣；對手付的先給人看清楚，兩拍
async function runTuck(move, from, to, delay, dur) {
  const token = ANIM.token, all = tuckTime(move, dur);
  if (delay) await wait(delay);
  const c = token === ANIM.token ? coverMember(move.to[1]) : null;
  if (typeof move.from === "string" && move.from.startsWith("play-")) ANIM.stay.splice(0).forEach((x) => x.remove());  // 對手打出的裝備：停在桌子中央的那張換成飛的這張
  if (!c) return;
  const { el: cover, rested, side } = c, s = rested ? 0.8 : 1, r = rested ? 90 : 0, el = flyCard(cardFace(move.card), from);
  const scale = (sizeOf(to) / sizeOf(from)) * s * 0.96, y = to.y + side * to.h * (rested ? 0.52 : 0.62), out = pose(from, to.x, y, scale, r), r0 = turned(move.from);
  const seen = move.show ? [{ transform: pose(from, from.x, from.y - 20, 1.3, 0), offset: 0.17 }, { transform: pose(from, from.x, from.y - 20, 1.3, 0), offset: 0.4 }] : [];
  await untilFinished(el.animate([{ transform: pose(from, from.x, from.y, 1, r0), offset: 0 }, ...seen, { transform: out, offset: move.show ? 0.68 : 0.5 }, { transform: out, offset: move.show ? 0.76 : 0.62 },
    { transform: pose(from, to.x, to.y, scale, r), offset: 1 }], { duration: all, easing: "linear" }));
  el.remove();
  cover.remove();
}

// 成員卡複製一張蓋在最上面，底下的卡塞進去、抽出來才看得出是在下面
function coverMember(uid) {
  const member = uidEl(uid);
  if (!member || !member.cloneNode) return null;
  const rect = centerOf(member), face = member.cloneNode(true), el = flyCard("", rect);
  face.removeAttribute("data-uid");
  face.classList.remove("new", "hit", "source", "can-pick", "picked", "can-drop");
  face.style.visibility = "";
  el.appendChild(face);
  el.classList.add("fly-cover");
  el.style.transform = "translate(-50%, -50%)";
  return { el, g: rect, rested: member.classList.contains("rested"), side: member.closest(".mat.theirs") ? -1 : 1 };  // side：往自己那側抽
}
// 藏在成員底下 → 抽出來露出一半 → 停一下
function liftFrames(c, fan = 0) {
  const s = c.rested ? 0.77 : 0.96, r = c.rested ? 90 : 0, out = { transform: pose(c.g, c.g.x + fan * c.g.w * 0.35, c.g.y + c.side * c.g.h * (c.rested ? 0.52 : 0.62), s, r) };
  return [{ transform: pose(c.g, c.g.x, c.g.y, s, r) }, out, out];
}
// 成員身上的卡被拿掉：從底下抽出來，停一下再飛走（不然吶喊突然蓋在成員上面）
const LIFT_TIME = 2, LIFT_OUT = 0.45;  // 總共幾倍 dur、抽出來停到幾成
async function runLift(move, from, to, delay, dur) {
  const token = ANIM.token, all = dur * LIFT_TIME;
  if (delay) await wait(delay);
  if (token !== ANIM.token) return;
  playSound("slide");
  const c = coverMember(move.from[1]) || { g: from, side: 1 }, [i, n] = move.fan || [0, 1];
  const el = flyCard(cardFace(move.card), c.g);
  if (c.el) setTimeout(() => c.el.remove(), all * LIFT_OUT);
  const done = await untilFinished(el.animate([...liftFrames(c, i - (n - 1) / 2).map((x, j) => ({ ...x, offset: [0, 0.25, LIFT_OUT][j] })),
    { transform: pose(c.g, to.x, to.y, sizeOf(to) / sizeOf(c.g), turned(move.to)), offset: 1 }], { duration: all, easing: "linear" }));
  el.remove();
  await arrive(move, done, dur);
}
// 飛到了：露出目標的卡，要翻面的翻過來
async function arrive(move, done, dur) {
  const t = done && move.hide ? placeEl(move.to) : null;
  if (!t) return;
  reveal(t);
  if (move.flip) await untilFinished(t.animate([{ transform: "rotateY(90deg)" }, { transform: "none" }], { duration: dur * 0.4 }));
}

async function runFly(move, from, to, delay, dur) {
  if (move.at) return runPlace(move, from, to, delay, dur);
  if (isTuck(move)) return runTuck(move, from, to, delay, dur);
  if (move.lift) return runLift(move, from, to, delay, dur);
  const waiting = move.open || (typeof move.from === "string" && /^(used|play)-/.test(move.from) ? ANIM.stay.splice(0) : []);  // 停在桌上的那張：開始飛的時候換成飛的這張
  playSound("slide", delay);
  if (waiting.length) setTimeout(() => waiting.forEach((x) => x.remove()), delay);
  const el = flyCard(move.card === "?" ? backCard(move.cheer ? "cheer" : "") : cardFace(move.card), from);
  el.style.opacity = 0;
  const into = move.phase === 0 && !move.shrink && Array.isArray(move.to) ? placeEl(move.to) : null, rested = !!into && into.classList.contains("rested");  // Bloom 到橫放的成員：跟著橫放
  const scale = (sizeOf(to) / sizeOf(from)) * (move.shrink ? 0.35 : rested ? 0.8 : 1);
  const r0 = move.open || (move.taken && (move.taken.look || move.taken.g)) ? 0 : turned(move.from), r1 = rested ? 90 : turned(move.to);
  const done = await untilFinished(el.animate(move.show ? [
    { transform: pose(from, from.x, from.y, 1, r0), opacity: 1 },
    { transform: pose(from, from.x, from.y - 20, 1.3, 0), opacity: 1, offset: 0.25 },
    { transform: pose(from, from.x, from.y - 20, 1.3, 0), opacity: 1, offset: 0.6 },
    { transform: pose(from, to.x, to.y, scale, r1), opacity: 1 },
  ] : [
    { transform: pose(from, from.x, from.y, 1, r0), opacity: 1 },
    { transform: pose(from, (from.x + to.x) / 2, (from.y + to.y) / 2 - 18, Math.max(1, (1 + scale) / 2) * 1.1, (r0 + r1) / 2), opacity: 1 },
    { transform: pose(from, to.x, to.y, scale, r1), opacity: 1 },
  ], { duration: move.show ? dur * 2 : dur, delay, easing: "ease-in-out" }));
  el.remove();
  await arrive(move, done, dur);
}

// 洗牌：從牌堆裡抽出一小疊，移到旁邊再蓋回最上面，連續五次
async function runShuffle(player, zone, dur) {
  const rect = placeGeo(`${zone}-${player}`);
  if (!rect) return;
  const r = turned(zone), tag = document.createElement("div"), times = 5, each = dur / (times + 0.6), jobs = [], cards = [];
  tag.className = "fly fly-where";
  playSound("shuffle");
  tag.textContent = "洗牌";
  document.body.appendChild(tag);
  tag.style.left = `${rect.x + (rect.x > innerWidth / 2 ? -1 : 1) * (rect.w * 1.6 + tag.offsetWidth / 2)}px`;
  tag.style.top = `${rect.y}px`;
  const side = rect.x > innerWidth / 2 ? -1 : 1;  // 往桌子中間抽，不會跑出畫面
  for (let i = 0; i < times; i++) for (let k = 0; k < 3; k++) {  // 一小疊三張，錯開一點看得出厚度
    const el = flyCard(backCard(zone === "cheer" ? "cheer" : ""), rect), lie = (x, y, rot) => pose(rect, rect.x + x + k * 2, rect.y + y - k * 2, 1, r + rot);
    cards.push(el);
    jobs.push(untilFinished(el.animate([{ transform: lie(0, 0, 0), opacity: 0, offset: 0 }, { transform: lie(side * rect.w * 0.25, 0, side * 2), opacity: 1, offset: 0.12 },
      { transform: lie(side * rect.w * 0.95, rect.h * 0.06, side * 7), opacity: 1, offset: 0.45 }, { transform: lie(side * rect.w * 0.5, -rect.h * 0.2, side * 3), opacity: 1, offset: 0.72 }, { transform: lie(0, 0, 0), opacity: 1, offset: 1 }],
      { duration: each * 1.5, delay: i * each, easing: "ease-in-out", fill: "both" })));
  }
  jobs.push(untilFinished(tag.animate([{ opacity: 0 }, { opacity: 1, offset: 0.12 }, { opacity: 1, offset: 0.88 }, { opacity: 0 }].map((x) => ({ ...x, transform: "translate(-50%, -50%)" })), { duration: dur })));
  await Promise.all(jobs);
  for (const x of [...cards, tag]) x.remove();
}

// 打出支援卡、使用推し技能：在桌子中央放大給人看清楚。rest：看完停在哪裡（支援卡停著，等效果處理完）；沒給就消失。stay：停著的卡記在哪裡
async function showcase(number, from, dur, rest = null, stay = ANIM.stay) {
  const tableBox = document.querySelector("#board .table").getBoundingClientRect();
  const x = tableBox.left + tableBox.width / 2, y = Math.max(150, Math.min(innerHeight - 150, tableBox.top + tableBox.height / 2));
  const rect = from || { x, y, w: 80, h: 112 };
  // 先用放大後的尺寸畫再縮小，放大時才清楚
  const big = { x: rect.x, y: rect.y, w: 200, h: 280 };
  playSound("slide");
  const el = flyCard(cardFace(number), big);
  const scale = sizeOf(rect) / 280;
  const ok = await untilFinished(el.animate([
    { transform: pose(rect, rect.x, rect.y, scale) },
    { transform: pose(rect, x, y, 1), offset: 0.3 },
    { transform: pose(rect, x, y, 1), offset: rest ? 0.75 : 0.85, opacity: 1 },
    rest ? { transform: pose(rect, rest.x, rest.y, sizeOf(rest) / 280), opacity: 1 } : { transform: pose(rect, x, y, 1.05), opacity: 0 },
  ], { duration: dur, easing: "ease-in-out" }));
  if (ok && rest) { el.style.transform = pose(rect, rest.x, rest.y, sizeOf(rest) / 280); stay.push(el); } else el.remove();
  return ok;
}

// 存檔區先照 n 張、最上面是 card 畫（重畫後已經是最後的樣子，卡還沒飛到之前要先顯示原本的）
function showArchive(player, card, n) {
  const el = zoneEl(`archive-${player}`);
  if (el) el.innerHTML = n ? `${cardFace(card)}${countHtml("存檔區", n)}` : emptySlot("存檔區");
}

function showHolo(player, n) {
  const el = zoneEl(`holo-${player}`);
  if (el) el.innerHTML = n ? `${backCard("land")}${countHtml("Holo 能量", n)}` : emptySlot("Holo 能量", "land");
}

// 效果發動：來源的卡發光（顏色看效果種類，effectClass）、光圈擴散兩次，旁邊寫是哪張卡的什麼效果。idle 是條件不符、什麼都沒發生，用灰色。
// 付在成員身上的卡、已經不在桌上的卡（支援卡）看不到正面，所以標籤裡附上那張卡
const isOshi = (number) => CARDS[number].type === "oshi_holomem";
function sourceEl(e) {
  if (isOshi(e.card)) return document.querySelector(`#board [data-z="oshi-${e.player}"] .card`);
  return e.uid === null ? null : uidEl(e.uid);
}
const DIE_FACES = ["⚀", "⚁", "⚂", "⚃", "⚄", "⚅"];
async function fireEffect(e, dur, token) {
  const el = sourceEl(e), tableBox = document.querySelector("#board .table").getBoundingClientRect(), rest = e.die && !el ? placeGeo(`used-${e.player}`) : null;
  const box = el ? el.getBoundingClientRect() : rest ? { left: rest.x - rest.w / 2, top: rest.y - rest.h / 2, width: rest.w, height: rest.h } : { left: tableBox.left + tableBox.width / 2, top: tableBox.top + tableBox.height / 2, width: 0, height: 0 };
  const x = box.left + box.width / 2, y = box.top + box.height / 2, made = [];
  const make = (cls, left, top, html = "") => {
    const div = document.createElement("div");
    div.className = `fly ${cls} ${effectClass(e.label)}${e.idle ? " idle" : ""}`;
    div.style.left = `${left}px`;
    div.style.top = `${top}px`;
    div.innerHTML = html;
    document.body.appendChild(div);
    made.push(div);
    return div;
  };
  const jobs = [], at = "translate(-50%, -50%)";
  if (!e.idle && !e.die) playSound("effect");
  if (el && !e.die) for (const k of e.idle ? [0] : [0, 1, 2]) {  // 第一圈停在卡上，後面兩圈往外擴散
    const ring = make("fly-fx", x, y);
    ring.style.width = `${box.width + 10}px`;
    ring.style.height = `${box.height + 10}px`;
    jobs.push(ring.animate(k ? [{ opacity: 0.9, transform: `${at} scale(1)` }, { opacity: 0, transform: `${at} scale(1.55)` }]
      : [{ opacity: 0, transform: `${at} scale(1.3)` }, { opacity: 1, transform: `${at} scale(1)`, offset: 0.15 }, { opacity: 1, transform: `${at} scale(1)`, offset: 0.85 }, { opacity: 0, transform: `${at} scale(1)` }],
    { duration: k ? dur * 0.45 : dur, delay: k ? dur * (0.1 + 0.3 * (k - 1)) : 0, fill: "both", easing: "ease-out" }));
  }
  const shown = el && baseNo(el.dataset.card) === e.card;
  const tag = e.die ? null : make("fly-fxname", x, y, `${shown ? "" : cardFace(e.face || e.card)}<div><b>${escapeHtml(CARDS[e.card].name)}</b><span>${escapeHtml(e.label)}${e.name ? `「${escapeHtml(e.name)}」` : ""}${e.idle ? "：條件不符，沒有作用" : "　發動！"}</span></div>`);
  if (tag) {
    const w = tag.offsetWidth / 2 + 8, h = tag.offsetHeight / 2 + 8, above = shown ? box.top + 6 : box.top - h + 4;  // 卡就在桌上的，名牌壓著卡的上緣；看不到的附卡圖，貼在上面（不然卡和名字分太開）
    tag.style.left = `${Math.max(w, Math.min(innerWidth - w, x))}px`;
    tag.style.top = `${!el ? y : above > h ? above : Math.min(innerHeight - h, box.top + box.height + (shown ? -6 : h - 4))}px`;
    jobs.push(tag.animate([{ opacity: 0, transform: `${at} scale(.8)` }, { opacity: 1, transform: `${at} scale(1)`, offset: 0.15 }, { opacity: 1, transform: `${at} scale(1)`, offset: 0.88 }, { opacity: 0, transform: `${at} scale(1)` }], { duration: dur, fill: "both" }));
  }
  if (e.dice && e.dice.length) {
    playSound("dice");  // 擲骰子：先亂轉，再停在擲出的點數；標籤的另一側
    const r2 = tag && tag.getBoundingClientRect(), side = (r2 ? r2.left + r2.width / 2 : x) > innerWidth / 2 ? -1 : 1;
    const die = make("fly-die", Math.max(40, Math.min(innerWidth - 40, x + side * (box.width / 2 + 46))), y);
    const face = (v) => `<span>${DIE_FACES[v - 1]}</span><b>${v}</b>`;
    let spin = setInterval(() => { die.innerHTML = face(1 + Math.floor(Math.random() * 6)); }, 70);
    die.innerHTML = face(1);
    jobs.push(die.animate([{ opacity: 0, transform: `${at} rotate(-200deg) scale(.4)` }, { opacity: 1, transform: `${at} rotate(20deg) scale(1.1)`, offset: 0.35 },
      { opacity: 1, transform: `${at} rotate(0deg) scale(1)`, offset: 0.45 }, { opacity: 1, transform: `${at} scale(1)`, offset: 0.9 }, { opacity: 0, transform: `${at} scale(1)` }], { duration: dur * 1.3, fill: "both" }));
    setTimeout(() => { clearInterval(spin); die.innerHTML = e.dice.map(face).join(""); die.classList.add("done"); }, dur * 0.45);
  }
  await Promise.all(jobs.map(untilFinished));
  made.forEach((d) => d.remove());
  return token === ANIM.token;
}
async function fireEffects(list, token, shown = [], rest = true) {
  const each = beats(list.length > 2 ? TEMPO.show : TEMPO.effect);
  // 公開的卡：在發動它的效果之後，從原本的地方拿到桌子中央給對手看（「公開し」）
  const show = async (upto) => {
    while (shown.length && shown[0].after <= upto) {
      const x = shown.shift(), z = { deck: "deck", hand: "hand", holo: "holo" }[x.zone] || "deck";
      const eye = (x.moves || []).find((move) => move && move.from[0] === "look");
      // 換好場面之後那一格已經空了，用之前量好的位置
      const from = (move) => move && move.from[0] === "look" ? move.g0 || placeGeo(move.from) : eye ? eye.g0 || placeGeo(eye.from) : z === "hand" ? centerOf(handEl(x.player, 0)) : centerOf(zoneEl(`${z}-${x.player}`));
      const mvs = x.moves || [], k = mvs.filter((move) => move && !move.taken).length, mid = k ? placeGeo(`play-${x.player}`) : null;
      let j = 0;
      for (const [i, number] of x.cards.entries()) {
        if (mvs[i] && mvs[i].taken) continue;
        const m = mid && mvs[i], start = from(mvs[i]);  // 接著要拿走的：停在桌子中央（好幾張就排開），從那裡飛過去
        if (m) m.g0 = { ...mid, x: mid.x + (j++ - (k - 1) / 2) * mid.w * 1.1 };
        if (!await showcase(number, start, beats(TEMPO.show), m ? m.g0 : null, m ? m.open : undefined)) return false;
      }
    }
    return true;
  };
  let k = 0;
  for (const e of list) {
    if (!await fireEffect(e, e.idle ? each * 0.8 : each, token)) return false;
    k = (e.index ?? k) + 1;
    if (!await show(k)) return false;
  }
  return !rest || show(Infinity);  // rest：剩下沒對到效果的公開卡也一起演完
}
// 這一步要另外標出來的效果：打出支援卡、推し技能時已經放大給人看過；藝能的效果沒作用時，藝能本身的動畫就夠了
// 等著處理的自動能力，來源已經離開舞台的：上一步擊倒之前已經標過了。擲了骰子的還是要演骰子（die：只演骰子）
const sameFx = (ability, b) => ability.card === b.card && ability.uid === b.uid && ability.label === b.label;
const onStage = (snap, side, uid) => membersOf(snap.players[side]).some((member) => member.uid === uid);
function firedToShow(prev, next, step) {
  const seen = step.kind === "support" ? step.card : step.kind === "oshi_skill" ? prev.players[step.actor ?? 0].oshi : null;
  let skip = seen;
  const early = (prev.waiting || []).filter((w) => !onStage(prev, w.player, w.uid));
  const dieOnly = (effect) => { effect.die = true; return (effect.dice || []).length > 0; };
  return (next.fired || []).map((effect, index) => ({ ...effect, index })).filter((effect) => {
    if (effect.die) return true;
    if (skip && effect.card === baseNo(skip)) { skip = null; return dieOnly(effect); }
    const k = early.findIndex((w) => sameFx(w, effect));
    if (k >= 0) { early.splice(k, 1); return dieOnly(effect); }
    return !(effect.idle && effect.label.startsWith("藝能"));
  });
}

// ---------------------------------------------------------------- 特效
// 大小照規則上的份量分三級：小（抽牌、吶喊、上場）、中（Bloom、聯動、打出支援卡）、大（藝能、擊倒、失去生命、推し技能）。
// 只動 transform 和 opacity，每個特效最多三十幾個元素，演完就拿掉：不會讓 CPU 一直忙（不然風扇很吵）
const AT = "translate(-50%, -50%)";
const colorOf = (number) => (CARDS[number] ? cardColor(number) : "#fff");
const isMine = (player) => typeof SIDES !== "undefined" && SIDES[player] === "我方";
const tableRect = () => document.querySelector("#board .table").getBoundingClientRect();

// 放一個特效元素，演完自己拿掉。回傳是不是演完的（被中斷是 false）
function spark(cls, x, y, frames, opt, { color, w, h, html, z } = {}) {
  const div = document.createElement("div");
  div.className = `fly ${cls}${ANIM.soft ? " soft" : ""}`;
  div.style.left = `${x}px`;
  div.style.top = `${y}px`;
  if (w) div.style.width = `${w}px`;
  if (h) div.style.height = `${h}px`;
  if (z) div.style.zIndex = z;
  if (color) div.style.setProperty("--ac", color);
  if (html) div.innerHTML = html;
  document.body.appendChild(div);
  return untilFinished(div.animate(frames, { fill: "both", easing: "ease-out", ...opt })).then((ok) => { div.remove(); return ok; });
}
// 裝飾用的特效：不等它演完，卡片到位就可以繼續
function softly(run) {
  ANIM.soft = true;
  try { run(); } finally { ANIM.soft = false; }
}
// 一圈往外擴散的光
const wave = (rect, color, size, dur, delay = 0) => spark("fly-wave", rect.x, rect.y, [{ opacity: 0, transform: `${AT} scale(.3)` }, { opacity: 1, transform: `${AT} scale(.6)`, offset: 0.15 }, { opacity: 0, transform: `${AT} scale(${size})` }], { duration: dur, delay }, { color });
// 照著卡片外框的光，往外散掉
const frameGlow = (rect, color, dur, delay = 0, grow = 1.35) => spark("fly-aura", rect.x, rect.y, [{ opacity: 0, transform: `${AT} scale(1)` }, { opacity: 1, transform: `${AT} scale(1.04)`, offset: 0.2 }, { opacity: 0, transform: `${AT} scale(${grow})` }], { duration: dur, delay }, { color, w: rect.w, h: rect.h });
// 往上升的光點：回復、加成
function rise(rect, color, n, dur, delay = 0) {
  return Array.from({ length: n }, (_, i) => {
    const x = rect.x + ((i + 0.5) / n - 0.5) * rect.w * 1.1, up = rect.h * (0.5 + ((i * 7) % 5) * 0.12);
    return spark("fly-mote", x, rect.y + rect.h * 0.45, [{ opacity: 0, transform: `${AT} scale(.4)` }, { opacity: 1, transform: `translate(0, ${-up * 0.35}px) ${AT} scale(1)`, offset: 0.3 }, { opacity: 0, transform: `translate(0, ${-up * 1.6}px) ${AT} scale(.3)` }],
      { duration: dur * 0.75, delay: delay + ((i * 3) % n) / n * dur * 0.25 }, { color });
  });
}

// 橫過卡桌的布條：換回合、表演步驟、勝負
function ribbon(text, sub, color, dur, sound = "turn") {
  playSound(sound);
  const tableBox = tableRect(), x = tableBox.left + tableBox.width / 2, y = Math.min(innerHeight / 2, tableBox.top + tableBox.height / 2);
  return spark("fly-ribbon", x, y, [{ opacity: 0, transform: `translate(-62%, -50%) scale(1, .2)` }, { opacity: 1, transform: `translate(-51%, -50%) scale(1, 1)`, offset: 0.2 },
    { opacity: 1, transform: `translate(-49%, -50%) scale(1, 1)`, offset: 0.8 }, { opacity: 0, transform: `translate(-38%, -50%) scale(1, .2)` }], { duration: dur, easing: "linear" }, { color, w: tableBox.width, z: 1005, html: `<b>${escapeHtml(text)}</b>${sub ? `<span>${escapeHtml(sub)}</span>` : ""}` });
}
const sideColor = (player) => (isMine(player) || (SIDES[player] === "P1") ? "#38bded" : "#ff9a3d");  // 藍是我方、橘是敵方，和紀錄的頭像一樣
const turnRibbon = (snap, dur) => ribbon(`${SIDES[snap.turn_player]}的回合`, `第 ${snap.turn} 回合`, sideColor(snap.turn_player), dur);
function resultRibbon(result, dur) {
  const w = result[0] === "win" ? result[1] : null;
  if (w === null) return ribbon("對局結束", "", "#887d54", dur);
  const mine = SIDES.includes("我方");
  return ribbon(mine ? (isMine(w) ? "勝利" : "敗北") : `${SIDES[w]} 獲勝`, "", mine && !isMine(w) ? "#8a93a8" : "#f2c94c", dur, mine && !isMine(w) ? "lose" : "win");
}

// 猜拳：開局決定誰選先後攻（6.2.1.5），和效果裡的猜拳。輸贏引擎已經決定了，出什麼只是照輸贏配的。
// 對戰時自己選要出什麼，對手出的配合輸贏。
// 兩人的拳頭一起晃三下 → 同時出手 → 贏的放大、輸的變淡，下面寫結果
const HANDS = ["✊", "✌️", "✋"], HAND_NAMES = ["石頭", "剪刀", "布"];  // 前一個贏後一個
// 雙方出什麼：mine 是 me 出的；輸贏照 winner
const handsOf = (me, mine, winner) => { const other = (mine + (winner === me ? 1 : 2)) % 3; return me === 0 ? [mine, other] : [other, mine]; };
// 平手：三次有一次兩人出一樣的，再猜一次。引擎只決定最後誰贏，平手重猜不影響輸贏的機率
const isTie = () => Math.random() < 1 / 3;
function askHand(el) {  // 按了才繼續；按「跳過動畫」時回傳 null
  const box = document.createElement("div");
  box.className = "jask";
  box.innerHTML = `<b>你要出什麼？</b><div>${HANDS.map((h, i) => `<button type="button" data-hand="${i}" aria-label="${HAND_NAMES[i]}"><i>${h}</i>${HAND_NAMES[i]}</button>`).join("")}</div>`;
  el.appendChild(box);
  return new Promise((done) => {
    const end = (x) => { box.remove(); done(x); };
    box.addEventListener("click", (event) => { const b = event.target.closest("[data-hand]"); if (b) end(Number(b.dataset.hand)); });
    ANIM.settle.push(() => end(null));
  });
}
async function janken(snap, winner, text) {
  const token = ANIM.token, tableBox = tableRect(), el = document.createElement("div"), left = isMine(1) ? 1 : 0;
  let hands;
  const hand = (player) => HANDS[hands[player]], shake = beats(TEMPO.show), all = shake + beats(TEMPO.banner);
  el.className = "fly fly-janken";
  el.setAttribute("role", "status");
  el.style.left = `${tableBox.left + tableBox.width / 2}px`;
  el.style.top = `${Math.min(innerHeight / 2, tableBox.top + tableBox.height / 2)}px`;
  el.innerHTML = `<b class="jt">猜拳</b><div class="jk">${[left, 1 - left].map((player) => `<div class="js" style="--ac:${sideColor(player)}">${cardFace(snap.players[player].oshi)}<div class="jh">✊</div><span>${SIDES[player]}</span></div>`).join("<i>VS</i>")}</div><div class="jr">${escapeHtml(text)}</div>`;
  document.body.appendChild(el);
  const sides = [...el.querySelectorAll(".js")], fists = [...el.querySelectorAll(".jh")], result = el.querySelector(".jr");
  if (result) result.style.visibility = "hidden";
  el.style.transform = AT;
  const swing = () => {
    for (const fist of fists) fist.animate([0, -26, 0, -26, 0, -26, 0].map((y) => ({ transform: `translateY(${y}px)` })), { duration: shake, easing: "ease-in-out" });
    for (const k of [1, 2, 3]) playSound("tuck", (shake * k) / 3 - 40);
  };
  for (let tie = true; tie;) {
    const picked = ANIM.pickHand && isMine(left) ? await askHand(el) : undefined;  // null：按了跳過
    if (token !== ANIM.token) { el.remove(); return false; }
    const mine = picked ?? Math.floor(Math.random() * 3);
    tie = picked !== null && isTie();
    hands = tie ? [mine, mine] : handsOf(left, mine, winner);
    if (!tie) break;
    swing();
    await wait(shake);
    if (token !== ANIM.token) { el.remove(); return false; }
    fists.forEach((fist) => { fist.textContent = HANDS[mine]; });
    if (result) { result.textContent = "平手，再猜一次"; result.style.visibility = ""; }
    await wait(beats(TEMPO.go));
    if (token !== ANIM.token) { el.remove(); return false; }
    fists.forEach((fist) => { fist.textContent = "✊"; });
    if (result) { result.style.visibility = "hidden"; result.textContent = text; }
  }
  swing();
  const show = untilFinished(el.animate([{ opacity: 0, transform: `${AT} scale(.85)` }, { opacity: 1, transform: `${AT} scale(1)`, offset: 0.06 }, { opacity: 1, transform: `${AT} scale(1)`, offset: 0.94 }, { opacity: 0, transform: `${AT} scale(1)` }], { duration: all, fill: "both" }));
  await wait(shake);
  if (token === ANIM.token) {
    playSound("collab");
    fists.forEach((fist, i) => { fist.textContent = hand(i ? 1 - left : left); popInEffect(fist, beats(TEMPO.go) * 0.6); });
    sides.forEach((s, i) => s.classList.add((i ? 1 - left : left) === winner ? "won" : "lost"));
    if (result) result.style.visibility = "";
    await show;
  }
  el.remove();
  return token === ANIM.token;
}
// 效果裡的猜拳（hSD20-013）：牌組還有卡卻沒抽到就是輸了。這一步還沒處理到猜拳是 null，有是贏的人
const JANKEN_CARDS = ["hSD20-013"];
function jankenIn(prev, next, step) {
  for (const number of JANKEN_CARDS) for (const player of [0, 1]) {
    const has = (s) => (s.resolving || []).some((x) => x.player === player && baseNo(x.card) === number), played = step.kind === "support" && (step.actor ?? 0) === player && !!step.card && baseNo(step.card) === number;
    if (!(played || has(prev)) || has(next) || !deckLeft(prev.players[player])) continue;
    return { p: player, card: number, winner: deckLeft(next.players[player]) < deckLeft(prev.players[player]) ? player : 1 - player };
  }
  return null;
}
const deckLeft = (playerState) => (Array.isArray(playerState.deck) ? playerState.deck.length : playerState.deck || 0);

// 上場（8.2）：卡片落在格子上，外框輕輕亮一下。不放圓圈
const landEffect = (rect, number, dur) => frameGlow(rect, colorOf(number), dur);

// Bloom（5.14）：新的卡疊上去的那一刻，光柱往上衝、花瓣散開。2nd 比 1st 大
function bloomEffect(rect, number, dur) {
  const color = colorOf(number), big = (CARDS[number] || {}).level === "second", size = big ? 1.35 : 1, jobs = [];
  playSound("bloom");
  jobs.push(spark("fly-pillar", rect.x, rect.y + rect.h / 2, [{ opacity: 0, transform: "translate(-50%, -100%) scale(.3, .2)" }, { opacity: 1, transform: "translate(-50%, -100%) scale(1, 1)", offset: 0.25 }, { opacity: 0, transform: "translate(-50%, -100%) scale(.15, 1.15)" }], { duration: dur * 0.8 }, { color, w: rect.w * 1.25, h: rect.h * 1.9 * size }));
  jobs.push(frameGlow(rect, "#fff", dur * 0.6, 0, 1.2), wave(rect, color, 1.5 * size, dur * 0.9));
  if (big) jobs.push(wave(rect, "#fff", 2.2, dur, dur * 0.12));
  const k = big ? 20 : 12;
  for (let i = 0; i < k; i++) {
    const t = ((i + Math.random() * 0.6) / k) * Math.PI * 2, far = rect.h * (0.65 + Math.random() * 0.55) * size, x = Math.cos(t) * far, y = Math.sin(t) * far, r = Math.random() * 360;
    jobs.push(spark("fly-petal", rect.x, rect.y, [{ opacity: 0, transform: `${AT} rotate(${r}deg) scale(.3)` }, { opacity: 1, transform: `translate(${x * 0.6}px, ${y * 0.6}px) ${AT} rotate(${r + 90}deg) scale(${size})`, offset: 0.3 },
      { opacity: 0, transform: `translate(${x}px, ${y + rect.h * 0.35}px) ${AT} rotate(${r + 240}deg) scale(.8)` }], { duration: dur }, { color }));
  }
  return Promise.all(jobs);
}

// 聯動（8.4、5.16）：到了聯動位置，只有聯動的成員亮一下。
// 不和中心連線：聯動效果不一定和中心有關，會誤會
function collabEffect(rect, dur) {
  playSound("collab");
  return frameGlow(rect, "#ff4b4b", dur);
}

// 失去生命（11.3.1.2、11.5.1）：生命區炸開、寫 −1，自己失去時卡桌邊緣閃紅光。接著才翻開那張吶喊
function lifeEffect(player, dur, delay = 0) {
  const z = zoneEl(`life-${player}`), rect = centerOf(z), tableBox = tableRect();
  if (!rect) return Promise.resolve(true);
  playSound("life", delay);
  const red = "#ff3d5e", jobs = [wave(rect, red, 1.9, dur, delay), wave(rect, "#fff", 1.2, dur * 0.8, delay), floatText(rect, "♥ −1", "fly-life", dur * 1.5, delay)];
  for (let i = 0; i < 9; i++) {
    const t = ((i + Math.random() * 0.6) / 9) * Math.PI * 2, far = rect.h * (0.6 + Math.random() * 0.4);
    jobs.push(spark("fly-shard", rect.x, rect.y, [{ opacity: 1, transform: `${AT} scale(.5)` }, { opacity: 0, transform: `translate(${Math.cos(t) * far}px, ${Math.sin(t) * far + 20}px) ${AT} rotate(${i * 80}deg) scale(1)` }], { duration: dur * 0.9, delay, fill: "backwards" }, { color: red }));
  }
  if (isMine(player)) jobs.push(spark("fly-danger", tableBox.left, tableBox.top, [{ opacity: 0 }, { opacity: 1, offset: 0.2 }, { opacity: 0 }], { duration: dur * 1.2, delay }, { w: tableBox.width, h: tableBox.height }));
  return Promise.all(jobs);
}

// 推し技能（8.5）：整條橫幅切過卡桌，推し的卡和技能名稱。SP 一場只能用一次（8.5.1.2），橫幅更高、加放射光
function oshiCutin(number, sp, dur) {
  const color = colorOf(number), tableBox = tableRect(), x = tableBox.left + tableBox.width / 2, y = Math.min(innerHeight / 2, tableBox.top + tableBox.height / 2), jobs = [];
  playSound("oshi");
  const all = (CARDS[number] || {}).abilities || [], a = all.find((k) => (sp ? /^SP/.test(k.label) : /^推し技能/.test(k.label)));
  if (sp) jobs.push(spark("fly-rays", x, y, [{ opacity: 0, transform: `${AT} scale(.5)` }, { opacity: 0.9, transform: `${AT} scale(2.6) rotate(14deg)`, offset: 0.25 }, { opacity: 0.9, transform: `${AT} scale(2.8) rotate(34deg)`, offset: 0.8 }, { opacity: 0, transform: `${AT} scale(3.2) rotate(44deg)` }], { duration: dur }, { color }));
  jobs.push(spark(`fly-cutin ${sp ? "sp" : ""}`, x, y, [{ opacity: 0, transform: `${AT} skewY(-3deg) scale(1.1, 0)` }, { opacity: 1, transform: `${AT} skewY(-3deg) scale(1, 1)`, offset: 0.14 }, { opacity: 1, transform: `${AT} skewY(-3deg) scale(1, 1)`, offset: 0.86 }, { opacity: 0, transform: `${AT} skewY(-3deg) scale(1.1, 0)` }],
    { duration: dur, easing: "linear" }, { color, w: tableBox.width, z: 1004 }));
  // 卡和技能名稱排成一組放在正中央（不然分得太開）
  jobs.push(spark("fly-cutset", x, y, [{ opacity: 0, transform: `translate(-200px, 0) ${AT}` }, { opacity: 1, transform: `translate(-8px, 0) ${AT}`, offset: 0.22 }, { opacity: 1, transform: `translate(8px, 0) ${AT}`, offset: 0.84 }, { opacity: 0, transform: `translate(140px, 0) ${AT}` }],
    { duration: dur, easing: "linear" }, { color, z: 1006, html: `${cardFace(number)}<div><span>${sp ? "SP 推し技能" : "推し技能"}</span><b>${escapeHtml(a ? a.name : (CARDS[number] || {}).name || "")}</b></div>` }));
  return Promise.all(jobs).then((r) => r.every(Boolean));
}

// 數字往上飄：受傷（紅）、回復（綠）、藝能加成（金）
async function floatText(rect, text, cls, dur, delay = 0) {
  const tag = document.createElement("div");
  tag.className = `fly-dmg ${cls}`;
  tag.textContent = text;
  tag.style.left = `${rect.x}px`;
  tag.style.top = `${rect.y}px`;
  tag.style.opacity = 0;
  document.body.appendChild(tag);
  await untilFinished(tag.animate([{ transform: "translate(-50%, -20%) scale(.5)", opacity: 1 }, { transform: "translate(-50%, -60%) scale(1.15)", opacity: 1, offset: 0.2 },
    { transform: "translate(-50%, -80%) scale(1)", opacity: 1, offset: 0.75 }, { transform: "translate(-50%, -150%) scale(1)", opacity: 0 }], { duration: dur, delay }));
  tag.remove();
}

// 把畫面上這位成員的 HP 改成受傷後的數字（還沒重畫之前用）
function showDamage(el, member, damage) {
  const left = Math.max(0, member.hp - damage), bar = el.querySelector(".hpbar div"), text = el.querySelector(".hpt");
  if (bar) bar.style.width = `${(left / member.hp) * 100}%`;
  if (text) text.innerHTML = hpText(left, member.hp);
  const tag = el.querySelector(".dmg");
  if (tag) { tag.textContent = `-${damage}`; tag.style.visibility = damage ? "" : "hidden"; }
}

// 畫面上這位成員的藝能加成先顯示 total（動畫演完才換成新的數字）
function showPlus(el, total) {
  const tag = el.querySelector(".ap");
  if (tag) { tag.textContent = `藝能 ${withSign(total)}`; tag.style.visibility = total ? "" : "hidden"; }
}

// 藝能打中的（struck）已經有爆開的特效；特殊傷害（5.22，效果造成的）是另一回事，用紫色、沒有斬擊，看得出不同
async function hitEffect(el, rect, amount, dur, struck = false) {
  if (!struck) playSound("hit");
  const fx = struck ? [] : burst(rect, "#c86bff", Math.min(1, amount / 250) * 0.5, dur * 0.7, 0, false);
  const tag = document.createElement("div");
  tag.className = "fly-dmg";
  tag.style.fontSize = `${Math.min(64, 32 + amount / 6)}px`;  // 傷害越高，數字越大
  tag.textContent = `-${amount}`;
  tag.style.left = `${rect.x}px`;
  tag.style.top = `${rect.y}px`;
  document.body.appendChild(tag);
  const base = el.classList.contains("rested") ? "rotate(90deg) scale(.8)" : "";
  el.animate([0, -7, 7, -5, 5, 0].map((x) => ({ transform: `translateX(${x}px) ${base}` })), { duration: dur * 0.5 });
  await untilFinished(tag.animate([{ transform: "translate(-50%, -50%) scale(.5)" }, { transform: "translate(-50%, -80%) scale(1.3)", offset: 0.3 },
    { transform: "translate(-50%, -160%) scale(1)", opacity: 0 }], { duration: dur }));
  tag.remove();
  await Promise.all(fx);
}

// 中線的步驟燈號照順序亮過去。一次選擇可能走過好幾個步驟（例如結束表演 → 結束 → 對手的重置、抽牌、吶喊），
// 中間沒有人要選擇，場面資料裡看不到，所以在這裡補。
async function walkSteps(steps, each, token) {
  for (const s of steps) {
    document.querySelectorAll("#board [data-st]").forEach((el) => el.classList.toggle("on", el.dataset.st === s));
    await wait(s === "end" ? each * 2 : each);
    if (token !== ANIM.token) return false;
  }
  return true;
}
function stepsBetween(prev, next) {
  const i = STEPS.indexOf(prev.step), j = STEPS.indexOf(next.step);
  if (next.turn === prev.turn) return { before: [], after: j > i + 1 && i >= 0 ? STEPS.slice(i + 1, j + 1) : [] };
  return { before: prev.turn > 0 && !next.result ? STEPS.slice(i + 1) : [], after: j > 0 ? STEPS.slice(next.turn <= 2 ? 1 : 0, j + 1) : [] };  // 各自的第一回合沒有重置步驟（7.2.1）
}

// 剋屬（特攻，12.3.4.3）：目標最上面的卡有藝能寫的那個顏色才加。沒有加到是 null，有是 [顏色, 加多少]
function advantageOn(art, member) {
  const card = member && member.stack && CARDS[member.stack[member.stack.length - 1]];
  return art && art.advantage && card && card.colors.includes(art.advantage[0]) ? art.advantage : null;
}

// 打中的那一下：閃光、放射光芒、兩道斬擊、衝擊波、碎片飛散，整張卡桌震一下。power 是 0～1，傷害越高越大。回傳動畫
function burst(rect, color, power, dur, delay, slash = true) {
  const jobs = [], at = AT, size = 0.8 + power * 0.7;
  const add = (cls, frames, more = {}) => jobs.push(spark(cls, rect.x, rect.y, frames, { duration: dur, delay, ...more }, { color, z: 1001 }));
  add("fly-rays", [{ opacity: 0, transform: `${at} scale(.2)` }, { opacity: 1, transform: `${at} scale(${size}) rotate(12deg)`, offset: 0.25 }, { opacity: 0, transform: `${at} scale(${size * 1.25}) rotate(28deg)` }]);
  for (const k of [0, 1]) add("fly-wave", [{ opacity: 0, transform: `${at} scale(.2)` }, { opacity: 1, transform: `${at} scale(.5)`, offset: 0.12 }, { opacity: 0, transform: `${at} scale(${size * (k ? 1.6 : 2.3)})` }], { delay: delay + k * dur * 0.12, duration: dur * (k ? 0.88 : 1) });
  if (slash) for (const k of [0, 1]) {
    const r = k ? 38 : -42;
    add("fly-slash", [{ opacity: 1, transform: `${at} rotate(${r}deg) scale(0, 1)` }, { opacity: 1, transform: `${at} rotate(${r}deg) scale(${size}, 1.2)`, offset: 0.4 }, { opacity: 0, transform: `${at} rotate(${r}deg) scale(${size * 1.15}, 0)` }], { delay: delay + k * dur * 0.14, duration: dur * 0.6, fill: "backwards" });
  }
  const n = 12 + Math.round(power * 12);
  for (let i = 0; i < n; i++) {
    const t = ((i + Math.random() * 0.7) / n) * Math.PI * 2, far = (70 + Math.random() * 90) * size, spin = Math.random() * 540 - 270;
    add("fly-shard", [{ opacity: 0, transform: `${at} scale(.4)` }, { opacity: 1, transform: `translate(${Math.cos(t) * far * 0.3}px, ${Math.sin(t) * far * 0.3}px) ${at} scale(1.1)`, offset: 0.1 },
      { opacity: 0, transform: `translate(${Math.cos(t) * far}px, ${Math.sin(t) * far + 26}px) ${at} rotate(${spin}deg) scale(.5)` }]);
  }
  const table = document.querySelector("#board .table"), s = 3 + power * 7;
  if (table) jobs.push(untilFinished(table.animate([[0, 0], [-s, s * 0.5], [s, -s * 0.6], [-s * 0.6, -s * 0.4], [s * 0.4, s * 0.3], [0, 0]].map(([x, y]) => ({ transform: `translate(${x}px, ${y}px)` })), { duration: dur * 0.7, delay })));
  return jobs;
}

// 藝能的傷害照規則的順序拆開（12.3.4）：基本值 → 藝能文字和其他加成 → 剋屬。total 是引擎記的實際傷害（strikes），
// extra 是和前面幾項的差：藝能文字當場加的、目標那邊的增減。還沒打（或舊的場面資料沒記）時 total 是 null，不寫合計
const attackResultOf = (next, args) => (next.strikes || []).find((x) => x.kind === "arts" && x.src === args[0]);
function artsTally(prev, args, next) {
  const [uid, i, target] = args, all = prev.players.flatMap(membersOf), member = all.find((member) => member.uid === uid), t = all.find((member) => member.uid === target);
  const card = member && member.stack && CARDS[member.stack[member.stack.length - 1]], art = card && card.abilities && card.abilities.filter((x) => x.type === "arts")[i];
  if (!art) return null;
  const adv = advantageOn(art, t), base = parseInt(art.power, 10) || 0, bonus = (member.arts_plus || 0) + ((member.text_plus || [])[i] || 0);
  const sum = Math.max(0, base + bonus + (adv ? adv[1] : 0));
  const blow = next && attackResultOf(next, args), real = blow ? blow.amount : null, total = real;
  return { name: art.name, cheers: art.cheers || [], base, bonus, adv, extra: real !== null ? real - sum : 0, total };
}

// 藝能分兩段，照 12.3.4 的順序：
// 宣告（artsEffect）：付在身上的吶喊變成光點聚到成員身上（吶喊只是條件，不會進存檔區，12.3.3.1.1），桌上寫出招式和基本值、加成、剋屬。
// 打中（artsStrike）：藝能文字處理完才衝出去，回傳的時候剛好打到；接著扣血。要人選擇的藝能，兩段會在不同步，所以記在 ANIM.attack
async function artsEffect(prev, args, dur) {
  const [uid, , target] = args, el = uidEl(uid), tel = uidEl(target), tally = artsTally(prev, args, null);
  ANIM.attack = { args, turn: prev.turn, tally: tally };
  if (!el || !tel) return true;
  playSound("charge");
  const a = centerOf(el), b = centerOf(tel), member = prev.players.flatMap(membersOf).find((member) => member.uid === uid), color = member && member.stack ? colorOf(member.stack[member.stack.length - 1]) : "#fff";
  const jobs = [], costs = tally && tally.cheers.length ? tally.cheers : ["colorless"], n = Math.max(12, costs.length * 4);
  el.style.zIndex = 20;
  jobs.push(untilFinished(el.animate([{ transform: "none" }, { transform: "translateY(-6px) scale(1.1)", offset: 0.35 }, { transform: "translateY(-6px) scale(1.1)", offset: 0.9 }, { transform: "none" }], { duration: dur, easing: "ease-in-out" })));
  jobs.push(spark("fly-aura", a.x, a.y, [{ opacity: 0, transform: `${AT} scale(1.3)` }, { opacity: 0.9, transform: `${AT} scale(1.12)`, offset: 0.4 }, { opacity: 0.9, transform: `${AT} scale(1.12)`, offset: 0.9 }, { opacity: 0, transform: `${AT} scale(1.12)` }], { duration: dur }, { color, w: a.w, h: a.h }));
  for (let i = 0; i < n; i++) {
    const t = (i / n) * Math.PI * 2, far = a.h * (0.85 + (i % 3) * 0.2);
    jobs.push(spark("fly-mote", a.x, a.y, [{ opacity: 0, transform: `translate(${Math.cos(t) * far}px, ${Math.sin(t) * far}px) ${AT} scale(1)` }, { opacity: 1, offset: 0.4 }, { opacity: 0, transform: `${AT} scale(.3)` }],
      { duration: dur * 0.5, delay: dur * 0.03 * (i % 4), easing: "ease-in" }, { color: colorVar(costs[i % costs.length]) }));
  }
  jobs.push(spark("fly-ring", b.x, b.y, [{ opacity: 0, transform: `${AT} scale(1.6) rotate(-20deg)` }, { opacity: 1, transform: `${AT} scale(1) rotate(0deg)`, offset: 0.4 }, { opacity: 1, transform: `${AT} scale(1)` }], { duration: dur }, { w: b.w + 16, h: b.h + 16 }));
  showArtsPanel(tally, a, b, color, dur);
  return (await Promise.all(jobs)).every(Boolean);
}
// 招式名稱和傷害的算式，一項一項跳出來。放在攻擊方向旁邊空間比較大的那一側，不擋住雙方的卡
function showArtsPanel(tally, a, b, color, dur) {
  if (ANIM.panel) ANIM.panel.remove();
  ANIM.panel = null;
  if (!tally) return;
  const div = document.createElement("div"), tableBox = tableRect(), x = (a.x + b.x) / 2, y = (a.y + b.y) / 2;
  div.className = "fly fly-art";
  div.style.setProperty("--ac", color);
  const right = x <= tableBox.left + tableBox.width / 2, edge = right ? Math.max(a.x + a.w / 2, b.x + b.w / 2) + 26 : Math.min(a.x - a.w / 2, b.x - b.w / 2) - 26;  // 從兩張卡的外緣開始放
  div.style.left = `${edge}px`;
  div.style.top = `${y}px`;
  div.style.translate = right ? "0 -50%" : "-100% -50%";
  if (innerWidth <= 700) Object.assign(div.style, { left: right ? "auto" : "6px", right: right ? "6px" : "auto", translate: "0 -50%" });  // 手機旁邊放不下：貼著畫面邊緣，算式變長時往內長
  const parts = [`<i>${tally.base}</i>`];
  if (tally.bonus) parts.push(`<i class="plus">${withSign(tally.bonus)}<small>加成</small></i>`);
  if (tally.adv) parts.push(`<i class="adv" style="--cc:${colorVar(tally.adv[0])}">+${tally.adv[1]}<small>剋屬　對${COLOR_ZH[tally.adv[0]]}色</small></i>`);
  div.innerHTML = `<b>${escapeHtml(tally.name)}</b><div class="sum">${parts.join("")}</div>`;
  document.body.appendChild(div);
  ANIM.panel = div;
  div.animate([{ opacity: 0 }, { opacity: 1 }], { duration: dur * 0.2 });
  [...div.querySelectorAll(".sum > *")].forEach((e, i) => popInEffect(e, dur * 0.3, dur * (0.25 + i * 0.22)));
}
const popInEffect = (e, dur, delay = 0) => untilFinished(e.animate([{ opacity: 0, transform: "scale(2)" }, { opacity: 1, transform: "scale(.92)", offset: 0.6 }, { opacity: 1, transform: "none" }], { duration: dur, delay, fill: "backwards", easing: "ease-out" }));

// 衝出去打中。k：最後的算式（artsTally）。回傳時剛好打到，碎片和震動記在 tail 裡繼續演
async function artsStrike(prev, args, tally, dur, tail) {
  const el = uidEl(args[0]), tel = uidEl(args[2]);
  if (!el || !tel) return true;
  const a = centerOf(el), b = centerOf(tel), dx = b.x - a.x, dy = b.y - a.y, deg = Math.atan2(dy, dx) * 180 / Math.PI, r = `translateY(-50%) rotate(${deg}deg)`;
  const member = prev.players.flatMap(membersOf).find((member) => member.uid === args[0]), color = member && member.stack ? colorOf(member.stack[member.stack.length - 1]) : "#fff";
  const power = Math.min(1, (tally ? tally.total ?? tally.base : 60) / 250), hit = dur * 0.55, panel = ANIM.panel;
  if (panel && tally) {
    const sum = panel.querySelector(".sum"), add = (cls, html) => { const e = document.createElement("i"); e.className = cls; e.innerHTML = html; sum.appendChild(e); popInEffect(e, dur * 0.35); };
    if (tally.extra) add("plus", `${withSign(tally.extra)}<small>效果</small>`);
    if (tally.total !== null) add("total", `＝${tally.total}`);
  }
  el.style.zIndex = 20;
  tail.push(untilFinished(el.animate([{ transform: "scale(1.1)" }, { transform: `translate(${-dx * 0.08}px, ${-dy * 0.08}px) scale(1.12)`, offset: 0.3 }, { transform: `translate(${dx * 0.28}px, ${dy * 0.28}px) scale(1.14)`, offset: 0.52 }, { transform: "none" }], { duration: dur, easing: "ease-in-out" })));
  tail.push(spark("fly-beam", a.x, a.y, [{ opacity: 0, transform: `${r} scaleX(0)`, offset: 0 }, { opacity: 1, transform: `${r} scaleX(.05)`, offset: 0.33 }, { opacity: 1, transform: `${r} scaleX(1)`, offset: 0.55 }, { opacity: 0, transform: `${r} scale(1, 2)`, offset: 0.85 }, { opacity: 0, transform: `${r} scale(1, 2)` }],
    { duration: dur, easing: "linear" }, { color, w: Math.hypot(dx, dy) }));
  if (!tally || tally.total !== 0) playSound(power > 0.55 ? "heavy" : "hit", hit);
  if (!tally || tally.total !== 0) tail.push(...burst(b, color, power, dur * 0.9, hit));
  if (panel) tail.push(untilFinished(panel.animate([{ opacity: 1 }, { opacity: 1, offset: 0.75 }, { opacity: 0 }], { duration: dur * 1.5, fill: "forwards" })).then((ok) => { panel.remove(); if (ANIM.panel === panel) ANIM.panel = null; return ok; }));
  return untilFinished(el.animate([{ opacity: 1 }, { opacity: 1 }], { duration: hit }));
}
// 這一步打到了沒有：目標受傷或離開、回到表演步驟的選擇、換回合了。藝能文字還在等人選擇就是還沒
function strikes(prev, next, args) {
  if (next.aiming) return false;
  const find = (snap) => snap.players.flatMap(membersOf).find((member) => member.uid === args[2]), a = find(prev), b = find(next);
  if (attackResultOf(next, args)) return true;
  return !b || !!a && (b.damage || 0) > (a.damage || 0) || !next.pending || next.pending.kind === "performance" || next.turn !== prev.turn || !!next.result;
}

// 擊倒（11.3）：成員閃一下、失去顏色、倒下來，停在原地；之後整疊進存檔區
async function downEffect(rect, dur, el = null) {
  playSound("down");
  const jobs = [wave(rect, "#ff3d5e", 1.8, dur * 0.8), spark("fly-flash", rect.x, rect.y, [{ opacity: 0, transform: AT }, { opacity: 1, transform: AT, offset: 0.12 }, { opacity: 0, transform: AT }], { duration: dur * 0.5 }, { w: rect.w, h: rect.h })];
  if (el) {
    const r = el.classList.contains("rested") ? 90 : 0, s = r ? 0.8 : 1;
    jobs.push(untilFinished(el.animate([{ transform: `rotate(${r}deg) scale(${s})`, opacity: 1 }, { transform: `translateY(-10px) rotate(${r - 4}deg) scale(${s * 1.06})`, opacity: 1, offset: 0.18 }, { transform: `translateY(8px) rotate(${r + 13}deg) scale(${s * 0.92})`, opacity: 0.55, offset: 0.5 }, { transform: `translateY(8px) rotate(${r + 13}deg) scale(${s * 0.92})`, opacity: 0.55 }],
      { duration: dur, easing: "ease-out", fill: "forwards" })));
  }
  jobs.push(spark("fly-dmg fly-down", rect.x, rect.y, [{ transform: `${AT} scale(2.4) rotate(-6deg)`, opacity: 0 }, { transform: `${AT} scale(1) rotate(-6deg)`, opacity: 1, offset: 0.22 }, { transform: `${AT} scale(1) rotate(-6deg)`, opacity: 1, offset: 0.82 }, { transform: `${AT} scale(1) rotate(-6deg)`, opacity: 0 }], { duration: dur }, { html: "擊倒" }));
  await Promise.all(jobs);
}

// 卡飛到之後的特效：照這張卡做了什麼
function arriveEffect(move) {
  if (move.phase !== 0 && move.phase !== 4 || !Array.isArray(move.to) || move.to[0] !== "uid" || move.card === "?") return null;
  const rect = centerOf(uidEl(move.to[1]));
  if (!rect) return null;
  playSound(move.shrink ? "tuck" : "place");
  if (move.shrink) return frameGlow(rect, colorOf(move.card), beats(TEMPO.go), 0, 1.15);  // 吶喊、裝備塞到底下：輕輕亮一下那個顏色
  return move.hide ? landEffect(rect, move.card, beats(TEMPO.go)) : bloomEffect(rect, move.card, beats(TEMPO.banner));
}

// 播一步。step：{kind 動作種類, card 打出的卡, args 藝能的參數, actor 誰做的}。播完回傳 true，被中斷回傳 false（中斷時畫面不一定重畫過）。
async function animateStep(prev, next, redraw, step = {}) {
  cancelAnimation(true);
  const token = ANIM.token;
  if (!ANIM.speed) { redraw(); return true; }
  const ms = (x) => x / ANIM.speed;
  const player = step.actor ?? 0, taken = step.taken || [];
  for (const t of taken) if (t.g) t.el = holdCard(t.n, t.g);

  // 開局：猜拳贏的人選先攻或後攻。對戰時自己贏的已經先演過了（step.seen）
  if (step.kind === "go_first" && !step.seen && !await janken(prev, player, `${SIDES[player]}贏了，選擇${next.first_player === player ? "先攻" : "後攻"}`)) return false;
  let direct = null;
  if (step.kind === "support" && step.card) {
    const hand = prev.players[player].hand, i = step.hand ?? hand.indexOf(step.card);
    const h = handEl(player, i >= 0 ? i : hand.length - 1);
    const from = centerOf(h);
    if (h) conceal(h);
    // 付給成員的停在桌子中央，其他的停在「使用中」的位置
    const spot = planMoves(prev, next, step).some((move) => move.from === `play-${player}` && move.card === step.card && move.phase === 0) ? "play" : "used";
    // 自己付的裝備：不在桌子中央停，從手牌直接塞到成員底下（不然會先停留）
    if (spot === "play" && from && typeof SIDES !== "undefined" && SIDES[player] === "我方") direct = from;
    else if (!await showcase(step.card, from, beats(TEMPO.show), placeGeo(`${spot}-${player}`))) return false;
  } else if (step.kind === "oshi_skill" && prev.players[player].oshi) {
    const sp = (step.args || [])[0] === "sp";
    if (!await oshiCutin(prev.players[player].oshi, sp, beats(sp ? TEMPO.big : TEMPO.banner))) return false;
  }
  if (step.kind === "arts" && step.args) {
    if (!await artsEffect(prev, step.args, beats(TEMPO.show))) return false;
  } else if (ANIM.attack && (ANIM.attack.turn !== prev.turn || prev.step !== "performance")) ANIM.attack = null;
  if (token !== ANIM.token) return false;

  const old = new Map();
  const faces = new Map();  // Bloom 之前的卡面
  const measure = () => { for (const playerState of prev.players) for (const member of membersOf(playerState)) old.set(member.uid, { g: centerOf(uidEl(member.uid)), m: member }); };
  measure();

  // 表演步驟受的傷、被擊倒：先在原本的位置演完，再走到下一個步驟。一步可能一路走到下一個回合，聯動成員已經回後台了
  // 效果也一樣：這個回合表演時發動的，在原本的位置標出來；其他的等換好場面再標
  const hitFirst = prev.step === "performance" || step.kind === "blow" || (prev.turn > 0 && next.turn !== prev.turn);
  const fired = firedToShow(prev, next, step), onBoard = (e) => hitFirst && e.turn === prev.turn && sourceEl(e);
  const early = fired.filter(onBoard);
  let late = fired.filter((e) => !early.includes(e));
  const opened = next.looking && next.looking.open && !prev.looking;  // 公開來看的幾張：直接攤在桌上，不用再一張一張展示
  const shown = opened ? [] : (next.shown || []).map((x) => ({ ...x })), moves = joinShown(planMoves(prev, next, step), shown, next);
  if (direct) for (const move of moves) if (move.from === `play-${player}` && move.card === step.card && move.phase === 0) move.g0 = direct;
  matchTaken(moves, next, taken);
  for (const t of taken) if (t.el && !t.used) t.el.remove();
  // 這一步觸發、來源成員卻要離開舞台的自動能力（擊倒時的贈禮）：要等下一步才處理，但先在成員還在的時候標出來，再擊倒
  const leaving = (next.waiting || []).filter((w) => !(prev.waiting || []).some((x) => sameFx(x, w)) && !onStage(next, w.player, w.uid) && sourceEl(w));
  if (hitFirst) {
    if (!await fireEffects(early.filter((e) => e.label.startsWith("藝能")), token, shown)) return false;  // 藝能文字先處理，再算傷害（12.3.4.2）
    // 每個效果先演特效，再演它造成的傷害：e.before 是效果開始前大家受的傷，
    // 所以演 e 之前只演到 e.before 為止，後面多出來的傷害等 e 演完再演
    const downs = [], tail = [], now = new Map(), hurt = new Map(), arc = prev.players.map((playerState, side) => added(playerState.archive, next.players[side].archive));
    next.players.forEach((playerState) => membersOf(playerState).forEach((member) => now.set(member.uid, member)));
    let struck = null;  // 剛被藝能打中的成員：爆開的特效已經有了
    const hitsUpTo = async (before) => {
      const jobs = [];
      prev.players.forEach((playerState, side) => {
        for (const oldMember of membersOf(playerState)) {
          const member = now.get(oldMember.uid), el = uidEl(oldMember.uid), rect = old.get(oldMember.uid).g, was = hurt.get(oldMember.uid) ?? (oldMember.damage || 0);
          if (!el || !rect || !oldMember.stack || was === Infinity) continue;
          const gone = !member && arc[side].includes(oldMember.stack[oldMember.stack.length - 1]);  // 離開舞台、進了存檔區的成員就是被擊倒
          if (gone && (!before || !before.has(oldMember.uid))) {
            // 特殊傷害擊倒的：先跳扣血的數字再倒下（藝能的有打中的特效和算式）
            const special = (next.strikes || []).filter((x) => x.kind === "special" && x.target === oldMember.uid).reduce((sum, x) => sum + x.amount, 0);
            if (special && !hurt.has(oldMember.uid)) jobs.push(hitEffect(el, rect, special, beats(TEMPO.show)));
            showDamage(el, oldMember, oldMember.hp);
            downs.push([rect, el]);
            hurt.set(oldMember.uid, Infinity);
            continue;
          }
          const to = before ? before.get(oldMember.uid) : member && member.stack ? member.damage || 0 : undefined;
          if (to === undefined || to <= was) continue;
          showDamage(el, oldMember, to);
          hurt.set(oldMember.uid, to);
          jobs.push(hitEffect(el, rect, to - was, beats(TEMPO.show), struck === oldMember.uid));
          if (struck === oldMember.uid) struck = null;
        }
      });
      await Promise.all(jobs);
      return token === ANIM.token;
    };
    // 藝能文字處理完，才真的打出去（12.3.4.5）
    const attack = ANIM.attack;
    if (attack && strikes(prev, next, attack.args)) {
      ANIM.attack = null;
      const blow = attackResultOf(next, attack.args), tally = artsTally(prev, attack.args, next), a = uidEl(attack.args[0]), b = uidEl(attack.args[2]);
      if (tally && attack.tally) tally.extra += tally.bonus - attack.tally.bonus;  // 宣告之後才加的（hBP10-077），牌子上還沒有
      if (!ANIM.panel && a && b) showArtsPanel(attack.tally, centerOf(a), centerOf(b), "#fff", ms(300));  // 上一步宣告的，牌子已經收掉了
      if (!await artsStrike(prev, attack.args, tally, beats(TEMPO.show), tail)) return false;
      if (token !== ANIM.token) return false;
      struck = blow ? blow.target : attack.args[2];  // 傷害可能改由別人承受（hSD13-001）
    }
    for (const e of early.filter((x) => !x.label.startsWith("藝能"))) {
      if (e.before && !await hitsUpTo(new Map(e.before))) return false;
      if (!await fireEffects([e], token, shown, false)) return false;
    }
    if (!await hitsUpTo(null)) return false;
    // 被擊倒時的贈禮也先演，再擊倒、送進存檔區
    if (!await fireEffects(leaving, token, shown)) return false;
    await Promise.all([...tail, ...downs.map(([rect, el]) => downEffect(rect, beats(TEMPO.show), el))]);
    if (token !== ANIM.token) return false;
  }

  const walk = stepsBetween(prev, next);
  if (!await walkSteps(walk.before, ms(walk.before.length > 2 ? 200 : 330), token)) return false;
  if (next.turn !== prev.turn && next.turn > 0 && !next.result) { await turnRibbon(next, beats(TEMPO.banner)); if (token !== ANIM.token) return false; }

  // 起點要在重畫之前量
  for (const move of moves) move.g0 ||= placeGeo(move.from);  // 已經展示完、停在桌上的就從那裡出發
  numberPuts(moves);
  for (const move of moves) if (move.at && move.g0 && typeof move.from === "string" && move.from.startsWith("play-")) {  // 從桌子中央出發的照號碼橫著攤開
    move.g0 = { ...move.g0, x: move.g0.x + (move.no - (move.n + 1) / 2) * move.g0.w * 1.1 };
  }
  measure();

  // 回答選擇之後才發動的贈禮：在還沒處理的場面上先演完，再換成處理後的場面
  const ACTIONS = ["place", "bloom", "collab", "baton", "support", "oshi_skill", "send_cheer", "activate"];
  if (!ACTIONS.includes(step.kind)) {
    const now = late.filter((effect, i) => effect.label === "贈禮" && effect.turn === prev.turn && sourceEl(effect) && late.slice(0, i).every((x) => x.label === "贈禮"));
    if (now.length && !await fireEffects(now, token, shown, now.length === late.length)) return false;
    late = late.filter((effect) => !now.includes(effect));
  }

  const grows = moves.filter((move) => move.phase === 0 && !move.hide && !move.shrink && move.g0 && Array.isArray(move.to) && move.to[0] === "uid");
  for (const move of grows) { const el = uidEl(move.to[1]); if (el && el.cloneNode) faces.set(move.to[1], el.cloneNode(true)); }
  redraw();
  $("board").classList.add("animating");
  for (const move of moves) if (move.taken && move.taken.look && !move.taken.el && move.g0) move.taken.el = holdCard(move.card, move.g0);  // 那一格空了，卡先停在原地
  // Bloom：新的卡面等卡疊上去才出現，之前先留著原本的（不然卡面先變了）
  for (const move of grows) {
    const el = uidEl(move.to[1]), face = faces.get(move.to[1]);
    if (!el || !face || !el.parentElement) continue;
    faces.delete(move.to[1]);
    for (const x of ["data-uid", "data-hidden"]) face.removeAttribute(x);
    face.classList.remove("new", "hit", "source", "can-pick", "picked", "can-drop");
    face.classList.add("was-face");
    face.style.visibility = "";
    conceal(el);
    el.parentElement.appendChild(face);
    const land = () => { face.remove(); reveal(el); };
    ANIM.settle.push(land);
    for (const x of grows) if (x.to[1] === move.to[1]) x.land = land;
  }
  // 吶喊的圓點等卡塞到成員底下才出現
  for (const move of moves) if (isTuck(move) && move.g0) {
    const el = uidEl(move.to[1]), oldMember = old.get(move.to[1]), now = next.players.flatMap(membersOf).find((member) => member.uid === move.to[1]);
    const cheers = (member) => ((member && member.attached) || []).filter((number) => CARDS[number].type === "cheer"), all = el ? el.querySelectorAll(".ch .dot") : [];
    if (el && CARDS[move.card].type !== "cheer") {  // 裝備：塞進去之後，底下露出來的那張才出現
      const under = [...((el.parentElement && el.parentElement.querySelectorAll(":scope > .under [data-card]")) || [])].filter((x) => x.dataset.card === move.card && !x.dataset.hidden).pop();
      if (under) { conceal(under); move.land = () => reveal(under); }
      continue;
    }
    const dot = addedIndexes(cheers(oldMember && oldMember.m), cheers(now)).filter((k) => cheers(now)[k] === move.card).map((k) => all[k]).find((x) => x && !x.dataset.hidden);
    if (!dot) continue;
    conceal(dot);
    move.land = () => { reveal(dot); dot.animate([{ transform: "scale(2.4)" }, { transform: "none" }], { duration: ms(350) }); };
  }
  // 看牌組上面幾張：效果的特效演完、卡開始飛的時候，視窗才打開（不然視窗先跑出來）
  const win = moves.some((move) => move.phase === 3.5) ? document.querySelector("#board .looking, #board .tray.look") : null;
  let shut = !!win;
  if (win) conceal(win);
  // 中心、聯動原本是空的，有人移過去：卡還沒到之前先留著空格子
  next.players.forEach((playerState, side) => {
    for (const [pos, label] of [["center", "中心"], ["collab", "聯動"]]) {
      const member = playerState[pos], oldMember = prev.players[side][pos], el = member && (!oldMember || oldMember.uid !== member.uid) && uidEl(member.uid), slot = el && el.closest && el.closest(".slot");
      if (!slot) continue;
      const ghost = document.createElement("div");
      ghost.className = "vacant";
      ghost.innerHTML = emptySlot(label);
      slot.prepend(ghost);
      ANIM.settle.push(() => ghost.remove());
    }
  });
  // 使用中的支援卡：還沒處理完就由桌面上的那張接手；這一步用完的先留在原地，等其他動畫演完再進存檔區
  if ((next.resolving || []).some((x) => x.player === player && x.card === step.card)) ANIM.stay.splice(0).forEach((x) => x.remove());
  for (const move of moves) if (move.phase === 6 && move.g0 && !ANIM.stay.length) {
    const el = flyCard(cardFace(move.card), move.g0);
    el.style.transform = "translate(-50%, -50%)";
    ANIM.stay.push(el);
  }
  // 存檔區等卡飛到了才變
  next.players.forEach((playerState, side) => {
    const coming = moves.filter((move) => move.to === `archive-${side}` && move.g0), n = playerState.archive.length, was = prev.players[side].archive;
    if (!coming.length) return;
    let k = coming.length;
    showArchive(side, was[was.length - 1] ?? playerState.archive[0], Math.max(0, n - k));
    for (const move of coming) move.land = () => { k--; showArchive(side, k ? move.card : playerState.archive[n - 1], n - k); };
    ANIM.settle.push(() => showArchive(side, playerState.archive[n - 1], n));
  });
  // Holo 能量也等卡飛到了才變多
  next.players.forEach((playerState, side) => {
    const coming = moves.filter((move) => move.to === `holo-${side}` && move.g0), n = playerState.holopower;
    if (!coming.length) return;
    let k = coming.length;
    showHolo(side, Math.max(0, n - k));
    for (const move of coming) move.land = () => showHolo(side, n - --k);
    ANIM.settle.push(() => showHolo(side, n));
  });
  // 重畫後的 HP 已經是效果處理完的：特效還沒演完之前，先顯示原本的
  // 回復和藝能加成的數字要等往上飄的動畫演完才變
  const later = [], settle = (run) => ANIM.settle.push(run);
  for (const playerState of next.players) for (const member of membersOf(playerState)) {
    const oldMember = old.get(member.uid), el = uidEl(member.uid);
    if (!oldMember || !el || !member.stack || !oldMember.m.stack) continue;
    const was = oldMember.m.damage || 0, now = member.damage || 0, plus = (member.arts_plus || 0) - (oldMember.m.arts_plus || 0);
    if (member.hp === oldMember.m.hp && (now < was || (now > was && late.length && !hitFirst))) {
      showDamage(el, member, was);
      settle(() => showDamage(el, member, now));
      if (now > was) later.push([el, member]);
    }
    if (plus > 0) { showPlus(el, artsTotal(member) - plus); settle(() => showPlus(el, artsTotal(member))); }
  }
  for (const move of moves) if (move.hide && move.g0) { const t = placeEl(move.to); if (t) conceal(t); }

  // 卡片一張接一張；張數多時排得密一點
  const fills = step.kind === "to_center", jobs = fills ? [] : [walkSteps(walk.after, ms(260), token)], dur = beats(TEMPO.go), gap = ms(Math.min(170, 900 / Math.max(1, moves.length)));
  const turn = (rested) => (rested ? "rotate(90deg) scale(.8)" : "rotate(0deg) scale(1)");
  // 這一步的動作（上場、Bloom、聯動、送吶喊）先演完，再標出發動的效果，最後才是效果造成的抽牌、傷害等等
  const cause = step.kind === "send_cheer" ? 4 : step.kind === "collab" ? 1 : 0;
  let t = 0, tucked = 0, phase = null, holoEnd = 0, fxDone = !late.length && !shown.length;
  const showFired = async (at) => {
    fxDone = true;
    await wait(at);
    if (token !== ANIM.token || !await fireEffects(late, token, shown)) return false;
    t = tucked = 0;
    return true;
  };
  const landed = () => Math.max(t ? t + dur : 0, tucked, payEnd ? payEnd + dur : 0, step.kind === "collab" ? holoEnd + dur + ms(250) : 0);
  const going = new Map();  // 換位置的成員 → 移動的動畫
  const fronts = new Set(prev.players.map((playerState) => playerState.collab && playerState.collab.uid)), wakes = next.turn !== prev.turn && next.players.some((playerState) => membersOf(playerState).some((member) => old.get(member.uid) && old.get(member.uid).m.rested && !member.rested));
  const pays = step.kind === "baton" ? moves.filter((move) => move.phase === -1 && move.g0).length : 0, payEnd = pays ? (pays - 1) * gap + dur * LIFT_TIME : 0;  // 交棒：付完吶喊才交換
  const slide = () => {
    // 舞台上的成員換位置、橫放或轉正。聯動時等牌組頂的卡進了 Holo 能量才移動（8.4）
    for (const playerState of next.players) for (const member of membersOf(playerState)) {
      const oldMember = old.get(member.uid), el = uidEl(member.uid);
      if (!oldMember || !oldMember.g || !el) continue;
      const rect = centerOf(el), dx = oldMember.g.x - rect.x, dy = oldMember.g.y - rect.y;
      if (Math.abs(dx) + Math.abs(dy) > 2 || !!oldMember.m.rested !== !!member.rested) {
        el.style.zIndex = 10;
        // 重置步驟：先全部轉正（7.2.2），聯動成員再退到後台、到了才橫放（7.2.3）
        const home = next.turn !== prev.turn && fronts.has(member.uid) && member.rested, long = home ? dur * 1.5 : dur;
        const held = step.kind === "collab" ? holoEnd : home && wakes ? dur * 0.8 : payEnd;
        // 附著的卡壓在底下，跟著成員卡一起移動、橫放或轉正
        const under = el.parentElement && el.parentElement.classList.contains("mw") ? [...el.parentElement.querySelectorAll(":scope > .under")] : [];
        for (const x of [el, ...under]) {
          const go = untilFinished(x.animate([{ transform: `translate(${dx}px, ${dy}px) ${turn(oldMember.m.rested)}` }, ...(home ? [{ transform: `translate(0px, 0px) ${turn(false)}`, offset: 0.62 }] : []), { transform: `translate(0px, 0px) ${turn(member.rested)}` }],
            { duration: long, delay: held, easing: "ease-in-out", fill: "backwards" }));
          jobs.push(go);
          going.set(member.uid, go);
          if (x === el && step.kind === "collab" && next.players[player].collab === member) jobs.push(go.then((ok) => { if (ok && token === ANIM.token) softly(() => collabEffect(rect, beats(TEMPO.show))); }));
        }
      }
    }
  };
  // 洗牌：這一步的卡都到位之後才洗。整手洗回去重抽的，洗完才抽；用完的支援卡，洗完才進存檔區
  const shuffles = (next.shuffled || []).slice(), again = moves.some((move) => move.back) || next.players.some((playerState, side) => (playerState.hand_resets || 0) > (prev.players[side].hand_resets || 0));
  const shuffleNow = async () => {
    if (!shuffles.length) return true;
    await Promise.all(jobs);
    if (token !== ANIM.token) return false;
    await Promise.all(shuffles.splice(0).map((x) => runShuffle(x.player, x.zone, beats(TEMPO.effect))));
    t = tucked = 0;
    phase = null;
    return token === ANIM.token;
  };
  if (step.kind !== "collab") {
    slide();
    // 換回合時聯動成員先退到後台，再抽牌、翻吶喊（7.2 → 7.4）；卡要飛去的成員還在移動時也先等（不然疊在一起）
    // 補中心也是：人到了中心，才進到手牌步驟抽牌（7.2.6 → 7.3）
    if (going.size && !pays && (fills || next.turn !== prev.turn || moves.some((move) => Array.isArray(move.to) && going.has(move.to[1]) && move.to[0] === "uid") || moves.some((move) => move.lift && going.has(move.from[1])))) {
      await Promise.all(going.values());
      if (token !== ANIM.token) return false;
    }
  }
  if (fills) jobs.push(walkSteps(walk.after, ms(260), token));
  let slid = step.kind !== "collab";
  for (const move of moves) {
    if (!fxDone && (move.phase > cause || move.open || (move.late && step.kind === "collab"))) {
      if (!slid) { slide(); slid = true; }
      if (!await showFired(landed())) return false;
      phase = null;
    }
    if ((move.phase === 6 || (again && move.phase >= 3)) && !await shuffleNow()) return false;
    if (phase !== null && move.phase !== phase) t = Math.max(t + dur * 0.6, tucked);
    if (shut && move.phase === 3.5) { shut = false; jobs.push(wait(t + (move.lift ? dur * LIFT_TIME * LIFT_OUT : 0)).then(() => { if (token === ANIM.token) reveal(win); })); }
    phase = move.phase;
    const to = move.g0 && placeGeo(move.to);
    if (move.taken && move.taken.el) setTimeout(() => move.taken.el.remove(), to ? t : 0);
    if (!to) { (move.open || []).forEach((x) => x.remove()); continue; }
    const fly = runFly(move, move.g0, to, t, dur);
    jobs.push(fly.then(() => { if (token !== ANIM.token) return null; const landing = move.land && move.land(); softly(() => arriveEffect(move)); return landing; }));
    if (typeof move.from === "string" && move.from.startsWith("life-") && !move.at) jobs.push(lifeEffect(Number(move.from.slice(5)), beats(TEMPO.show), t));
    if (move.phase === 1 && !move.late) holoEnd = t + dur;
    if (isTuck(move)) tucked = t + tuckTime(move, dur);
    else if (move.lift && !move.at) tucked = Math.max(tucked, t + dur * LIFT_TIME);
    t += move.fan ? 0 : !move.at ? gap : move.i < move.n - 1 ? 0 : dur * (putTime(move) - 0.4);
  }

  if (!slid) slide();
  if (prev.step !== "performance" && next.step === "performance" && next.turn === prev.turn) softly(() => ribbon("表演步驟", "", "#534b88", beats(TEMPO.banner)));
  if (!fxDone && !await showFired(landed())) return false;

  for (const [el, member] of later) showDamage(el, member, member.damage || 0);
  // 受傷、回復、藝能加成
  for (const playerState of next.players) for (const member of membersOf(playerState)) {
    const oldMember = old.get(member.uid), el = uidEl(member.uid);
    if (!oldMember || !oldMember.g || !el) continue;
    const rect = { ...centerOf(el) };
    if (!hitFirst && member.stack && (member.damage || 0) > (oldMember.m.damage || 0)) jobs.push(hitEffect(el, rect, member.damage - (oldMember.m.damage || 0), beats(TEMPO.show)));
    if (!member.stack || !oldMember.m.stack) continue;
    const heal = (oldMember.m.damage || 0) - (member.damage || 0), plus = (member.arts_plus || 0) - (oldMember.m.arts_plus || 0);
    if (heal > 0) jobs.push(floatText(rect, `回復 ${heal}`, "fly-heal", beats(TEMPO.show)), ...rise(rect, "#35d873", 8, beats(TEMPO.show)));
    if (heal > 0) playSound("heal");
    if (plus > 0) jobs.push(floatText(rect, `藝能 +${plus}`, "fly-plus", beats(TEMPO.show), heal > 0 ? beats(TEMPO.go) : 0), ...rise(rect, "#ffd23f", 6, beats(TEMPO.show), heal > 0 ? beats(TEMPO.go) : 0));
  }
  await Promise.all(jobs);
  if (token !== ANIM.token || !await shuffleNow()) return false;
  ANIM.settle.splice(0).forEach((run) => run());
  ANIM.stay.splice(0).forEach((x) => x.remove());
  $("board").classList.remove("animating");
  if (ANIM.panel) { ANIM.panel.remove(); ANIM.panel = null; }  // 藝能文字還在等人選擇：牌子先收起來，不擋著選，打中時再放
  if (next.result && !prev.result) await resultRibbon(next.result, beats(TEMPO.banner));
  if (token !== ANIM.token) return false;
  return true;
}

// 提示：停在桌子中央一下。r：{text, note, cards 公開的手牌}
async function showNotice(r) {
  const token = ANIM.token, tableBox = document.querySelector("#board .table").getBoundingClientRect(), el = document.createElement("div");
  el.className = "fly fly-notice";
  el.setAttribute("role", "status");
  el.style.left = `${tableBox.left + tableBox.width / 2}px`;
  el.style.top = `${Math.min(innerHeight / 2, tableBox.top + tableBox.height / 2)}px`;
  el.innerHTML = `<b>${escapeHtml(r.text)}</b>${r.note ? `<span>${escapeHtml(r.note)}</span>` : ""}${r.cards.length ? `<div class="cards">${r.cards.map((number) => cardFace(number)).join("")}</div>` : ""}`;
  document.body.appendChild(el);
  const at = "translate(-50%, -50%)";
  await untilFinished(el.animate([{ opacity: 0, transform: `${at} scale(.85)` }, { opacity: 1, transform: `${at} scale(1)`, offset: 0.08 }, { opacity: 1, transform: `${at} scale(1)`, offset: 0.93 }, { opacity: 0, transform: `${at} scale(1)` }],
    { duration: 2800 / (ANIM.speed || 1), fill: "both" }));
  el.remove();
  return token === ANIM.token;
}

// 兩格合成一格：場面用後面的 b，發生過的事兩格接起來。中間的場面（cut、blow）記的是「到那時為止發生過的事」，前一格的也要算進去，splitAt 才切得對
function joinSnaps(a, b) {
  const both = (x) => x && { ...x, ...Object.fromEntries(["fired", "shown", "placed", "shuffled", "strikes"].map((key) => [key, [...(a[key] || []), ...(x[key] || [])]])) };
  return { ...both(b), cut: both(b.cut), blow: a.blow || both(b.blow) };
}

// 對手的吶喊被拿下來、接著由對手排順序放回去（hBP09-014）：合成一格，從成員底下抽出來直接放回應援牌組。用在 joinPuts 之後
function joinPulls(list, me) {
  const out = [];
  for (const x of list) {
    const list = out[out.length - 1], looking = list && list.f.snap.looking, snap = x.f.snap;
    if (looking && looking.stage && looking.player !== me && x.f.kind === "cheer_to_bottom" && !snap.looking && !(snap.fired || []).length && !(snap.shown || []).length) {
      list.f = { ...list.f, snap: joinSnaps(list.f.snap, snap) };
      list.last = x.last;
    } else out.push({ ...x });
  }
  return out;
}

// 照順序放回牌組，最後一張也選好了：先讓人看清楚全部的號碼，再開始放
async function holdNumbers() {
  if (!ANIM.speed) return true;
  const token = ANIM.token;
  await wait(beats(TEMPO.go));
  return token === ANIM.token;
}

// 照順序放回牌組的卡：引擎一次問一張，畫面等全部選完才一起放。
// 同一位玩家連續放的合成一格：frames[i] 附上 actor；中間有效果發動或公開卡就不合。回傳 [{f, first, last}]，first、last 是第幾格到第幾格
const PUT_KINDS = ["to_deck_bottom", "to_deck_top", "cheer_to_bottom"];
function joinPuts(frames) {
  const out = [], quiet = (snap) => !(snap.fired || []).length && !(snap.shown || []).length;
  frames.forEach((frame, i) => {
    const list = out[out.length - 1], own = (snap, card) => snap && { ...snap, placed: (snap.placed || []).map((q, k) => (card && !k ? { ...q, card } : q)) };
    if (list && PUT_KINDS.includes(frame.kind) && frame.kind === list.f.kind && frame.actor === list.f.actor && quiet(list.f.snap) && !(frame.redraws || []).length) {
      list.f = { ...frame, card: null, hand: null, snap: joinSnaps(own(list.f.snap, list.f.card), { ...own(frame.snap, frame.card), cut: own(frame.snap.cut, frame.card) }) };
      list.last = i;
    } else out.push({ f: frame, first: i, last: i });
  });
  return out;
}

// 引擎做完一個選擇會一路走到下一個選擇。中間的場面 mid（next.blow、next.cut）把這一步拆成兩段：回傳 [到 mid 為止, 之後剩下的]
function splitAt(next, mid, step, more) {
  const rest = (key, from = (mid[key] || []).length) => (next[key] || []).slice(from), n = (mid.fired || []).length, puts = PUT_KINDS.includes(step.kind) ? (next.placed || []).length : (mid.placed || []).length;
  // 前一段就發動、之後才擲骰子的：後一段只演骰子
  const rolled = (mid.fired || []).map((e, i) => ({ ...next.fired[i], dice: ((next.fired[i] || {}).dice || []).slice((e.dice || []).length), die: true })).filter((e) => e.dice.length);
  return [{ ...mid, placed: (next.placed || []).slice(0, puts), ...more },
    { ...next, blow: null, cut: null, fired: [...rolled, ...rest("fired")], shown: rest("shown").map((x) => ({ ...x, after: x.after - n + rolled.length })), shuffled: rest("shuffled"), strikes: rest("strikes"), placed: rest("placed", puts) }];
}
// 做完一件事就沒有別的事能做時（丟手牌、送吶喊、擊倒……），引擎同一步就走到下一個回合：先在原本的回合演完，再換回合（不然變成對方的回合才丟牌）
function beforeTurn(prev, next, step) {
  const mid = next.cut;
  return !mid || !prev.turn || mid.turn !== prev.turn || next.turn === prev.turn || next.result ? null : splitAt(next, mid, step, { step: mid.step === "end" ? "end" : prev.step, blow: next.blow });  // 結束步驟補了中心：燈號先走到結束
}
// 藝能文字動到卡片（丟手牌、存檔區洗回牌組……）、加了藝能傷害：先演完，才打出傷害（12.3.4）。都沒有的不用拆
// 主要步驟的特殊傷害、支援卡中途擲的骰子也是：吶喊送到了、牌抽完了，才扣血、才擲
function beforeBlow(prev, next, step) {
  const mid = next.blow;
  if (!mid || mid.turn !== prev.turn) return null;
  if (mid.step === "main") return splitAt(next, mid, step, {});
  const was = new Map(prev.players.flatMap(membersOf).map((member) => [member.uid, member.arts_plus || 0])), buffed = mid.players.flatMap(membersOf).some((member) => (member.arts_plus || 0) > (was.get(member.uid) ?? Infinity));
  return prev.step !== "performance" || !(buffed || (mid.shuffled || []).length || planMoves(prev, mid, step).length) ? null
    : splitAt(next, mid, step, { aiming: true });
}
// 效果裡的猜拳：猜完之前的場面，抽的牌還在牌組、支援卡還沒處理完（不然手牌先空出位置，就看得出輸贏）。回傳 [之前的場面, 猜拳]
function beforeJanken(prev, next, step) {
  const r = jankenIn(prev, next, step);
  if (!r) return null;
  const n = deckLeft(prev.players[r.p]) - deckLeft(next.players[r.p]), players = next.players.slice(), playerState = players[r.p], archive = playerState.archive.slice();
  const i = archive.findLastIndex((number) => baseNo(number) === baseNo(r.card));
  const [card] = i >= 0 ? archive.splice(i, 1) : [r.card];  // 要連版本一起記，不然認不出進存檔區的就是這張，會當成從牌組飛出去
  players[r.p] = { ...playerState, hand: playerState.hand.slice(0, playerState.hand.length - n), deck: playerState.deck + n, archive };
  return [{ ...next, players, resolving: [...(next.resolving || []), { player: r.p, card }], pending: null, acting: null }, r];
}

// 最後一張生命已經翻開、送完就分出勝負的那一步：送吶喊不用演，直接宣布結果
const lastCheer = (prev, next, step) => step.kind === "send_cheer" && !!prev.held && !!next.result && !prev.result && !prev.players[prev.held.player].life.length;

// 播一格：開局的重抽拆成一次一次，每次先跳提示，再把整手飛回牌組、重新抽。draw(場面, 前一個場面) 重畫桌面
async function playFrame(prev, frame, step, draw) {
  const again = frame.redraws || [];
  if (!again.length) {
    if (ANIM.speed && lastCheer(prev, frame.snap, step)) {
      cancelAnimation(true);
      const token = ANIM.token;
      draw(frame.snap, prev);
      await resultRibbon(frame.snap.result, beats(TEMPO.banner));
      return token === ANIM.token;
    }
    const cut = beforeTurn(prev, frame.snap, step);
    if (cut) {
      if (!await playFrame(prev, { ...frame, snap: cut[0] }, step, draw)) return false;
      return animateStep(cut[0], cut[1], () => draw(frame.snap, cut[0]), { kind: "turn_end", actor: step.actor });
    }
    const text = beforeBlow(prev, frame.snap, step);
    if (text) {
      if (!await animateStep(prev, text[0], () => draw(text[0], prev), step)) return false;
      return animateStep(text[0], text[1], () => draw(frame.snap, text[0]), { kind: "blow", actor: step.actor });
    }
    const rps = beforeJanken(prev, frame.snap, step);
    if (rps) {
      const [mid, r] = rps;
      if (!await animateStep(prev, mid, () => draw(mid, prev), step)) return false;
      if (ANIM.speed && !await janken(mid, r.winner, r.winner === r.p ? `${SIDES[r.p]}贏了，抽 3 張` : `${SIDES[r.p]}輸了，不能抽牌`)) return false;
      const none = { fired: [], shown: [], placed: [], shuffled: [], strikes: [] };
      return animateStep(mid, { ...frame.snap, ...none }, () => draw(frame.snap, mid), { kind: "janken", actor: step.actor });
    }
    return animateStep(prev, frame.snap, () => draw(frame.snap, prev), step);
  }
  cancelAnimation();
  let at = prev;
  for (const r of again) {
    const was = at, to = { ...(r.snap || frame.snap), shuffled: [{ player: r.player, zone: "deck" }] };
    if (r.text && !await showNotice(r)) return false;
    if (!await animateStep(was, to, () => draw(to, was), { kind: "mulligan", actor: r.player })) return false;
    at = to;
  }
  return true;
}
