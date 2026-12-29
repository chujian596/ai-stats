# F-356 会员管理：写权限真探测（无损）+ 支持 gho_ 密钥（admin 58.15）

## 背景
用户填了两把 `github_pat_`（第一把来自 `.diag-pat`，第二把来自家族系统云桥配置），都说「生成的码上传不了云端、生效不了」。

## 实测结论（2026-12-29）
- 这两把 fine-grained PAT 对 `chujian596/ai-stats` 的 `GET /repos` 返回 `permissions.push = true`，但真正 `PUT /contents/members.json` 返回 **403 Resource not accessible by personal access token** → **只读，不能写**。
- 说明 F-354 用 `permissions.push` 做自检会「假阳性」，告诉用户"能写"却仍然 403。
- 本机 `gho_`（gh CLI OAuth，scopes 含 repo）实测可写：假 sha PUT 返回 409 `members.json does not match`。
- 云端 members.json 的 `updated` 仍是 2026-12-24，7 位客户，证明用户几天来的新建/删除确实一条都没写进去。

## 改法（admin58.html / admin.html 同构）
1. **写权限改为真探测**：对 `members.json` 发一次带假 sha(`0`×40) 的 PUT：
   - 401/403 → 只读
   - 409/422/400 → 可写（sha 对不上，文件不动）
   - 200/201 → 可写（不应发生）
   该探测**不新建文件、不改云端内容**（第一次试过对不存在路径做探测，GitHub 会真的创建文件，已删除并废弃该做法）。
2. 探测结果优先于 `permissions.push`（后者仅在探测结果不明时作参考）。
3. 密钥前缀校验放宽到 `github_pat_ / ghp_ / gho_`，输入框 placeholder 同步。
4. 版号 admin 58.14 → 58.15。

## 质检
- `pw_admin.py`（重写为干净路由）：只读(PUT 403) → `__patCanWrite=false`、红条「这个密钥只能读…」、设置页「只读，改不了云端」；可写(PUT 409) → `__patCanWrite=true`、红条「已连接云端 · 改动立即生效」；两例 JS 错误 0。
- 真 API 探测（无损）：`.diag-pat` → 403 判只读；`gho_` → 409 判可写，与预期一致。

## 附带：新增授权码
云端 members.json 新增 1 位：`978…→ bde6fcbcfd416f19`（note「新授权 2026-12-29」· 月费 · 到期 2027-01-28），客户数 7 → 8。
对应授权码见对话（D 开头 9 位，明文码只在用户手上，云端只存指纹）。

## 给用户的结论
手上两把 `github_pat_` 都是**只读**，必须换：
- 快：用 gh CLI 那把 `gho_`（58.15 起可填，已实测可写）
- 稳：GitHub 生成经典 PAT（勾 repo），或 fine-grained 里把 Contents 明确设为 Read and write
