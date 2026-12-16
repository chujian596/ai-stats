/* 录入落账前预防校验门禁
   合法玩法必须正常落账；缺号/多号组合、越界号、金额非正必须整批不落账。
   页面执行后写到 window.__preventQA。 */
(async()=>{
const WAIT=ms=>new Promise(r=>setTimeout(r,ms));
const results=[], fails=[];
function add(name, ok, detail){ results.push({name,status:ok?'PASS':'FAIL',detail}); if(!ok) fails.push({name,detail}); }
function num(v){ return Number(v)||0; }

function reset(){
  try{ orders=[]; hkOrders=[]; shop='A'; window.__al=[]; window.__failedLines=[];
    document.querySelectorAll('.ai-ov').forEach(x=>x.remove()); }catch(e){}
  const cn=document.getElementById('customerName'); if(cn)cn.value='质检甲';
}
try{localStorage.clear(); localStorage.setItem('ai_preview_enabled','0');}catch(e){}
window.__previewConfirmed=true; window.__dupConfirmed=true;
window.__skipAmbig=true; window.__ambigAbort=false;
window.myAlert=m=>{window.__al=(window.__al||[]).concat(String(m));};
window.myConfirm=(m,f)=>{if(typeof f==='function')f();};
window.myChoice=(m,t,opts,cb)=>{if(cb&&opts&&opts.length)cb(0);};
window._texiaoChoice='perZod'; window._waveChoice=null; window._waveCanonical=null;
window.PARSE_DEFAULTS={waveAmount:'perNum',teZod:'perZod',pingZod:'perZod',bareNumAmount:'perNum'};

async function caseSave(name, text, expectSave, expAmt, expCodesLen){
  reset();
  document.getElementById('input').value=text;
  let threw='';
  try{ doSave(); }catch(e){ threw=e.message||String(e); }
  await WAIT(200);
  const all=[...orders,...hkOrders];
  const n=all.length;
  add(name+' 落账张数='+(expectSave?1:0), (expectSave?n===1:n===0) && !threw, {n,threw});
  if(expectSave && all[0]){
    if(expAmt!=null) add(name+' 金额='+expAmt, Math.abs(num(all[0].amount)-expAmt)<0.02, {amt:num(all[0].amount)});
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

// 硬拦：缺号/多号组合、越界号、金额非正，必须整批不落账
await caseSave('三中三缺号(2号)', '三中三 10,22 各组5', false);
await caseSave('二中二多号(3号)', '二中二 10,22,33 各10', false);
await caseSave('越界号50', '50各5', false);
await caseSave('越界号00', '00各5', false);
await caseSave('金额为0', '09各0', false);

window.__preventQA={tested:results.length,pass:results.filter(r=>r.status==='PASS').length,fail:fails.length,fails:fails.slice(0,15),results};
})();
