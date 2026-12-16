# 专用资料索引

先从当前需求、构建选项、器件型号和 SDK 版本判断适用范围。只打开与当前目标匹配的条目。没有收录对应平台时，按 [API 手册](api.md) 和 [构建手册](toolchain.md) 查目标自己的头文件、示例、文档和编译命令。不要为了使用某个工具而改换技术路线。

| 确定使用的技术 | 可用资料 | 不适用的情形 |
| --- | --- | --- |
| Keil 工程文件或 STM32 固件 | [目标、驱动库和启动核查](../references/stm32-keil.md) · [Keil 目标检查器](../scripts/inspect_keil.py) | Keil 解析脚本只处理其支持的工程 XML。使用别的 IDE 时按实际配置核对。 |
| ESP-IDF 和多板映射 | [配置、板型和资源核对](../references/esp-idf-boards.md) · [Kconfig 与 CMake 比对工具](../scripts/check_kconfig_cmake.py) | 静态差集只覆盖传入文件。不同工程不一定要求两个集合完全一致。 |
| FreeRTOS | [移植、栈、队列、DMA 与故障现场](../references/freertos-debug.md) | 其他内核或裸机需重新查明调用上下文、同步和计量单位，不能直接照搬 API。 |
| 按键、非易失存储、显示或半双工通信 | [外设专题](../references/mcu-modules.md) | 只读对应小节。固定时序、首字标志、分页、参数表等依赖具体协议和业务。 |
| 识别或明确使用收录的开发板 | [板卡目录](boards.md) | 核实型号与版本后才读取板级指南。模板只在需要新建对应工程或用户指定参考时使用。 |

两项检查工具使用 Python 3 标准库，在开发机上运行。脚本路径基于顶层 `SKILL.md` 所在目录，工程参数基于实际项目路径。它们不参与固件构建。

## 历史工程案例

仅在用户指定这些案例或正在处理同一工程时读取。芯片相同或功能相似均不足以认定为同一工程。

- [独立模块和 lebo 工程](cases/keil-projects.md)
- [小智 ESP32 工程](cases/esp-project.md)
- [拉咯比哩的驱动、UI 与 AI 应用示例](cases/lagebili.md)
