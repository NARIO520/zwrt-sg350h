# zwrt-sg350h

GitHub Actions 在线编译 [fxfall/ZWRT](https://github.com/fxfall/ZWRT) 的 **STAR SG350H**（STAR SG350H / SG351 / SG350 v1.1）固件。

**纯上游编译**：直接克隆上游 `next`（v4.0 分支），不打补丁、不注入 `files/`、不改任何源码，仅通过 `.config` 选择目标与软件包。

## 机型信息

| 项 | 值 |
|---|---|
| Target | `zte / zx279133` |
| Profile | `DEVICE_star_sg350h` |
| SoC | ZX279133（双核 A53）/ 512 MiB |
| 网口 | 10G XG-PON / 10G-EPON 光口 + 1× 2.5G + 3× 1G + USB |
| 架构 | `aarch64_cortex-a53` |

## 三个构建版本

| 工作流 | 内容 | Release tag |
|---|---|---|
| `Build ZWRT SG350H` | 上游默认配置（plain） | `zwrt-SG350H-<上游提交日期>-<sha>` |
| `Build ZWRT SG350H audit (2 plugins)` | plain 基础 + 仅追加审计插件（audit） | `zwrt-SG350H-<上游提交日期>-<sha>`（与其它变体共用） |
| `Build ZWRT SG350H full (12 plugins)` | 额外编入 8 组插件（full） | `zwrt-SG350H-<上游提交日期>-<sha>`（与其它变体共用） |

三套固件**合并发布到同一个 Release**：plain 为原名，audit 版文件名带 `-audit` 后缀，full 版文件名带 `-full` 后缀，可按需选刷。

**audit 版** = plain 配置 + 仅 `luci-app-zte-audit` + `zte-audit` 这 1 组 2 个包（配置里除这两个包外与 plain 完全一致；不生成 `initramfs.itb`，编译后校验 manifest 中包含这两个包，缺一即失败）。

**full 版额外编入的 8 组插件**（12 个包，都是上游树内置包，无 feed、无源码改动）：

- `luci-app-zte-iptv` + `zte-iptv-omcproxy` + `zte-iptv-msd` — ZTE IPTV（二层桥 / 组播代理 / MSD Hub）
- `luci-app-prism` — 轻量透明代理 + NPU TUN 直通
- `luci-app-flowproxy` — 流量分流
- `dae` — eBPF 透明代理
- `mcfast` — 组播入口 eBPF 快转
- `luci-app-lumen` — 轻量纯 C 边缘网关（DNS/DDNS/ACME/TLS 反代/中继）
- `luci-app-zte-mesh` + `zte-meshd` — 统一 Wi-Fi Mesh / 多 OEM 直接入网 / FTTR 控制器
- `luci-app-zte-audit` + `zte-audit` — NPU 协调 L7 行为审计（QUICv2 数据面 / SQM mark / 流式快照）

full 版为支持 eBPF 额外启用宿主 LLVM 工具链与内核 `CONFIG_KERNEL_DEBUG_INFO_BTF=y`；
编译后会校验 manifest 中 12 个包全部进镜像、内核 BTF 已落地，缺一即失败。

## 触发方式

- **Actions → 选对应工作流 → Run workflow**
- 编译成功后**自动发布到 Releases**（tag 见上表），同名 tag 重复构建会覆盖资产
- `tag` 输入可选：留空自动生成（日期取上游 commit 的 UTC 日期，plain / audit / full 无论如何排队都得到同一个 tag），填了则用你的 tag
- 修改 `.md` 或工作流文件本身不会触发构建
- plain / audit / full 的**发布阶段共享并发锁串行执行**：先完成的一方先建 Release，后完成的一方在锁内下载 Release 现有资产、合并生成 notes 再写回，避免互相覆盖；只保留最新 **3 份** Release（按 Release 实际发布时间清理，自定义 tag 的 Release 也计入）

## 产物

同时出现在 **Releases** 和 Actions artifact（保留 30 天）里，**每个变体一个压缩包（`*.zip`）**：

- `*squashfs-sysupgrade.zip` / `*squashfs-sysupgrade-audit.zip` / `*squashfs-sysupgrade-full.zip` — 网页升级（保留配置刷写）；audit 版带 `-audit` 后缀，full 版带 `-full` 后缀
  - 压缩包内含：`*squashfs-sysupgrade*.bin`、`*initramfs.itb`（**仅 plain 版提供**，audit / full 版不含）、`*.manifest`、`profiles.json`、`sha256sums`
- 解压后在该目录执行 `sha256sum -c sha256sums` 即可校验固件、manifest 与 profiles.json（`sha256sums` 按最终文件名重新生成）

Release notes 含版本说明（ZWRT 版本 / ImmortalWrt 基线 / 内核）、插件信息（plain 无额外插件、audit 含 2 个审计包、full 含 8 组共 12 个包，按实际发布的变体动态生成）与压缩包 sha256 校验值。

Actions artifact 名为 `zwrt-SG350H-{plain,audit,full}-<上游短 SHA>`，Release tag 为 `zwrt-SG350H-<上游提交日期>-<上游短 SHA>`。

## 刷机红线

TTL 刷机教程与分区说明见上游 [`docs/README.md`](https://github.com/fxfall/ZWRT/blob/next/docs/README.md)。
本仓库只负责编译，**不保证**任何机型的刷机安全性；SG350H 在上游文档中标注已实测（免改 U-Boot 环境变量），其余机型以各自刷机文档为准。

## 注意

- 免费 runner（2 核 / 14 GB 可用）单次编译约 1–1.5 小时，`timeout-minutes: 355`。
- `dl/` 与 `.ccache` 均做了 actions/cache（ccache 上限 2G，plain / audit / full 共享同机型缓存），第二次起编译明显变快；发布阶段会自动清理旧缓存，按分组各保留最新 1 份（`dl` 按机型+变体、`ccache` 按机型）。
- 本仓库不保存任何账号密码，属于纯公开构建配置。

## 补发 Release

若某次构建成功但发布步骤失败/被跳过，用 `Backfill release from artifact` 工作流：
需填写 4 个必填项：该次 run 的 **run id**（不是 run number）、Release tag、机型展示名 `device_label`（如 `SG350H`）、机型代号 `device`（如 `star_sg350h`），runner 会把那次 artifact 直接发成 Release。
上游 `sha` / 版本号优先取自产物里的 meta JSON；若目标 Release 已存在，会先拉取其现有资产再重写 notes，不会丢掉另一变体的记录（发布锁与常规构建共用，避免并发写）。
