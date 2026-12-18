#!/usr/bin/env python3
"""清理旧 actions/cache，按分组各保留最新 1 份。

分组规则：去掉缓存 key 末尾的 run_id。
- zwrt-dl-<device>-<variant>-<run_id>   → 按机型+变体分组
- zwrt-ccache-<device>-<run_id>          → 按机型分组
用法：python3 .github/scripts/prune_caches.py <owner/repo>（需要环境变量 GH_TOKEN）
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request


def main() -> int:
    repo = sys.argv[1]
    token = os.environ["GH_TOKEN"]
    base = f"https://api.github.com/repos/{repo}"

    def req(url: str, method: str = "GET"):
        r = urllib.request.Request(url, method=method, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(r, timeout=30) as resp:
            body = resp.read().decode()
        return json.loads(body) if body else None

    caches = []
    page = 1
    while True:
        data = req(f"{base}/actions/caches?per_page=100&page={page}")
        items = data.get("actions_caches", [])
        caches.extend(items)
        if len(items) < 100 or len(caches) >= data.get("total_count", 0):
            break
        page += 1

    groups: dict[str, list[dict]] = {}
    for c in caches:
        if not c["key"].startswith(("zwrt-dl-", "zwrt-ccache-")):
            continue
        group = re.sub(r"-\d+$", "", c["key"])
        groups.setdefault(group, []).append(c)

    deleted = kept = 0
    for group, items in groups.items():
        items.sort(key=lambda c: c["created_at"], reverse=True)
        keep = items[0]["id"]
        for c in items:
            if c["id"] == keep:
                kept += 1
                continue
            try:
                req(f"{base}/actions/caches/{c['id']}", method="DELETE")
                print(f"deleted {c['key']} ({c['size_in_bytes'] / 1048576:.0f} MB)")
                deleted += 1
            except Exception as e:
                print(f"skip {c['key']}: {e}")
    print(f"cache prune done: kept={kept} deleted={deleted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
