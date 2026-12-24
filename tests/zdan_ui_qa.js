/* F-329 总单（合伙大盘口）浏览器层 QA：隔离、分堆、三笔勾稽、两级屏蔽、开关记忆。
   用法：页面内 fetch 本文件后 eval，返回 {pass,fail,cases:[]}。 */
(async () => {
  const R = { pass: 0, fail: 0, cases: [] };
  const ok = (name, cond, detail) => {
    R.cases.push({ name, pass: !!cond, detail: detail || '' });
    cond ? R.pass++ : R.fail++;
  };

  window.prompt = () => null;
  window.confirm = () => true;
  window.myAlert = () => {};
  window.myConfirm = (m, fn) => { if (fn) fn(); };

  // 关闭保存前预览，避免弹窗阻塞；清个人账与总单
  try { localStorage.setItem(PREVIEW_KEY, '0'); } catch (e) {}
  orders = []; hkOrders = [];
  zdanSaveOrders([]);
  zdanSavePartners([]);

  const draw = { regularNums: [1, 2, 3, 4, 5, 6], specialNum: 7, period: 'QA' };

  // 1. 隔离：总单保存不写个人账
  zdanCtx.on = true; zdanCtx.partner = '阿明';
  doSave('16 各10');
  const zd1 = zdanLoadOrders();
  ok('隔离-个人账零污染', orders.length === 0 && hkOrders.length === 0 && zd1.length === 1,
    '个人单=' + orders.length + ' 港单=' + hkOrders.length + ' 总单=' + zd1.length);
  ok('隔离-首单本金10', Math.abs((zd1[0] ? zd1[0].amount : 0) - 10) < 1e-9,
    'amount=' + (zd1[0] && zd1[0].amount));
  ok('隔离-归属伙伴', zd1[0] && zd1[0].customer === '阿明' && zd1[0].zdan === true,
    'customer=' + (zd1[0] && zd1[0].customer));

  // 2. 成员分堆
  zdanCtx.on = true; zdanCtx.partner = '阿强';
  doSave('09 各20');
  const zd2 = zdanLoadOrders();
  const agg = zdanAggregate(zd2, {}, draw);
  const by = agg.byPartner;
  ok('分堆-两堆各一注', !!by['阿明'] && by['阿明'].qty === 1 && !!by['阿强'] && by['阿强'].qty === 1,
    Object.keys(by).map(k => k + ':' + by[k].qty).join(','));
  ok('分堆-本金合计30', Math.abs(agg.full.bet - 30) < 1e-9, 'bet=' + agg.full.bet);

  // 3. 三笔勾稽：未屏蔽时 blocked 全 0，full = included
  const bal = (a, b) => Math.abs(a - b) < 1e-9;
  ok('勾稽-全量=计入(未屏蔽)', bal(agg.full.bet, agg.included.bet) && bal(agg.full.payout, agg.included.payout) && bal(agg.full.qty, agg.included.qty),
    'full.bet=' + agg.full.bet + ' inc.bet=' + agg.included.bet);

  // 4. 特号/特肖不进屏蔽：即使 filter 标 false，特号仍恒计入 included
  const f = { cat: { '特号': false }, sub: {} };
  const agg2 = zdanAggregate(zd2, f, draw);
  ok('屏蔽-特号恒计入', bal(agg2.included.bet, 30) && bal(agg2.blocked.bet, 0), 'inc.bet=' + agg2.included.bet + ' blk.bet=' + agg2.blocked.bet);
  ok('勾稽-全量=计入+屏蔽',
    bal(agg2.full.bet, agg2.included.bet + agg2.blocked.bet) &&
    bal(agg2.full.payout, agg2.included.payout + agg2.blocked.payout) &&
    bal(agg2.full.qty, agg2.included.qty + agg2.blocked.qty),
    'bet ' + agg2.full.bet + '=' + agg2.included.bet + '+' + agg2.blocked.bet);

  // 4b. 聚合层构造连肖/组合订单，验二级子项分类与屏蔽（不经过解析，避开写法歧义）
  const synth = [
    { customer: '阿明', amount: 20, codes: ['连肖虎猴龙'], codeAmts: { '连肖虎猴龙': 20 } },
    { customer: '阿强', amount: 30, codes: ['三中三:1,2,3'], codeAmts: { '三中三:1,2,3': 30 } }
  ];
  const agg3 = zdanAggregate(synth, {}, draw);
  ok('分类-连肖三连', !!agg3.byCat['连肖/三连'], Object.keys(agg3.byCat).join(','));
  ok('分类-组合三中三', !!agg3.byCat['组合/三中三'], Object.keys(agg3.byCat).join(','));
  const f3 = { cat: {}, sub: { '三连': false, '三中三': false } };
  const agg3b = zdanAggregate(synth, f3, draw);
  ok('屏蔽-二级子项进屏蔽', bal(agg3b.blocked.bet, 50) && bal(agg3b.included.bet, 0),
    'blk.bet=' + agg3b.blocked.bet + ' inc.bet=' + agg3b.included.bet);

  // 5. 开关记忆：写回后重载一致
  zdanSaveFilter({ cat: { '平特': false }, sub: {} });
  const fr = zdanLoadFilter();
  ok('记忆-开关持久化', fr.cat && fr.cat['平特'] === false, JSON.stringify(fr.cat || {}));

  // 6. 交互：类目屏蔽翻转口径（false=屏蔽），连肖/组合 head 只展开子项不切整类
  zdanSaveFilter({ cat: {}, sub: {} });
  document.querySelector('.tog-cell[data-cat="平特"]').click();
  const fi1 = zdanLoadFilter();
  ok('交互-类目屏蔽存false', fi1.cat['平特'] === false, JSON.stringify(fi1.cat));
  document.querySelector('.tog-cell[data-cat="平特"]').click();
  const fi2 = zdanLoadFilter();
  ok('交互-类目恢复非false', fi2.cat['平特'] !== false, JSON.stringify(fi2.cat));
  document.querySelector('.tog-cell[data-cat="连肖"]').click();
  const fi3 = zdanLoadFilter();
  ok('交互-连肖head不切屏蔽', !(fi3.cat && fi3.cat['连肖'] === false), JSON.stringify(fi3.cat || {}));

  // 7. 删除/撤销：按 id 删单笔、撤销上一条，且不碰个人账
  const beforeDel = zdanLoadOrders();
  zdanDelOrder(beforeDel[0].id);
  const afterDel = zdanLoadOrders();
  ok('删除-单笔删后剩一笔', afterDel.length === 1, '剩=' + afterDel.length);
  ok('删除-个人账零污染', orders.length === 0 && hkOrders.length === 0, '个人=' + orders.length);
  zdanUndoLast();
  ok('撤销-撤销上一条后清空', zdanLoadOrders().length === 0, '剩=' + zdanLoadOrders().length);

  // 8. 开奖号码球 / 汇总卡结构 / 金额格式 / 说明折叠
  lastDraw = draw;
  _refreshZdanDraw();
  const balls = [...document.querySelectorAll('#zdanBalls .zd-ball')];
  ok('开奖-号码球7个', balls.length === 7, 'balls=' + balls.length);
  ok('开奖-特码加号', !!document.querySelector('#zdanBalls .zd-ball-plus'), 'plus');
  ok('开奖-号码球可见', document.getElementById('zdanBalls').style.display === 'flex', 'display=' + document.getElementById('zdanBalls').style.display);
  const ubtnShown = document.getElementById('zdanUndoDraw');
  ok('撤销-有开奖显示撤销按钮', ubtnShown && ubtnShown.style.display !== 'none', 'display=' + (ubtnShown && ubtnShown.style.display));
  ok('撤销-按钮绑定总单撤销入口', ubtnShown && /zdanClearDraw/.test((ubtnShown.onclick && ubtnShown.onclick.toString()) || ''), 'onclick');
  const labels = [...document.querySelectorAll('#zdanSummary .card-label')].map(x => x.textContent.trim());
  ok('汇总-两张卡标题', labels.some(t => t.includes('全量总单')) && labels.some(t => t.includes('计入总单')), labels.join('|'));
  ok('汇总-已屏蔽内嵌区', !!document.querySelector('#zdanSummary .zd-blocked-inline'), 'inline');
  ok('金额-无千分位逗号', zdanFmt(1100.5) === '1100.50', zdanFmt(1100.5));
  ok('说明-默认收起', document.getElementById('zdanHintBody').style.display === 'none', 'display=' + document.getElementById('zdanHintBody').style.display);
  zdanToggleHint();
  ok('说明-展开后可见', document.getElementById('zdanHintBody').style.display === 'block', 'display=' + document.getElementById('zdanHintBody').style.display);

  // 9. 撤销开奖：清掉开奖记录后，撤销按钮隐藏、文字与号码球回到未获取
  lastDraw = null;
  try { localStorage.removeItem(sk('lastDraw')); localStorage.removeItem(sk('lastDrawPeriod')); } catch (e) {}
  _refreshZdanDraw();
  const ubtnHidden = document.getElementById('zdanUndoDraw');
  ok('撤销-无开奖隐藏撤销按钮', ubtnHidden && ubtnHidden.style.display === 'none', 'display=' + (ubtnHidden && ubtnHidden.style.display));
  ok('撤销-文字回未获取', document.getElementById('zdanDrawTxt').textContent === '未获取开奖数据', document.getElementById('zdanDrawTxt').textContent);
  ok('撤销-号码球隐藏', document.getElementById('zdanBalls').style.display === 'none', document.getElementById('zdanBalls').style.display);

  // 10. 特肖三态开关：记忆持久化 + 渲染选中态
  try {
    zdanSaveTzod('perZod');
    ok('三态-记忆perZod', zdanLoadTzod() === 'perZod', zdanLoadTzod());
    zdanRenderTzod();
    const tzOpts = [...document.querySelectorAll('#zdanTzodOpts .zd-tzod-opt')];
    const selZod = tzOpts.filter(o => o.getAttribute('data-mode') === 'perZod');
    ok('三态-三选项齐全', tzOpts.length === 3, 'opts=' + tzOpts.length);
    ok('三态-选中perZod高亮', selZod.length === 1 && selZod[0].classList.contains('sel'), 'sel=' + selZod.length);
    zdanSaveTzod('unrecog');
    ok('三态-记忆unrecog', zdanLoadTzod() === 'unrecog', zdanLoadTzod());
    zdanSaveTzod('perNum');
    zdanRenderTzod();
  } catch (e) { ok('三态-无异常', false, String(e)); }

  // 11. 未识别区：入区/渲染/勾选/删除/改文案重录
  try {
    zdanSaveUnrecog([]);
    zdanPushUnrecog('阿明', '特虎猴猪各5', '归属待选择');
    const u1 = zdanLoadUnrecog();
    ok('未识别-入区一条', u1.length === 1 && u1[0].raw === '特虎猴猪各5', 'n=' + u1.length);
    zdanRenderUnrecog();
    const uNodes = [...document.querySelectorAll('#zdanUnrecog .zd-unrecog-item')];
    ok('未识别-渲染一条', uNodes.length === 1, 'nodes=' + uNodes.length);
    ok('未识别-渲染勾选框', !!document.querySelector('.zd-unrecog-chk'), 'chk');
    const uid = u1[0].id;
    // 改文案为可识别裸号 16各10，重录后应落总单并从未识别移除
    const edit = document.querySelector('.zd-unrecog-edit[data-id="' + uid + '"]');
    if (edit) edit.value = '16各10';
    zdanRecheckUnrecog(uid);
    const u2 = zdanLoadUnrecog();
    ok('未识别-重录后移除', u2.length === 0, '剩=' + u2.length);
    ok('未识别-重录落总单', zdanLoadOrders().some(o => Math.abs((o.amount || 0) - 10) < 1e-9), 'orders=' + zdanLoadOrders().length);
    // 再入两条测全选删除
    zdanPushUnrecog('阿强', '特鼠马各8', '待选');
    zdanPushUnrecog('阿强', '特龙兔各8', '待选');
    zdanRenderUnrecog();
    const u3 = zdanLoadUnrecog();
    ok('未识别-再入两条', u3.length === 2, 'n=' + u3.length);
    zdanToggleAllUnrecog(true);
    ok('未识别-全选勾选', [...document.querySelectorAll('.zd-unrecog-chk')].every(c => c.checked), 'all checked');
    u3.forEach(x => zdanDelUnrecog(x.id));
    zdanRenderUnrecog();
    ok('未识别-删除后清空', zdanLoadUnrecog().length === 0, '剩=' + zdanLoadUnrecog().length);
  } catch (e) { ok('未识别-无异常', false, String(e)); }

  return R;
})();
