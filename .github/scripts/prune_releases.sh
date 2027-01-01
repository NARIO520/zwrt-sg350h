#!/usr/bin/env bash
# 按 Release 实际发布时间（published_at）保留最新 3 份；可选按 tag 前缀过滤（多机型共用仓库时）。
# 受保护 Release（RELEASE_KEEP_TAGS，空格分隔的 tag 子串，默认 20261229-0202a35）
# 不参与“最新 3 份”的计数，也不会被清理。
# 需要 env：GH_TOKEN, REPO；可选 RELEASE_TAG_PREFIX（如 zwrt-SG350H-）；可选 RELEASE_KEEP_TAGS。
# 注意不能用 created_at：它是目标分支提交时间，同一分支提交多次构建会全部相同。
set -euo pipefail

KEEP_TAGS="${RELEASE_KEEP_TAGS:-20261229-0202a35}"

if [ -n "${RELEASE_TAG_PREFIX:-}" ]; then
  LIST=$(gh api --paginate "repos/${REPO}/releases?per_page=100" \
    --jq ".[] | select(.tag_name | startswith(\"${RELEASE_TAG_PREFIX}\")) | [.published_at // .created_at, .tag_name] | @tsv")
else
  LIST=$(gh api --paginate "repos/${REPO}/releases?per_page=100" \
    --jq '.[] | [.published_at // .created_at, .tag_name] | @tsv')
fi

# 剔除受保护 Release：它们不参与保留计数，也不会被删除
LIST=$(printf '%s\n' "$LIST" | awk -v keep="$KEEP_TAGS" '
  BEGIN { n = split(keep, a, " ") }
  {
    for (i = 1; i <= n; i++) if (a[i] != "" && index($0, a[i]) > 0) next
    print
  }')

printf '%s\n' "$LIST" | LC_ALL=C sort -r | tail -n +4 | cut -f2 | while read -r tag; do
  [ -n "$tag" ] || continue
  if ! gh release view "$tag" --repo "$REPO" >/dev/null 2>&1; then
    echo "  skip $tag（Release 已不存在）"
    continue
  fi
  echo "删除旧 Release: $tag"
  if gh release delete "$tag" --repo "$REPO" --yes; then
    enc="${tag//\//%2F}"
    if gh api -X DELETE "repos/${REPO}/git/refs/tags/${enc}" >/dev/null 2>&1; then
      echo "  已删除 Release 与 tag ref: $tag"
    else
      echo "  已删除 Release；tag ref $tag 不存在或无法删除（无害）"
    fi
  else
    echo "::warning::删除 Release 失败: $tag（可能权限不足或 API 限流），下次运行会重试"
  fi
done
echo "清理完成：${RELEASE_TAG_PREFIX:-全部} 保留最新 3 份 Release（受保护: ${KEEP_TAGS}）"
