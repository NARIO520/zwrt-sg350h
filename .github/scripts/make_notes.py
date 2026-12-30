#!/usr/bin/env python3
"""生成 ZWRT Release 说明（单机型：plain / full 变体共用同一 Release）。

由构建 workflow 的 publish 步骤调用（合并工作流后一次发布全部已成功变体）：
- --meta    产物目录中任一变体的 meta JSON（仅用于版本号等字段）
- --dist    本次发布的产物目录（out/，含所有成功变体的 zip，优先级最高，sha256 现算）
- --other   从 Release 拉回的全部资产目录（reltmp/ 或 existing/，按文件名补齐缺失项）

notes 按 --dist 与 --other 中实际存在的资产动态生成：
全部变体都成功时覆盖全部变体，只有部分变体成功时只描述成功的变体。

用法：
    python3 .github/scripts/make_notes.py \
        --meta out/meta-star_sg350h-plain.json \
        --dist out --other reltmp \
        --device-label SG350H --device star_sg350h \
        --tag zwrt-SG350H-20261214-68d00b7e \
        --upstream fxfall/ZWRT --upstream-ref master --upstream-sha 68d00b7e \
        --run-url https://github.com/.../actions/runs/123 --run-number 7 \
        --output notes.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import zipfile
from pathlib import Path

PLUGIN_GROUPS = [
    "`luci-app-zte-iptv` + `zte-iptv-omcproxy` + `zte-iptv-msd` — ZTE IPTV（二层桥 / fw4 组播代理 / MSD Hub）",
    "`luci-app-prism` — 轻量透明代理路由 + NPU TUN 直通",
    "`luci-app-flowproxy` — FlowProxy 流量分流",
    "`mcfast` — 组播入口 eBPF 快转",
    "`luci-app-lumen` — 轻量纯 C 边缘网关（DNS/DDNS/ACME/TLS 反代/中继）",
    "`luci-app-zmesh` + `zmeshd` + `zmeshd-ir` + `zmesh-ctl` — ZMesh 控制面（原厂/零注入 EasyMesh / AiMesh / QWRT 纳管 / FTTR 零配置）",
    "`luci-app-zte-oc` — ZX279133 NPU / CCI / NPPT 频率调节（运行时超频，带 20 秒确认/回滚与开机崩溃哨兵）",
    "`luci-app-zte-audit` + `zte-audit` — NPU 协调 L7 行为审计（QUICv2 数据面 / SQM mark / 流式快照）",
]


def human_size(num: int) -> str:
    units = ["B", "KiB", "MiB", "GiB"]
    value = float(num)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.2f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{num} B"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(name: str) -> str:
    """按文件名后缀判断变体（zip / bin / itb 通用）。"""
    stem = name
    for ext in (".zip", ".bin", ".itb"):
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break
    for suffix, variant in (("-full-mwan3", "full-mwan3"), ("-full", "full"), ("-audit", "audit")):
        if stem.endswith(suffix):
            return variant
    return "plain"


def scan_dir(directory: Path) -> list[dict]:
    """扫描目录下的产物并现算大小与 sha256。

    优先识别压缩包（每个变体一个 zip）；目录里没有 zip 时退回散装固件（兼容旧 Release）。
    """
    images: list[dict] = []
    if not directory.is_dir():
        return images
    zips = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix == ".zip")
    if zips:
        for p in zips:
            contents: list[str] = []
            try:
                with zipfile.ZipFile(p) as zf:
                    contents = sorted(zf.namelist())
            except zipfile.BadZipFile:
                pass
            images.append({
                "name": p.name,
                "size": p.stat().st_size,
                "sha256": sha256_of(p),
                "contents": contents,
            })
        return images
    for p in sorted(directory.iterdir()):
        if p.is_file() and p.suffix in (".bin", ".itb"):
            images.append({
                "name": p.name,
                "size": p.stat().st_size,
                "sha256": sha256_of(p),
            })
    return images


def collect_images(dist: Path, other: Path | None, meta: dict) -> list[dict]:
    """合并固件清单。

    优先级：--dist（本变体刚构建的固件，现算 sha256）> meta JSON 里的 images
    （仅当 dist 为空时兜底）> --other（Release 上另一变体的旧资产，只补缺失文件名）。
    同名固件永远以本地刚构建的为准。
    """
    images: dict[str, dict] = {}

    local = scan_dir(dist)
    if not local:
        local = list(meta.get("images", []))
    for img in local:
        images[img["name"]] = img

    if other is not None:
        for img in scan_dir(other):
            images.setdefault(img["name"], img)

    return [images[k] for k in sorted(images)]


def main() -> int:
    ap = argparse.ArgumentParser(description="生成 ZWRT Release 说明")
    ap.add_argument("--meta", required=True, help="本变体 meta JSON")
    ap.add_argument("--dist", required=True, help="本变体固件目录（out/）")
    ap.add_argument("--other", default="", help="另一变体固件目录（reltmp/ 或 existing/）")
    ap.add_argument("--device-label", required=True)
    ap.add_argument("--device", required=True)
    ap.add_argument("--tag", required=True, help="Release tag（写入说明表格）")
    ap.add_argument("--upstream", default="fxfall/ZWRT")
    ap.add_argument("--upstream-ref", default="master")
    ap.add_argument("--upstream-sha", default="")
    ap.add_argument("--run-url", default="")
    ap.add_argument("--run-number", default="")
    ap.add_argument("--output", default="notes.md")
    args = ap.parse_args()

    dist = Path(args.dist)
    if not dist.is_dir():
        print(f"[error] 目录不存在: {dist}", file=sys.stderr)
        return 1

    meta_path = Path(args.meta)
    meta: dict = {}
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"[warn] 无法解析 {meta_path}: {exc}", file=sys.stderr)

    other = Path(args.other) if args.other else None
    images = collect_images(dist, other, meta)
    if not images:
        print("[error] 没有找到任何固件", file=sys.stderr)
        return 1

    variants = {classify(i["name"]) for i in images}
    has_full = "full" in variants
    has_plain = "plain" in variants
    variant_names: list[str] = []
    if has_plain:
        variant_names.append("plain 上游默认 + 审计 2 包 + 频率调节")
    if has_full:
        variant_names.append("full 含插件版")
    variant_desc = " + ".join(variant_names)

    zwrt_ver = meta.get("zwrt_version") or "4.0"
    base_ver = meta.get("base_version") or "25.12"
    kernel_ver = meta.get("kernel_version") or "7.3.10"

    assets = "\n".join(
        f"- `{i['name']}`（{human_size(i['size'])}）"
        + ("\n  - 内含：" + "、".join(f"`{c}`" for c in i["contents"]) if i.get("contents") else "")
        for i in images
    )
    sha_lines = "\n".join(f"{i['sha256']}  {i['name']}" for i in images)

    built_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M 北京时间")
    run_label = f"run #{args.run_number}" if args.run_number else "本次构建"
    run_link = f"[{run_label}]({args.run_url})" if args.run_url else run_label

    lines: list[str] = []
    lines.append(
        f"**{args.device_label}** ZWRT 固件（{variant_desc}），"
        f"纯编译上游 [`{args.upstream}`](https://github.com/{args.upstream})，未对源码做任何修改。"
    )
    lines.append("")
    lines.append("| 项目 | 内容 |")
    lines.append("|---|---|")
    lines.append(
        f"| 上游 | [`{args.upstream}`](https://github.com/{args.upstream}) "
        f"`{args.upstream_sha}`（分支 `{args.upstream_ref}`） |"
    )
    lines.append(f"| 版本 | ZWRT {zwrt_ver} · ImmortalWrt {base_ver} · Linux {kernel_ver} |")
    lines.append(f"| 设备 | `{args.device}` |")
    lines.append(f"| Release | `{args.tag}` |")
    lines.append(f"| 构建时间 | {built_at} |")
    lines.append(f"| 构建 | {run_link} |")
    lines.append("")
    lines.append("### 版本说明")
    lines.append("")
    if args.upstream_ref in ("master", "nnp"):
        branch_desc = (
            f"- 上游分支 `{args.upstream_ref}`（ZWRT {zwrt_ver} · NNP 原生 NPU 可编程微码架构："
            "全开源 `nnp.bin` 微码 + 单体 `kmod-nnp` 驱动，"
            "`nf_flow_table → direct-FT v5` 三层硬件加速）"
        )
    else:
        branch_desc = (
            f"- 上游分支 `{args.upstream_ref}`（ZWRT {zwrt_ver} / ZFP {zwrt_ver} 架构："
            "`nf_flow_table → fnoffload → npu` 三层硬件加速、ZFP 四分区微码、zte-core 7 包解耦）"
        )
    lines.append(branch_desc)
    lines.append(f"- 基线：ImmortalWrt `openwrt-{base_ver}`，内核 Linux {kernel_ver}")
    lines.append("- 源码零改动：仅选择机型并追加审计与频率调节（plain 3 个包）或追加插件（full 14 个包）")
    lines.append("")
    lines.append("### 插件信息")
    lines.append("")
    if has_plain:
        lines.append("**plain 版**（默认文件名）：上游默认 + 审计插件 + 频率调节（3 个包）：")
        lines.append("")
        lines.append(f"- {PLUGIN_GROUPS[-2]}")
        lines.append(f"- {PLUGIN_GROUPS[-1]}")
        lines.append("")
    if has_full:
        lines.append("**full 版**（文件名带 `-full` 后缀）额外编入 8 组插件（14 个包）：")
        lines.append("")
        lines.extend(f"- {g}" for g in PLUGIN_GROUPS)
        lines.append("")
    if not has_plain:
        lines.append("> 本次 Release 暂未包含 plain 版固件（plain 构建可能尚未完成或失败）。")
        lines.append("")
    if not has_full:
        lines.append("> 本次 Release 暂未包含 full 版固件（full 构建可能尚未完成或失败）。")
        lines.append("")
    lines.append("### 产物")
    lines.append("")
    lines.append(assets)
    lines.append("")
    lines.append('每个版本（变体）打成一个压缩包，内含固件、`manifest`、`profiles.json` 与 `sha256sums`；解压后可在该目录执行 `sha256sum -c sha256sums` 校验。')
    lines.append("`*sysupgrade.bin` 用于网页升级，`*initramfs.itb` 用于 TTL/TFTP 内存引导救砖（仅 plain 版提供，full 版不含）。")
    lines.append("")
    lines.append("### 压缩包校验（sha256）")
    lines.append("")
    lines.append("```bash")
    lines.append(sha_lines)
    lines.append("```")
    lines.append("")
    lines.append(
        f"刷机前请阅读上游 [docs/README.md](https://github.com/{args.upstream}"
        f"/blob/{args.upstream_ref}/docs/README.md) 的分区红线。"
    )
    lines.append("")
    lines.append(
        "> 注：feeds pin 完全沿用上游 feeds.conf.default，不做任何改写；"
        "构建前会预检所有 feed pin 提交的可达性，不可达则提前失败（保持纯上游编译）。"
    )
    lines.append("")

    out = Path(args.output)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"[ok] 写入 {out}（{len(images)} 个产物）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
