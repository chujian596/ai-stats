# F-361 旧内核 flex gap 垫片 + 分组小计表列宽（v61.82-Pro）

## 背景
用户机型 iQOO U5x / Android 11 / WebView Chrome 83.0.4103.106（自检页实测）。
Chrome 83 不支持 flex 布局的 `gap`（需 84+），页面里 32 条 `display:flex + gap` 规则在真机上间距全部失效，
表现为「好几处元素挤在一起、金额连成一片」。另「按玩法分组小计」表金额列被 nowrap+ellipsis 截成 `24140…`。

## 做了什么
1. flex gap 特性检测：head 末尾内联脚本，用两个 10px 固定宽子元素量实际间距，
   `gap < 6px` 即判定旧内核，给 `<html>` 挂 `.nogap`；正常内核不挂，零副作用。`window.__FLEX_GAP` 可自检。
2. 从页面 CSS 反推出全部 flex+gap 规则（32 条 → 39 条垫片规则），自动生成 `.nogap` 同名选择器的 margin 替代：
   - nowrap 行：`> * + *{margin-left:列间距}`
   - column 方向：`> * + *{margin-top:行间距}`
   - wrap 容器：`> *{margin-right/下}` + 容器自身负 margin 抵消尾部，等效 gap 且不留尾。
3. 分组小计表列宽：play 25→24%、num 11→10%、money 22→23%、pnl 20% 不变；金额列字号 12→11px、
   表头 11→10px、padding 4→3px，金额加 `tabular-nums` 与 `letter-spacing:-.3px`，
   让 `24140.00 / 24910.00 / −5790.00` 这类 8 字符金额在 342px 表宽内完整显示。

## 依据
- CSS.supports('gap','1px') 在 Chrome 83 返回 true（属性被识别，只是 flex 上下文无效），不能用作判定，故用实测间距。
- 首次「总单统计 4 个数字挤一行」是旧版 .zd-grid 的问题，现版本已是 2×2 grid（grid gap 在 66+ 就支持），不需要改。

## 质检
- tests/browser_gate.py：632/632 全过（QA118、词库157、混搭11、选择对账55、录入金额38、归属号码表125、存量复核7、预防校验75、裸号8、归档/日志/诊断36、开奖按钮2）。
- 表格探针：表宽 342px，本金/赔付列各 78px，`24140.00` `24910.00` `−770.00` 与表头「注数」均 `scrollWidth == clientWidth`（无截断）。
- 溢出扫描：`.nogap` 开/关两态，首屏 flex 容器新增横向溢出项 0。

## 怎么优化
- 后续新增 flex+gap 规则时，需同步在垫片段落补一条 `.nogap` 规则（或把生成脚本挂进测试）。
- 若换内核（Chrome 84+），`.nogap` 自动不挂，垫片整体失效，无需回滚。
