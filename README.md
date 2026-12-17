# embedded-firmware-style

面向 Codex 的通用嵌入式 C/C++ 开发技能，适用于从零编写模块、移植驱动、维护已有工程和排查故障。没有指定芯片时，可以先完成可独立验证的逻辑。已有项目沿用实际 SDK、目录结构和构建方式。

## Windows 快速开始

[下载完整仓库](https://github.com/zhu987655-create/skill/archive/refs/heads/main.zip)，解压外层 ZIP。保留同一版本的 [发布清单](manifest.json)、清单指定的内部 ZIP、脚本和 `tools/` 目录。

| 需求 | 双击运行 | 环境 |
| --- | --- | --- |
| 首次使用、添加个人规则、应用补丁或切换新版 | [Update-Embedded-Firmware.cmd](Update-Embedded-Firmware.cmd) | Python 3.9+，只需标准库 |
| 恢复上次变更之前的文件 | [Rollback-Embedded-Firmware.cmd](Rollback-Embedded-Firmware.cmd) | Python 3.9+，需要已有历史快照 |
| 只安装或验证未改动的基础版 | [Install-Embedded-Firmware.cmd](Install-Embedded-Firmware.cmd) | Windows PowerShell，无需 Python |

安装后在 Codex 新对话中输入 `$embedded-firmware-style` 并说明任务。安装、更新、回滚和本机检索均可离线进行。

## 按需查阅公开驱动和硬件实现

使用 [采集与检索指南](CORPUS.md) 建立本地参考库。可编辑 [来源清单](corpus/sources.json)，选择 GitHub 和 Gitee 的具体仓库和文件。首次同步需要联网，程序自动核对来源、筛选、提取函数或 RTL 模块、去重和建立全文索引。

```powershell
python -B -X utf8 tools/corpus.py sync --resume
python -B -X utf8 tools/corpus.py check
python -B -X utf8 tools/corpus.py search "FreeRTOS 队列中断发送"
```

扩充清单包含 61 个仓库来源的 278 份源码，含 MCU 驱动、RTOS、协议栈、产品板级支持、DSP、端侧推理与 RTL。首次采集会发起较多匿名请求。遇到限流时，等平台恢复后再次运行同一条带 `--resume` 的命令，已通过筛选的文件可复用。

需要在 Codex 中按需调用时，建库后运行 `python -B tools/manage_skill.py apply --with-corpus`。索引和待审记录仅保存在本机。审核授权和验证依据后才可导出训练候选，工具不会自动训练。

## 设置个人规则

1. 先运行一次 `Update-Embedded-Firmware.cmd`，它会显示个人目录。默认在 `%USERPROFILE%\.codex\embedded-firmware-style\`。如果设置了 `CODEX_HOME`，请使用 `%CODEX_HOME%\embedded-firmware-style\`。
2. 打开个人目录里的 `custom\rules.md`，写入你需要的规则，保存为 UTF-8。例如「新增 C 模块时，引脚和器件型号放在头文件中，业务层通过参数选择设备」。也可参考 [个人规则示例](examples/custom/rules.md)。
3. 再次运行 `Update-Embedded-Firmware.cmd`。管理器把个人资料复制到安装目录下的 `custom/`，并在安装版 `SKILL.md` 中加入读取规则的指引。空规则文件不会改变技能入口。

升级时下载新版完整仓库，解压到新文件夹后运行其中的更新脚本。继续使用原来的 `CODEX_HOME` 即可。个人目录与仓库分开，日常改规则无需重新打包。

## 修改现有文件或应用补丁

将可信补丁放在个人目录的 `patches/` 下。管理器按相对文件名排序，从已校验的原版重新应用每份补丁。可以先复制 [JSON 替换示例](examples/patches/010-interface.json) 或 [统一差异示例](examples/patches/020-verification.patch) 试用。示例默认不启用。

- 新增资料放进 `custom/`，在 `rules.md` 中按需引用。修改原有文件用 `.json`、`.patch` 或 `.diff`。
- 停用某份补丁时，给文件名追加 `.off`，然后重新运行更新脚本。补丁有先后依赖时，请同时检查后续补丁。
- 若直接改过安装目录，管理器会比较上次生成的文件、本地实装文件和本次生成的文件。不同位置的改动可自动合并。同一位置发生冲突时会显示文件名和原因，保留原安装。

详见 [个性化、首次接管和恢复说明](PERSONALIZATION.md)。只想查看变化时，在解压后的仓库根目录运行以下命令。

```powershell
python tools/manage_skill.py preview
```

## 基础安装说明

两种安装方式都将技能放到 `%CODEX_HOME%\skills\embedded-firmware-style`。未设置 `CODEX_HOME` 时使用 `%USERPROFILE%\.codex\skills\embedded-firmware-style`。请勿同时安装多份。

`Install-Embedded-Firmware.cmd` 会核对 ZIP、文件列表和逐项 SHA-256。已有安装与原版不同时会停止，保留原目录。使用个人规则后请用 `Update-Embedded-Firmware.cmd` 管理更新。

**校验失败**  先重新下载同一次提交的安装程序、清单和 ZIP。清单可发现损坏、漏文件和混用版本，无法证明被同时替换的清单与 ZIP 来自可信发布者。请从可信仓库获取文件。

## 示例

> $embedded-firmware-style 用 C 写一个两路独立的采样报警模块。每路都有上下限，区间内保持上次状态，无效样本不触发通知。暂时不绑定芯片。给出接口、调用示例和主机验证结果。

> $embedded-firmware-style 只读检查串口 DMA 从中断接收到任务消费的完整路径，定位可能丢帧的环节，分开说明静态证据与需要上板观察的现象。

## 内容

| 入口 | 用途 |
| --- | --- |
| [使用说明](embedded-firmware-style-guide.md) | 全部功能、13 套板级模板、脚本参数和使用示例 |
| [技能入口](embedded-firmware-style/SKILL.md) | 需求、实现、改动范围、真实调用路径和验证方法 |
| [底层 API](embedded-firmware-style/manual/api.md)、[构建工具链](embedded-firmware-style/manual/toolchain.md)、[硬性约束](embedded-firmware-style/manual/constraints.md) | 确认当前目标的接口、资源、时序和构建要求 |
| [专用资料与案例](embedded-firmware-style/manual/index.md)、[板卡索引](embedded-firmware-style/manual/boards.md) | STM32、ESP-IDF、FreeRTOS、按键、存储、显示及具体工程 |
| [Keil 目标检查](embedded-firmware-style/scripts/inspect_keil.py)、[Kconfig 与 CMake 比对](embedded-firmware-style/scripts/check_kconfig_cmake.py) | 在开发机使用 Python 3 进行只读检查 |

模板需要对应的工具链和硬件。烧录前核对实际板型、引脚、分区及已有数据，尤其注意引导区和 NVS。案例中的编译、主机测试与实机记录只适用于各自说明的条件。

## 资料来源及许可

[来源说明](embedded-firmware-style/references/sources.md)列出了引用的技术资料和案例。[许可目录](embedded-firmware-style/licenses/)保留上游许可文本。引用的工程案例提供分析与链接，使用第三方资料时请遵守对应许可。

## 维护与发布

在 `embedded-firmware-style/` 中修改源码。完成后，在仓库根目录用 Python 3.9 或更新版本运行以下命令，只需标准库。

```powershell
python tools/package_release.py
python tools/package_release.py --check
```

第一条命令重新打包，逐项对照源码后生成 [manifest.json](manifest.json)。第二条命令只读核对源码、ZIP 和清单，发现差异时以非零状态退出。发布时将源码、ZIP 和清单放进同一次提交。直接修改 GitHub 上的源码不会自动重建 ZIP。

- `archive` 记录当前包名。需要换名时使用 `python tools/package_release.py --archive next.zip`，下次打包会沿用新名称。旧 ZIP 由维护者决定是否保留。
- `version` 用 ZIP 的 SHA-256 前 16 位生成简短标识，实际校验使用完整的 `sha256`。文件数 `fileCount` 和逐文件记录 `files` 都从本次源码生成。
- 在 Windows 上运行 `python -B -m unittest discover -s tools -v` 可用临时目录测试发布、安装、补丁、合并和回滚，不改动当前用户的安装。
