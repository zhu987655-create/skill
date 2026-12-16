# 拉咯比哩的驱动、UI 与 AI 应用示例

仅在用户点名参考这些工程或正处理对应版本时打开。通用实现方法见 [从需求到实现](../../references/implementation.md)，验证方式见 [调用链与验证证据](../../references/checks.md)。案例中的目录、命名、芯片、引脚和调度方式均属于各自工程。

## 核对的版本

来源为[作者的 Gitee 主页](https://gitee.com/lagebili)。下文相对路径以对应 Keil 工程的源码根目录为准。链接固定到核对时的提交，行号仅适用于这些版本。

| 示例 | 标签和提交 | 本次核查范围 |
| --- | --- | --- |
| [驱动篇](https://gitee.com/lagebili/lgbl-driver-example) | `v310` · `c2ebde03ab2a` | 工程文件、主循环、显示缓冲与总线操作 |
| [UI 篇](https://gitee.com/lagebili/LgblUiExample) | `V405` · `3c2e36c6191a` | 任务入口、控件回调、物理按键事件与输出 |
| [AI 应用示例](https://gitee.com/lagebili/lgbl-ai-example) | `V511` · `26d6473ae007` | 规格、实施任务、检查清单、计算器逻辑与菜单显示链路 |

## 驱动篇 · 写入显存之后还要核对什么

[主循环](https://gitee.com/lagebili/lgbl-driver-example/blob/c2ebde03ab2a69d676553194060fada567bd920e/LgblDriverProject/01Code/LgblDriverExample/Core/Src/main.c) 第 92–113 行完成 GPIO 和显示初始化，反复调用 `vTestExecute`。[应用代码](https://gitee.com/lagebili/lgbl-driver-example/blob/c2ebde03ab2a69d676553194060fada567bd920e/LgblDriverProject/01Code/LgblDriverExample/User/App/test.c) 第 118–153 行先写字符和字符串，再调用 `vOledRefreshFromBuffer`。在[显示驱动](https://gitee.com/lagebili/lgbl-driver-example/blob/c2ebde03ab2a69d676553194060fada567bd920e/LgblDriverProject/01Code/LgblDriverExample/User/Device/oled_device.c) 第 429–444 行，该函数按页取出实例持有的显存数据，发送寻址命令和页面数据。

这里可借鉴的是由调用方决定内容和刷新时机，由驱动负责设备寻址、缓冲组织和传输。若目标本来就能直接写入，且不需要合并更新，保留直接写入即可。

**容易误判的地方。** 同一驱动第 127–131 行的 `s_vOledIicWaitAck` 只操作时钟线，未采样数据线。从函数名和返回路径无法确认从设备已应答。排查“写了但没有显示”时，应分别检查缓冲内容、总线波形、真实应答以及设备显示状态。此处只读了代码，没有采集波形。

## UI 篇 · 确认键在哪一轮生效

[任务注册](https://gitee.com/lagebili/LgblUiExample/blob/3c2e36c6191a3c650332b66e52e084160e9154f1/LgblUiExample/Core/Src/main.c)中有弱入口，[任务实现](https://gitee.com/lagebili/LgblUiExample/blob/3c2e36c6191a3c650332b66e52e084160e9154f1/LgblUiExample/User/Task/ui_task.c)第 36–46 行循环调用 `vTest`。[页面代码](https://gitee.com/lagebili/LgblUiExample/blob/3c2e36c6191a3c650332b66e52e084160e9154f1/LgblUiExample/User/UiPage/page_led_ctrl.c)第 281–334 行决定了事件何时被消费。

| 时间 | 观察点 | 可从源码推断的结果 |
| --- | --- | --- |
| 第一次进入本轮回调遍历 | `vButtonCallbackExecuteAll` | 读取的是处理本轮新按键之前的控件状态。 |
| 本轮稍后 | `vButtonProcess` | 若读到确认事件，清除该事件，将选中控件标记为按下。 |
| 下一轮遍历 | `vButtonCallback_On`、`emButtonTriggerStatusScan` | 若选中 On 且形成新的按下边沿，调用 `vLedOn`。持续按下不能视为新的边沿。 |
| 输出 | [指示灯驱动](https://gitee.com/lagebili/LgblUiExample/blob/3c2e36c6191a3c650332b66e52e084160e9154f1/LgblUiExample/User/Device/led_device.c)第 50–75 行 | 更新逻辑状态，再按设备配置计算电平并调用 GPIO 接口。 |

页面还会扫描取消键，但在该版本的 `vButtonProcess` 中未见对应的事件消费分支。是否要补功能取决于页面需求。迁移时应保留所需的事件语义，重新核对采集、消费、清除和输出顺序。不得把“一轮”直接换算成固定毫秒数。

## AI 应用示例 · 从规格追到当前运行入口

[计算器规格](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/docs/11_%E8%AE%A1%E7%AE%97%E5%99%A8%E6%A8%A1%E5%9D%97_Spec.md)定义了按键、状态和错误语义。后续[菜单规格](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/docs/12_%E8%8F%9C%E5%8D%95%E7%B3%BB%E7%BB%9F_Spec.md)、[实施任务](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/docs/12_%E8%8F%9C%E5%8D%95%E7%B3%BB%E7%BB%9F_Tasks.md)和[检查清单](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/docs/12_%E8%8F%9C%E5%8D%95%E7%B3%BB%E7%BB%9F_Checklist.md)又调整了显示通路。早期计算器文档中出现的专用队列，不能直接当作当前实现。核对时以同一版本的目标文件、创建代码及实际收发调用为依据。

### 计算器的独立逻辑

用 Clang 22.1.4 在 Windows x86-64 上以 C99 编译原版 [calc_operation.c](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Operation/calc_operation.c) 和 [calc_device.c](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Device/calc_device.c)。通过 `vCalcInitAll` 初始化，用 `vCalcHandleKeyIndex` 逐次送入键索引，最后用 `c_pucGetCalcMainLine` 检查内容、长度和结束符。以下按顺序执行，AC 表示清除。

| 输入或操作 | 主行预期 | 主机观察 |
| --- | --- | --- |
| 初始化 | `0` | 通过 |
| `7 / 2 =` | `3` | 通过 |
| `AC 7 / 0 =` | `Err` | 通过 |
| 在上一步出错后按 `3` | `3` | 通过 |
| `AC 1 2 3 4 5` | `1234` | 通过 |
| 退格 | `123` | 通过 |
| 依次送入未映射或越界索引 0、2、15、20 | 保持 `123` | 通过 |
| `AC 1265 × 1008 =` | `1275120` | 通过 |
| AC | `0` | 通过 |

**还要单独核对输出容量。** [计算器结构](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Device/calc_device.h)第 79 行主行只有 8 字节，含字符串结束符最多容纳 7 个字符。`9999 × 9999` 的结果是 `99980001`，需要 8 个数字和 1 个结束符。`calc_device.c` 第 416–419 行按转换长度复制后追加结束符，这条边界存在越界写风险。该判断来自静态分析，未执行越界输入。移植时应同时核对数字范围、文本容量、消息内的副本和显示宽度。改动输入位数或单独放大一处缓冲都可能遗漏其他限制。

### 菜单事件与屏幕消息

1. [工程文件](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/MDK-ARM/LgblAiExample.uvprojx)列出了任务源文件和内核适配层。[main.c](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/Core/Src/main.c)第 182–225 行创建按键、键盘和屏幕队列，注册任务并启动内核。该文件另有弱入口。若要证明最终链接选择了哪个实现，还需要检查目标链接映射。
2. [按键任务](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Task/btn_task.c)把点击事件送入 `btnMsgQueueHandle`。[菜单任务](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Task/menu_task.c)接收后先判断是否处于其他应用。处于菜单时，由[按键映射](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Operation/menu_operation.c)把物理按键转换为导航动作，[菜单状态机](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Device/menu_device.c)推进状态并返回动作。
3. 以移动光标为例，菜单任务经 `s_vMenuSendFrame` 组装菜单帧并向 `scrQueueHandle` 提交。[显示任务](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Task/oled_task.c)在循环内先推进已有刷新，再取一帧，由 `s_vOledDrawScreen` 按类型绘制。一次提交不能证明本次内容已经显示。
4. 菜单帧使用零等待提交，返回值被丢弃。队列满时，本次状态改变可能未反映到屏幕。还应验证退出应用后队列里是否残留旧帧，再由需求决定是否重发、合并或过滤。这里没有实测丢帧。

### 队列宽度与对象大小的交叉核对

`main.c` 第 188 行创建深度为 8、每项 80 字节的屏幕队列。菜单任务第 91–94 行、显示任务第 235–249 行均传入单个 [stScrMsgTdf 对象](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/User/Task/oled_task.h)的地址。[本工程的 CMSIS 适配层](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/Middlewares/Third_Party/FreeRTOS/Source/CMSIS_RTOS_V2/cmsis_os2.c)第 1723–1729、1778、1819 行将元素大小和收发操作交给底层队列。[内核实现](https://gitee.com/lagebili/lgbl-ai-example/blob/26d6473ae007786d45431516e93cb502fba19db1/Middlewares/Third_Party/FreeRTOS/Source/queue.c)第 445、2102、2166 行保存并使用该大小复制数据。

使用 Clang 22.1.4、`--target=arm-none-eabi -mcpu=cortex-m3 -mthumb -ffreestanding -std=c11` 做独立布局检查。保留 V511 的 `oled_task.h` 和 `cmsis_os2.h`，用只包含后者的临时 `cmsis_os.h` 隔离内核依赖，读取编译器生成的 `sizeof` 常量。没有链接或运行目标固件。

| 枚举选项 | 类型标签大小 | 消息对象大小 | 80 字节超出对象的长度 |
| --- | --- | --- | --- |
| `-fshort-enums` | 1 字节 | 70 字节 | 10 字节 |
| `-fno-short-enums` | 4 字节 | 72 字节 | 8 字节 |

在这两种布局下，按 80 字节复制都会越过对象边界，发送端会多读，接收端会多写。原 Keil 目标的确切大小还需用其编译器和实际选项核实。优先让创建参数与各端的共享类型一致。如果外部工具锁定槽宽，则必须提供足够大的真实收发槽并规定编码。不可把本表的 70、72 或 80 当作其他工程的默认值。

本次没有修改作者工程，也没有执行原工程完整构建、烧录或实机测试。主机检查仅覆盖列出的计算器行为。规格和清单中的其他验证项目不计入本次结果。
