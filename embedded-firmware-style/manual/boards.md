# 开发板索引


仅在用户指定板型、识别开发板或项目有对应硬件证据时查此表。先核对芯片丝印、模组、底板版本及关键外设，再读命中的一份指南。型号不确定时只比较识别特征，不默认选择引脚、分区或烧录方式。移植时分别核对两端。没有匹配项就依据实际硬件资料开发，不能用最相近的板型补齐未知参数。

| 板型与指南 | 区分依据 | 示例框架 |
| --- | --- | --- |
| [ESP32-WROOM-32 · 30 针](../boards/esp32-wroom-30pin/guide.md) | 每侧 15 针，常见 DOIT V1 | ESP-IDF |
| [ESP32-WROOM-32 · 36 针](../boards/esp32-wroom-36pin/guide.md) | 每侧 18 针，留意 Flash 引出脚 | ESP-IDF |
| [ESP32-WROOM-32 · 38 针](../boards/esp32-wroom-38pin/guide.md) | 每侧 19 针，核对 DevKitC、NodeMCU-32S 的排针 | ESP-IDF |
| [ESP32-C3 OLED 0.42](../boards/esp32c3-oled042/guide.md) | 72×40 OLED，SSD1306 | ESP-IDF |
| [ESP32-C6-LCD-1.47](../boards/esp32c6-lcd147/guide.md) | 非触摸版，ST7789 | ESP-IDF |
| [ESP32-C6-Touch-LCD-1.47](../boards/esp32c6-touch-lcd147/guide.md) | 触摸版，JD9853 和 AXS5106L | ESP-IDF |
| [JC-ESP32P4-M3-DEV](../boards/esp32p4-jc-m3-dev/guide.md) | 开发底板、外接显示和摄像头接口 | ESP-IDF |
| [JC4880P443C_I_W](../boards/esp32p4-jc4880p443/guide.md) | 4.3 英寸一体屏、GT911 触摸 | ESP-IDF |
| [ESP32-S3 CAM · 40 针](../boards/esp32s3-cam-40pin/guide.md) | 摄像头与 microSD | Arduino |
| [ESP32-S3-RLCD-4.2](../boards/esp32s3-rlcd42/guide.md) | 反射式屏、音频及传感器 | Arduino |
| [STM32F401RCT6 Black Pill](../boards/stm32f401rc-blackpill/guide.md) | 核对 HID 引导程序与应用偏移 | STM32Cube |
| [STM32F411CEU6 Black Pill](../boards/stm32f411-blackpill/guide.md) | 核对 F411CE 丝印、晶振和 USB | STM32Cube |
| [WeAct STM32H750VBT6](../boards/stm32h750-weact/guide.md) | MiniSTM32H7xx，ST7735、外部存储与缓存 | STM32Cube |

**已有项目优先沿用其构建系统。** 模板只用于匹配的板型和框架。不要因为同属 STM32 或 ESP32-S3 就套用本表的工程。C6 的两个 1.47 英寸版本、P4 的两款底板以及两种 Black Pill 都需要各自核对。

**新建项目时**，从目标板 `guide.md` 同级的 `template/` 读取 `README.md`、`platformio.ini` 和板级头文件。这些模板都使用 PlatformIO。需要创建独立示例时，在对应板目录中检查 `template/variants/new-project.sh` 的复制范围，指定一个未使用的绝对路径和 `--minimal` 或 `--full`。Windows 下可用兼容的 Bash，也可按脚本的文件清单创建新工程，保留隐藏文件。模板注释中原称 `SKILL.md` 的板级规则现位于该板的 `guide.md`。

只读任务不运行模板或上传命令。生成工程与操作硬件分别处理。涉及 NVS、存储卡写入、引导区和全局工具链改动时，先查看 [模板注意事项](../references/sources.md)。
