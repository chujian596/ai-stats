/*
 * F-329 总单逻辑层自测（纯 node，无 DOM 依赖）
 * 校验：两级分类映射 / 屏蔽判定 / 三笔勾稽 / 盈亏正负 / 成员分组归属。
 * 与 app-pro.html / app.html 内 zdan* 函数保持同一口径；落地后此处规则须与页面一致。
 * 用法：node tests/zdan_logic_qa.mjs
 */
const Z = '马蛇龙兔虎牛鼠猪狗鸡猴羊';
const NUM2ZODIAC = {};
[['马',[1,13,25,37,49]],['蛇',[2,14,26,38]],['龙',[3,15,27,39]],['兔',[4,16,28,40]],
 ['虎',[5,17,29,41]],['牛',[6,18,30,42]],['鼠',[7,19,31,43]],['猪',[8,20,32,44]],
 ['狗',[9,21,33,45]],['鸡',[10,22,34,46]],['猴',[11,23,35,47]],['羊',[12,24,36,48]]]
 .forEach(([z, ns]) => ns.forEach(n => NUM2ZODIAC[n] = z));

// ---- 赔率桩（对齐 ODDS_DEFAULTS 默认值）----
const ODDS = { special: 47, pteSingle: 2, er2: 60, er3: 600, er23: 20, lx: { 2: 4, 3: 10, 4: 30, 5: 100 } };

function drawZodiacSet(draw) {
  const s = {};
  (draw.regularNums || []).concat([draw.specialNum]).forEach(n => {
    const z = NUM2ZODIAC[n]; if (z) s[z] = true;
  });
  return s;
}
function lxOdds(zs) { return ODDS.lx[zs.length] || ODDS.lx[2]; }

function codeWinMult(code, draw) {
  if (code.indexOf('连肖') === 0) {
    const zs = code.replace('连肖', '').replace(/[0-9]/g, '');
    if (!zs) return 0;
    const zsSet = drawZodiacSet(draw);
    return zs.split('').every(z => zsSet[z]) ? lxOdds(zs) : 0;
  }
  if (code.indexOf('平特') === 0) {
    const pz = code.replace('平特', '');
    return drawZodiacSet(draw)[pz] ? ODDS.pteSingle : 0;
  }
  if (code.indexOf('平尾') === 0) {
    const t = parseInt(code.replace('平尾', ''), 10);
    let hit = Number(draw.specialNum) % 10 === t;
    if (!hit) hit = (draw.regularNums || []).some(n => Number(n) % 10 === t);
    return hit ? 1.8 : 0;
  }
  if (code.indexOf('二中二:') === 0 || code.indexOf('三中三:') === 0 || code.indexOf('三中二:') === 0) {
    const all = new Set(draw.regularNums || []);
    const nums = code.split(':')[1].split(',').map(Number);
    const hit = nums.filter(n => all.has(Number(n))).length;
    const ok = code.indexOf('三中二:') === 0 ? hit >= 2 : hit >= nums.length;
    if (!ok) return 0;
    return code.indexOf('二中二:') === 0 ? ODDS.er2 : (code.indexOf('三中三:') === 0 ? ODDS.er3 : ODDS.er23);
  }
  if (/^\d{2}$/.test(code)) return Number(code) === Number(draw.specialNum) ? ODDS.special : 0;
  return 0;
}

function codeSales(o, code) {
  if (o.codeAmts && o.codeAmts[code] != null) return Number(o.codeAmts[code]) || 0;
  const times = (o.codes || []).filter(c => c === code).length;
  return (Number(o.price) || 0) * times;
}

// ---- 总单分类 / 屏蔽 / 聚合（契约实现，落地页面须同构）----
function zdanClassify(code) {
  if (/^\d{2}$/.test(code)) return { cat: '特号', sub: '特号' };
  if (code.indexOf('平特') === 0) return { cat: '平特', sub: '平特' };
  if (code.indexOf('平尾') === 0) return { cat: '平尾', sub: '平尾' };
  if (code.indexOf('连肖') === 0) {
    const zs = code.replace('连肖', '').replace(/[0-9]/g, '');
    const n = zs.length;
    const sub = n === 2 ? '二连' : n === 3 ? '三连' : n === 4 ? '四连' : n === 5 ? '五连' : '连肖';
    return { cat: '连肖', sub };
  }
  if (code.indexOf('二中二:') === 0) return { cat: '组合', sub: '二中二' };
  if (code.indexOf('三中二:') === 0) return { cat: '组合', sub: '三中二' };
  if (code.indexOf('三中三:') === 0) return { cat: '组合', sub: '三中三' };
  if (new RegExp('^[' + Z + ']$').test(code)) return { cat: '特肖', sub: '特肖' };
  return { cat: '其他', sub: code }; // 波色/单双/大小，不进屏蔽体系
}

function zdanIsBlocked(code, f) {
  const c = zdanClassify(code);
  if (c.cat === '其他') return false;
  if (c.cat === '特号' || c.cat === '特肖') return false;  // 不进屏蔽体系
  if (f.cat && f.cat[c.cat] === false) return true;
  if (c.sub !== c.cat && f.sub && f.sub[c.sub] === false) return true;
  return false;
}

function _bucket() { return { qty: 0, bet: 0, payout: 0, pnl: 0 }; }
function _apply(b, bet, payout) { b.qty++; b.bet += bet; b.payout += payout; b.pnl = b.bet - b.payout; }

function zdanAggregate(orders, f, draw) {
  const full = _bucket(), included = _bucket(), blocked = _bucket();
  const byCat = {}, byPartner = {};
  (orders || []).forEach(o => {
    const seen = {};
    let oPayout = 0;
    (o.codes || []).forEach(code => {
      if (seen[code]) return; seen[code] = true;
      const bet = codeSales(o, code);
      const payout = bet * codeWinMult(code, draw);
      oPayout += payout;
      const c = zdanClassify(code);
      const b = zdanIsBlocked(code, f) ? blocked : included;
      _apply(b, bet, payout);
      _apply(full, bet, payout);
      const ck = c.cat + (c.sub !== c.cat ? '/' + c.sub : '');
      if (!byCat[ck]) byCat[ck] = _bucket();
      _apply(byCat[ck], bet, payout);
    });
    const p = o.customer || '未分组';
    if (!byPartner[p]) byPartner[p] = _bucket();
    byPartner[p].qty++;
    byPartner[p].bet += Number(o.amount) || 0;
    byPartner[p].payout += oPayout;
    byPartner[p].pnl = byPartner[p].bet - byPartner[p].payout;
  });
  return { full, included, blocked, byCat, byPartner };
}

// ---- 用例 ----
const draw = { regularNums: [1, 2, 3, 4, 5, 6], specialNum: 7 };
// 阿明：07特号中 / 平特鼠中 / 连肖鼠牛二连中 / 二中二:1,2 中；每 code 本金 10
const o1 = {
  customer: '阿明', amount: 40, codes: ['07', '平特鼠', '连肖鼠牛', '二中二:1,2'],
  codeAmts: { '07': 10, '平特鼠': 10, '连肖鼠牛': 10, '二中二:1,2': 10 }
};
// 阿强：平尾8 不中（regular 1-6、特7，无 8 尾）
const o2 = { customer: '阿强', amount: 10, codes: ['平尾8'], codeAmts: { '平尾8': 10 } };
// 未分组：08 09 不中
const o3 = { customer: '', amount: 20, codes: ['08', '09'], codeAmts: { '08': 10, '09': 10 } };
const orders = [o1, o2, o3];

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('PASS', name); }
  else { fail++; console.log('FAIL', name, detail || ''); }
}
const near = (a, b) => Math.abs(a - b) < 1e-6;

// 1. 分类映射
check('分类-特号', zdanClassify('07').cat === '特号' && zdanClassify('07').sub === '特号');
check('分类-平特', zdanClassify('平特鼠').cat === '平特');
check('分类-平尾', zdanClassify('平尾3').cat === '平尾');
check('分类-连肖二连', (c => c.cat === '连肖' && c.sub === '二连')(zdanClassify('连肖鼠牛')));
check('分类-连肖三连', zdanClassify('连肖鼠牛虎').sub === '三连');
check('分类-组合二中二', (c => c.cat === '组合' && c.sub === '二中二')(zdanClassify('二中二:1,2')));
check('分类-组合三中三', zdanClassify('三中三:1,2,3').sub === '三中三');
check('分类-特肖', zdanClassify('鼠').cat === '特肖');
check('分类-波色归其他不屏蔽', zdanClassify('红波').cat === '其他');

// 2. 默认全计入，无 blocked
const fAllOn = { cat: {}, sub: {} };
const r0 = zdanAggregate(orders, fAllOn, draw);
check('默认 blocked 为 0', r0.blocked.qty === 0 && near(r0.blocked.bet, 0));
check('默认 full=included', r0.full.qty === r0.included.qty && near(r0.full.bet, r0.included.bet));

// 3. 屏蔽连肖整类 + 二中二子项
const f1 = { cat: { '连肖': false }, sub: { '二中二': false } };
const r1 = zdanAggregate(orders, f1, draw);
const blockedCodes = ['连肖鼠牛', '二中二:1,2'];
check('屏蔽-连肖整类', zdanIsBlocked('连肖鼠牛', f1) === true);
check('屏蔽-二中二子项', zdanIsBlocked('二中二:1,2', f1) === true);
check('屏蔽-特号不被连肖带屏蔽', zdanIsBlocked('07', f1) === false);
check('屏蔽-特号即使cat=false仍计入', zdanIsBlocked('07', { cat: { '特号': false }, sub: {} }) === false);
check('屏蔽-特肖即使cat=false仍计入', zdanIsBlocked('鼠', { cat: { '特肖': false }, sub: {} }) === false);
check('屏蔽-波色永不屏蔽', zdanIsBlocked('红波', f1) === false);
check('屏蔽-缺键默认计入', zdanIsBlocked('平特鼠', { cat: {}, sub: {} }) === false);

// 4. 三笔勾稽
['qty', 'bet', 'payout', 'pnl'].forEach(k => {
  check('勾稽-full=' + k, near(r1.full[k], r1.included[k] + r1.blocked[k]),
    `${r1.full[k]} vs ${r1.included[k]}+${r1.blocked[k]}`);
});

// 5. 金额核对（draw 命中）
// 07 中 10*47=470；平特鼠 10*2=20；平尾8 不中；08/09 不中
check('赔付-特号命中', near(r1.included.payout, 470 + 20), 'payout=' + r1.included.payout);
check('本金-全量', near(r1.full.bet, 70), 'bet=' + r1.full.bet);
// blocked：连肖 10*4=40，二中二 10*60=600 → payout 640，bet 20
check('屏蔽块赔付', near(r1.blocked.payout, 640), 'payout=' + r1.blocked.payout);

// 6. 盈亏正负（庄家口径：未中赚本金>0；高赔率命中赔出<0）
const winOrder = { customer: 'x', amount: 10, codes: ['07'], codeAmts: { '07': 10 } };
const loseOrder = { customer: 'y', amount: 10, codes: ['08'], codeAmts: { '08': 10 } };
const rWin = zdanAggregate([winOrder], fAllOn, draw);
const rLose = zdanAggregate([loseOrder], fAllOn, draw);
check('盈亏-命中为负(庄家赔出)', rWin.full.pnl < 0, 'pnl=' + rWin.full.pnl);
check('盈亏-未中为正(庄家留本金)', rLose.full.pnl > 0, 'pnl=' + rLose.full.pnl);

// 7. 成员分组归属
check('分组-阿明', r1.byPartner['阿明'] && near(r1.byPartner['阿明'].bet, 40));
check('分组-阿强', r1.byPartner['阿强'] && near(r1.byPartner['阿强'].bet, 10));
check('分组-空名归未分组', r1.byPartner['未分组'] && near(r1.byPartner['未分组'].bet, 20));

console.log('\n结果：' + pass + ' pass / ' + fail + ' fail');
process.exit(fail ? 1 : 0);
