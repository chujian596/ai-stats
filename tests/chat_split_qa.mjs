/*
 * 群消息批量粘贴：按昵称切块归位 纯逻辑自测（纯 node，无 DOM 依赖）
 * 校验：
 *  - 时间戳行切块；时间行上一非订单行=昵称；内容跨行归块
 *  - 块内空行不打断 body、不误判昵称
 *  - 同一昵称多条消息按人聚合
 *  - 边界：开头直接时间行（匿名）、昵称冒号、内容行误判时间
 * 与 app-pro.html / app.html 内切块函数保持同一口径；落地后此处规则须与页面一致。
 * 用法：node tests/chat_split_qa.mjs
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
const __dirname = path.dirname(fileURLToPath(import.meta.url));

// 时间戳行：2026年12月23日 18:48 / 2026-12-23 18:48
const TIME_RE = /^\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日\s*\d{1,2}:\d{2}/;
// 订单特征：数字 / 生肖 / 玩法关键词。含任一即视为订单内容行，否则视为昵称候选。
const ORDER_RE = /[0-9]|[马蛇龙兔虎牛鼠猪狗鸡猴羊]|各|平|特|尾|头|波|连|中|号|数|码|注|复式|二连|三连|四连|五连/;

function splitChatBlocks(text) {
  const lines = String(text || '').split(/\r\n|\n/).map(s => s.trim());
  const blocks = [];
  let cur = null;
  let pendingName = '';
  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i];
    if (!ln) continue;
    if (TIME_RE.test(ln)) {
      if (cur) blocks.push(cur);
      cur = { name: pendingName || '', time: ln, body: [] };
      pendingName = '';
      continue;
    }
    if (cur === null) {
      pendingName = ln; // 还没遇到第一条时间戳：先记昵称候选
    } else if (ORDER_RE.test(ln)) {
      cur.body.push(ln);
    } else {
      pendingName = ln; // 空行之后、时间行之前的非订单行 = 下一条消息昵称
    }
  }
  if (cur) blocks.push(cur);
  // 双层转发：外层「昵称+时间」是空壳（body 无订单），内层才是真消息；空壳块剔除
  return blocks.filter(b => b.body.length > 0);
}

// 按昵称聚合：同姓名块的内容合并，保留出现顺序
function groupBlocks(blocks) {
  const order = [];
  const map = {};
  blocks.forEach(b => {
    const key = b.name || '未分组';
    if (!map[key]) { map[key] = { name: b.name, blocks: [], body: [] }; order.push(key); }
    map[key].blocks.push(b);
    b.body.forEach(line => map[key].body.push(line));
  });
  return order.map(k => map[k]);
}

// 组合：从 arr 中取 k 个的全部不重复组合
function combinations(arr, k) {
  const res = [];
  (function walk(start, picked) {
    if (picked.length === k) { res.push(picked.slice()); return; }
    for (let i = start; i < arr.length; i++) { picked.push(arr[i]); walk(i + 1, picked); picked.pop(); }
  })(0, []);
  return res;
}

const ZH = { 一:1, 二:2, 两:2, 三:3, 四:4, 五:5, 六:6, 七:7, 八:8, 九:9, 十:10 };
function zhNum(s) { if (/^\d+$/.test(s)) return parseInt(s, 10); return ZH[s] || null; }

// 中文金额词组 → 阿拉伯：支持 五 / 十 / 二十 / 十五 / 二十五 / 一百 / 两百 等；纯数字原样返回
function zhAmount(s) {
  const t = String(s || '').trim();
  if (/^\d+(?:\.\d+)?$/.test(t)) return parseFloat(t);
  if (t === '十') return 10;
  let m = t.match(/^([一二两三四五六七八九])?十([一二三四五六七八九])?$/);
  if (m) {
    const tens = m[1] ? ZH[m[1]] : 1;
    const ones = m[2] ? ZH[m[2]] : 0;
    return tens * 10 + ones;
  }
  m = t.match(/^(一百|两百|三百|四百|五百|六百|七百|八百|九百)$/);
  if (m) return { 一百:100, 两百:200, 三百:300, 四百:400, 五百:500, 六百:600, 七百:700, 八百:800, 九百:900 }[m[1]];
  return ZH[t] ?? null;
}

// 剥行尾孤立口语/盘口标记：新(新澳门)、这样、个、米、澳；只剥尾缀，不动号中/词中字
function stripTrailingJunk(line) {
  return String(line || '')
    .replace(/[、，,．.]?\s*(这样|那样|新|澳|米|个)\s*$/g, '')
    .trim();
}

// F-330 杂字剥除：平特肖后冗余「一」（平特肖狗一200→平特肖狗200）；生肖/号码与「各」间冗余「号」（虎号各5/02.23号各15）；不动「各号/每号」
function stripRedundantZhuoYi(line) {
  return String(line || '')
    .replace(/(平特肖?)([马蛇龙兔虎牛鼠猪狗鸡猴羊])一(\d)/g, '$1$2$3')
    .replace(/([马蛇龙兔虎牛鼠猪狗鸡猴羊])号各/g, '$1各')
    .replace(/(\d{2})号各/g, '$1各');
}

// 生肖异体别名归一：㺅（猴异体）→ 猴；其余异体暂无样本，不臆造
function normalizeZodAlias(line) {
  return String(line || '').replace(/㺅/g, '猴');
}

// 行末斜杠金额归一：号串/价（03 15 27/30、…45./5）→ 各价；样本斜杠不作号串内分隔，仅出现在行末金额前
function normalizeSlashAmount(line) {
  return String(line || '').replace(/\/\s*([0-9]+(?:\.\d+)?)\s*$/, '各$1');
}

// 叠量词去重：各数各数→各数、各号各号→各号、各各→各、量词尾字重复只留一个；不动号码
function normalizeDupQuant(line) {
  return String(line || '')
    .replace(/各数各数/g, '各数')
    .replace(/各号各号/g, '各号')
    .replace(/各各/g, '各')
    .replace(/([数号个肖位码])\1+/g, '$1');
}

// 号码粘连中文金额：16二十 / 29九十 → 16各二十 / 29各九十（金额再由 zhAmount 转阿拉伯）
function splitStuckAmount(line) {
  const AMT = '二十|三十|四十|五十|六十|七十|八十|九十|十|[一二三四五六七八九]';
  return String(line || '').replace(new RegExp('(\\d{2})\\s*(' + AMT + ')(?=[，,。、\\s]|米|斤|个|新|澳|$)', 'g'), '$1各$2');
}

// 「X有」→ 连肖归一：二有/三有/四有/五有 = 二连/三连/四连/五连肖（生肖串在后，金额尾段保留）
function normalizeYouLianxiao(line) {
  const m = String(line || '').match(/^([二三四五])有\s*([马蛇龙兔虎牛鼠猪狗鸡猴羊]+)(.*)$/);
  if (m) {
    const map = { 二:'二连肖', 三:'三连肖', 四:'四连肖', 五:'五连肖' };
    return map[m[1]] + m[2] + m[3];
  }
  return line;
}

// 包尾拆分：包1.2.3尾 → [尾1, 尾2, 尾3]；非包尾写法返回 null
function splitBaoTail(line) {
  const m = String(line || '').match(/^包\s*([0-9](?:\s*[.、,，]\s*[0-9])+)\s*尾/);
  if (!m) return null;
  return m[1].split(/[.、,，]/).map(x => '尾' + x.trim());
}

// 解析复式写法标签，返回 {total, pick}；total 缺省=生肖个数。兼容：六复五 / 二复 / 三复式 / 四肖复式 / 复二 / 五肖复式
function parseFushiTag(line) {
  let m = String(line || '').match(/([二三四五六七八九十\d])\s*肖?\s*复\s*[式]?\s*([二三四五六七八九十\d])/);
  if (m) return { total: zhNum(m[1]), pick: zhNum(m[2]) };
  m = String(line || '').match(/复\s*([二三四五六七八九十\d])/);
  if (m) return { total: null, pick: zhNum(m[1]) };
  m = String(line || '').match(/([二三四五六七八九十\d])\s*肖?\s*复/);
  if (m) return { total: null, pick: zhNum(m[1]) };
  return null;
}

// 生肖复式：N 肖选 k 个一组，展开成 C(N,k) 注对应连肖；每注本金 unit
function expandFushi(zs, k, unit) {
  const comb = combinations(zs, k);
  return comb.map(c => ({ code: '连肖' + c.join(''), unit: unit, qty: 1 }));
}

// 端到端：整行「生肖串 N复k 各价」展开成多行 k 连肖注；非生肖复式返回 null
// 例：鼠牛虎鸡狗猪六复五各10 → 6 个五连肖，每注各10（C(6,5)=6 注）
function expandZodiacFushi(line) {
  const s = String(line || '').trim();
  const Z = '马蛇龙兔虎牛鼠猪狗鸡猴羊';
  const zm = s.match(new RegExp('^([' + Z + ']{2,})'));
  if (!zm) return null;
  const zs = zm[1];
  const tag = parseFushiTag(s);
  if (!tag || !tag.pick) return null;
  const amtM = s.match(/(?:各|每|个|组)?\s*([0-9]+(?:\.[0-9]+)?)\s*$/);
  if (!amtM) return null;
  const amt = amtM[1], pick = tag.pick;
  if (pick < 2 || pick > 5 || pick > zs.length) return null;
  const comb = combinations(zs.split(''), pick);
  return comb.map(c => '连肖' + c.join('') + '各' + amt).join('\n');
}

// ---------- F-330 三：波色多色并列拆分 ----------
// 从行内提取并列波色字（红/蓝/绿），去重保序；单波色返回 1 个
function splitWaveColors(line) {
  const m = String(line || '').match(/[红蓝绿]波?/g) || [];
  return [...new Set(m.map(x => x[0]))];
}
// 波色复合 canonical：色 + 单双 + 大小（蓝+单 → 蓝波单）
function waveCanonical(color, sd, dx) {
  let c = color + '波';
  if (sd) c += sd;
  if (dx) c += dx;
  return c;
}

// ---------- F-330 三：组合/聚合注后接裸号注分句 ----------
// 组合玩法词
const COMBO_WORD = /二中二|三中二|三中三/;
// 裸号串注：两位号码串（点/横/顿/空格分隔）后直接跟「各+金额」，无组合词/生肖/波色词
function isBareNumBet(seg) {
  if (COMBO_WORD.test(seg)) return false;
  if (/[马蛇龙兔虎牛鼠猪狗鸡猴羊红蓝绿波单双大小合数头尾连肖]/.test(seg)) return false;
  return /^\d{2}(?:[.\-、\s]\d{2})*\s*各\s*[0-9零一二三四五六七八九十百]+/.test(seg.trim());
}

// ---------- F-330 三：特肖多肖默认档 ----------
// perNum=每号各X / perZod=每肖各X / unrecog=存未识别区；非法值回退默认 perNum
function resolveTzodMode(choice) {
  return ['perNum', 'perZod', 'unrecog'].includes(choice) ? choice : 'perNum';
}

// ---------- F-330 三：裸特肖「数=各数」倒装归一 ----------
// 兼容「虎狗数各5 / 龙数5 / 鸡各数15」：行首生肖 + 量词(各/数/号 任意顺序 0-2 个) + 金额；
// 量词含「数/号」按各号口径归一为「各数」；平特/连肖/裸号串行原样返回。
function normalizeBareTeZod(line) {
  const m = String(line || '').match(/^([马蛇龙兔虎牛鼠猪狗鸡猴羊]+)\s*([各数号]{1,2})\s*([0-9]+(?:\.[0-9]+)?)(.*)$/);
  if (!m) return line;
  const zods = m[1], q = m[2], amt = m[3], tail = m[4] || '';
  const qNorm = /[数号]/.test(q) ? '各数' : '各';
  return '特' + zods + qNorm + amt + tail;
}

// ---------- F-330：行内多段特肖/裸肖「生肖各X」分句 ----------
// 一行内出现两段及以上「生肖串+量词+金额」时，段间拆成独立行；
// 仅认生肖段，号串/波色/组合/平特/连肖不参与，避免拆残号码串。
function splitMultiZodSegments(line) {
  const L = String(line || '').trim();
  if (!L) return L;
  const zod = '马蛇龙兔虎牛鼠猪狗鸡猴羊';
  const segRe = new RegExp('特?[' + zod + ']+\\s*(?:各|数|号|个|肖|位)?\\s*[0-9]+(?:\\.[0-9]+)?', 'g');
  const matches = [];
  let m;
  while ((m = segRe.exec(L)) !== null) matches.push({ s: m.index, e: m.index + m[0].length });
  if (matches.length < 2) return L;
  let out = L.slice(0, matches[1].s).trim();
  for (let i = 1; i < matches.length; i++) {
    out += '\n' + L.slice(matches[i].s, matches[i].e).trim();
  }
  const tail = L.slice(matches[matches.length - 1].e).trim();
  if (tail) out += tail;
  return out;
}

// ---------- 断言 ----------
let pass = 0, fail = 0;
function assert(cond, msg) {
  if (cond) { pass++; console.log('  ✓', msg); }
  else { fail++; console.log('  ✗ FAIL', msg); }
}

// 多人交错模拟样例（同一人多条、跨行内容）
const multi = [
  '悟道',
  '2026年12月23日 18:48',
  '鸡平500',
  '',
  '阿强',
  '2026年12月23日 18:50',
  '3头各5',
  '',
  '悟道',
  '2026年12月23日 18:52',
  '37.150',
  '',
  '阿强',
  '2026年12月23日 19:18',
  '05-34-20',
  '12-26-18三中三各10',
  '',
  '大美',
  '2026年12月23日 19:21',
  '平特牛400',
].join('\n');

console.log('多人交错样例');
const b1 = splitChatBlocks(multi);
assert(b1.length === 5, '切成 5 块，实际 ' + b1.length);
assert(b1[0].name === '悟道', '第1块昵称=悟道');
assert(b1[1].name === '阿强', '第2块昵称=阿强');
assert(b1[2].name === '悟道', '第3块昵称=悟道');
assert(b1[3].name === '阿强', '第4块昵称=阿强');
assert(b1[4].name === '大美', '第5块昵称=大美');
assert(b1[0].body.join('|') === '鸡平500', '第1块内容=鸡平500');
assert(b1[3].body.length === 2, '阿强第二块内容跨 2 行，实际 ' + b1[3].body.length);
assert(b1[3].body.join('|') === '05-34-20|12-26-18三中三各10', '阿强第二块两行内容齐全');

const g1 = groupBlocks(b1);
assert(g1.length === 3, '聚合成 3 人，实际 ' + g1.length);
assert(g1[0].name === '悟道' && g1[0].blocks.length === 2, '悟道 2 条消息合并');
assert(g1[1].name === '阿强' && g1[1].blocks.length === 2, '阿强 2 条消息合并');
assert(g1[2].name === '大美' && g1[2].blocks.length === 1, '大美 1 条消息');

// 块内空行分隔多条订单：空行不打断 body、不误判昵称
console.log('块内空行分隔多条订单');
const inner = [
  '悟道',
  '2026年12月23日 19:33',
  '07，19，10，22，04，40各2三中三复式',
  '',
  '平鸡100',
  '',
  '08，32，44各10',
  '20各30',
  '',
  '悟道',
  '2026年12月23日 19:50',
  '11-06-31-01-03',
].join('\n');
const bInner = splitChatBlocks(inner);
assert(bInner.length === 2, '切成 2 块');
assert(bInner[0].body.join('|') === '07，19，10，22，04，40各2三中三复式|平鸡100|08，32，44各10|20各30',
  '首块 4 条订单跨空行全部进 body，实际: ' + bInner[0].body.join('|'));

// 边界：开头直接时间行 → 匿名归未分组
console.log('边界：开头直接时间行');
const lead = [
  '2026年12月23日 18:48',
  '鸡平500',
  '',
  '老李',
  '2026年12月23日 18:50',
  '20各30',
].join('\n');
const b2 = splitChatBlocks(lead);
assert(b2.length === 2, '切成 2 块');
assert(b2[0].name === '', '首块无昵称（归未分组）');
assert(b2[1].name === '老李', '次块昵称=老李');

// 边界：昵称带冒号、内容行含数字但不像时间
console.log('边界：昵称冒号 / 内容行数字');
const colon = [
  '阿强：',
  '2026年12月23日 20:34',
  '37-10',
  '',
  '悟道',
  '2026年12月23日 20:31',
  '虎狗数各5',
].join('\n');
const b3 = splitChatBlocks(colon);
assert(b3[0].name === '阿强：', '冒号昵称原样保留（落地时可去尾冒号）');
assert(b3[1].body.join('|') === '虎狗数各5', '次块内容正确');

// 真实样例（仓库内固化）：全量块数 / 昵称 / 每块 body 不丢行
console.log('真实样例附件');
const sampleDir = path.join(__dirname, 'samples');
let att = '';
try {
  att = path.join(sampleDir, 'chat-wudao-single.txt');
  if (!fs.existsSync(att)) att = '';
} catch (e) { att = ''; }
if (att) {
  const real = fs.readFileSync(att, 'utf8');
  const b4 = splitChatBlocks(real);
  assert(b4.every(x => x.name === '悟道'), '真实样例所有块昵称=悟道');
  const totalBody = b4.reduce((n, x) => n + x.body.length, 0);
  console.log('  信息: 真实样例 ' + b4.length + ' 块，body 合计 ' + totalBody + ' 行');
  assert(b4.length >= 20, '时间块数量 ≥20，实际 ' + b4.length);
  // 样例里应被识别为内容的关键行不得丢
  const allBody = b4.flatMap(x => x.body);
  ['鸡平500', '3头各5', '37.150', '平特牛400', '虎狗数各5', '平特牛1000', '平牛200'].forEach(k => {
    assert(allBody.indexOf(k) >= 0, '内容行保留: ' + k);
  });
} else {
  console.log('  （悟道样例不在本机，跳过真实样例全量断言）');
}

// 双层转发样例：外层 Aa+时间是空壳，内层 日日顺心+内层时间 才是真消息
console.log('双层转发样例');
const dlFile = path.join(sampleDir, 'chat-riri-double.txt');
if (fs.existsSync(dlFile)) {
  const dl = fs.readFileSync(dlFile, 'utf8');
  const b5 = splitChatBlocks(dl);
  assert(b5.length === 28, '剔除空壳后 28 块，实际 ' + b5.length);
  assert(b5.every(x => x.name === '日日顺心'), '剩余块昵称全为内层「日日顺心」');
  assert(b5.every(x => x.name !== 'Aa'), '外层 Aa 不残留');
  assert(b5.every(x => /20:/.test(x.time)), '保留内层时间（20:xx）');
  const totalBody = b5.reduce((n, x) => n + x.body.length, 0);
  console.log('  信息: 双层样例 ' + b5.length + ' 块，body 合计 ' + totalBody + ' 行');
} else {
  console.log('  （双层样例不在本机，跳过）');
}

// 生肖复式通用：N 肖选 k 展开；六肖复五 = 选 5
console.log('生肖复式拆注');
const lx5 = expandFushi(['鼠', '牛', '虎', '鸡', '狗', '猪'], 5, 10);
assert(lx5.length === 6, '六肖选五拆 6 注，实际 ' + lx5.length);
assert(lx5.every(x => x.code.length === 2 + 5), '每注 5 肖（连肖+5字）');
assert(lx5.reduce((s, x) => s + x.unit, 0) === 60, '本金合计 6×10=60，实际 ' + lx5.reduce((s, x) => s + x.unit, 0));
assert(new Set(lx5.map(x => x.code)).size === 6, '6 注生肖组合互不重复');

// 二/三/四复式组合数核对
assert(expandFushi(['鼠', '牛', '虎', '兔'], 2, 10).length === 6, '四肖选二 C(4,2)=6 注');
assert(expandFushi(['鼠', '牛', '虎', '兔', '龙'], 3, 10).length === 10, '五肖选三 C(5,3)=10 注');
assert(expandFushi(['鼠', '牛', '虎', '兔', '龙', '马'], 4, 10).length === 15, '六肖选四 C(6,4)=15 注');

// 复式写法归一：各种字样都归到对应 pick
console.log('复式写法归一');
assert(parseFushiTag('鼠牛虎兔二复各10').pick === 2, '二复 → 选2');
assert(parseFushiTag('鼠牛虎兔龙三复式各10').pick === 3, '三复式 → 选3');
assert(parseFushiTag('鼠牛虎兔四肖复式各10').pick === 4, '四肖复式 → 选4');
assert(parseFushiTag('复二').pick === 2, '复二 → 选2');
assert(parseFushiTag('五肖复式各10').pick === 5, '五肖复式 → 选5');
const l6 = parseFushiTag('鼠牛虎鸡狗猪六复五各10');
assert(l6.total === 6 && l6.pick === 5, '六复五 → 总数6 选5');
const lx6 = expandZodiacFushi('鼠牛虎鸡狗猪六复五各10');
const lx6Lines = lx6.split('\n');
assert(lx6Lines.length === 6, '六复五展开 6 行五连肖，实际 ' + lx6Lines.length);
assert(lx6Lines.every(x => /^连肖[鼠牛虎鸡狗猪]{5}各10$/.test(x)), '每行 五连肖+各10');
assert(expandZodiacFushi('鼠牛虎兔三连肖20') === null, '连肖非复式，返回 null');
assert(expandZodiacFushi('鼠牛虎兔二复各10') !== null, '二复可识别');

// 中文金额词组归一
console.log('中文金额金额归一');
assert(zhAmount('五') === 5, '五 → 5');
assert(zhAmount('二十') === 20, '二十 → 20');
assert(zhAmount('十') === 10, '十 → 10');
assert(zhAmount('十五') === 15, '十五 → 15');
assert(zhAmount('二十五') === 25, '二十五 → 25');
assert(zhAmount('一百') === 100, '一百 → 100');
assert(zhAmount('30') === 30, '纯数字 30 原样');

// 剥行尾口语/盘口标记
console.log('剥尾缀');
assert(stripTrailingJunk('02.14.26各10，新') === '02.14.26各10', '尾「新」剥除');
assert(stripTrailingJunk('01-05-12-20-21-42各20这样') === '01-05-12-20-21-42各20', '尾「这样」剥除');
assert(stripTrailingJunk('09.02.34各10个') === '09.02.34各10', '尾「个」剥除');
assert(stripTrailingJunk('47各40米') === '47各40', '尾「米」剥除');

// 杂字「一/号」剥除
console.log('杂字剥除');
assert(normalizeZodAlias('㺅，蛇，虎号各5') === '猴，蛇，虎号各5', '㺅 → 猴 异体归一');
assert(normalizeSlashAmount('07 18 34/80') === '07 18 34各80', '号串/价 → 各价');
assert(normalizeSlashAmount('03.39各数30') === '03.39各数30', '已带量词不动');
assert(normalizeDupQuant('03.39各数各数30') === '03.39各数30', '各数各数 → 各数');
assert(normalizeDupQuant('02.23各号各号15') === '02.23各号15', '各号各号 → 各号');
assert(normalizeDupQuant('09.27各10') === '09.27各10', '正常单量词不动');
assert(stripRedundantZhuoYi('平特肖狗一200') === '平特肖狗200', '平特肖后「一」剥除');
assert(stripRedundantZhuoYi('虎号各5') === '虎各5', '生肖后冗余「号」剥除');
assert(stripRedundantZhuoYi('02.23号各15') === '02.23各15', '号码后冗余「号」剥除');
assert(stripRedundantZhuoYi('蛇鸡各号65') === '蛇鸡各号65', '「各号」保留不动');

// 号码粘连中文金额分隔
console.log('粘连金额分隔');
assert(splitStuckAmount('16二十米') === '16各二十米', '16二十 → 16各二十');
assert(splitStuckAmount('29九十') === '29各九十', '29九十 → 29各九十');
assert(splitStuckAmount('09.02.34各10') === '09.02.34各10', '已带「各」不动');

// 「X有」→ 连肖归一
console.log('X有连肖归一');
assert(normalizeYouLianxiao('二有 鸡猴350') === '二连肖鸡猴350', '二有鸡猴 → 二连肖鸡猴');
assert(normalizeYouLianxiao('三有 鸡猴兔350') === '三连肖鸡猴兔350', '三有鸡猴兔 → 三连肖');
assert(normalizeYouLianxiao('四有 鸡猴兔龙330') === '四连肖鸡猴兔龙330', '四有鸡猴兔龙 → 四连肖');

// 包尾拆分
console.log('包尾拆分');
assert(JSON.stringify(splitBaoTail('包1.2.3尾各数100')) === JSON.stringify(['尾1','尾2','尾3']), '包1.2.3尾 → 尾1/2/3');
assert(splitBaoTail('红波各数20') === null, '非包尾写法返回 null');

// 波色多色并列拆分
console.log('波色多色并列拆分');
assert(JSON.stringify(splitWaveColors('蓝绿波 单数 各5')) === JSON.stringify(['蓝','绿']), '蓝绿波 → 蓝、绿两色');
assert(JSON.stringify(splitWaveColors('红波10')) === JSON.stringify(['红']), '单色红波 → 红');
assert(waveCanonical('蓝','单',null) === '蓝波单', '蓝+单 → 蓝波单');
assert(waveCanonical('绿','单',null) === '绿波单', '绿+单 → 绿波单');

// 组合/聚合注后接裸号注分句（判定；多行编排交页面分句正则）
console.log('组合后裸号注分句判定');
assert(isBareNumBet('15.36.19.12各15') === true, '裸号串各15 判为裸号注');
assert(isBareNumBet('19.46二中二30') === false, '组合注不是裸号注');
assert(isBareNumBet('05,17,29各10') === false, '纯号串带逗号内部不断为裸号注');

// 特肖多肖默认档
console.log('特肖多肖默认档');
assert(resolveTzodMode('perNum') === 'perNum', 'perNum 原样');
assert(resolveTzodMode('perZod') === 'perZod', 'perZod 原样');
assert(resolveTzodMode('unrecog') === 'unrecog', 'unrecog 原样');
assert(resolveTzodMode(null) === 'perNum', '空值回退默认 perNum');
assert(resolveTzodMode('xxx') === 'perNum', '非法值回退默认 perNum');

console.log('\n裸特肖「数=各数」倒装归一');
assert(normalizeBareTeZod('虎狗数各5') === '特虎狗各数5', '虎狗数各5 → 特虎狗各数5');
assert(normalizeBareTeZod('龙数5米') === '特龙各数5米', '龙数5米 → 特龙各数5米');
assert(normalizeBareTeZod('鸡各数15米') === '特鸡各数15米', '鸡各数15米 → 特鸡各数15米');
assert(normalizeBareTeZod('平特牛400') === '平特牛400', '平特前缀原样');
assert(normalizeBareTeZod('马蛇300') === '马蛇300', '无量词裸肖原样（交回歧义链路）');
assert(normalizeBareTeZod('13.23.43.17.37.33各数5米') === '13.23.43.17.37.33各数5米', '裸号串原样');

console.log('\n行内多段生肖分句');
assert(splitMultiZodSegments('特牛鼠各5 猪各10') === '特牛鼠各5\n猪各10', '牛鼠各5 / 猪各10 拆两段');
assert(splitMultiZodSegments('特虎鸡猴各15 牛各5') === '特虎鸡猴各15\n牛各5', '虎鸡猴各15 / 牛各5 拆两段');
assert(splitMultiZodSegments('特鼠牛各5 猴鸡各10') === '特鼠牛各5\n猴鸡各10', '鼠牛各5 / 猴鸡各10 拆两段');
assert(splitMultiZodSegments('特虎猴猪各5 05 41 03 15 39各10') === '特虎猴猪各5 05 41 03 15 39各10', '后段号串承接不拆');
assert(splitMultiZodSegments('15.36.19.12各15') === '15.36.19.12各15', '裸号串不动');
assert(splitMultiZodSegments('平特兔100') === '平特兔100', '平特单段不动');

console.log('\n结果: ' + pass + ' 通过 / ' + fail + ' 失败');
process.exit(fail ? 1 : 0);
