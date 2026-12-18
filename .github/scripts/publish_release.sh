#!/usr/bin/env bash
# 把一个变体的 zip 发布到 Release（同机型多变体共用同一 Release）。
# 需要 env：GH_TOKEN, REPO, DEVICE, DEVICE_LABEL, VARIANT, UPSTREAM_SHA, TAG_DATE,
#           CUSTOM_TAG(可空), UPSTREAM, UPSTREAM_REF, RUN_URL, RUN_NUMBER,
#           TAG_PREFIX(可空，默认 zwrt-<DEVICE_LABEL>), RELEASE_TITLE(可空，默认 ZWRT (<DEVICE_LABEL>))
set -euo pipefail

TAG_PREFIX="${TAG_PREFIX:-zwrt-${DEVICE_LABEL}}"
RELEASE_TITLE="${RELEASE_TITLE:-ZWRT (${DEVICE_LABEL})}"

TAG="${CUSTOM_TAG:-}"
if [ -z "$TAG" ]; then
  TAG="${TAG_PREFIX}-${TAG_DATE}-${UPSTREAM_SHA}"
fi
echo "RELEASE_TAG=$TAG" >> "$GITHUB_ENV"

# 标题里省略 tag 前缀，例如 zwrt-SG350H-20261217-7ed52d7 → 20261217-7ed52d7
if [ -n "$TAG_PREFIX" ] && [[ "$TAG" == "${TAG_PREFIX}-"* ]]; then
  SHORT_TAG="${TAG#"${TAG_PREFIX}-"}"
else
  SHORT_TAG="$TAG"
fi

# Release 只上传压缩包：每个变体一个 zip（内含固件、manifest、profiles.json、sha256sums）
FW=$(find out -maxdepth 1 -type f -name '*.zip' | sort)
test -n "$FW" || { echo "::error::未找到固件压缩包"; exit 1; }

if gh release view "$TAG" --repo "$REPO" >/dev/null 2>&1; then
  echo "release $TAG 已存在（另一变体或上次构建已发布），走合并路径"
  gh release upload "$TAG" $FW --repo "$REPO" --clobber
elif gh release create "$TAG" $FW --repo "$REPO" \
  --title "${RELEASE_TITLE} ${SHORT_TAG}" \
  --target main-v2 \
  --latest; then
  echo "release $TAG 已创建"
else
  echo "::warning::create 失败（可能已由另一变体创建），转合并路径"
  gh release upload "$TAG" $FW --repo "$REPO" --clobber
fi

# 清理同一 Release 上本变体的旧散装附件（历史流程发布的 .bin/.itb），避免与 zip 并存
# 只删当前变体：plain 无后缀，其余按 -<VARIANT> 后缀匹配，其它变体资产不动
while read -r asset; do
  [ -n "$asset" ] || continue
  case "$asset" in
    *.bin|*.itb) ;;
    *) continue ;;
  esac
  if [ "$VARIANT" = "plain" ]; then
    case "$asset" in
      *-full.*|*-full-mwan3.*|*-audit.*) continue ;;
    esac
  else
    case "$asset" in
      *-$VARIANT.*) ;;
      *) continue ;;
    esac
  fi
  echo "删除本变体旧散装附件: $asset"
  gh release delete-asset "$TAG" "$asset" --repo "$REPO" --yes
done <<< "$(gh release view "$TAG" --repo "$REPO" --json assets --jq '.assets[].name')"

# 从 Release 拉回全部资产（自己 + 其它变体），notes 按真实资产生成
mkdir -p reltmp
gh release download "$TAG" --repo "$REPO" --dir reltmp --clobber

python3 .github/scripts/make_notes.py \
  --meta "out/meta-${DEVICE}-${VARIANT}.json" \
  --dist out --other reltmp \
  --device-label "$DEVICE_LABEL" --device "$DEVICE" \
  --tag "$TAG" \
  --upstream "$UPSTREAM" --upstream-ref "$UPSTREAM_REF" --upstream-sha "$UPSTREAM_SHA" \
  --run-url "$RUN_URL" --run-number "$RUN_NUMBER" \
  --output notes.md
NOTES=$(cat notes.md)
gh release edit "$TAG" --repo "$REPO" --notes "$NOTES"
echo "https://github.com/${REPO}/releases/tag/$TAG" >> "$GITHUB_STEP_SUMMARY"
