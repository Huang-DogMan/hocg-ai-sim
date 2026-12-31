// 場面的畫法：重播、覆盤和對打畫面共用。頁面要先定義 CARDS、NAMES、viewer()、currentSnap()。
// 版面照官方卡桌：靠中線一排是聯動・中心・推し，外側一排是後台；左邊生命・應援牌組，右邊 Holo 能量・牌組・存檔區。
// 對手那一側上下左右都反過來，像坐在對面。卡片大小由 board.css 的 --ch（卡片高度）決定。
// data-z 標出每個區域，動畫（animate.js）靠它找起點和終點。

const LEVEL = { debut: "Debut", first: "1st", second: "2nd", spot: "Spot" };
const STEP = { setup: "準備", reset: "重置", hand: "抽牌", cheer: "吶喊", main: "主要", performance: "表演", end: "結束" };
const STEPS = ["reset", "hand", "cheer", "main", "performance", "end"];
const COLOR_ZH = { white: "白", green: "綠", red: "紅", blue: "藍", purple: "紫", yellow: "黃", colorless: "無色" };

const $ = (id) => document.getElementById(id);
const escapeHtml = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
// 術語用粗體：給寫好的 HTML 用，標籤、屬性和「」裡的名稱不動。中文是介面的字，日文是卡片原文
const TERMS = /(<[^>]*>|「[^」]*」)|SP 推し技能|推し技能|舞台技能|聯動效果|Bloom 效果|應援牌組|特殊傷害|藝能|聯動|吶喊|交棒|存檔區|Holo 能量|贈禮|中心|後台|成員|舞台|支援卡|SP推しスキル|推しスキル|ステージスキル|コラボエフェクト|ブルームエフェクト|エールステップ|メインステップ|パフォーマンスステップ|リセットステップ|手札ステップ|エールデッキ|特殊ダメージ|アーツ|コラボ|エール|バトンタッチ|アーカイブ|ホロパワー|ギフト|センター|バック|ホロメン|ステージ|サポートカード|Bloom|Debut|LIMITED/g;
const bold = (html) => html.replace(TERMS, (found, skip) => skip || `<strong class="tm">${found}</strong>`);
const colorVar = (c) => `var(--c-${c || "colorless"})`;
const baseNo = (number) => String(number).split("__")[0];  // 場面裡的卡寫成「卡號__版本」（card_art.py），比對卡號時去掉版本
const cardColor = (number) => colorVar((CARDS[number] && CARDS[number].colors[0]) || "colorless");
function cardLabel(number) {
  const card = CARDS[number];
  if (!card) return number;
  return card.type === "holomem" ? `${card.name}（${LEVEL[card.level] || ""}・${baseNo(number)}）` : card.name;
}

// ---- 卡圖：有的話寫成 CSS class（每張只放一次），卡片用 class 引用；沒下載卡圖的顯示文字
// ART 是各個版本（異圖）的圖，CARDS 也查得到，但不列舉：收錄卡片一種卡只列一次
(function installCardImages() {
  const rules = [];
  for (const [key, url] of Object.entries(ART)) {
    const number = baseNo(key), card = CARDS[number];
    if (!card || !url) continue;
    rules.push(`.ci-${key}${card.face === key ? `,.ci-${number}` : ""}{background-image:url(${url})}`);
    Object.defineProperty(CARDS, key, { value: Object.assign(Object.create(card), { hasImg: true }) });
    if (card.face === key) card.hasImg = true;
  }
  for (const [number, card] of Object.entries(CARDS)) {
    if (card.img) { rules.push(`.ci-${number}{background-image:url(${card.img})}`); card.hasImg = true; delete card.img; }
  }
  if (!rules.length) return;
  const st = document.createElement("style");
  st.textContent = rules.join("\n");
  document.head.appendChild(st);
})();
const hasImage = (number) => CARDS[number] && CARDS[number].hasImg;

function canSee(owner) { const v = viewer(); return v === null || v === owner; }

// 官方的卡背：主牌組是黑金色，吶喊（生命、應援牌組）加上 cheer 是粉彩色
const backCard = (extra = "", attrs = "") => `<div class="card back ${extra}" ${attrs}></div>`;
const dots = (list) => list.map((number) => `<span class="dot" title="${COLOR_ZH[CARDS[number].colors[0]] || ""}吶喊" style="background:${cardColor(number)}"></span>`).join("");

// 手牌、存檔區頂端等不在舞台上的卡
function cardFace(number, cls = "") {
  if (number === "?" || !CARDS[number]) return backCard(cls);
  if (hasImage(number)) return `<div class="card pic ci-${number} ${cls}" data-card="${number}" title="${escapeHtml(cardLabel(number))}"></div>`;
  const card = CARDS[number];
  const kind = card.type === "holomem" ? (LEVEL[card.level] || "") : card.type === "support" ? (card.limited ? "LIMITED" : "支援") : card.type === "cheer" ? "吶喊" : "推し";
  const hp = card.type === "holomem" ? `HP ${card.hp}` : "";
  return `<div class="card ${cls}" data-card="${number}" title="${escapeHtml(cardLabel(number))}">
    <div class="band" style="background:${cardColor(number)}"><span>${kind}</span><span>${hp}</span></div>
    <div class="nm">${escapeHtml(card.name)}</div></div>`;
}

// 「アーツ+X」的合計：來自聯動效果、推し技能、支援卡等
const withSign = (n) => (n > 0 ? `+${n}` : `${n}`);
// 藝能加成：其他效果（arts_plus）加上藝能自己文字的加成（text_plus，各藝能不同時取最大的）
const textPlus = (member) => Math.max(0, ...(member.text_plus || []));
const artsTotal = (member) => (member.arts_plus || 0) + textPlus(member);
function plusTitle(member) {
  const card = CARDS[member.stack[member.stack.length - 1]], arts = card ? card.abilities.filter((x) => x.type === "arts") : [];
  return [member.arts_plus ? `其他效果 ${withSign(member.arts_plus)}` : "", ...(member.text_plus || []).map((t, i) => (t ? `「${(arts[i] || {}).name || "藝能"}」的文字 ${withSign(t)}` : ""))].filter(Boolean).join("；");
}
const artsPlus = (member) => (artsTotal(member) ? `<div class="ap" title="${escapeHtml(plusTitle(member))}">藝能 ${withSign(artsTotal(member))}</div>` : "");

// 附著的工具、吉祥物、粉絲卡：像實體卡那樣壓在成員卡下面，從右邊露出一截（點那一截看卡片）
function withUnder(member, html) {
  const others = member.attached.filter((number) => CARDS[number].type !== "cheer");
  if (!others.length) return html;
  const under = others.map((number, i) => `<div class="under" style="--j:${others.length - i}">${cardFace(number)}</div>`).join("");
  return `<div class="mw${member.rested ? " rested" : ""}" style="--k:${others.length}">${under}${html}</div>`;
}

// 效果的特效顏色（board.css 的 .fx-…）
const effectClass = (label) => ({ "Bloom 效果": "fx-bloom", "聯動效果": "fx-collab", "贈禮": "fx-gift" }[label] || "fx-other");

function memberCard(member, owner, prevIds, prevDamage, source = false) {
  if (member.face_down && !canSee(owner)) return backCard("", `data-uid="${member.uid}"`);
  return withUnder(member, memberFace(member, prevIds, prevDamage, source));
}

const hpText = (left, hp) => `<span class="hpl">HP </span>${left}/${hp}`;
function memberFace(member, prevIds, prevDamage, source) {
  const top = member.stack[member.stack.length - 1];
  const card = CARDS[top];
  const left = member.hp - member.damage;
  const pct = Math.max(0, Math.min(100, (left / member.hp) * 100));
  const cheers = member.attached.filter((number) => CARDS[number].type === "cheer");
  const cls = ["card"];
  if (member.rested) cls.push("rested");
  if (source) cls.push("source", effectClass(source.label));  // 正在等人選擇的是這張卡的效果
  if (member.stack.length > 1) cls.push("stacked");
  if (!prevIds.has(member.uid)) cls.push("new");
  else if (member.damage > (prevDamage.get(member.uid) || 0)) cls.push("hit");
  const title = `${escapeHtml(cardLabel(top))}${member.rested ? "（休息）" : ""}`;
  if (hasImage(top)) {
    return `<div class="${cls.join(" ")} pic ci-${top}" data-card="${top}" data-uid="${member.uid}" title="${title}">
      ${member.stack.length > 1 ? `<span class="stk">疊${member.stack.length - 1}</span>` : ""}
      ${member.damage ? `<span class="dmg">-${member.damage}</span>` : ""}
      <div class="ov">
        ${artsPlus(member)}
        <div class="ch">${dots(cheers)}</div>
        <div class="hpbar"><div class="${pct <= 35 ? "low" : ""}" style="width:${pct}%"></div></div>
        <div class="hpt">${hpText(left, member.hp)}</div>
      </div></div>`;
  }
  return `<div class="${cls.join(" ")}" data-card="${top}" data-uid="${member.uid}" title="${title}">
    <div class="band" style="background:${cardColor(top)}"><span>${LEVEL[card.level] || ""}${card.buzz ? " Buzz" : ""}</span><span>${member.face_down ? "背面" : member.stack.length > 1 ? `疊${member.stack.length - 1}` : ""}</span></div>
    <div class="nm">${escapeHtml(card.name)}</div>
    <div class="hpbar"><div class="${pct <= 35 ? "low" : ""}" style="width:${pct}%"></div></div>
    <div class="hpt">${hpText(left, member.hp)}</div>
    <div class="ch">${dots(cheers)}</div>
    ${artsPlus(member)}
    ${member.damage ? `<span class="dmg">-${member.damage}</span>` : ""}
  </div>`;
}

const SLOT_ID = { 聯動: "collab", 中心: "center" };
function slot(label, inner) { return `<div class="slot" data-slot="${SLOT_ID[label] || ""}">${inner}<span class="lbl">${label}</span></div>`; }

const ZONE_JP = { 聯動: "コラボ", 中心: "センター", 推し: "推しホロメン", 生命: "ライフ", 應援牌組: "エールデッキ",
                  "Holo 能量": "ホロパワー", 牌組: "デッキ", 存檔區: "アーカイブ" };
// 空格子的顏色照官方場地：聯動、中心、Holo 能量、牌組是黑金色，其他是白色
const DARK_SLOTS = ["聯動", "中心", "Holo 能量", "牌組"];
const emptySlot = (label, cls = "") => `<div class="empty ${cls} ${DARK_SLOTS.includes(label) ? "dark" : "light"}"><b>${label}</b><i>${ZONE_JP[label]}</i></div>`;

// 牌堆的名稱和張數分開包：手機把張數標在小卡上
const countHtml = (label, n) => `<span class="count"><span>${label}</span> <span class="n">${n}</span></span>`;
function pile(count, label, attrs, face = "", shape = "") {
  const top = count ? face || backCard(shape) : emptySlot(label, shape);
  return `<div class="pile" ${attrs}>${top}${count ? countHtml(label, count) : ""}</div>`;
}

function matHtml(snap, player, prev, mine) {
  const playerState = snap.players[player];
  const pp = prev.players[player];
  const prevIds = new Set();
  const prevDamage = new Map();
  for (const member of [pp.center, pp.collab, ...pp.back]) if (member) { prevIds.add(member.uid); prevDamage.set(member.uid, member.damage); }
  const all = viewer() === null;
  const oshi = playerState.oshi ? CARDS[playerState.oshi] : null;
  const act = snap.acting && snap.acting.player === player ? snap.acting : null, byOshi = act && act.card === baseNo(playerState.oshi);
  const mem = (member, label) => (member ? memberCard(member, player, prevIds, prevDamage, act && !byOshi && act.uid === member.uid ? act : null) : emptySlot(label));
  const oshiCard = oshi && hasImage(playerState.oshi)
    ? `<div class="card oshi ${byOshi ? "source" : ""} pic ci-${playerState.oshi}" data-card="${playerState.oshi}" title="${escapeHtml(oshi.name)}">${playerState.used.sp_skill ? `<span class="stk">SP 已用</span>` : ""}</div>`
    : oshi ? `<div class="card oshi ${byOshi ? "source" : ""}" data-card="${playerState.oshi}" title="${escapeHtml(oshi.name)}">
      <div class="band" style="background:${cardColor(playerState.oshi)}"><span>推し</span><span>${playerState.used.sp_skill ? "SP 已用" : ""}</span></div>
      <div class="nm">${escapeHtml(oshi.name)}</div><span class="life">LIFE ${oshi.life}</span></div>` : emptySlot("推し");
  // 靠中線的一排：自己是 聯動・中心・推し；對手反過來
  const front = [slot("聯動", mem(playerState.collab, "聯動")), slot("中心", mem(playerState.center, "中心")), slot("推し", `<div data-z="oshi-${player}">${oshiCard}</div>`)];
  if (!mine) front.reverse();
  const back = playerState.back.map((member) => `<div class="slot">${mem(member)}</div>`);
  const lifeCards = playerState.life.map((number, i) => `<div class="card back cheer land" style="--i:${i}">${all && number !== "?" ? dots([number]) : ""}</div>`).join("");
  const life = `<div class="lifepile" data-z="life-${player}" style="--n:${Math.max(0, playerState.life.length - 1)}">${lifeCards || emptySlot("生命", "land")}${playerState.life.length ? countHtml("生命", playerState.life.length) : ""}</div>`;
  const archiveTop = playerState.archive.length ? cardFace(playerState.archive[playerState.archive.length - 1]) : "";
  const holo = pile(playerState.holopower, "Holo 能量", `data-z="holo-${player}"`, "", "land");
  // 左欄：生命、應援牌組；右欄：Holo 能量、牌組、存檔區（對手那側由 CSS 上下反過來）
  const deck = pile(playerState.deck, "牌組", `data-z="deck-${player}" data-zone="deck" data-p="${player}"`);
  // 翻開、等著送給成員的吶喊：從存檔區拿的放在存檔區上面，其他的放在應援牌組上面
  const heldHtml = snap.held && snap.held.player === player ? `<div class="held" data-z="held-${player}">${cardFace(snap.held.card)}</div>` : "";
  const fromArchive = heldHtml && snap.held.source === "archive", held = fromArchive ? "" : heldHtml;
  const archive = `<div class="cheerbox">${pile(playerState.archive.length, "存檔區", `data-z="archive-${player}" data-zone="archive" data-p="${player}" title="點開看存檔區的所有卡"`, archiveTop)}${fromArchive ? heldHtml : ""}</div>`;
  // 打出去、效果還沒處理完的支援卡：停在場地旁邊，處理完才進存檔區（10.7.2.5.1.1）
  const using = (snap.resolving || []).filter((x) => x.player === player).map((x) => cardFace(x.card)).join("");
  return `<div class="mat ${mine ? "mine" : "theirs"}">
    <div class="a-left">${life}<div class="cheerbox">${pile(playerState.cheer_deck, "應援牌組", `data-z="cheer-${player}"`, backCard("cheer"))}${held}</div></div>
    <div class="a-front lane">${front.join("")}</div>
    <div class="a-back lane backzone">${back.join("") || `<span class="none">後台（バック）</span>`}</div>
    <div class="a-right">${holo}${deck}${archive}</div>
    ${mine ? sideInfo(snap, player) : `<div class="infos">${handHtml(snap, player, false)}${sideInfo(snap, player)}</div>`}
    <div class="used" data-z="used-${player}">${using && `${using}<b>使用中</b>`}</div>
  </div>`;
}

// 正在看的牌組上面幾張：攤在桌子中央。對手看的只看得到張數
// 正在排放回牌組的順序（重播用）：選過的標 1、2、3……。cards 是這一區的卡，回傳每張的號碼
function pickNos(snap, player, cards) {
  const left = snap.picked && snap.picked.player === player && canSee(player) ? snap.picked.cards.map((number, i) => [number, i + 1]) : [];
  return cards.map((cardNumber) => { let k = left.findIndex(([x]) => x === cardNumber); if (k < 0) k = left.findIndex(([number]) => baseNo(number) === cardNumber); return k < 0 ? "" : `<i class="no">${left.splice(k, 1)[0][1]}</i>`; });
}
// 看牌組上面幾張時，視窗大小從頭到尾一樣：拿走的那格留著空位（不然視窗突然縮小）。
// snaps 是連續的場面；looking.slots 是最初攤開的每一格，拿走的是 null。looking.order 是這次拿走的在 cards 裡的位置（同名的卡有好幾張時才需要）
function linkLooks(snaps) {
  snaps.forEach((snap, i) => {
    const a = i ? snaps[i - 1].looking : null, b = snap.looking;
    if (!b || b.slots) return;
    b.slots = b.cards.slice();
    if (!a || a.player !== b.player || a.zone !== b.zone) return;
    const slots = (a.slots || a.cards).slice(), live = slots.map((number, k) => k).filter((k) => slots[k] !== null);
    const need = b.cards.slice(), gone = [];
    for (const [j, k] of live.entries()) {  // 剩下的照原本的順序排：從後面留起，拿走的是同名裡的第一張
      const rest = live.slice(j).filter((x) => slots[x] === slots[k]).length;
      if (need.filter((number) => number === slots[k]).length < rest) gone.push(k);
      else need.splice(need.indexOf(slots[k]), 1);
    }
    if (need.length) return;  // 另外翻開的，不是同一批
    const picked = (a.order || []).map((j) => live[j]).filter((k) => k !== undefined);
    for (const k of gone) {
      const at = picked.findIndex((x) => slots[x] === slots[k]);
      slots[at < 0 ? k : picked.splice(at, 1)[0]] = null;
    }
    b.slots = slots;
  });
}
const lookTitle = (k) => `${k.stage ? "排放回應援牌組的順序" : `看${k.zone === "cheer" ? "應援牌組" : "牌組"}上面的牌`}：${(k.slots || k.cards).length} 張`;
function lookHtml(snap) {
  const looking = snap.looking;
  if (!looking) return "";
  const see = looking.open || canSee(looking.player), nos = pickNos(snap, looking.player, looking.cards);
  let i = 0;
  const one = (number) => { if (number === null) return `<div class="gone"></div>`; const no = nos[i++]; return `<div class="pickno">${no}${see && number !== "?" ? cardFace(number) : backCard(looking.zone === "cheer" ? "cheer" : "")}</div>`; };
  return `<div class="looking"><b>${SIDES[looking.player]}${lookTitle(looking)}</b><div data-z="look">${(looking.slots || looking.cards).map(one).join("")}</div></div>`;
}

function handHtml(snap, player, mine) {
  const playerState = snap.players[player];
  const see = canSee(player);
  const nos = snap.looking ? [] : pickNos(snap, player, playerState.hand);
  const cards = playerState.hand.map((number, i) => `<div class="hc ${nos[i] ? "pickno" : ""}">${nos[i] || ""}${see ? cardFace(number) : backCard()}</div>`).join("");
  return `<div class="hand ${mine ? "mine" : "theirs"}" data-z="hand-${player}">${cards || `<span class="none">沒有手牌</span>`}</div>`;
}


// 兩邊的稱呼：和 AI 對打是「我方、敵方」，AI 互打是 P1、P2
let SIDES = ["P1", "P2"];
const sideName = (player) => ((NAMES[player] || "").startsWith(SIDES[player]) ? NAMES[player] : `${SIDES[player]}・${NAMES[player] || ""}`);

function sideInfo(snap, player) {
  const playerState = snap.players[player];
  const u = playerState.used;
  const flag = (on, t) => `<span class="${on ? "on" : ""}">${t}</span>`;
  const active = snap.turn > 0 && snap.turn_player === player && !snap.result;
  const order = snap.first_player === player ? "先攻" : snap.first_player >= 0 ? "後攻" : "";
  return `<div class="side-info ${active ? "active" : ""}">
    <span class="pname">${escapeHtml(sideName(player))}${order ? `・${order}` : ""}</span>
    <span>手牌 ${playerState.hand.length}</span>
    <span class="flags">${flag(u.collab, "已聯動")}${flag(u.baton, "已交棒")}${flag(u.oshi_skill, "已用推し技能")}${flag(u.limited, "已用 LIMITED")}${flag(u.sp_skill, "已用 SP")}</span>
  </div>`;
}

function centerLine(snap) {
  if (snap.result) return `<div class="centerline"><span class="res">${resultText(snap.result)}</span></div>`;
  if (snap.turn === 0) return `<div class="centerline"><span class="turn">開局準備</span></div>`;
  const steps = STEPS.map((s) => `<span class="st ${snap.step === s ? "on" : ""}" data-st="${s}">${STEP[s]}</span>`).join("");
  return `<div class="centerline"><span class="turn">第 ${snap.turn} 回合・${SIDES[snap.turn_player]}</span>${steps}</div>`;
}

// 整張卡桌：bottom 是坐在下面（自己這側）的玩家
function tableHtml(snap, prev, bottom) {
  const top = 1 - bottom;
  return `<div class="table">
    ${matHtml(snap, top, prev, false)}
    ${centerLine(snap)}
    ${matHtml(snap, bottom, prev, true)}
    ${handHtml(snap, bottom, true)}
    ${lookHtml(snap)}
  </div>`;
}

function memberName(snap, uid) {
  for (let player = 0; player < 2; player++) {
    const playerState = snap.players[player];
    for (const member of [playerState.center, playerState.collab, ...playerState.back]) {
      if (member && member.uid === uid && member.stack) return `${SIDES[player]} 的 ${CARDS[member.stack[member.stack.length - 1]].name}`;
    }
  }
  return `成員#${uid}`;
}

function effectText(s, e) {
  if (e.kind === "arts_plus") return `${memberName(s, e.uid)} 藝能 +${e.amount}`;
  if (e.kind === "no_special_back") return `${SIDES[e.player]} 的後台不受特殊傷害`;
  if (e.kind === "arts_plus_once") return `${memberName(s, e.uid)} 這次藝能 +${e.amount}`;
  if (e.kind === "first_arts_minus") return `${memberName(s, e.uid)} 在下個對手回合，中心第一次受到的藝能傷害 -${e.amount}`;
  if (e.kind === "down_draw") return `${memberName(s, e.uid)} 用藝能擊倒時抽 ${e.amount} 張`;
  const side = SIDES[e.player];
  if (e.kind === "arts_plus_name") return `${side} 的 ${e.name} 藝能 +${e.amount}`;
  if (e.kind === "arts_plus_group") return `${side} 的 ${e.name || e.tag || "成員"} 藝能 +${e.amount}`;
  if (e.kind === "arts_minus_from_first") return `${side} 受到 1st 成員的藝能傷害 -${e.amount}`;
  if (e.kind === "colorless_minus") return `${memberName(s, e.uid)} 用藝能少付 1 張任意吶喊`;
  if (e.kind === "baton_minus") return `${memberName(s, e.uid)} 交棒少付 ${e.amount} 張任意吶喊`;
  if (e.kind === "rest_center_later") return `下個對手表演步驟開始時，有聯動成員的話，${memberName(s, e.uid)} 會休息並移到後台`;
  if (e.kind === "archive_hand_later") return `${side} 的表演步驟開始時，要存檔 2 張手牌`;
  if (e.kind === "no_reset") return `${memberName(s, e.uid)} 下次重置步驟不會恢復`;
  if (e.kind === "arts_again") return `${memberName(s, e.uid)} 可以再用一次同一個藝能`;
  if (e.kind === "also_second") return `${memberName(s, e.uid)} 也當作 2nd 成員`;
  if (e.kind === "down_center_life") return `${e.tag} 成員擊倒對手中心時，對手生命再 -1`;
  if (e.kind === "down_center_swap") return `${e.name} 用藝能擊倒對手中心時，對手要從後台換 1 人到中心`;
  return "";
}

function resultText(r) {
  if (!r) return "";
  return r[0] === "draw" ? "平手" : `${sideName(r[1])} 獲勝`;
}

function chips(list) {
  return list.map((number) => `<span class="chip" data-card="${number}" style="border-left-color:${cardColor(number)}">${escapeHtml(cardLabel(number))}</span>`).join("");
}

function inspectZone(player, zone) {
  const playerState = currentSnap().players[player];
  if (zone === "archive") openArchive(player);
  else if (zone === "deck") {
    const top = viewer() === null && playerState.deck_top.length ? `\n牌組頂（左邊是最上面）：<div class="chips">${chips(playerState.deck_top)}</div>` : "";
    $("inspect").innerHTML = `<div class="t">${SIDES[player]} 的牌組：${playerState.deck} 張</div>${top}`;
  }
}

// 存檔區是公開的（規則 4.14.2），雙方的都可以隨時看：開一個視窗攤開所有的卡，最近放進去的在前面
function openArchive(player) {
  let el = $("zonepop");
  if (!el) {
    el = document.createElement("div");
    el.id = "zonepop";
    document.body.appendChild(el);
    el.addEventListener("click", (event) => {
      const tab = event.target.closest("[data-side-tab]");
      if (tab) openArchive(Number(tab.dataset.sideTab));
      else if (event.target === el || event.target.closest(".zclose")) closeArchive();
    });
    el.addEventListener("mouseover", (event) => { const target = event.target.closest("[data-card]"); if (target) inspect(target.dataset.card); });
  }
  const snap = currentSnap(), mine = SIDES[1] === "我方" ? 1 : 0, list = snap.players[player].archive.slice().reverse();
  el.innerHTML = `<div class="zbox"><div class="zhead">${[mine, 1 - mine].map((side) => `<button data-side-tab="${side}" class="${side === player ? "on" : ""}">${SIDES[side]}的存檔區　${snap.players[side].archive.length} 張</button>`).join("")}<button class="zclose">關閉</button></div>
    <div class="zcards">${list.map((number) => cardFace(number)).join("") || `<p>還沒有卡</p>`}</div></div><div class="inspect" id="zoneinspect">指著或點卡片看完整效果。最近放進去的排在最前面。</div>`;
  INSPECT = "zoneinspect";
}
function closeArchive() { const el = $("zonepop"); if (el) { el.remove(); INSPECT = "inspect"; } }
document.addEventListener("keydown", closeArchive);

// 一段能力一個框：先標明種類（贈禮、藝能……），再寫名稱、費用和效果
function abilityHtml(ability) {
  const cost = ability.type !== "arts" ? "" : `<div class="cost">費用 ${ability.cheers.map((color) =>
    `<span class="dot" title="${COLOR_ZH[color]}" style="background:${colorVar(color)}"></span>`).join("") || "無"}（${ability.cheers.map((color) => COLOR_ZH[color]).join("、")}）・傷害 <b>${ability.power}</b>${
    ability.advantage ? `・對${COLOR_ZH[ability.advantage[0]]}色 +${ability.advantage[1]}` : ""}</div>`;
  return `<div class="ab ab-${ability.type}"><div class="abh"><span class="abl">${ability.label}</span>${ability.jp ? `<span class="abj">${ability.jp}</span>` : ""}</div>${
    ability.name ? `<div class="abn">${escapeHtml(ability.name)}</div>` : ""}${cost}${ability.text ? `<div class="abt">${bold(escapeHtml(ability.text))}</div>` : ""}</div>`;
}

let INSPECT = "inspect";  // 詳細資料顯示在哪一欄（看牌組的視窗有自己的一欄）
function inspect(number, uid) {
  const card = CARDS[number];
  if (!card) return;
  const lines = [`${hasImage(number) ? `<div class="big ci-${number}"></div>` : ""}<div class="t">${escapeHtml(card.name)}</div>`];
  const colors = card.colors.map((color) => COLOR_ZH[color] || color).join("、");
  if (card.type === "holomem") {
    lines.push(`${baseNo(number)}・${LEVEL[card.level] || ""}${card.buzz ? "・Buzz" : ""}・${colors}・HP ${card.hp}・交棒 ${card.baton.length ? card.baton.map((x) => COLOR_ZH[x]).join("") : "免費"}`);
  } else if (card.type === "oshi_holomem") {
    lines.push(`${baseNo(number)}・推し・${colors}・生命 ${card.life}`);
  } else if (card.type === "support") {
    lines.push(`${baseNo(number)}・支援（${SUPPORT_ZH[card.support] || card.support}）${card.limited ? "・LIMITED" : ""}`);
  } else {
    lines.push(`${baseNo(number)}・${colors}吶喊`);
  }
  lines[lines.length - 1] += card.abilities.map(abilityHtml).join("");
  if (uid !== undefined) {
    const snap = currentSnap();
    for (const playerState of snap.players) for (const member of [playerState.center, playerState.collab, ...playerState.back]) {
      if (member && member.uid === uid && member.stack) {
        if (artsTotal(member)) lines.push(`<b>目前藝能傷害 ${withSign(artsTotal(member))}</b>（${escapeHtml(plusTitle(member))}）`);
        lines.push(`疊在下面：${member.stack.slice(0, -1).map(cardLabel).join("、") || "沒有"}`);
        lines.push(`身上的卡：${member.attached.map(cardLabel).join("、") || "沒有"}`);
      }
    }
  }
  $(INSPECT).innerHTML = lines[0] + lines.slice(1).join("\n");
}

// 點卡片看詳細、點牌組或存檔區看內容
document.addEventListener("click", (event) => {
  const z = event.target.closest("[data-zone]");
  if (z && !z.classList.contains("can-drop")) { inspectZone(Number(z.dataset.p), z.dataset.zone); return; }
  const el = event.target.closest("[data-card]");
  if (el && el.dataset.card !== "?") inspect(el.dataset.card, el.dataset.uid !== undefined ? Number(el.dataset.uid) : undefined);
});

// 可以收合的區塊：<div class="foldbox" data-fold="名字" data-open>，有 data-open 的預設打開。開過或關過就記住
function wireFolds(changed) {
  document.querySelectorAll("[data-fold]").forEach((box) => {
    const key = `fold:${box.dataset.fold}`, bar = box.querySelector(".foldbar"), saved = localStorage.getItem(key);
    const set = (on) => { box.classList.toggle("open", on); bar.setAttribute("aria-expanded", on); };
    set(saved === null ? box.dataset.open !== undefined : saved === "1");
    bar.onclick = () => { const on = !box.classList.contains("open"); localStorage.setItem(key, on ? "1" : "0"); set(on); changed(); };
  });
}

// ---- 用卡圖表示動作（比文字好讀）：做什麼、用哪張 → 對誰。整句文字留在滑鼠提示，沒有卡圖時寫卡名
const SUPPORT_ZH = { item: "物品", event: "活動", tool: "工具", mascot: "吉祥物", fan: "粉絲", staff: "工作人員" };
const miniCard = (number) => (number === "?" || hasImage(number) ? cardFace(number) : `<span class="nocard" data-card="${number}">${escapeHtml(cardLabel(number))}</span>`);
// 圖示（自己畫的線條圖，24×24）。指著會顯示文字，對戰紀錄上面另有「圖示說明」
const ICONS = {
  enter: "M12 3v11M7 10l5 5 5-5M4 20h16", link: "M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7",
  bloom: "M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5M9.6 9.2a3.4 3.4 0 1 1 4.8 0M14.6 10a3.4 3.4 0 1 1 1.4 4.5M14.8 13.6a3.4 3.4 0 1 1-3.6 2.8M12.8 16.4a3.4 3.4 0 1 1-3.6-2.8M8 14.5A3.4 3.4 0 1 1 9.4 10",
  swap: "M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4", use: "M13 20H4V3h11v7M18 11l1.4 3.6L23 16l-3.6 1.4L18 21l-1.4-3.6L13 16l3.6-1.4z",
  star: "M12 3l2.7 5.7 6.3.8-4.6 4.3 1.2 6.2L12 17l-5.6 3 1.2-6.2L3 9.5l6.3-.8z", gift: "M4 11h16v9H4zM3 7h18v4H3zM12 7v13M12 7C10 3 6 3 6 5.5S9 7 12 7c3 0 6 1 6-1.5S14 3 12 7",
  sword: "M14.5 17.5L3 6V3h3l11.5 11.5M13 19l6-6M16 16l4 4M19 21l2-2", cheer: "M3 11v3l13 5V6zM16 9a3.5 3.5 0 0 1 0 7M6 15.5V20h4v-3",
  clip: "M20 11l-8.5 8.5a5 5 0 0 1-7-7L13 4a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4L14.5 7", pick: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M8 12l3 3 5-6",
  draw: "M14 11V3H4v15h7M17 13v8M13 17h8", bottom: "M5 3h14v8H5zM12 11v10M8 17l4 4 4-4", top: "M5 13h14v8H5zM12 13V3M8 7l4-4 4 4", bolt: "M13 2L4 14h7l-1 8 9-12h-7z",
  box: "M3 4h18v5H3zM5 9v11h14V9M10 13h4", shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z", next: "M5 4l10 8-10 8zM19 5v14", redraw: "M20 11a8 8 0 1 0-2.3 6M20 4v7h-7",
  no: "M6 6l12 12M18 6L6 18", ok: "M4 12l5 5L20 6", heart: "M12 20S4 15 4 9a4 4 0 0 1 8-1.5A4 4 0 0 1 20 9c0 6-8 11-8 11z", dice: "M4 4h16v16H4zM8.5 8.5h.01M15.5 15.5h.01M12 12h.01M15.5 8.5h.01M8.5 15.5h.01",
  cup: "M7 4h10v5a5 5 0 0 1-10 0zM7 5H3c0 4 2 5 4 5M17 5h4c0 4-2 5-4 5M12 14v4M8 20h8",
};
const icon = (k, title) => `<span class="ico ico-${k}" role="img" title="${escapeHtml(title)}" aria-label="${escapeHtml(title)}"><svg viewBox="0 0 24 24"><path d="${ICONS[k]}"/></svg></span>`;
// picture 的 do → [圖示, 圖示旁邊還要寫的短字, 是不是對手不公開的（畫卡背；"cheer" 是吶喊的卡背）]。沒列在這裡的照原本寫字
const DO_ICON = {
  上場: ["enter"], 中心: ["enter", "中心"], 後台: ["enter", "後台"], Bloom: ["bloom"], 聯動: ["link"], 交棒: ["swap"], 補中心: ["enter", "中心"], 使用: ["use"], 推し技能: ["star"], "SP 推し技能": ["star", "SP"], 起動贈禮: ["gift"],
  攻擊: ["sword"], 送吶喊: ["cheer"], 移動吶喊: ["cheer"], 付給: ["clip"], 選: ["pick"], 加入手牌: ["draw"], 放到牌組底: ["bottom"], 放回牌組頂: ["top"], 放回應援牌組底: ["bottom"], "放進 Holo 能量": ["bolt"],
  支付: ["box"], 存檔: ["box"], 存檔擋特殊傷害: ["shield"], 改由這位承受: ["shield"], 結束主要步驟: ["next", "主要"], 結束表演步驟: ["next", "表演"], 重抽手牌: ["redraw", "重抽"], 不重抽: ["ok", "不重抽"], "後台放好了，開始對戰": ["ok", "開始"], "後台先不放成員，開始對戰": ["ok", "開始"], 不放中心成員: ["no", "中心"], 選擇先攻: ["pick", "先攻"], 選擇後攻: ["pick", "後攻"], 不選: ["no"], 不回應: ["no"], 是: ["ok"], 否: ["no"],
  把一張牌放到牌組底: ["bottom", "", "back"], 把一張牌放回牌組頂: ["top", "", "back"], 從看到的牌拿一張加入手牌: ["draw", "", "back"], "把一張手牌放進 Holo 能量": ["bolt", "", "back"], 把一張吶喊放回應援牌組底: ["bottom", "", "cheer"],
  "中心放一位成員（背面朝上）": ["enter", "中心", "back"], "後台放一位成員（背面朝上）": ["enter", "後台", "back"],
};
const MARK_ICON = { draw: ["draw", "抽牌"], life: ["heart", "生命"], dice: ["dice", "擲骰子"], result: ["cup", "勝負"], redraw: ["redraw", "沒有 Debut，自動重抽"], off: ["cheer", "身上的吶喊放回牌組"], down: ["no", "離場"], enter: ["enter", "上場"] };
function markHtml(mark) {  // 圖示＋數字：「抽 3 張」→ ＋3，「生命 −1（剩 4）」→ −1（剩 4）
  const k = MARK_ICON[mark.kind];
  if (!k) return escapeHtml(mark.t);
  const t = { draw: () => mark.t.replace(/\D/g, "").replace(/^/, "+"), life: () => mark.t.replace("生命 ", ""), dice: () => mark.t.split("：").pop(), result: () => mark.t, redraw: () => mark.t.replace(/\D/g, ""), off: () => mark.t.replace("吶喊 ", "") }[mark.kind];
  return `${icon(k[0], k[1])}${t ? escapeHtml(t()) : ""}`;
}
const LEGEND = [["enter", "上場、放到舞台"], ["bloom", "Bloom"], ["link", "聯動"], ["swap", "交棒"], ["use", "使用支援卡"], ["star", "推し技能"], ["sword", "攻擊（藝能）"], ["cheer", "吶喊"], ["clip", "付給成員"], ["gift", "贈禮"], ["draw", "抽牌、加入手牌"], ["bottom", "放到牌組底"], ["top", "放回牌組頂"],
  ["bolt", "放進 Holo 能量"], ["box", "支付、存檔"], ["shield", "擋傷害"], ["heart", "生命"], ["no", "離場、不選"], ["pick", "選擇"], ["next", "結束步驟"], ["redraw", "重抽"], ["dice", "擲骰子"]];
const legendHtml = () => `<details class="legend"><summary>圖示說明</summary><div>${LEGEND.map(([k, t]) => `<span>${icon(k, t)}${t}</span>`).join("")}</div></details>`;
// 紀錄左邊是誰：推し的頭像，藍框是我方、橘框是敵方。沒有卡圖時寫字
const whoHtml = (player, oshi) => (player === null ? `<span class="who"></span>` : oshi && hasImage(oshi) ? `<span class="who face side${SIDES[player] === "我方" || SIDES[player] === "P1" ? "0" : "1"} ci-${oshi}" role="img" title="${SIDES[player]}" aria-label="${SIDES[player]}"></span>` : `<span class="who p${player}">${SIDES[player]}</span>`);

// pic 是 replay_view.picture，marks 是 replay_view.marks：同一位成員的變化直接標在卡上，其他的接在後面
function actionHtml(pic, actor, text, marks = []) {
  if (!pic) return escapeHtml(text);  // 舊的紀錄、伺服器還沒重開
  const left = marks.filter((mark) => !(mark.kind === "enter" && ["上場", "中心", "後台"].includes(pic.do)));
  const one = (c) => {
    const mine = left.filter((mark) => (c.uid !== undefined ? mark.uid === c.uid : mark.kind === "enter" && baseNo(mark.n) === baseNo(c.n))).slice(0, c.uid === undefined ? 1 : undefined), hit = mine.find((mark) => mark.kind === "hit");
    mine.forEach((mark) => left.splice(left.indexOf(mark), 1));
    const at = c.at ? `${c.p !== actor ? SIDES[c.p] : ""}${c.at}` : "";
    return `<span class="ac">${miniCard(c.n)}${mine.length ? `<em>${mine.map(markHtml).join(" ")}</em>` : ""}${at || hit ? `<small>${at}${hit ? `<br>剩 ${Math.max(0, hit.left)}` : ""}</small>` : ""}</span>`;
  };
  const [k, word, hidden] = DO_ICON[pic.do] || [];
  const verb = k ? `${icon(k, pic.do)}${word ? `<b>${word}</b>` : ""}${hidden ? `<span class="ac">${backCard(hidden === "cheer" ? "cheer" : "")}</span>` : ""}` : `<b>${escapeHtml(pic.do)}</b>`;
  const cards = pic.from.map(one).join("") + (pic.to ? `<i>→</i>${one(pic.to)}` : "");
  const rest = left.map((mark) => (mark.n ? one({ n: mark.n, uid: mark.uid, p: mark.p, at: "" }) : `<span class="mk">${mark.p === undefined || mark.p === actor ? "" : `${SIDES[mark.p]} `}${markHtml(mark)}</span>`));
  return `<span class="act" title="${escapeHtml(text)}">${verb}${cards}${pic.note ? `<span class="nt${pic.do === "攻擊" ? " artname" : ""}">${escapeHtml(pic.note)}</span>` : ""}${rest.join("")}</span>`;
}
// 句子裡用「」寫的卡換成卡圖：「1st 名字（卡號）」，或支援卡的「名字」
let BY_NAME = null;
function cardIn(s) {  // 「…」裡是哪張卡的卡號；認不得是 undefined
  BY_NAME ||= Object.fromEntries(Object.entries(CARDS).filter(([, card]) => card.type === "support").map(([number, card]) => [card.name, number]));
  const found = /^「(.*?)(?:（([\w-]+)）)?」$/.exec(s), number = found && (found[2] || BY_NAME[found[1]]);
  return number && CARDS[number] ? number : undefined;
}
function cardText(t) {
  return String(t).split(/(「[^」]*」)/).map((s) => { const number = cardIn(s); return number ? `<span class="ac" title="${escapeHtml(s)}">${miniCard(number)}</span>` : escapeHtml(s); }).join("");
}
// AI選擇的一步（advice.Outcomes._steps 寫的句子）→ 和紀錄一樣的圖示＋卡圖。認不得的句子只把卡名換成圖
const LINE_FORMS = [[/^(?:(.*?)的)?(「[^」]*」) Bloom 成(「[^」]*」)$/, "Bloom", 3], [/^(Bloom) 成(「[^」]*」)$/, "Bloom", 1], [/^()把(「[^」]*」)付給(?:(.*?)的)?(「[^」]*」)$/, "使用", 4], [/^讓(?:(.*?)的)?(「[^」]*」)聯動$/, "聯動", 2],
  [/^交棒給(?:(.*?)的)?(「[^」]*」)$/, "交棒", 2], [/^()讓(「[^」]*」)上場$/, "上場", 2], [/^()用(「[^」]*」)$/, "使用", 2], [/^(?:(.*?)的)?(「[^」]*」)攻擊(?:(.*?)的)?(「[^」]*」)$/, "攻擊", 4], [/^用(?:(.*?)的)?(「[^」]*」)的藝能攻擊$/, "攻擊", 2]];
function lineHtml(t) {
  if (t === "用推し技能" || t === "用 SP 推し技能") return actionHtml({ do: t.slice(1).trim(), from: [], to: null, note: "" }, 0, t);
  for (const [re, verb, shape] of LINE_FORMS) {
    const found = re.exec(t);
    if (!found) continue;
    const card = (s, at) => ({ n: cardIn(s), p: 0, at: at ? at.replace(/第 (\d+) 位/, " $1") : "" });
    const from = card(found[2], shape === 1 ? "" : found[1]), to = shape === 3 ? card(found[3]) : shape === 4 ? card(found[4], found[3]) : null;
    if (from.n && (!to || to.n)) return actionHtml({ do: verb, from: [from], to, note: "" }, 0, t);
  }
  return cardText(t);
}
document.addEventListener("mouseover", (event) => { const el = event.target.closest && event.target.closest(".ac [data-card]"); if (el) inspect(el.dataset.card); });

// 選推薦的和玩家選擇，打到你下個回合結束差在哪：只列差距超過誤差、也夠大的，最多三項
const DIFF = [["took", "拿到對手的生命"], ["lost", "失去的生命"], ["hand", "手牌"], ["stage", "舞台上的成員"], ["cheer", "舞台上的吶喊"]];
// 選了 first 之後，模擬裡最常見的接下來的打法：steps 是 [[動作, 這樣做的比例], ...]（advice.Outcomes.line）
// first 已經是 HTML（actionHtml）
function stepsHtml(title, first, steps) {
  if (!steps) return "";
  const items = [`<li>${first}</li>`, ...steps.map(([x, r]) => `<li>${lineHtml(x)}${r < 0.95 ? `<span class="dim">（約 ${Math.round(100 * r)}% 的情況）</span>` : ""}</li>`)];
  return `<div class="line"><b>${title}</b><ol>${items.join("")}</ol></div>`;
}
// 分成幾塊：mean 平均的差別、events 會發生的比例、none 兩塊都沒有時的說明。ai、me 是表頭怎麼稱呼兩邊
function diffParts(diff, ai, me) {
  const big = DIFF.filter(([k]) => diff[k][2] && Math.abs(diff[k][0] - diff[k][1]) >= 0.2).slice(0, 3);
  const ev = diff.events || [], pct = (v) => `${Math.round(100 * v)}%`;  // events：發生的比例差很多的事（coach._events）
  const table = (head, rows) => (rows.length ? `<table class="cmp"><tr><th>${head}</th><th>${ai}</th><th>${me}</th></tr>${rows.map(([t, a, b]) => `<tr><td>${t}</td><td>${a}</td><td>${b}</td></tr>`).join("")}</table>` : "");
  return { none: `<div class="use">到你下個回合結束，這幾項的差別都沒有超過誤差。</div>`,
    mean: table("到你下個回合結束（平均）", big.map(([k, t]) => [t, diff[k][0].toFixed(1), diff[k][1].toFixed(1)])),
    events: table("會發生的比例（位置是現在的）", ev.map(([t, a, b]) => [cardText(t), pct(a), pct(b)])) };
}
function diffText(diff) {
  const x = diffParts(diff, "AI選擇", "玩家選擇");
  return x.mean + x.events || x.none;
}

// 手機沒有滑鼠可以「指著」：長按桌上的卡，從下面跳出說明；點別的地方收起來（theme.css 的 sheet）
const HOLD = { timer: 0, x: 0, y: 0, eat: false };
const stopHold = () => clearTimeout(HOLD.timer);
document.addEventListener("pointerdown", (event) => {
  HOLD.eat = false;
  if (document.body.classList.contains("sheet")) {  // 開著的時候：點外面只收起來，不會順便出牌
    if (event.target.closest("#inspect, .zoombar")) return;
    document.body.classList.remove("sheet");
    HOLD.eat = true;
    event.stopPropagation();
    event.preventDefault();
    return;
  }
  const el = event.pointerType !== "mouse" && event.isPrimary && event.target.closest && event.target.closest("#board [data-card]");
  if (!el) return;
  Object.assign(HOLD, { x: event.clientX, y: event.clientY });
  stopHold();
  HOLD.timer = setTimeout(() => {
    if (typeof dropGhost === "function") dropGhost();  // 放開時不算點選
    HOLD.eat = true;
    inspect(el.dataset.card, el.dataset.uid !== undefined ? Number(el.dataset.uid) : undefined);
    document.body.classList.add("sheet");
    if (typeof openZoom === "function" && PHONE.matches) openZoom(el);  // 對打網頁：占滿畫面，可以左右翻（phone.js）
  }, 420);
}, true);
document.addEventListener("pointermove", (event) => { if (Math.hypot(event.clientX - HOLD.x, event.clientY - HOLD.y) > 8) stopHold(); }, true);
for (const k of ["pointerup", "pointercancel"]) document.addEventListener(k, stopHold, true);
document.addEventListener("click", (event) => { if (HOLD.eat) { HOLD.eat = false; event.stopPropagation(); event.preventDefault(); } }, true);
document.addEventListener("contextmenu", (event) => { if (event.pointerType === "touch" && event.target.closest("#board")) event.preventDefault(); });
