/* 裸号/裸肖口径门禁（本轮三处改动）
   1) 纯特号多号、没标各号/各数/共：整批不落账，拦截提示补全；
   2) 单肖裸肖三选：平特 / 特肖分摊 / 各号；
   3) 头尾等玩法聚合展开多号：沿用各号口径，不误拦。
   页面执行后写到 window.__bareNumsQA。 */
(async()=>{
const WAIT=ms=>new Promise(r=>setTimeout(r,ms));
try{localStorage.clear();localStorage.setItem('ai_preview_enabled','0');}catch(e){}
window.__previewConfirmed=true; window.__dupConfirmed=true;
window.myAlert=m=>{window.__al=(window.__al||[]).concat(String(m));};
window.myConfirm=(m,f)=>{if(typeof f==='function')f();};
window.PARSE_DEFAULTS={waveAmount:'perNum',teZod:'perZod',pingZod:'perZod',bareNumAmount:null};
let __pick=0;
try{ window.__skipAmbig=false; window.__mixSel={}; window.__comboSel={}; }catch(e){}
window.myChoice=(t,msg,opts,cb)=>{ if(cb&&opts&&opts.length) cb(__pick); };

const results=[], fails=[]; let tested=0;
function reset(){
  try{orders=[];hkOrders=[];shop='A';window.__al=[];window.__failedLines=[];window.__ambigAbort=false;window.__bareNumsChoice={};}catch(e){}
  document.querySelectorAll('.ai-ov').forEach(x=>x.remove());
  const cn=document.getElementById('customerName'); if(cn)cn.value='质检乙';
}
// [名称, 原文, 期望落账?, 期望金额, 期望codes数, myChoice选项(0平特/1分摊/2各号), 备注]
const cases=[
  ['纯号2号无各', '05 17 50', false, null, null, null, '应拦截不落账'],
  ['纯号3号无各', '05 17 29 50', false, null, null, null, '应拦截不落账'],
  ['纯号各号', '05 17 29各50', true, 150, 3, null, '各号 50×3'],
  ['裸肖-平特', '猴50', true, 50, 1, 0, '平特猴 50'],
  ['裸肖-特肖分摊', '猴50', true, 50, 4, 1, '整肖4码共50'],
  ['裸肖-各号', '猴50', true, 200, 4, 2, '4码各50=200'],
  ['尾号聚合', '0尾100', true, 400, 4, null, '0尾4码各100'],
  ['头号聚合', '头0 100', true, 900, 9, null, '0头9码各100']
];
for(const [name,txt,expSave,expAmt,expLen,pick,note] of cases){
  reset();
  __pick = pick==null ? 0 : pick;
  document.getElementById('input').value=txt;
  let err='';
  try{ doSave(); }catch(e){ err=e.message||String(e); }
  await WAIT(220);
  const left=document.querySelector('.ai-ov'); if(left) left.remove();
  const all=[...orders,...hkOrders];
  const n=all.length;
  const amt=all[0]?Number(all[0].amount||0):0;
  const len=all[0]?(all[0].codes||[]).length:0;
  let ok = !expSave ? n===0 : n===1;
  if(expSave && expAmt!=null) ok = ok && Math.abs(amt-expAmt)<0.02;
  if(expSave && expLen!=null) ok = ok && len===expLen;
  tested++;
  const row={name,note,expSave,expAmt,gotN:n,gotAmt:amt,gotLen:len,err,status:ok?'PASS':'FAIL'};
  if(!ok) fails.push(row);
  results.push(row);
}
window.__bareNumsQA={tested,pass:results.filter(r=>r.status==='PASS').length,fail:fails.length,fails:fails.slice(0,10),results};
})();
