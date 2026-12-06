#!/bin/bash
# 深夜/开奖后轻量补抓轮（#455）：只补下期待开料快照并重建待开推荐榜。
# 口径边界：不结算入账、不重算任何历史台账（九肖/杀三/六维/六七肖/改料/crowd/排行/位置），
# 历史已开期保持云端定稿冻结；本脚本仅刷新 sites-current / 名录 / current-recommend 待开视图。
cd "$(dirname "$0")" || exit 1

# 1. 抓下一期快照（脚本自动探测待开期号；失败站分类留待下一轮，不阻塞）
python3 ../snapshot_pull.py || echo "SNAPSHOT_PULL_WARN $(date '+%F %T')"

# 2. 当前票池 → 站点登记 → 站点目录 → 待开推荐榜（待开视图最小闭环）
#    站名由 directory/registry 生成阶段补齐；不跑 enrich_site_names，避免回写历史台账文件。
python3 build_sites_current.py || exit 1
python3 build_site_registry.py || exit 1
python3 build_site_directory.py || exit 1
python3 build_current_recommend.py || exit 1

# 3. 仅待开榜相关文件纳入提交；历史台账不在本脚本写盘范围
FILES="data/sites-current.json
data/site-registry.json
data/site-directory.json
data/current-recommend.json"

git add $FILES 2>/dev/null

CHANGED=$(python3 data_changed.py $FILES)
if [ -n "$CHANGED" ]; then
  echo "变化文件：$(echo $CHANGED | tr '\n' ' ')"
  git -c user.name=bot -c user.email=bot@local commit -q -m "待开榜轻量补抓：$(date '+%Y-%m-%d %H:%M')"
  if git push -q origin main; then
    echo "PUSHED $(date '+%F %T')"
  else
    echo "PUSH_FAILED $(date '+%F %T')"
    exit 1
  fi
else
  git reset -q >/dev/null 2>&1
  echo "NO_CHANGE $(date '+%F %T')"
fi
