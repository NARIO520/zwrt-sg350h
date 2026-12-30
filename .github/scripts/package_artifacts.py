#!/usr/bin/env python3
"""把 out/ 下的固件、manifest、profiles.json 打成一个 zip，并写出 meta JSON。

用法（在 ZWRT 源码目录下）：
    python3 ../.github/scripts/package_artifacts.py --out ../out --device star_sg350h --variant plain

打包成功后，meta 的 images 记录 zip 的名称、大小与 sha256（与 Release 实际资产一致）。
版本号等构建信息从环境变量读取（ZWRT_VER / BASE_VER / KERNEL_VER / UPSTREAM / UPSTREAM_REF / UPSTREAM_SHA）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="打包固件 zip 并写入 meta")
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", required=True)
    ap.add_argument("--variant", required=True)
    args = ap.parse_args()

    out = Path(args.out)
    files = sorted(
        p for p in out.iterdir()
        if p.is_file() and (p.suffix in (".bin", ".itb", ".manifest") or p.name == "profiles.json")
    )
    ups = [p for p in files if p.suffix == ".bin" and "sysupgrade" in p.name]
    if not ups:
        raise SystemExit("error: 未找到 sysupgrade 固件")
    if len(ups) != 1:
        raise SystemExit("error: sysupgrade 固件应唯一，实际为: " + ", ".join(p.name for p in ups))

    # 按最终文件名重新生成 sha256sums（full / audit 固件已加后缀，原 sha256sums 对不上）
    sums = [f"{sha256_of(p)}  {p.name}" for p in files]
    sums_path = out / "sha256sums"
    sums_path.write_text("\n".join(sums) + "\n", encoding="utf-8")
    files.append(sums_path)

    zip_path = out / (ups[0].stem + ".zip")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, arcname=p.name)
    print(f"created {zip_path.name}: {zip_path.stat().st_size} bytes")
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            print(f"  {info.filename}  {info.file_size} bytes")

    images = []
    for p in sorted(out.glob("*.zip")):
        images.append({
            "name": p.name,
            "size": p.stat().st_size,
            "sha256": sha256_of(p),
        })
    meta = {
        "device": args.device,
        "variant": args.variant,
        "upstream": os.environ.get("UPSTREAM", "fxfall/ZWRT"),
        "upstream_ref": os.environ.get("UPSTREAM_REF", "master"),
        "upstream_sha": os.environ.get("UPSTREAM_SHA", ""),
        "zwrt_version": os.environ.get("ZWRT_VER", ""),
        "base_version": os.environ.get("BASE_VER", ""),
        "kernel_version": os.environ.get("KERNEL_VER", ""),
        "images": images,
    }
    meta_path = out / f"meta-{args.device}-{args.variant}.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {meta_path.name}: {len(images)} zip(s)")
    print(json.dumps(meta, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
