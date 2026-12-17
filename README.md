# embedded-firmware-style

面向 Codex 的通用嵌入式 C/C++ 开发技能，适用于从零编写模块、移植驱动、维护已有工程和排查故障。没有指定芯片时，可以先完成可独立验证的逻辑。已有项目沿用实际 SDK、目录结构和构建方式。

## 安装到 Windows 本地 Codex

1. [下载整个仓库](https://github.com/zhu987655-create/skill/archive/refs/heads/main.zip) 并解压一层。保留同一目录下的 [安装程序](Install-Embedded-Firmware.cmd)、[发布清单](manifest.json) 和清单中 `archive` 指定的 ZIP。里面的 ZIP 保持原样。
2. 确认文件来自可信的同一版本后，双击 `Install-Embedded-Firmware.cmd`。安装器使用 Windows PowerShell，在本机校验整个 ZIP、文件列表和逐项 SHA-256。安装无需 Python 或网络。
3. 安装到当前用户的 `%CODEX_HOME%\skills\embedded-firmware-style`。未设置 `CODEX_HOME` 时使用 `%USERPROFILE%\.codex\skills\embedded-firmware-style`。在 Codex 新对话中输入 `$embedded-firmware-style` 并描述任务。

**已有安装**  再次运行只做校验。已有文件被修改、缺失或多出文件时，程序会停止并保留原目录。需要替换版本时，先将旧目录完整备份到技能目录之外，再运行安装器。不要同时保留两份可被 Codex 扫描到的技能。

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
- 在 Windows 上运行 `python tools/test_release.py -v` 可用临时目录测试发布和安装流程，不改动当前用户的安装。
