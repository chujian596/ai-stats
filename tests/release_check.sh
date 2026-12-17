#!/bin/bash
# 发版质检：自动部分。用法： bash tests/release_check.sh
set -e
cd "$(dirname "$0")/.."

echo "=== 1/6 语法门禁 ==="
python3 - << 'PY'
import re, pathlib
s = pathlib.Path('app-pro.html').read_text()
open('/tmp/_chk.js','w').write("\n;\n".join(re.findall(r'<script[^>]*>(.*?)</script>', s, re.S)))
print('已抽取脚本 ->', '/tmp/_chk.js')
PY
/opt/nodejs/22/bin/node --check /tmp/_chk.js && echo "语法 OK"

echo "=== 2/6 回归：专业版 + 客户版 107 项金额矩阵 ==="
for f in app-pro.html app.html; do
  python3 tests/coverage_check.py "$f" > /dev/null
  OUT=$(/opt/nodejs/22/bin/node /tmp/_cov.js)
  echo "--- $f ---"
  echo "$OUT" | tail -1
  FAIL=$(echo "$OUT" | grep -c "❌" || true)
  if [ "$FAIL" != "0" ]; then echo "$f 有失败项，禁止发版"; echo "$OUT" | grep "❌"; exit 1; fi
done

echo "=== 3/6 发版硬校验（版本三处一致 + 关键元素不丢） ==="
python3 tests/verify_release.py || { echo "硬校验失败，禁止发版"; exit 1; }

echo "=== 4/6 关键项自检（金额断言） ==="
echo "107 项矩阵已在第 2 步逐项断言，失败即中止"
# 旧客户版三层账用例（client_three_book_qa / client_category_bill_qa）已归档 tests/legacy/：
# 现客户版为 pro-core 内核，旧三层账视图已下线，不再纳入发版门禁。
if grep -q "APP_MODE = 'pro-core'" app.html; then
  echo "客户版当前为专业内核，跳过旧客户版三层账用例（已归档 tests/legacy/）"
fi

echo "=== 5/6 浏览器端到端（QA 116 + 词库 154 + 混搭 4 + 选择对账 55 + 录入金额 38） ==="
python3 tests/browser_gate.py || { echo "浏览器门禁失败，禁止发版"; exit 1; }

echo "=== 6/6 连肖专项（数字连数前缀 + 含马赔率：二3.5/三8/四27） ==="
python3 tests/lx_num_prefix_qa.py || { echo "连肖专项门禁失败，禁止发版"; exit 1; }

echo
echo "自动部分通过。别忘了跑人工项："
echo "  见 tests/RELEASE_CHECKLIST.md 第二段（该弹/不该弹/多选合并/明细合并/其他功能）
  混搭命中/赔付：浏览器执行 tests/settle_mixed.js，要求 4/4 PASS"
