# ESP-IDF 板型、异步链路与配置

适用于实际采用 ESP-IDF 的工程。命令以使用 BOARD_TYPE_ 前缀的多板工程为例。没有板型选择机制时，直接核对目标配置、组件依赖和实际编译单元。文件名、前缀和构建目录按项目替换。

## 换板或改配置后行为未变化

按“声明 → 选择 → 映射 → 注册 → 编译运行”五层核对证据，先确认当前工程、目标芯片与构建目录：

| 核对问题 | 查看位置 | 核对方式 |
| --- | --- | --- |
| 菜单里能否选中 | `main/Kconfig.projbuild`（或组件 `Kconfig`） | 检查 choice 下的 `config` 与 `default`，核对默认名是否存在、依赖条件是否满足。 |
| 本次是否选中 | `sdkconfig`、`build/config/sdkconfig.h` | 核对目标芯片与启用的板型宏；区分默认配置、保存配置与生成配置，留意自定义 `SDKCONFIG` 路径。 |
| 能否映射到源文件 | `main/CMakeLists.txt` | 运行下方检查命令，比对 Kconfig 和 CMake 中的符号，分别核对当前板型的定义和引用，再追到具体源文件和条件编译。 |
| 板级实现是否生效 | 实际组件、工厂或应用入口 | 核对条件编译、注册、构造参数和最终初始化调用。 |
| 编译和运行的是哪份 | `build/project_description.json`、`compile_commands.json`、`.map` 文件、启动日志 | 核对配置文件与构建产物的时间戳，在链接映射中查板级工厂对应的目标文件，并结合设备启动日志确认运行镜像。 |

### 从工程根目录运行检查

把示例中的技能目录替换为实际包含 `SKILL.md` 的目录。脚本随技能提供，无需复制到工程。工程文件路径相对于当前工程根目录，遇到自定义配置或构建目录时按实际路径替换。

**Windows PowerShell**

```powershell
$skillDir = 'E:\Skills\embedded-firmware-style'
$checker = Join-Path $skillDir 'scripts\check_kconfig_cmake.py'
python "$checker" --kconfig main/Kconfig.projbuild --cmake main/CMakeLists.txt `
  --prefix BOARD_TYPE_ --sdkconfig sdkconfig --build-dir build
```

**Bash**

```bash
skill_dir="$HOME/.agents/skills/embedded-firmware-style"
python3 "$skill_dir/scripts/check_kconfig_cmake.py" \
  --kconfig main/Kconfig.projbuild \
  --cmake main/CMakeLists.txt \
  --prefix BOARD_TYPE_ \
  --sdkconfig sdkconfig \
  --build-dir build
```

### 读懂检查结果

加 `--json` 后，查看 `sdkconfig` 下的两个独立列表。仅检查符合前缀且值为 `y` 的项，同一项可能同时出现在两个列表中。

| 字段 | 含义 | 下一步 |
| --- | --- | --- |
| `enabled_but_missing_in_kconfig` | 已启用，但在指定的 Kconfig 文件中找不到定义 | 核对是否漏传了组件的 Kconfig，再查旧配置、符号改名或删除。即使 CMake 仍有引用，也会列出。 |
| `enabled_but_missing_in_cmake` | 已启用，但在指定的 CMake 文件中找不到引用 | 核对板型映射、其他构建脚本及动态拼接的变量名。 |

脚本只扫描传入的文件，不展开 Kconfig 的 `source` 或 CMake 的 `include()`。有多个文件时，在 `--kconfig` 或 `--cmake` 后依次列出。加 `--strict` 后，发现差异或构建过期警告时返回 `1`，无差异时返回 `0`。参数错误或指定的输入文件不存在时返回 `2`。

只要求排查时，保留现有配置与旧构建证据；获准修改后再按项目流程重配与构建。禁止手改自动生成的 `sdkconfig.h`、删除用户配置或擅自烧录。

## ESP32-S3 外设、分区与内存

- **先确认板卡和占用。** 从原理图、模组型号、`CONFIG_IDF_TARGET`、板类构造和启动日志核对。按外设列出控制器、信号方向、GPIO、上拉或有效电平、总线地址、初始化方和复用冲突。先排除 Flash、PSRAM、启动绑带、USB 和调试占用。不要把其他 S3 开发板的管脚表当成本板接线。
- **复用已有总线。** 同一 I²C 控制器先找已有总线句柄，检查地址冲突、速率和并发保护，再决定设备挂接方式。I²S 以主控为参照核对收发方向、时钟来源、采样率、位宽、声道及单工或双工。驱动与板类双方都初始化时，追到首次失败的调用及已申请资源。
- **区分故障影响。** 总线建立失败、面板初始化失败、刷新失败分别查错误返回和后续对象是否可用。按现有策略选择终止、重试或禁用单个外设。重复初始化要处理上一次的部分成功，不把所有错误改成无条件重启。
- **核对 OTA 和资源分区。** 从 `CONFIG_PARTITION_TABLE_FILENAME` 找到 CSV，再看实际分区表、`flash_args` 或对应烧录清单。核对容量与区间、应用镜像与各目标槽大小、资源包与资源分区大小、NVS 和升级数据是否保留。表中省略的偏移以生成结果为准。配置容量仍需与硬件核对。
- **定位内存不足。** 区分内部 RAM、PSRAM、任务栈和驱动要求的 DMA 内存。按分配所需的能力分别查当前可用量、历史最低量、最大连续块及失败请求大小。先查具体驱动、芯片和版本的对齐与缓存限制，再移动缓冲区。

## 遵循仓库既有 C++ 风格

动手前先读仓库的 `.clang-format` 与代码规范文档（如 `docs/code_style.md`）。保持既有的缩进、列宽、头文件分组和命名习惯（例如成员尾下划线、常量前缀、回调命名风格），限制格式化范围在本次改动行内，不破坏库要求的符号与公开接口。
