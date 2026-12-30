// 把一個選項對應到卡桌上的東西：對打用滑鼠操作、覆盤標出推薦和實際的選擇，都用這裡。
// 頁面要提供 table()：{me: 做選擇的玩家, snap: 眼前的場面, side: 那位玩家坐在哪一半，"mine" 是下面、"theirs" 是上面}
// 一個選項對應成 {src, dst, tap}：
//   src  從哪裡拿起來："h:卡號"（手牌）、"m:uid"（成員）、"t:卡號"（托盤裡的卡）、"o:選項"、"oshi"、"held"（翻開的吶喊）；null 表示直接點目標就好
//   dst  放到哪裡："m:uid"、"o:選項"（托盤或中線的按鈕）、"center"、"collab"、"back"、"holo"、"deck"、"archive"、
//        "mat"（自己這半邊的任何地方）、"mine"（加上手牌）；null 表示點了就跳出小選單
//   tap  點一下就算數，不用再點目標（照樣可以拖過去）
function gesture(a, decision) {
  const [kind, x, y, z] = a;
  const hand = table().snap.players[table().me].hand.map(baseNo);
  switch (kind) {
    case "setup_center": return { src: `h:${x}`, dst: "center" };
    case "setup_back": case "place": return { src: `h:${x}`, dst: "back" };
    case "bloom": return { src: `h:${x}`, dst: `m:${y}` };
    case "support": return { src: `h:${x}`, dst: y === undefined ? "mat" : `m:${y}` };
    case "to_holopower": return { src: `h:${x}`, dst: "holo", tap: true };
    case "collab": return { src: `m:${x}`, dst: "collab" };
    case "baton": return { src: `m:${x}`, dst: "center" };
    case "to_center": return { src: `m:${x}`, dst: "center", tap: true };
    case "arts": return { src: `m:${x}`, dst: `m:${z}` };
    case "move_cheer": return { src: `m:${x}`, dst: `m:${z}` };
    case "activate": return { src: `m:${x}`, dst: null };
    case "oshi_skill": return { src: "oshi", dst: null };
    case "send_cheer": case "choose_holomem": case "redirect": case "guard": case "dodge": case "choose_cheer_on": return { src: null, dst: `m:${x}` };
    case "pay": return typeof x === "number" ? { src: null, dst: `m:${x}` } : { src: `h:${x}`, dst: BACK_COST[decision.what] ? "deck" : "archive", tap: true };
    case "cheer_to": case "attach": return { src: `t:${x}`, dst: `m:${y}` };
    case "choose_card": return decision.kind === "archive_hand" ? { src: `h:${x}`, dst: "archive", tap: true } : null;
    case "to_deck_bottom": case "to_deck_top": {  // 從手牌選的時候，整副手牌都是選項；不然就是剛才翻開看的牌，放托盤
      const opts = new Set(decision.options.map((option) => option.action[1]));
      return opts.size === new Set(hand).size && hand.every((n) => opts.has(n)) ? { src: `h:${x}`, dst: "deck", tap: true } : null;
    }
    default: return null;
  }
}
// 費用是把卡放回牌組，不是丟到存檔區的（decision.what）
const BACK_COST = { reveal_hand: "放回牌組底", reveal_hand_top: "放回牌組頂", back_debut_to_deck_bottom: "放回牌組底", stage_cheer_to_cheer_deck_bottom: "放回應援牌組" };
// 這個選項會讓自己失去哪張卡：回傳要怎麼說，其他選項是 null。點一下就丟掉太容易點錯，所以要標清楚、再確認一次
function lossOf(a, decision) {
  if (a[0] === "pay") return BACK_COST[decision.what] || (decision.what === undefined ? "付掉" : "丟掉");
  if (a[0] === "choose_card" && decision.kind === "archive_hand") return "丟掉";
  if (a[0] === "to_holopower") return "放進 Holo 能量";
  if (a[0] === "to_deck_bottom" || a[0] === "to_deck_top") { const g = gesture(a, decision); return g && g.src ? (a[0] === "to_deck_top" ? "放回牌組頂" : "放回牌組底") : null; }  // 只算從手牌選的
  return null;
}
// 放在中線的按鈕（托盤打開時，「不選」這類改放托盤裡）
const DOCK = { end_main: "結束主要步驟", end_performance: "結束回合", setup_done: "設定完成", skip: "不選", no_response: "不回應" };
const ALWAYS_DOCK = ["end_main", "end_performance", "setup_done"];

const boardAll = (sel) => [...document.querySelectorAll(`#board ${sel}`)];

// 代號 → 畫面上的元素（同名的手牌有好幾張，都算）
function srcEls(src) {
  if (src === "held") return boardAll(`[data-z="held-${table().me}"] .card`);
  if (src.startsWith("o:")) return boardAll(`[data-opt="${src.slice(2)}"]`);
  if (src.startsWith("t:")) return boardAll(`[data-tray="${src.slice(2)}"]`);
  if (src === "oshi") return boardAll(`[data-z="oshi-${table().me}"] .card`);
  if (src.startsWith("h:")) return boardAll(`[data-z="hand-${table().me}"] .card`).filter((el) => baseNo(el.dataset.card) === src.slice(2));
  return boardAll(`[data-uid="${src.slice(2)}"]`);
}
function dstEls(dst) {
  const { me, side } = table();
  if (dst.startsWith("m:")) return boardAll(`[data-uid="${dst.slice(2)}"]`);
  if (dst.startsWith("o:")) return srcEls(dst);
  if (["holo", "deck", "archive"].includes(dst)) return boardAll(`[data-z="${dst}-${me}"]`);
  if (dst === "mine") return boardAll(`.mat.${side}, .hand.${side}`);
  if (dst === "back") return boardAll(`.mat.${side} .backzone`);
  if (dst === "mat") return boardAll(`.mat.${side}`);
  return boardAll(`.mat.${side} [data-slot="${dst}"]`);
}
