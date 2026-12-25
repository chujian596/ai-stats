/* 录入落账前预防校验门禁
   合法玩法必须正常落账；缺号/多号组合、越界号、金额非正必须整批不落账。
   页面执行后写到 window.__preventQA。 */
(async()=>{
const WAIT=ms=>new Promise(r=>setTimeout(r,ms));
const results=[], fails=[];
function add(name, ok, detail){ results.push({name,status:ok?'PASS':'FAIL',detail}); if(!ok) fails.push({name,detail}); }
function num(v){ return Number(v)||0; }

function reset(){
  try{ orders=[]; hkOrders=[]; shop='A'; window.__al=[]; window.__failedLines=[]; window.__ambigAbort=false;
    document.querySelectorAll('.ai-ov').forEach(x=>x.remove()); }catch(e){}
  const cn=document.getElementById('customerName'); if(cn)cn.value='质检甲';
}
try{localStorage.clear(); localStorage.setItem('ai_preview_enabled','0');}catch(e){}
window.__previewConfirmed=true; window.__dupConfirmed=true;
window.__skipAmbig=true; window.__ambigAbort=false;
window.myAlert=m=>{window.__al=(window.__al||[]).concat(String(m));};
window.myConfirm=(m,f)=>{if(typeof f==='function')f();};
window.myChoice=(m,t,opts,cb)=>{if(cb&&opts&&opts.length)cb(window.__mixPick||0);};
window._texiaoChoice='perZod'; window._waveChoice=null; window._waveCanonical=null;
window.PARSE_DEFAULTS={waveAmount:'perNum',teZod:'perZod',pingZod:'perZod',bareNumAmount:'perNum'};

async function caseSave(name, text, expectSave, expAmt, expCodesLen, pick){
  reset();
  window.__mixPick = pick||0;
  document.getElementById('input').value=text;
  let threw='';
  try{ doSave(); }catch(e){ threw=e.message||String(e); }
  await WAIT(120);
  // 波色/单双二级弹窗：按默认「各号」点选，避免二级框吞掉落账
  let ov=document.querySelector('.ai-ov');
  if(ov){ const btns=Array.from(ov.querySelectorAll('button')); const b=btns.find(x=>/每号|各号/.test(x.innerText||'')); if(b) b.click(); }
  await WAIT(200);
  const all=[...orders,...hkOrders];
  const n=all.length;
  add(name+' 落账张数='+(expectSave?1:0), (expectSave?n===1:n===0) && !threw, {n,threw});
  if(expectSave && all[0]){
    if(expAmt!=null) add(name+' 金额='+expAmt, Math.abs(num(all[0].amount)-expAmt)<0.02, {amt:num(all[0].amount), codes:all[0].codes, ca:all[0].codeAmts});
    if(expCodesLen!=null) add(name+' 组数='+expCodesLen, (all[0].codes||[]).length===expCodesLen, {codes:(all[0].codes||[])});
  }
}

// 合法：必须正常落账
await caseSave('三中三3号', '三中三 10,22,19 各组5', true, 5, 1);
await caseSave('二中二2号', '二中二 10,19 各10', true, 10, 1);
await caseSave('复式三中三4组', '05-19-24-44复式三中三各5', true, 20, 4);
await caseSave('单特号', '09各5', true, 5, 1);
await caseSave('平特单肖', '平特猴500', true, 500, 1);
await caseSave('连肖三肖', '鼠马兔连肖50', true, 50, 1);

// 硬拦：缺号组合、越界号、金额非正，必须整批不落账
await caseSave('三中三缺号(2号)', '三中三 10,22 各组5', false);
await caseSave('越界号50', '50各5', false);
await caseSave('越界号00', '00各5', false);
await caseSave('金额为0', '09各0', false);

// 复式：②a 别字复试归一 / ②b 末尾语序横杠 / ②c 裸金额按每组口径
await caseSave('复式-别字复试', '复试三中三 10,22,19 各组5', true, 5, 1);
await caseSave('复式-末尾语序横杠', '04-07-18-22-30三中三各组1', true, 10, 10);
await caseSave('复式-裸金额每组', '三中三复式04 07 18 22 30 100', true, 1000, 10);
await caseSave('二中二3号复式', '二中二 10,22,33 各10', true, 30, 3);

// 混号：聚合词 + 明写特号写同一行＝单内两段叠加（段一聚合各号、段二明写号各号），
// 明写号即使属于该聚合集合也照算（重复下注保留），不弹窗、不丢号
await caseSave('混号-单+特号(两段)', '单 09各20', true, 520, 26);
await caseSave('混号-马+特号(两段)', '马 09各10', true, 60, 6);
await caseSave('混号-头4+特号(两段)', '头4 25各20', true, 220, 11);
await caseSave('混号-尾5+特号(两段)', '尾5 18各100', true, 600, 6);
await caseSave('混号-平尾+特号(两段)', '平尾1 09各10', true, 20, 2);
await caseSave('混号-红波+特号(两段)', '红波 09各20', true, 360, 18);
await caseSave('混号-红波单+特号(两段)', '红波单 05各10', true, 90, 9);
await caseSave('混号-生肖龙+明写重复号', '龙+25.49.31.43.03.15各50', true, 500, 10);
await caseSave('混号-生肖龙+非龙号', '龙+25.49.31.43各50', true, 400, 8);
// 多色并列又写了具体号：不拆行、不按某一个色硬算，整行进「没识别」并保留完整原文
await caseSave('多色并列带具体号-不落账', '蓝绿波 01 02 各5', false, null, 0);
await caseSave('多色并列带具体号-不落账2', '红蓝波 03 各10', false, null, 0);
// 波色已写明「各X」＝每号各X，直接按各号落账，不再弹「总额还是各号」
await caseSave('波色各X-直接各号', '红波各10', true, 170, 17);
await caseSave('波色单各X-直接各号', '红波单各10', true, 80, 8);
// 混号不误伤：纯聚合、单号、头尾、生肖号在该肖号集内
await caseSave('不误伤-单数各20', '单数各20', true, 500, 25);
await caseSave('不误伤-尾5各100', '尾5各100', true, 500, 5);

window.__preventQA={tested:results.length,pass:results.filter(r=>r.status==='PASS').length,fail:fails.length,fails:fails.slice(0,15),results};
})();
