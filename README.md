# zwrt-sg350h

GitHub Actions 在线编译 [fxfall/ZWRT](https://github.com/fxfall/ZWRT) 的 **STAR SG350H**（STAR SG350H / SG351 / SG350 v1.1）固件。

**纯上游编译**：直接克隆上游 `master`，不打补丁、不注入 `files/`、不改任何源码，只用 `.config` 三行目标选择。

## 机型信息

| 项 | 值 |
|---|---|
| Target | `zte / zx279133` |
| Profile | `DEVICE_star_sg350h` |
| SoC | ZX279133（双核 A53）/ 512 MiB |
| 网口 | 10G XG-PON / 10G-EPON 光口 + 1× 2.5G + 3× 1G + USB |
| 架构 | `aarch64_cortex-a53` |

## 触发方式

- **Actions → Build ZWRT SG350H → Run workflow**
- 编译成功后**自动发布到 Releases**（tag 形如 `zwrt-SG350H-20261204-1a2b3c4`），同名 tag 重复构建会覆盖资产
- `tag` 输入可选：留空自动生成，填了则用你的 tag
- 修改 `.md` 或工作流文件本身不会触发构建

## 产物

同时出现在 **Releases** 和 Actions artifact（保留 30 天）里：

- `*squashfs-sysupgrade.bin` — 网页升级（保留配置刷写）
- `*initramfs.itb` — 内存引导（TTL / TFTP 救砖用）
- `sha256sums`、`*manifest`、`profiles.json`

产物名带上游短 SHA，例如 `zwrt-SG350H-1a2b3c4`。

## 刷机红线

TTL 刷机教程与分区说明见上游 [`docs/README.md`](https://github.com/fxfall/ZWRT/blob/master/docs/README.md)。
本仓库只负责编译，**不保证**任何机型的刷机安全性；带 Wi-Fi 的 PON 机型在上游仍标注「未实机验证」。

## 注意

- 免费 runner（2 核 / 14 GB 可用）单次编译约 1–1.5 小时，`timeout-minutes: 355`。
- `dl/` 目录做了 actions/cache，第二次起编译明显变快。
- 本仓库不保存任何账号密码，属于纯公开构建配置。

## 补发 Release

若某次构建成功但发布步骤失败/被跳过，用 `Backfill release from artifact` 工作流：
填入该次 run 的 **run id**（不是 run number）和 tag，runner 会把那次 artifact 直接发成 Release。
