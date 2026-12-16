# 已有工程案例 · 小智 2.2.4


以下路径来自一份 ESP32-S3 的 `bread-compact-wifi` 工程。使用时先复核本次 Target。板类、名称或分区不同就从当前源码重新追踪。

| 现场 | 从哪里追 | 判断依据 |
| --- | --- | --- |
| 换板后仍跑旧逻辑 | `main/Kconfig.projbuild`、`main/CMakeLists.txt`、`sdkconfig` | 一份工程里两侧各有 131 种板型，交集仅 130。`BOARD_TYPE_AI_DOG` 只在 Kconfig 定义，已启用的 `BOARD_TYPE_BREAD_COMPACT_WIFI` 只在 CMake 有映射。`default` 或 `depends on` 提到旧名称不能补上定义。旧构建也不能证明现在重配仍选它。 |
| 引脚或 OLED 变化 | `main/boards/bread-compact-wifi/config.h` 与 `compact_wifi_board.cc` | 核对 `InitializeDisplayI2c` 使用的端口、SDA/SCL 和面板尺寸分支。该实现对面板初始化失败可退到 `NoDisplay`，不表示此前每一步失败都能继续。 |
| 按下按键却没有进入对话 | `InitializeButtons` → `ToggleChatState` → `MAIN_EVENT_TOGGLE_CHAT` → `HandleToggleChatEvent` | 启动中单击会转入配网并提前返回。其他状态再看事件位、协议对象、当前状态和音频通道。音量键直接调用编解码器，不走同一条事件链。 |
| 播放断续 | `main/application.cc` 的 `OnIncomingAudio` → `main/audio/audio_service.cc` 的 `PushPacketToDecodeQueue` | 先分清状态过滤与队列满。此处默认不等待，队列满可返回 `false`，调用点未检查返回值。排查时分别计数，不凭代码直接断言现场丢包。 |
| 静音后重启恢复音量 | `main/audio/audio_codec.cc` 的 `SetOutputVolume`、`Start` 与 `main/settings.cc` | 查 `audio/output_volume` 写入、提交和读取。该版本启动时会把不大于零的值改为 10，先确认是否要求保留静音。 |
| 升级失败 | `partitions/v2/16m.csv` 与匹配的构建产物 | 该表每个 OTA 槽为 `0x3F0000` 字节，不能将整片 Flash 或两个槽的总大小当成单个应用镜像的上限。 |


## 沿异步链路从输入追到结果

1. **锁定板级参数**：从入口与主应用初始化找到当前板类，读板级 `config.h` 和构造参数，确认引脚、有效电平与组件默认值（部分参数填 `0` 表示沿用组件配置，需继续追底层组件）。
2. **区分底层事件与业务绑定**：看底层驱动（如 `button.cc`）如何转发单击、按下、释放、长按，再查板类初始化中各回调的绑定；不要假设所有按键都走同一分发路径。
3. **拆清异步边界**：设置事件位或调用 `Schedule` 仅代表“请求已发出”，不代表动作已执行。顺着主循环取事件、状态机守卫条件与协议检查往下追，核对排队后状态变化时的复查与失败恢复逻辑。
4. **核对状态机**：新增状态时同步检查状态名、合法进出路径、超时、取消以及对 UI/LED/音频的联动通知。

## 保存成功但重启后变回旧值

把“用户输入 → 内存值 → 存储写入结果 → commit 结果 → 重启读回原值 → 启动策略处理后的值”分段记录。常见陷阱包括：

- 合法静音值 `0` 写进 NVS 且读回成功，但启动逻辑把 `<= 0` 统一重置成默认值（如 `10`）。
- 通用读接口把“键不存在”与“读取失败”合并为同一个默认值，掩盖存储故障。

先确认产品策略（例如重启是否应保留静音），再决定改动存储层还是启动策略层。
