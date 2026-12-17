/* 归属 / 金额 / 反例 三层质检（临时门禁用，保留入库）
   A 单行归属：parseLine 解析出的 codes 集合 + per 口径 + 金额，与标准表对拍；
   B 批量混搭：走真实 doSave，从落账 lines 逐注重解析 codes 归属与逐注金额；
   C 号码表：波色/单双/大小/合数 links 集合严格对拍，互不串色、互补并集 49；
   D 错字归一：复试→复式 回归。
   页面执行后写到 window.__attribQA。 */
(async()=>{
const WAIT=ms=>new Promise(r=>setTimeout(r,ms));
const results=[], fails=[];
function add(name, ok, detail){ const row={name,status:ok?'PASS':'FAIL',detail}; results.push(row); if(!ok) fails.push(row); }
function num(v){ return Number(v)||0; }
function eqSet(a,b){ const x=new Set(a), y=new Set(b); if(x.size!==y.size) return false; for(const k of x) if(!y.has(k)) return false; return true; }
function expAmt(codes, price, per){ return per ? num(price)*codes.length : num(price); }

function reset(){
  try{
    orders=[]; hkOrders=[]; shop='A';
    window.__lastSavedOrderId=null; window.__al=[]; window.__failedLines=[];
    document.querySelectorAll('.ai-ov').forEach(x=>x.remove());
  }catch(e){}
  const cn=document.getElementById('customerName'); if(cn) cn.value='质检甲';
  const sm=document.getElementById('saveMsg'); if(sm) sm.innerHTML='';
}
try{localStorage.clear(); localStorage.setItem('ai_preview_enabled','0');}catch(e){}
window.__previewConfirmed=true; window.__dupConfirmed=true;
window.__skipAmbig=true; window.__ambigAbort=false;
window.myAlert=m=>{window.__al=(window.__al||[]).concat(String(m));};
window.myConfirm=(m,f)=>{if(typeof f==='function')f();};
window.myChoice=(m,t,opts,cb)=>{if(cb&&opts&&opts.length)cb(0);};
window._texiaoChoice='perZod'; window._waveChoice=null; window._waveCanonical=null;
window.PARSE_DEFAULTS={waveAmount:'perNum',teZod:'perZod',pingZod:'perZod',bareNumAmount:'perNum'};

/* ---------- A. 单行归属 + 金额对拍 ---------- */
// [名称, 原文, 期望codes(集合), 期望per, 期望金额]
const A=[
  ['特号单注','09各5',['09'],true,5],
  ['特号展开49号','05 17 29各10',['05','17','29'],true,30],
  ['平特单肖','平特猴500',['平特猴'],false,500],
  ['平特后缀','鼠平200',['平特鼠'],false,200],
  ['连肖三肖','鼠马兔连肖50',['连肖鼠马兔'],false,50],
  ['连肖冒号金额','连肖虎猪鸡兔:100',['连肖虎猪鸡兔'],false,100],
  ['连肖斜杠金额','连肖鼠马兔/50',['连肖鼠马兔'],false,50],
  ['二中二组合','二中二 10,19 各10',['二中二:10,19'],true,10],
  ['三中三组合','三中三 10,22,19 各组5',['三中三:10,22,19'],true,5],
  ['复式前置单组','复式三中三 04-07-18 100',['三中三:04,07,18'],false,100,true],
  ['复试别字单组','复试三中三 04-07-18 100',['三中三:04,07,18'],false,100,true],
  ['产品复式连写单组','三中三复式04-07-18 100',['三中三:04,07,18'],false,100,true],
  ['生肖各数展开','马各数5',['01','13','25','37','49'],true,25],
  ['双肖各号','狗羊各号10',['09','21','33','45','12','24','36','48'],true,80],
  ['红波聚合','红波各10',['红波'],true,10],
  ['绿波聚合','绿波各数40',['绿波'],true,40],
  ['蓝波聚合','蓝波各数20',['蓝波'],true,20],
  ['单数聚合','单20',['单数'],false,20],
  ['双数聚合','双20',['双数'],false,20],
  ['大聚合','大15',['大'],false,15],
  ['小聚合','小15',['小'],false,15],
  ['平尾单尾','平尾1尾100',['平尾1'],true,100],
  ['平尾平特前缀','平特1尾100',['平尾1'],true,100],
  ['平尾斜杠','平尾1/100',['平尾1'],true,100],
  ['平尾多尾','平特尾1.2.3各100',['平尾1','平尾2','平尾3'],true,300],
];
for(const [name,text,expCodes,expPer,expAmtV,norm] of A){
  let r=null, err='';
  try{
    let src=text;
    if(norm && typeof normalizeComboLine==='function') src=normalizeComboLine(text);
    r=parseLine(src);
  }catch(e){ err=e.message||String(e); }
  if(!r){ add('A '+name+' 能解析',false,{err}); continue; }
  const codes=r.codes||[];
  add('A '+name+' 归属集合', eqSet(codes,expCodes), {got:codes,exp:expCodes});
  add('A '+name+' 每注口径', !!r.isPer===expPer, {per:!!r.isPer,exp:expPer});
  add('A '+name+' 金额='+expAmtV, Math.abs(expAmt(codes,r.price,r.isPer)-expAmtV)<0.02,
      {got:expAmt(codes,r.price,r.isPer),price:r.price,per:!!r.isPer});
}

/* ---------- B. 批量混搭：逐注归属 + 逐注金额 ---------- */
reset();
const mix='鸡各数10\n09 21 33 45各5\n三中三 10,22,19 各组5\n二中二 10,19 各组10\n平特猴500\n绿波各数40\n蓝波各数20\n鼠马兔连肖50';
document.getElementById('input').value=mix;
let threw='';
try{ doSave(); }catch(e){ threw=e.message||String(e); }
await WAIT(300);
const all=[...orders,...hkOrders];
add('B 混搭落单1张', all.length===1 && !threw, {n:all.length,threw});
const o=all[0]||{};
const lines=o.lines||[];
// 期望逐注：[codes 子集或精确集合, 期望金额]
const BExp=[
  [['10','22','34','46'],40],            // 鸡各数10 → 4 号 ×10
  [['09','21','33','45'],20],            // 4 号 ×5
  [['三中三:10,22,19'],5],
  [['二中二:10,19'],10],
  [['平特猴'],500],
  [['绿波'],640],
  [['蓝波'],320],
  [['连肖鼠马兔'],50],
];
add('B 混搭注数='+BExp.length, lines.length===BExp.length, {n:lines.length,exp:BExp.length});
BExp.forEach((exp,i)=>{
  const ln=lines[i];
  if(!ln){ add('B 第'+(i+1)+'注存在',false,{}); return; }
  let pr=null, perr='';
  try{ pr=parseLine(ln.r); }catch(e){ perr=e.message||String(e); }
  const codes=pr?(pr.codes||[]):[];
  add('B 第'+(i+1)+'注归属', pr && eqSet(codes,exp[0]), {got:codes,exp:exp[0],err:perr,raw:ln.r});
  add('B 第'+(i+1)+'注金额='+exp[1], Math.abs(num(ln.a)-exp[1])<0.02, {got:num(ln.a),exp:exp[1]});
});
const mixTotal=BExp.reduce((s,x)=>s+x[1],0);
add('B 混搭总额='+mixTotal, Math.abs(num(o.amount)-mixTotal)<0.02, {got:num(o.amount),exp:mixTotal});
/* ---------- C. 号码表严格对拍 + 互不串色 ---------- */
const P={};
(products||[]).forEach(p=>{ if(p.links&&p.links.length) P[p.code]=[...p.links].map(x=>String(x).padStart(2,'0')); });
const std={
  '红波':['01','02','07','08','12','13','18','19','23','24','29','30','34','35','40','45','46'],
  '绿波':['05','11','17','27','33','39','43','49','06','16','22','28','32','38','44','21'],
  '蓝波':['03','09','04','10','14','15','20','25','31','26','37','42','41','47','48','36'],
  '单数':['01','03','05','07','09','11','13','15','17','19','21','23','25','27','29','31','33','35','37','39','41','43','45','47','49'],
  '双数':['48','02','04','06','08','10','12','14','16','18','20','22','24','26','28','30','32','34','36','38','40','42','44','46'],
  '大':['25','26','27','28','29','30','31','32','33','34','35','36','37','38','39','40','41','42','43','44','45','46','47','48','49'],
  '小':['01','02','03','04','05','06','07','08','09','10','11','12','13','14','15','16','17','18','19','20','21','22','23','24'],
};
for(const k of Object.keys(std)){
  add('C 号码表 '+k+' 集合一致', !!P[k] && eqSet(P[k],std[k]), {got:P[k]?P[k].length:0,exp:std[k].length});
}
function inter(a,b){ return a.filter(x=>b.includes(x)); }
const wave=['红波','绿波','蓝波'];
let waveOverlap=false;
for(let i=0;i<wave.length;i++)for(let j=i+1;j<wave.length;j++){ if(inter(P[wave[i]]||[],P[wave[j]]||[]).length) waveOverlap=true; }
add('C 三波互不串色', !waveOverlap, {});
const waveUnion=new Set([...(P['红波']||[]),...(P['绿波']||[]),...(P['蓝波']||[])]);
add('C 三波并集=49号', waveUnion.size===49, {n:waveUnion.size});
add('C 单双互补', eqSet([...(P['单数']||[])],[...std['单数']]) && eqSet([...(P['双数']||[])],[...std['双数']]), {});
add('C 大小互补', eqSet([...(P['大']||[])],[...std['大']]) && eqSet([...(P['小']||[])],[...std['小']]), {});

/* ---------- D. 语序 / 错字归一回归 ---------- */
const knownGaps=[];
// 基准：号码在前 + 复式三中三 + 各X 必须能落账（与 order_amount 同款写法）
reset();
document.getElementById('input').value='05-19-24-44复式三中三各5';
let dthrew='';
try{ doSave(); }catch(e){ dthrew=e.message||String(e); }
await WAIT(200);
const dall=[...orders,...hkOrders];
const dcodes=(dall[0]||{}).codes||[];
add('D 号码在前复式三中三可落账', dall.length===1 && !dthrew, {n:dall.length,threw:dthrew});
add('D 复式出4组三中三', dcodes.length===4 && dcodes.every(c=>/^三中三:/.test(c)), {codes:dcodes});
add('D 复式金额=20', Math.abs(num((dall[0]||{}).amount)-20)<0.02, {amt:(dall[0]||{}).amount});
// 5 号复式裸金额（无各X）：每组下注，C(5,3)=10 组 ×100 = 1000
reset();
document.getElementById('input').value='三中三复式 04 07 18 25 31 100';
let d5threw='';
try{ doSave(); }catch(e){ d5threw=e.message||String(e); }
await WAIT(200);
const d5all=[...orders,...hkOrders];
const d5codes=(d5all[0]||{}).codes||[];
add('D 5号复式裸金额可落账', d5all.length===1 && !d5threw, {n:d5all.length,threw:d5threw});
add('D 5号复式出10组三中三', d5codes.length===10 && d5codes.every(c=>/^三中三:/.test(c)), {codes:d5codes});
add('D 5号复式金额=1000', Math.abs(num((d5all[0]||{}).amount)-1000)<0.02, {amt:(d5all[0]||{}).amount});
// 前置「复式/复试」词形、产品+复式连写、复式裸金额（无「各X」）已在 ②c 归一补齐并转入 A 段断言

/* ---------- E. 平尾并入平特类目（分账/账单/赔回） ---------- */
reset();
document.getElementById('input').value='平尾1尾100\n平特猴200';
let ethrew='';
try{ doSave(); }catch(e){ ethrew=e.message||String(e); }
await WAIT(200);
add('E 平尾平特可落账', !ethrew, {ethrew});
if(typeof catOfCode==='function'){
  add('E 平尾归类 pte', catOfCode('平尾1')==='pte', {got:catOfCode('平尾1')});
}
if(typeof billSalesByCat==='function'){
  const esales=billSalesByCat();
  add('E 账单平特含平尾=300', Math.abs(esales.pte-300)<0.02, {got:esales.pte});
}
if(typeof billPayoutByCat==='function'){
  const d1={specialNum:'13',regularNums:[1,2,3,4,5,6]};   // 平码1 尾1命中
  const p1=billPayoutByCat(d1);
  add('E 尾1命中赔180进pte', Math.abs(p1.pte-180)<0.02, {got:p1.pte});
  // 单独落平尾0，验 0 尾 2 倍（到手含本金）
  reset();
  document.getElementById('input').value='平尾0尾100';
  try{ doSave(); }catch(e){}
  await WAIT(200);
  const d2={specialNum:'10',regularNums:[22,24,25,26,27,28]}; // 特码10 尾0命中
  const p2=billPayoutByCat(d2);
  add('E 尾0命中赔200进pte', Math.abs(p2.pte-200)<0.02, {got:p2.pte});
}

/* ---------- 反例：缺目标必须抛错，不得猜全号 ---------- */
function parseErr(v){ try{ parseLine(v); return ''; }catch(e){ return e.message||String(e); } }
add('反例 尾缺目标抛错', parseErr('尾1000').indexOf('尾数没写目标')>=0, {msg:parseErr('尾1000')});
add('反例 平特缺生肖抛错', parseErr('平特5').indexOf('平特后面没写生肖')>=0, {msg:parseErr('平特5')});
add('反例 头缺目标抛错', parseErr('头1000').indexOf('头数没写目标')>=0, {msg:parseErr('头1000')});
add('反例 纯金额不落号码', parseErr('100').indexOf('没有识别到产品')>=0, {msg:parseErr('100')});

/* ---------- 标签判定：平特简写不得误标特肖 ---------- */
if(typeof playTagOf==='function'){
  add('标签 平马按code判平特', playTagOf('平马100',['平特马'])==='平特', {got:playTagOf('平马100',['平特马'])});
  add('标签 平龙按code判平特', playTagOf('平龙100',['平特龙'])==='平特', {got:playTagOf('平龙100',['平特龙'])});
  add('标签 纯生肖判特肖', playTagOf('虎100',['虎'])==='特肖', {got:playTagOf('虎100',['虎'])});
  add('标签 平尾判平尾', playTagOf('平尾1尾100',['平尾1'])==='平尾', {got:playTagOf('平尾1尾100',['平尾1'])});
  add('标签 平马无code兜底平特', playTagOf('平马100')==='平特', {got:playTagOf('平马100')});
}

window.__attribQA={tested:results.length,pass:results.filter(r=>r.status==='PASS').length,fail:fails.length,fails:fails.slice(0,15),knownGaps,results};
})();
