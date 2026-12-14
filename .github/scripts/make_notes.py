#!/usr/bin/env python3
"""生成 ZWRT Release 说明（单机型：plain + full 两个变体共用同一 Release）。

由构建 workflow 的 publish 步骤调用：
- --meta    本变体构建时写出的 meta JSON（版本信息 + 本变体固件 sha256）
- --dist    本变体固件目录（out/）
- --other   另一变体固件目录（reltmp/，从 Release 下载，sha256 现算）

两个变体的 publish 步骤都会调用本脚本（无论谁后跑完，notes 都由最后者统一写入），
版本信息取自 meta JSON，产物与 sha256 覆盖两个变体的全部固件。

用法：
    python3 .github/scripts/make_notes.py \
        --meta out/meta-star_sg350h-plain.json \
        --dist out --other reltmp \
        --device-label SG350H --device star_sg350h \
        --tag zwrt-SG350H-20261214-68d00b7e \
        --upstream fxfall/ZWRT --upstream-ref next --upstream-sha 68d00b7e \
        --run-url https://github.com/.../actions/runs/123 --run-number 7 \
        --output notes.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path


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


def collect_images(args) -> list[dict]:
    """合并两个变体的固件清单：reltmp 现算 + meta JSON（本变体，优先覆盖同名）。"""
    images: list[dict] = []

    other = Path(args.other) if args.other else None
    if other is not None and other.is_dir():
        for p in sorted(other.iterdir()):
            if p.is_file() and p.suffix in (".bin", ".itb"):
                images.append({
                    "name": p.name,
                    "size": p.stat().st_size,
                    "sha256": sha256_of(p),
                })

    meta_path = Path(args.meta) if args.meta else None
    meta = {}
    if meta_path is not None and meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"[warn] 无法解析 {meta_path}: {exc}", file=sys.stderr)

    for img in meta.get("images", []):
        images.append(img)

    # 按文件名去重：同名时以 meta JSON（本变体刚构建的）为准
    seen: dict[str, dict] = {}
    for img in images:
        seen.setdefault(img["name"], img)
    return [seen[k] for k in sorted(seen)]


def main() -> int:
    ap = argparse.ArgumentParser(description="生成 ZWRT Release 说明")
    ap.add_argument("--meta", required=True, help="本变体 meta JSON")
    ap.add_argument("--dist", required=True, help="本变体固件目录")
    ap.add_argument("--other", default="", help="另一变体固件目录（reltmp）")
    ap.add_argument("--device-label", required=True)
    ap.add_argument("--device", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--upstream", default="fxfall/ZWRT")
    ap.add_argument("--upstream-ref", default="next")
    ap.add_argument("--upstream-sha", default="")
    ap.add_argument("--run-url", default="")
    ap.add_argument("--run-number", default="")
    ap.add_argument("--output", default="notes.md")
    args = ap.parse_args()

    dist = Path(args.dist)
    if not dist.is_dir():
        print(f"[error] 目录不存在: {dist}", file=sys.stderr)
        return 1

    images = collect_images(args)
    if not images:
        print("[error] 没有找到任何固件", file=sys.stderr)
        return 1

    meta_path = Path(args.meta)
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}

    zwrt_ver = meta.get("zwrt_version") or "4.0"
    base_ver = meta.get("base_version") or "25.12"
    kernel_ver = meta.get("kernel_version") or "7.3.8"

    assets = "\n".join(f"- `{i['name']}`" for i in images)
    sha_lines = "\n".join(f"{i['sha256']}  {i['name']}" for i in images)

    built_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    run_label = f"run #{args.run_number}" if args.run_number else "本次构建"
    run_link = f"[{run_label}]({args.run_url})" if args.run_url else run_label

    lines: list[str] = []
    lines.append(
        f"**{args.device_label}** ZWRT 固件（plain 上游默认版 + full 含插件版），"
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
    lines.append(f"| 构建时间 | {built_at} |")
    lines.append(f"| 构建 | {run_link} |")
    lines.append("")
    lines.append("### 版本说明")
    lines.append("")
    lines.append(
        f"- 上游分支 `{args.upstream_ref}`（ZWRT {zwrt_ver} / ZFP {zwrt_ver} 架构："
        "`nf_flow_table → fnoffload → npu` 三层硬件加速、ZFP 四分区微码、zte-core 7 包解耦）"
    )
    lines.append(f"- 基线：ImmortalWrt `openwrt-{base_ver}`，内核 Linux {kernel_ver}")
    lines.append("- 源码零改动：仅选择机型（plain）或追加插件（full）")
    lines.append("")
    lines.append("### 插件信息")
    lines.append("")
    lines.append("**plain 版**（默认文件名）：上游默认，无额外插件。")
    lines.append("")
    lines.append("**full 版**（文件名带 `-full` 后缀）额外编入 8 组插件（12 个包）：")
    lines.append("")
    lines.append("- `luci-app-zte-iptv` + `zte-iptv-omcproxy` + `zte-iptv-msd` — ZTE IPTV（二层桥 / fw4 组播代理 / MSD Hub）")
    lines.append("- `luci-app-prism` — 轻量透明代理路由 + NPU TUN 直通")
    lines.append("- `luci-app-flowproxy` — FlowProxy 流量分流")
    lines.append("- `dae` — eBPF 透明代理（内核已启用 BTF）")
    lines.append("- `mcfast` — 组播入口 eBPF 快转")
    lines.append("- `luci-app-lumen` — 轻量纯 C 边缘网关（DNS/DDNS/ACME/TLS 反代/中继）")
    lines.append("- `luci-app-zte-mesh` + `zte-meshd` — 统一 Wi-Fi Mesh / 多 OEM 直接入网 / FTTR 控制器")
    lines.append("- `luci-app-zte-audit` + `zte-audit` — NPU 协调 L7 行为审计（QUICv2 数据面 / SQM mark / 流式快照）")
    lines.append("")
    lines.append("### 产物")
    lines.append("")
    lines.append(assets)
    lines.append("")
    lines.append("`*sysupgrade.bin` 用于网页升级，`*initramfs.itb` 用于 TTL/TFTP 内存引导救砖（仅 plain 版提供）。")
    lines.append("")
    lines.append("### 固件校验（sha256）")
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
    print(f"[ok] 写入 {out}（{len(images)} 个固件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
