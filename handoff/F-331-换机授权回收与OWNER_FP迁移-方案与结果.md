# F-331 换机授权回收与 OWNER_FP 迁移（方案与结果）

日期：2026-12-24
角色：MainAgent（云端）
触发：用户换新机（码 D780A7275FBD28A02 / 指纹 41c40742f50851bc），原机小米17 Pro Max 已出售并恢复出厂。

## 一、做什么

1. members.json 删除旧机指纹 `780a7275fbd28a02`（原备注"老X 本机"，年费至 2036-12-28）。
2. whitelist.json 同步删除该指纹（原白名单兜底放行会导致"删了会员记录也能进"）。
3. OWNER_FP（本机免授权白名单）由 `['780a7275fbd28a02','e5690e7d2be068d2']` 改为 `['41c40742f50851bc','e5690e7d2be068d2']`，涉及 `app-pro.html`、`app.html`、`index.html`。
4. members.json 新增新机记录：`41c40742f50851bc` / 年费 / 2036-12-28 / 备注"老X 新机·VOVI X6"。

## 二、为什么

- 旧机已出售，但旧指纹同时存在于 members.json、whitelist.json、OWNER_FP 三处放行名单，买家重装 App 输入旧码即可继续使用；OWNER_FP 更会绕过会员表直接免授权。
- 旧机 localStorage 内保存授权码明文与历史订单账本，存在客户名/金额泄露面；远程无法清除，只能在准入层作废。
- 因此准入回收要三处同改，只删 members.json 不生效。

## 三、怎么做

- 用 Python 读改写两个 JSON（保留原有缩进结构与中文），逐处打印剩余指纹清单核对。
- OWNER_FP 三处网页字符串精确替换，替换后计数 1 处/文件。
- 版本：pro `v61.64-Pro → v61.65-Pro`，client `v61.57 → v61.58`，`version.txt` / `version-client.txt` 同步（不改壳，不重打 APK）。
- 发布：git 提交指定文件 + 重建 `/tmp/pages-aistats` 后 wrangler pages deploy，GH Pages 与 CF Pages 双端。

## 四、怎么优化 / 后续

- 白名单（whitelist.json）里仍保留 6 个客户指纹（测试号、罗亚、叶、罗亚2/3/4）：它作为兜底放行名单，会让过期客户绕过 members.json，建议后续评估是否只保留 members.json 一处权威。
- `android-webview/assets/shell.html` 的 OWNER_FP 仍是旧指纹，属壳代码，按约定攒到下次出包一并改并重打包；在此之前远程页面三处已生效。
- 以后再换机：只需报设备码，按同流程"新指纹入 members + OWNER_FP 换新 + 旧指纹三处删除"。

## 五、质检结果

| 项 | 结果 |
|---|---|
| pro 全矩阵门禁（tests/browser_gate.py, APP_PAGE=app-pro.html） | 624/624 通过 |
| client 全矩阵门禁（APP_PAGE=app.html） | 624/624 通过 |
| 授权断言（浏览器内实算 fpOf） | pro/client 均 PASS：新机指纹=41c40742f50851bc 且 isOwner 为真；旧指纹不在 OWNER_FP |
| members.json 剩余指纹 | 6 个客户 + 新机，旧机已移除 |
| whitelist.json 剩余指纹 | 6 个客户，旧机已移除 |

## 六、依据

- `fpOf(code) = sha256('ai-stats|' + 大写去非字母数字).substring(0,16)`（app-pro.html ≈2506 行）。
- 准入判定：`isOwnerDevice()` 走 OWNER_FP；否则查 MEMBERS，MEMBERS 不可用时回落 whitelistActive + DEVICE_WHITELIST。
- 偏好：换机授权由助手按指纹登记并双端发布；资料/授权类数据变动必须 GH 与 CF 同步。
