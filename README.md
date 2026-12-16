# embedded-firmware-style

面向 Codex 的通用嵌入式 C/C++ 开发技能，适用于从零编写模块、移植驱动、维护已有工程和排查故障。没有指定芯片时，可以先完成可独立验证的逻辑。已有项目沿用实际 SDK、目录结构和构建方式。

## 安装到 Windows 本地 Codex

1. 将 [安装程序](Install-Embedded-Firmware.cmd) 和 [技能压缩包](embedded-firmware-style-general-lgbl.zip) 下载到同一文件夹。也可以从 GitHub 下载整个仓库并解压。请保留里面的技能压缩包及其文件名。
2. 查看脚本内容并确认来源后，双击 `Install-Embedded-Firmware.cmd`。它在本机校验压缩包的 SHA-256 和 333 个文件，安装到当前用户的 `%CODEX_HOME%\skills\embedded-firmware-style`。未设置 `CODEX_HOME` 时使用 `%USERPROFILE%\.codex\skills\embedded-firmware-style`。
3. 在 Codex 新对话中输入 `$embedded-firmware-style` 并描述任务。若检测到同名但不同内容的文件，安装程序会停止，保留原有文件。

也可手动解压技能压缩包，将其中的 `embedded-firmware-style` 整个目录放入自己的 Codex 技能目录。避免同时安装两份。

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

## 文件校验

`embedded-firmware-style-general-lgbl.zip` 的 SHA-256 值为

```text
5e941c47a1dfdc937180d15564ca4298f6ff6934ff6a0f03d198cf44f6e72c8c
```
