/* 存量订单只读复核器（检测，不改任何数据）
   遍历已落账订单，按落账口径重算，挑出：金额不闭合、逐注金额不符、
   码金额覆盖/翻倍、号码越界、组合号个数错、落账行无法重解析。
   导出 auditOrders(list) -> issues[]；浏览器自测段写 window.__auditRecheckQA。 */
function num(v){ return Number(v)||0; }

function auditOrders(list){
  const issues=[];
  (list||[]).forEach((o, idx)=>{
    const tag='#'+(idx+1)+' '+(o.customer||'散客');
    const amt=num(o.amount);
    const lines=o.lines||[];
    const ca=o.codeAmts||{};

    if(!(amt>0)) issues.push({o:tag, type:'金额非正', got:amt});

    const lineSum=lines.reduce((s,l)=>s+num(l.a),0);
    const caSum=Object.values(ca).reduce((s,v)=>s+num(v),0);
    if(Math.abs(lineSum-amt)>0.02) issues.push({o:tag, type:'明细合计≠订单金额', lineSum, amt});
    if(Math.abs(caSum-amt)>0.02) issues.push({o:tag, type:'码金额合计≠订单金额', caSum, amt});

    const expCA={};
    lines.forEach((l, li)=>{
      let pr=null, err='';
      try{ pr=parseLine(l.r); }catch(e){ err=e.message||String(e); }
      if(err){ issues.push({o:tag, line:li+1, type:'落账行无法重解析', raw:l.r, err}); return; }
      // 属性玩法（红波/单数/大/合数…）落账时按各号展开，复核必须同口径展开后再比，
      // 否则「红波各10」会被当成 1 注 10 元，跟落账的 17 注 170 对不上
      const codes=[];
      (pr.codes||[]).forEach(c=>{
        let lk=null; try{ lk=(typeof attrLinksOf==='function')?attrLinksOf(c):null; }catch(e){ lk=null; }
        (lk&&lk.length?lk:[c]).forEach(x=>codes.push(x));
      });
      const qty=codes.length;
      const unit=pr.isPer ? pr.price : (pr.price/(qty||1));
      const expA=qty*unit;
      if(Math.abs(num(l.a)-expA)>0.02)
        issues.push({o:tag, line:li+1, type:'逐注金额不符', got:num(l.a), exp:expA, raw:l.r});

      codes.forEach(c=>{
        if(/^\d{2}$/.test(c)){ const n=+c; if(n<1||n>49) issues.push({o:tag,line:li+1,type:'号码越界',code:c}); }
        const parts=String(c).split(':');
        if(parts.length>1){
          const prod=parts[0], nums=parts.slice(1).join(':').split(',').filter(Boolean);
          if(prod==='三中三' && nums.length!==3) issues.push({o:tag,line:li+1,type:'三中三组号个数错',code:c});
          if(prod==='二中二' && nums.length!==2) issues.push({o:tag,line:li+1,type:'二中二组号个数错',code:c});
          const dup=new Set(nums); if(dup.size!==nums.length) issues.push({o:tag,line:li+1,type:'组合号重复',code:c});
          nums.forEach(n=>{ const v=+n; if(v<1||v>49) issues.push({o:tag,line:li+1,type:'组合号越界',code:c}); });
        }
        expCA[c]=(expCA[c]||0)+unit;
      });
    });

    Object.keys(expCA).forEach(c=>{
      const got=num(ca[c]);
      if(Math.abs(got-expCA[c])>0.02)
        issues.push({o:tag, type:'码金额不符(覆盖/翻倍)', code:c, got, exp:expCA[c]});
    });
  });
  return issues;
}

/* ---------- 浏览器自测：合法单应 0 异常；注入问题单应全部检出 ---------- */
if(typeof window!=='undefined'){
(async()=>{
  const WAIT=ms=>new Promise(r=>setTimeout(r,ms));
  const results=[], fails=[];
  function add(name, ok, detail){ results.push({name,status:ok?'PASS':'FAIL',detail}); if(!ok) fails.push({name,detail}); }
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

  // 1) 合法单：平特两行合并 + 波色 + 生肖各数 + 组合 + 连肖 + 复式三中三
  reset();
  document.getElementById('input').value=[
    '平特兔300','平特兔500','红波各10','马各数5',
    '二中二 10,19 各10','鼠马兔连肖50','05-19-24-44复式三中三各5'
  ].join('\n');
  try{ doSave(); }catch(e){ add('合法单不抛错',false,e.message||String(e)); }
  await WAIT(300);
  const goodIssues=auditOrders(orders);
  add('合法单 0 异常', goodIssues.length===0, {issues:goodIssues});

  // 2) 注入各类问题单，逐条必须被检出
  reset();
  function badOrder(over){ return Object.assign({customer:'坏单',raw:'',lines:[],codes:[],codeAmts:{},amount:0}, over); }
  const bads=[
    {name:'明细合计≠订单金额', o:badOrder({amount:800, lines:[{r:'平特兔300',a:300,hk:false},{r:'平特兔300',a:300,hk:false}], codeAmts:{'平特兔':600}}), match:'明细合计≠订单金额'},
    {name:'码金额被覆盖(第二笔没累加)', o:badOrder({amount:500, lines:[{r:'平特兔300',a:300,hk:false},{r:'平特兔500',a:500,hk:false}], codeAmts:{'平特兔':500}}), match:'码金额不符'},
    {name:'逐注金额不符', o:badOrder({amount:20, lines:[{r:'二中二 10,19 各10',a:99,hk:false}], codeAmts:{'二中二:10,19':99}}), match:'逐注金额不符'},
    {name:'号码越界50', o:badOrder({amount:5, lines:[{r:'50各5',a:5,hk:false}], codeAmts:{'50':5}}), match:'号码越界'},
    {name:'三中三组号个数错', o:badOrder({amount:5, lines:[{r:'三中三 10,22 各组5',a:5,hk:false}], codeAmts:{'三中三:10,22':5}}), match:'三中三组号个数错'},
    {name:'金额非正', o:badOrder({amount:0, lines:[], codeAmts:{}}), match:'金额非正'},
  ];
  bads.forEach(b=>{
    orders=[b.o];
    const iss=auditOrders(orders);
    const hit=iss.some(x=>String(x.type).indexOf(b.match)>=0);
    add('检出 ['+b.name+']', hit, {issues:iss});
  });

  window.__auditRecheckQA={tested:results.length,pass:results.filter(r=>r.status==='PASS').length,fail:fails.length,fails:fails,results};
})();
}
