# 资料来源与适用范围

开发板与专用资料部分覆盖 `stm32-esp32-skills.zip` 中的 18 个条目。5 个通用条目经过筛选和改写，编入按需查阅的技术资料。13 个板卡条目各自保留指南、硬件资料及工程模板。其中两款 ESP32-S3 的通用经验也用于小智工程指南，数量按原始条目去重。原始项目链接来自所附资料的来源说明，许可文本随包保留。

| 资料 | 在本技能中的用途 | 许可 |
| --- | --- | --- |
| [Mindrally/skills](https://github.com/Mindrally/skills) 的 `embedded-stm32` | HAL 初始化、CubeMX 保留区、DMA 和中断。用缓冲区归属规则替代原示例中的单缓冲立即复用。 | [Apache 2.0](../licenses/embedded-stm32-Apache-2.0.txt) |
| [mohitmishra786/low-level-dev-skills](https://github.com/mohitmishra786/low-level-dev-skills) 的 `stm32-baremetal`、`freertos`、`openocd-jtag` | 启动与链接、时钟树、任务通信、栈和异常现场。按原生内核及 ESP-IDF 分别说明，调试以既有环境为准。 | [MIT](../licenses/low-level-dev-MIT.txt) |
| [yunxiao11xie/esp32-dev-skill](https://github.com/yunxiao11xie/esp32-dev-skill) 的 `esp32-dev` | 提炼外设归属、事件传递、内存及错误处理，沿用现有工程分层。 | [MIT](../licenses/esp32-dev-MIT.txt) |
| [alexex1993/mcu-skills](https://github.com/alexex1993/mcu-skills) 的 10 个 ESP32 和 3 个 STM32 板卡条目 | 将板级入口整理为 `boards/板型/guide.md`，保留正文、参考资料和模板。添加中文核对提示，更新相对路径，并调整 S3 CAM 识别步骤，优先查丝印和现有日志。 | [MIT](../licenses/mcu-skills-MIT.txt) |

独立案例页中的 Keil 目标示例来自 Keys、EEPROM 和 U8g2_OLED 的 STM32F103C8 工程，以及 lebo 的 ZE4、EZ4 系列 STM32F103ZE 工程。ESP-IDF 案例来自小智 ESP32 2.2.4 的一份工程快照，包含该工程本地的板型差异。不能由此推断其他同版本工程也有这些差异。

`inspect_keil.py` 为配套的只读检查工具。`check_kconfig_cmake.py` 沿用修正版。两者均在开发机运行，固件工程无需引入这些脚本或任何示例工程。

## 补充工程参考

[拉咯比哩的 Gitee 主页](https://gitee.com/lagebili)提供了驱动篇 `v310`、UI 篇 `V405` 和 AI 应用示例 `V511`。本次参考了缓冲区与设备交互、事件消费顺序，以及如何把规格、实施任务和检查项与实际代码对应。仓库地址、提交号、核查条件和局限见 [工程案例](../manual/cases/lagebili.md)。这里只提供自行整理的分析及链接，不附带作者源码、工程文件或文档副本。这三份工程无须安装，不计入原压缩包的 18 个条目。

## 模板注意事项

板级资料保留原文中上游作者的版本说明和测试描述。使用前按手头的设备、依赖和工具链复核。不要把上游的测试记录写成本次实测。

| 条目 | 运行前先核对 |
| --- | --- |
| WROOM 系列与 C6 触摸版 | 部分完整示例在 NVS 初始化异常时会擦除 NVS。先查 `nvs_flash_erase` 调用、数据归属与备份需求。 |
| C3、C6 显示板 | 现成模板已附字体。运行 `genfont.py` 前检查字体路径、依赖与输出文件。C6 触摸版的 `monitor_port`、`upload_port` 使用 macOS 路径，Windows 上按设备实际端口设置。 |
| S3 CAM 与 RLCD | CAM 完整示例的按键操作可能写入存储卡。两板模板使用 Arduino，迁入 ESP-IDF 时应重查驱动、组件和引脚归属。 |
| P4 系列 | 检查 PlatformIO 配置引用的 pioarduino 版本、外部依赖和分区表。原文中修改全局安装或重装工具的做法仅适用于对应故障，不能作为建工程的默认步骤。 |
| F401RC Black Pill | 对照 `platformio.ini` 的 HID、DFU、ST-Link 环境和实际引导程序。错误地址可能覆盖引导区。HID 上传钩子可能安装 hidapi，探测设备也可能引发复位。 |
| 所有板卡 | `assets/IMAGE.md` 是原始图片说明。WROOM 36 针、JC4880P443 和 F401RC 三份仅有占位说明，其余使用外链。离线时按实物丝印、排针和原理图识别。 |
