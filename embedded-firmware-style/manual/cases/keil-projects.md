# 已有工程案例 · 多目标、移植与时基

仅在任务指定这些工程时使用。下列配置来自历史快照，修改前重读当前目标。

**目录中有两份启动文件时先核对排除项。** 例如一份 Keys 工程中，`Keys` 保留 `Examples/key_demo.c` 和 `Core/Src/startup_stm32f103.c`。`Keys_App` 保留 `Core/Src/main.c` 和 `OLED_Base/Core/Src/startup_stm32f103.c`。两者都可能在工程树中可见。只修 Demo 时，先确认对应 Target 的入口，不删除另一目标使用的文件。EEPROM 工程还可能在单个文件上设置排除项。

## F103C8 与 F103ZE 移植

- 把芯片完整料号、板卡版本、工程设备名、启动向量和链接范围逐项配对。独立 Keys、EEPROM、OLED 样例中的 C8 配置不能用来推断另一块 ZE 板的硬件。
- 在旧版 STM32F10x SPL 中核对中容量 `STM32F10X_MD` 和大容量 `STM32F10X_HD` 所选的头文件分支。其他库按各自的命名规则查。不要移入 F4/H7 示例的 PLL、GPIO 寄存器、浮点选项或引导偏移。
- 启动向量可能写在 C 文件。对照当前 `IRQn_Type` 逐项检查向量名称、保留槽和处理函数。例：若 C8 模板止于 `USBWakeUp_IRQn`，只改成 ZE 宏不能给 `TIM5_IRQn` 补上向量。再核对初始栈、`Reset_Handler`、`SystemInit`、实际使用的分散加载配置、向量偏移和应用分区。
- 用 FreeRTOS 时从 `FreeRTOSConfig.h` 的别名追到 SVC、PendSV、SysTick 的最终符号和移植层。若业务节拍、HAL 时基与内核共用定时器，查清每个处理函数的调用频率与是否重复计时。

## lebo 的 ZE4 与 EZ4 工程

有多个相似目录时，记录工程相对路径与 Target。只看项目名可能选错版本。不要把临时备份、独立模块或同名诊断版当成当前工程。以下是已核对过的配置示例，复用前重读本次文件。

| 工程 | 实际差异 | 修改前核对 |
| --- | --- | --- |
| `ZE4_Test_BSP` | `Platform/startup_stm32f10x_hd.s`、`STM32F10X_HD`，目标 IROM 长度 `0x80000` | 从 `BSP/AT24Cxx/bsp_at24cxx.h` 查型号和管脚。此例为 AT24C16，SCL 用 PB6，SDA 用 PB7。不要沿用 C8 模块的存储配置。 |
| `ZE4_Test` | `MDK-ARM/memory.sct` 中应用区长度 `0x7F000`，末尾 4 KiB 留给历史数据 | 同为 ZE 也要保留实际分区。若脚本提示 `Define` 像目录列表，核对 `IncludePath` 和实际编译命令里的宏及头文件搜索路径。 |
| `EZ4_Diagnostics_Source` | `src/task/main.c` 为入口，`src/operation/eeprom.h` 定义标志和读取次数，硬件操作在 `src/device` | 区分字索引和字节地址，追踪读成功、读失败与初始化的分支。与另一份同名诊断工程比较时，先核对入口和启动文件。 |

如果把 C8 版本的存储代码迁入 ZE4，先查清型号宏的单位。某个 C8 参数头把 AT24C16 写作末地址 2047，ZE4_Test 使用容量数值 16（Kbit），ZE4_Test_BSP 单列容量 2048 字节。跨工程应核对最终字节范围 `0x0000–0x07FF`，不要直接复用宏的数值。

**移植 FreeRTOS 时先查 SysTick 的归属。** 在 ZE4_Test_BSP 中，`BSP/Timebase/bsp_timebase.c` 配置 SysTick，并在 `SysTick_Handler` 里递增 `s_millis`。C8 的 EEPROM 工程则把 `xPortSysTickHandler` 映射为同名入口。原样合并可能重复定义，简单删掉 BSP 入口又会让依赖毫秒计数的超时停止。先决定时基由谁维护，核对调度器启动前和启动后的计时路径，分别验证外设超时与任务延时。

## 从症状缩小范围

- **按键时间不准**。从时钟源、APB 分频及该型号的定时器时钟规则查起。普通向上计数、每次溢出更新一次时，周期为 `(PSC + 1) × (ARR + 1) / f_TIM`。再乘软件分频，和实测回调间隔核对。工程描述里的 `CLOCK` 字段不能代替运行时钟树。检查 `KEY_SCAN_HZ` 的实际引用，再按 MCU 模块指南换算消抖间隔。
- **EEPROM 读错地址**。先核对编译宏覆盖、`storage_config.h` 和器件丝印。某些 `at24cxx_model.h` 用末地址表示型号，此时物理容量为末地址加一。再检查参数表允许的地址范围、标志占用及旧布局。扩大芯片容量不等于扩大业务分区。只读标志优先走能独立返回状态的读接口，避免顺带调用可能写入的初始化函数。
- **串口只有首包或偶发错帧**。分别查外设时钟和波特率、GPIO 复用、RS-485 方向、TX 完成判据、接收缓冲归属、帧边界和错误恢复。不要把某块板的方向脚或有效电平直接套给另一块板。连续帧与超时处理见并发和调试指南。
