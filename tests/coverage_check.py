# 广覆盖测试：用完整保存流程(doSave)跑各种真实写法，统计一次过/需确认/真失败
import sys,json,re
f=sys.argv[1]
s=open(f,encoding='utf-8').read()
def grab(pat, optional=False):
    m=re.search(pat,s)
    if not m:
        if optional: return None
        raise ValueError('未找到 '+pat)
    a=m.start();d=0;i=a
    while i<len(s):
        if s[i]=='{': d+=1
        elif s[i]=='}':
            d-=1
            if d==0: break
        i+=1
    return s[a:i+1]
doSave=grab(r'function doSave\('); parseLine=grab(r'function parseLine\(text\)')
valid=grab(r'function validateParsedOrder\(')
comboNeed=grab(r'function _comboNeedNum\(')
comboProdVar = (re.search(r"var _COMBO_PRODS = .*?;", s).group(0))
parseTail=grab(r'function parsePingTail\(', optional=True) or ''
_s=s.find('const ATTR_SET = {};')
_e=s.find('\n\nfunction codeSalesForOrder', _s) if _s >= 0 else -1
attr=s[_s:_e] if _s >= 0 and _e > _s else ''
cnToNum=grab(r'function cnToNum\(')
norm=grab(r'function normalizeComboLine\(')
comboInfo=grab(r'function comboBlockInfo\(', optional=True) or 'function comboBlockInfo(){return null;}'
comboBlocks=grab(r'function normalizeComboBlocks\(', optional=True) or 'function normalizeComboBlocks(x){return x;}'
lxSuffix=grab(r'function lxBatchSuffixInfo\(', optional=True) or ''
lxBare=grab(r'function lxBareZodGroup\(', optional=True) or ''
lxBlocks=grab(r'function normalizeLianxiaoBlocks\(', optional=True) or 'function normalizeLianxiaoBlocks(x){return x;}'
carryPrice=grab(r'function normalizeBlockCarryPrice\(', optional=True) or 'function normalizeBlockCarryPrice(x){return x;}'
lxText=grab(r'function normalizeLianxiaoText\(', optional=True) or ''
mergeStandalone=grab(r'function mergeComboStandaloneLines\(', optional=True) or ''
moveTrail=grab(r'function moveTrailingPlayToFront\(', optional=True) or ''
carry=grab(r'function carryPlayAcrossClauses\(', optional=True) or ''
inherit=grab(r'function inheritZodTitleLines\(', optional=True) or ''
playTag=grab(r'function playTagOf\(', optional=True) or ''
pretty=grab(r'function prettyRawLine\(', optional=True) or ''
stripWord=grab(r'function stripPlayWord\(', optional=True) or ''
tagDisp=grab(r'function tagDisplayText\(', optional=True) or ''
mixedAgg = ((grab(r'function _mixedAggInfo\(', optional=True) or '')
          +(grab(r'function _mixReparse\(', optional=True) or '')
          +(grab(r'function _aggCount\(', optional=True) or '')
          +(grab(r'function _aggLabel\(', optional=True) or '')
          +(grab(r'function _isMixedAggregate\(', optional=True) or 'function _isMixedAggregate(){return false;}'))
escFn=grab(r'function esc\(', optional=True) or 'function esc(x){return String(x==null?"":x);}'
lxZodVar = "var LX_ZOD = '[马蛇龙兔虎牛鼠猪狗鸡猴羊]';" if lxBlocks else ''
hkLine=grab(r'function isHKLine\('); hkStrip=grab(r'function stripHKMark\(')
fix=grab(r'function showFixDialog\(rawLine, msg\)', optional=True) or 'function showFixDialog(){return false;}'
i2=s.index('return [{"code": "01"')
_b=i2+s[i2:].index('['); _d=0; _k=_b
while _k<len(s):
    if s[_k]=='[': _d+=1
    elif s[_k]==']':
        _d-=1
        if _d==0: break
    _k+=1
prods=s[_b:_k+1]

pre = """
const window={}; const els={};
let _popupCount=0;
function _el(id){ if(!els[id]) els[id]={id:id,value:'',innerHTML:'',textContent:'',style:{},appendChild:function(){},remove:function(){},querySelector:function(){return {onclick:null,style:{}}},addEventListener:function(){}}; return els[id]; }
const document={getElementById:_el,createElement:function(){_popupCount++;return {style:{},innerHTML:'',appendChild:function(){},remove:function(){},querySelector:function(){return {onclick:null,style:{}}}}},body:{appendChild:function(){}},addEventListener:function(){}};
const localStorage={getItem:function(){return null;},setItem:function(){},removeItem:function(){}};
function myAlert(m){ console.log('[ALERT] '+m); } function prompt(){ return null; }
function myConfirm(m,cb){ if(typeof cb==='function') cb(); } function warnBatchNotSaved(){} function handleSave(){} function showMultiDlg(){} function previewEnabled(){ return false; }
// 统一选择弹窗桩：测试只关心是否弹窗/是否落单，不渲染真实 UI
function showCardChoice(cfg){ return document.createElement('div'); }
var orders=[],hkOrders=[],roster=[],storageOK=true,lastPrice=null,_texiaoChoice=null,mode='normal',pendingProduct=null;
var shop='A';  // 店铺桩：A=澳门 B=香港，港单默认分流要用
function saveOrders(){} function saveRoster(){} function restoreIfNeeded(){} function renderAll(){} function switchTab(){} function exportBackup(){} function autoPayout(){}
const NUM2ZODIAC_REV={'马':[1,13,25,37,49],'蛇':[2,14,26,38],'龙':[3,15,27,39],'兔':[4,16,28,40],'虎':[5,17,29,41],'牛':[6,18,30,42],'鼠':[7,19,31,43],'猪':[8,20,32,44],'狗':[9,21,33,45],'鸡':[10,22,34,46],'猴':[11,23,35,47],'羊':[12,24,36,48]};
const products = """ + prods + """;
""" + norm + "\n" + comboInfo + "\n" + comboBlocks + "\n" + lxZodVar + "\n" + lxSuffix + "\n" + lxBare + "\n" + lxBlocks + "\n" + carryPrice + "\n" + lxText + "\n" + mergeStandalone + "\n" + moveTrail + "\n" + carry + "\n" + inherit + """
function logErr(){}
function billBookDate(){return '';} function billToday(){return '';} function billSetBookDate(){} function billSaveArchive(){}
function showParseFailDialog(){} function _copyText(t,ok,bad){ if(ok) ok(); } function diagEnabled(){ return false; }
function toPriceNum(x){const n=parseFloat(x);if(!isNaN(n))return n;const cn={零:0,一:1,二:2,两:2,三:3,四:4,五:5,六:6,七:7,八:8,九:9};const m=String(x).match(/(十|[一二两三四五六七八九][千百十]?[一二两三四五六七八九]?十?[一二两三四五六七八九]?)/);if(!m)return 0;const t=m[1];let v=0,p=0;while(p<t.length){const c=t[p];if(cn[c]!==undefined){v+=cn[c];p++;}else if(c==='十'){v=(v||1)*10;p++;}else if(c==='百'){v*=100;p++;}else if(c==='千'){v*=1000;p++;}else p++;}return v||0;}
"""

CASES = [
 # 号码类：各种分隔符
 ("点分隔+各数", "05.17.29.09.21.33.45各数10米"),
 ("横杠+特", "特05-17-29-09-21-33-45各10米"),
 ("空格分隔", "05 17 29 09 21 33 45 各10米"),
 ("顿号分隔", "05、17、29各10"),
 ("斜杠分隔", "05/17/29各10"),
 ("逗号分隔", "05,17,29各10"),
 ("两个号", "05 17各10"),
 ("单个号", "特05各10"),
 ("带标题+汇总", "澳特：\n05-17-29-09-21-33-45各数10米\n共70米"),
 ("三组重复", "05-17-29-09-21-33-45各数10米\n05-17-29-09-21-33-45各数10米\n05-17-29-09-21-33-45各数10米"),
 ("一行两注", "05 17各10，21 33各5"),
 ("中文金额", "05 17 29各十米"),
 ("元单位", "05 17 29各10元"),
 ("块单位", "05 17 29各10块"),
 # 生肖类
 ("特肖各", "特马兔各5米"),
 ("平特肖各", "平特马兔各10"),
 ("多肖三个", "特马兔狗各10"),
 ("裸肖各(需确认)", "马兔各5"),
 ("单肖", "特马各10"),
 # 大小写金额：中文/大写必须和阿拉伯数字走同一套弹窗
 ("中文金额-特肖", "特马龙兔各一百"),
 ("大写金额-特肖", "特马龙兔各壹佰"),
 ("中文金额-平特", "平特马龙兔各一百"),
 ("中文金额-波色", "红波一百"),
 # 连肖
 ("X连YZ", "马连龙兔10块"),
 ("连肖二", "连肖龙虎兔100"),
 ("三连肖", "龙虎兔三连肖100"),
 ("平连", "平连龙虎100"),
 # 中特
 ("二中二", "19 35二中二10"),
 ("三中三", "19 16 35三中三8"),
 # 波色类
 ("纯波色", "红波10"),
 ("波色+特前缀", "特红波10"),
 ("波色单", "蓝波单10"),
 ("波色大", "蓝波大5块"),
 ("波色小单", "绿波小单20块"),
 ("波色单大", "蓝波单大10"),
 ("合数单", "合数单10"),
 ("裸单", "特单50"),
 ("裸双", "特双50"),
 ("大", "特大100"),
 # 混合
 ("号码+生肖两行", "05 17 29各10\n特马兔各5"),
 ("三行混合", "05 17 29各10\n特马兔各5\n19 35二中二10"),
 ("带共字行", "05 17 29各10\n共30米"),
 # ===== 金额断言：不该弹的必须直接算对 =====
 ("断言-平特单肖", "平特马80", 80),
 ("断言-单号", "05 10", 10),
 ("断言-连肖", "连马龙兔10", 10),
 ("断言-二中二", "02 15二中二10", 10),
 ("断言-三中三", "19 16 35三中三8", 8),
 ("断言-特马各5", "特马各5", 25),
 ("断言-特马各数5", "特马各数5", 25),
 ("断言-特马各号5", "特马各号5", 25),
 ("断言-特马每个5", "特马每个5", 25),
 ("断言-狗各数5", "狗各数5", 20),
 ("断言-09各5", "09各5", 5),
 ("断言-平龙马各号5", "平龙马各号5", 10),
 ("断言-平特一肖猴", "平特一肖猴200", 200),
 ("断言-平特肖兔", "平特肖兔100", 100),
 ("断言-特猴各50", "特猴各50", 200),
 ("断言-特猴各5+平特一肖", "特猴各50\n平特一肖猴200", 400),
 # ===== 组合玩法整类：产品前后、各种分隔符、金额贴合 =====
 ("断言-组合裸逗号", "二中二03,10 100", 100),
 ("断言-组合中文逗号", "三中二03，10，22 100", 100),
 ("断言-组合产品在后", "03,10二中二100", 100),
 ("断言-组合横杠在后", "07-24-32三中三100", 100),
 ("断言-组合空格无冒号", "三中三 07 24 32 100", 100),
 ("断言-组合斜杠", "二中二03/10 100", 100),
 ("断言-组合连写金额", "三中二03,10,22100", 100),
 ("断言-一行两组组合", "二中二03,10 100 三中三07,24,32 100", 200),
 ("断言-香港组合", "香港 二中二03,10 100", 100),
 ("断言-香港组合两行", "香港 03 100\n香港 二中二03,10 100", 200),
 # ===== 客户真实写法：每数各 / 头尾各 =====
 ("断言-每数各两行", "01.13.49.21.33.45.02.38.每数各100。\n06.18.30.22.34.46.每数各40。", 1040),
 ("断言-混搭三分号", "特号01.02.03.04各100；二中二03,10 50；三中三07,24,32 30", 480),
 ("断言-混搭三空格", "特号01.02.03.04各100 二中二03,10 50 三中三07,24,32 30", 480),
 ("断言-每号各两行", "01.13.49.21.33.45.02.38.每号各100。\n06.18.30.22.34.46.每号各40。", 1040),
 ("断言-尾5各", "尾5各100", 500),
 ("断言-5尾各", "5尾各100", 500),
 ("断言-尾数5各", "尾数5各100", 500),
 ("断言-头4各", "头4各100", 1000),
 ("断言-头数0各", "头数0各100", 900),
 ("断言-特尾5各", "特尾5各100", 500),
 ("断言-特头0各", "特头0各100", 900),
 ("断言-多尾9组", "尾1.2.3.4.5.6.7.8.9各100", 4500),
 ("断言-多头1至4", "头1.2.3.4.每数各100", 4000),
 ("断言-多尾0和5", "尾0.5各100", 900),
 ("断言-多头0至4", "头0.1.2.3.4各100", 4900),
 ("断言-多尾空格", "尾1 2 3 4 5 6 7 8 9各100", 4500),
 ("断言-多头空格", "头1 2 3 4各100", 4000),
 ("断言-尾0至9", "尾0-9各100", 4900),
 ("断言-头1至4", "头1-4各100", 4000),
 ("断言-反向多尾", "1.2.3.4尾各100", 2000),
 ("断言-双点重复", "尾1..2各100", 1000),
 ("断言-连肖空格", "连肖龙 虎 兔100", 100),
 ("断言-连肖散空格", "连肖 龙 虎 兔100", 100),
 ("断言-特肖各数", "特肖 龙虎兔各数100", 1200),
 ("歧义-特肖各", "特肖 龙虎兔各100"),
 ("断言-特肖每肖", "特肖 龙虎兔每肖100", 300),
 ("断言-特肖每位", "特肖 龙虎兔每位100", 1200),
 ("歧义-特肖每", "特肖 龙虎兔每100"),
 ("歧义-特肖各中文", "特肖 龙虎兔各一百"),
 ("断言-三中三空格", "三中三07 24 32 100", 100),
 ("断言-二中二空格", "二中二03 10 100", 100),
 # ===== 产品名单独一行 + 下一行号码/组金额 =====
 ("断言-组合独行三中三", "三中三\n04-07-18组100", 100),
 ("断言-组合独行二中二", "二中二\n03-10组100", 100),
 ("断言-组合独行三中二", "三中二\n03-10-22组100", 100),
 ("断言-组合独行顿号", "三中三\n04、07、18组100", 100),
 ("断言-组合独行空格", "三中三\n04 07 18组100", 100),
 ("断言-组合独行香港", "香港三中三\n04-07-18组100", 100),
 ("断言-组合独行澳门", "澳门三中三\n04-07-18组100", 100),
 ("断言-组合同行香港组", "香港三中三04-07-18组100", 100),
 # ===== F-324 三中三/复式分行锚点：标题行/末行玩法/复式尾词双顺序 =====
 ("断言-F324-S1末行玩法", "09-30-31\n30-31-34\n04-07-34\n09-36-45\n04-36-07三中三各5", 25),
 ("断言-F324-S4标题行", "三中三各组10\n14，18，39\n14，27，24\n42，39，02\n24，02，18\n12，02，42", 50),
 ("断言-F324-S5首行连体", "三中三14，18，39\n14，27，24\n42，39，02\n24，02，18\n12，02，42各10", 50),
 ("断言-F324-S6空标题", "三中三\n14，18，39\n14，27，24\n42，39，02\n24，02，18\n12，02，42各10", 50),
 ("断言-F324-S7末行玩法", "14，18，39\n14，27，24\n42，39，02\n24，02，18\n12，02，42各10三中三", 50),
 ("断言-F324-S8复式尾词", "10，34，26，38，33，45，17，41，31，43，12，36各1复式三中三", 220),
 ("断言-F324-S3复式混单组", "12，24，48，02，14，26，18，42，03，27，39各1三中三复式\n\n14，18，39\n14，27，24\n42，39，02\n24，02，18\n12，02，42各10三中三", 215),
 # ===== F-325 尾短横号串各号：号串与各/金额之间多写的短横应清掉 =====
 ("断言-F325-尾短横各30", "11-32-44-22-06-43-13-49-33-各30元", 270),
 ("断言-F325-逗号尾短横", "11,32,44,22,06,43,13,49,33-各30元", 270),
 ("断言-F325-号串复式玩法", "24，09，04，17，27，01复式三中三各2", 40),
 ("断言-F325-号串玩法复式", "24，09，04，17，27，01三中三复式各2", 40),
 # ===== F-326 历史遗留七类缺口：A1/A2/A3/A4/A5/A6/A7 =====
 ("断言-F326-A1粘连四位", "26.12.24.3237各10", 50),
 ("断言-F326-A2香下别名", "香下：32.35.45各60", 180),
 ("断言-F326-A3点号三注连肖", "连肖龙马羊100.连肖兔羊牛50.连肖龙狗兔鸡100.", 250),
 ("断言-F326-A4号字后缀", "37号200", 200),
 ("断言-F326-A4号码后缀", "37号码200", 200),
 ("断言-F326-A5纯号串逗号", "35 ，32，各40", 80),
 ("断言-F326-A5两行逗号号串", "35 ，32，各40\n29，16，07，各20", 140),
 ("断言-F326-A6尾语序空格", "9 尾各号40", 200),
 ("断言-F326-A7长串各十斤", "20-31-09-03-15-01-13-11-23-35-47-各十斤", 110),
 ("断言-F326-A7各十二斤", "20-31-09-03-15-01-13-11-23-35-47-各十二斤", 132),
 ("断言-F327-重复号保留点号", "43.44.43.33.各数30", 120),
 ("断言-F327-重复号保留横杠", "43.46.34.16.42.31.43各40", 280),

]

runner = pre + cnToNum + "\n" + parseTail + "\n" + comboProdVar + "\n" + comboNeed + "\n" + valid + "\n" + parseLine + "\n" + attr + "\n" + hkLine + "\n" + hkStrip + "\n" + fix + "\n" + escFn + "\n" + playTag + "\n" + pretty + "\n" + stripWord + "\n" + "var tagWordMode='raw';\n" + tagDisp + "\n" + mixedAgg + "\n" + doSave + "\n" + """
const CASES = """ + json.dumps(CASES, ensure_ascii=False) + """;
let ok=0, needConfirm=0, fail=0;
for(const [name, text, expAmt] of CASES){
  // 分店制：带香港标记的用例走香港店，其余走澳门店
  shop = isHKLine(text) ? 'B' : 'A';
  orders=[]; hkOrders=[]; _popupCount=0; _texiaoChoice=null; window._waveChoice=null; window._failedLines=[];
  let alertMsg='';
  const _origAlert = myAlert; myAlert = function(m){ alertMsg=m; };
  _el('input').value = text;
  let threw=null;
  try{ doSave(); }catch(e){ threw=e.message; }
  myAlert = _origAlert;
  const _allAmt = orders.reduce(function(a,o){return a+o.amount;},0) + hkOrders.reduce(function(a,o){return a+o.amount;},0);
  const _anyCount = orders.length + hkOrders.length;
  if(_anyCount > 0 && expAmt !== undefined && Math.abs(_allAmt - expAmt) > 0.01){
    fail++; console.log('❌ '+name+' ⇒ 金额不符：期望 '+expAmt+'，实得 '+_allAmt);
  } else if(_anyCount > 0){
    ok++; console.log('✅ '+name+' ⇒ '+(orders.length?orders.length+'澳单':'')+(_anyCount-orders.length?(_anyCount-orders.length)+'港单 ':'')+'共'+_allAmt+'米'+(expAmt!==undefined?'（期望 '+expAmt+' ✓）':''));
  } else if(_popupCount > 0){
    needConfirm++; console.log('🟡 '+name+' ⇒ 弹窗需确认（正常流程）');
  } else {
    fail++; console.log('❌ '+name+' ⇒ '+(alertMsg||threw||'无输出'));
  }
}
console.log('\\n结果：一次过 '+ok+' / 需确认 '+needConfirm+' / 失败 '+fail+'（共'+CASES.length+'）');
"""
open('/tmp/_cov.js','w',encoding='utf-8').write(runner)
