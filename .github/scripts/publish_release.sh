#!/usr/bin/env bash
# 把 out/ 下的全部变体 zip 一次发布到 Release（同机型多变体共用同一 Release）。
# 合并工作流后 publish job 只跑一次：out/ 里只有本次成功变体的产物，
# notes 由 make_notes.py 按实际存在的资产动态生成（某变体失败时只描述成功的变体）。
# 需要 env：GH_TOKEN, REPO, DEVICE, DEVICE_LABEL, UPSTREAM_SHA, TAG_DATE,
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
  echo "release $TAG 已存在（此前发布过），走合并路径"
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

# 本次发布涉及的变体（由 zip 文件名后缀推断）
ZIP_VARIANTS=$(for z in $FW; do
  base=$(basename "$z" .zip)
  case "$base" in
    *-full-mwan3) echo full-mwan3 ;;
    *-audit) echo audit ;;
    *-full) echo full ;;
    *) echo plain ;;
  esac
done | sort -u)
echo "本次发布变体: $(echo $ZIP_VARIANTS)"

# 清理同一 Release 上旧流程遗留的散装附件（.bin/.itb），避免与 zip 并存
# 只删本次发布的变体：plain 无后缀，其余按 -<variant>. 后缀匹配，其它变体资产不动
while read -r asset; do
  [ -n "$asset" ] || continue
  case "$asset" in
    *.bin|*.itb) ;;
    *) continue ;;
  esac
  av="plain"
  case "$asset" in
    *-full-mwan3.*) av=full-mwan3 ;;
    *-audit.*) av=audit ;;
    *-full.*) av=full ;;
  esac
  if printf '%s\n' "$ZIP_VARIANTS" | grep -qx "$av"; then
    echo "删除本变体旧散装附件: $asset"
    gh release delete-asset "$TAG" "$asset" --repo "$REPO" --yes
  fi
done <<< "$(gh release view "$TAG" --repo "$REPO" --json assets --jq '.assets[].name')"

# 清理已下线旧变体（audit / full-mwan3）遗留的 zip：现在工作流只构建 plain / full
while read -r asset; do
  [ -n "$asset" ] || continue
  case "$asset" in
    *-audit.zip|*-full-mwan3.zip)
      echo "删除已下线旧变体附件: $asset"
      gh release delete-asset "$TAG" "$asset" --repo "$REPO" --yes ;;
  esac
done <<< "$(gh release view "$TAG" --repo "$REPO" --json assets --jq '.assets[].name')"

# 从 Release 拉回全部资产（自己刚上传的 + 之前已存在的），notes 按真实资产生成
mkdir -p reltmp
gh release download "$TAG" --repo "$REPO" --dir reltmp --clobber

# 取一份产物 meta（多份内容一致，仅用于版本号等字段，缺省走 make_notes 默认值）
META=""
for m in out/meta-"${DEVICE}"-*.json; do
  if [ -f "$m" ]; then META="$m"; break; fi
done
if [ -z "$META" ]; then
  META="out/meta-${DEVICE}-missing.json"
  echo "::warning::未找到 out/meta-${DEVICE}-*.json，版本信息将使用默认值"
fi

python3 .github/scripts/make_notes.py \
  --meta "$META" \
  --dist out --other reltmp \
  --device-label "$DEVICE_LABEL" --device "$DEVICE" \
  --tag "$TAG" \
  --upstream "$UPSTREAM" --upstream-ref "$UPSTREAM_REF" --upstream-sha "$UPSTREAM_SHA" \
  --run-url "$RUN_URL" --run-number "$RUN_NUMBER" \
  --output notes.md
NOTES=$(cat notes.md)
gh release edit "$TAG" --repo "$REPO" --notes "$NOTES"
echo "https://github.com/${REPO}/releases/tag/$TAG" >> "$GITHUB_STEP_SUMMARY"
