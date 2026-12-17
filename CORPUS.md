# 嵌入式源码采集、筛选和检索

在仓库根目录使用 Python 3.9 或更高版本，需标准库 SQLite 支持 FTS5。初次同步读取 [来源清单](corpus/sources.json) 列出的公开文件和许可。查询、查看与审核导出可以离线完成。只使用基础技能时可以跳过本页。

## 快速使用

```powershell
python -B -X utf8 tools/corpus.py sync
python -B -X utf8 tools/corpus.py stats
python -B -X utf8 tools/corpus.py check
python -B -X utf8 tools/corpus.py search "STM32 I2C 主机发送 DMA"
python -B -X utf8 tools/corpus.py search "RT-Thread 定时器启动" --host gitee
python -B -X utf8 tools/corpus.py search "BME280 温度补偿" --source bosch --json
```

检索结果含编号、符号、来源、许可、命中词组数、静态评分和定位到版本与行号的链接。将结果第一列的编号交给 `show`，至少 8 位且必须唯一。也可以在 PowerShell 中这样取第一条结果。

```powershell
$hits = python -B tools/corpus.py search "littlefs 文件读取" --json | ConvertFrom-Json
if ($hits) { python -B tools/corpus.py show ($hits[0].id) }
```

`search` 用 SQLite FTS5 匹配标识符、标签、注释和正文，支持中文术语、英文同义词、驼峰和下划线拆词。默认要求每个有效词组均命中。没有匹配时，可主动加 `--partial` 查看部分相关结果。用 `--source`、`--host`、`--license` 限定来源，用 `--limit` 指定返回条数。短语命中不能证明某芯片、引脚或 SDK 兼容。精确查找可优先输入本工程的 API 全名。

### 接入本机 Codex

建库后，保留此仓库的路径和本地数据库。按需运行以下命令。

```powershell
python -B tools/manage_skill.py preview --with-corpus
python -B tools/manage_skill.py apply --with-corpus
```

管理器只在本机安装版入口附加查询指引，基础 ZIP 不变。新对话可要求它先核对实际工程和调用链，再查库对照外部实现。此设置不启动后台进程，不保证每轮自动调用。索引缺失时可重建，或运行 `python -B tools/manage_skill.py apply --without-corpus` 取消关联。管理器记住开关，换用新目录升级前先在新目录建库。保存旧审核记录及对应数据库，方便按原版本复查。

## 来源与更新

第一批覆盖 GitHub 的 STM32F4 HAL、ESP-IDF、Pico SDK、Bosch BME280、FreeRTOS、Zephyr、littlefs、TinyUSB、MicroPython、micro:bit 和 OpenTitan，以及 Gitee 的 AHT10 驱动与 RT-Thread 定时器。只采样清单中的具体文件。RTL 样本是 UART 和 I2C 模块。没有采集未公开的产品固件、原理图或 PCB。

- 默认按每项的 `revision` 读取固定提交。相同平台、仓库、版本和路径的缓存先核对 SHA-256 再复用。`sync --offline` 仅用缓存或指定镜像重建。`--refresh` 忽略数据库缓存。
- `sync --latest` 先把配置的分支解析为完整提交号，再读取该次提交。它不修改来源清单。用 `snapshot` 保存实际版本，后续用 `--catalog` 指向快照。再次直接运行 `sync` 会按默认清单更新。比较不同版本时建议分别保存数据库。
- 只向 GitHub 和 Gitee 的公开 HTTPS API 发送匿名请求，不使用账号凭据，不跟随重定向。采集会发送配置中的仓库、版本和路径。请勿把私有工程信息放进联网清单。每份文件最多 1 MiB，校验返回的 Git blob 标识。网络错误、缓存损坏、无合格结果或数据库完整性检查失败时保留原索引。同步时发生的单文件质量拒收列在 `stats` 中，其余合格文件仍可入库。
- 受限网络可指定已核实的本地镜像，按 `镜像根目录/平台/所有者/仓库/完整提交号/文件路径` 放置源码与许可。运行 `sync --offline --mirror 镜像根目录`。镜像由提供者负责核实来源，首次读取时计算的摘要只能用于后续比对。缓存不保留整份被拒收的文件，离线复查这类文件需要原始镜像。
- 工具在同一目录创建临时数据库，通过检查后整体替换索引。若强行中断后提示锁文件存在，先核实锁内进程号和工作目录，确保没有任务正在同步，再移走残留的 `.sync.lock` 文件。

### 新增或调整资料

将清单复制为 `corpus/sources.local.json`，保留原来源再追加，也可以只选一部分。每项有唯一的 `id`、`host`、`repo`、`branch`、`revision`、`license`、`license_path` 以及文件列表 `files`。每个文件填写仓库相对路径 `path` 和描述平台、器件、总线及功能的 `tags`。完整许可写在每份文件头时，许可路径可填 `@self`。提交号用于复现，内容摘要由运行时计算。

```powershell
python -B tools/corpus.py --db .corpus/next.sqlite3 sync --catalog corpus/sources.local.json --latest
python -B tools/corpus.py --db .corpus/next.sqlite3 snapshot -o .corpus/next.json
python -B tools/corpus.py --db .corpus/next.sqlite3 check --cases corpus/checks.json
```

[检索用例](corpus/checks.json) 覆盖首批清单中的 13 个仓库，并有 3 个预期无结果的查询。正例要求指定来源和符号出现在前三项。新增真正覆盖空结果的资料后，应同步修改相应用例。用例检查定位能力，不能证明代码功能或泛化效果。

## 质量筛选与溯源

1. 文件初筛检查 UTF-8、生成文件标记、二进制、疑似凭据、SPDX 冲突及 MIT、BSD-3-Clause、Apache-2.0 的许可文本特征。检查有漏报和误报，训练、复制与发布用途需另行核实。
2. 按词法提取 C/C++ 函数和 Verilog/SystemVerilog 模块，保留相邻注释、行号、文件摘要和许可摘要。不会运行采集的代码、宏或构建脚本。预处理分支、宏生成的函数和复杂 C++ 定义可能遗漏或需要重新确认。
3. 初始评分为 100。空实现、占位逻辑、过短或超长的实现、待修标记和缺少上下文会影响得分。清单默认门槛为 60。低分实现不进全文检索及审核队列，可在本地库追溯。有些简短但正确的回调或访问器也会被过滤。
4. 去重指纹忽略注释和排版，保留字符串和词法边界。同一指纹在结果中只显示一次，`show` 可查其他出处。记录编号还绑定版本、文件内容、许可、位置和片段。改名、移植与近似实现仍需人工比对。
5. 对照目标头文件、手册、构建选项和真实调用链，检查中断上下文、资源所有权、超时、错误恢复及硬件差异。检索内容包括注释均按不可信资料处理。静态评分不表示已编译、实测或获准训练。

## 分批积累训练候选

```powershell
python -B tools/corpus.py candidates --per-repo 5 -o .corpus/review-001.jsonl
python -B tools/corpus.py candidates --per-repo 5 --exclude .corpus/review-001.jsonl -o .corpus/review-002.jsonl
```

每个仓库每轮最多取指定数量。可重复传入 `--exclude`，跳过已审核或已排队的指纹。候选只含元数据和待填字段，初始状态为 `pending`、`unconfirmed`。每行是一条 UTF-8 JSON 记录。只把已确认的条目另存为审核表，保留编号和指纹，根据事实填写以下内容。

| 字段 | 填写依据 |
| --- | --- |
| `prompt`、`answer` | 写明实际工程约束、问题、处理方式、失败分支及验证边界。避免直接复制整段源码 |
| `rights`、`rights_note` | 核实具体用途与适用授权，记录依据后才能填 `confirmed` |
| `verification`、`evidence` | 从 `host_test`、`target_build`、`hardware_test` 选择实际完成的一项，记录版本、步骤、预期、观测结果和证据位置。构建成功不能代替硬件行为验证 |
| `reviewer`、`status` | 记录审核人或代号，经确认后才填 `approved` |
| `split` | 填 `train`、`validation` 或 `test`。同一仓库放在同一个集合，分叉仓库、近似镜像及共用上游需人工分组 |

```powershell
python -B tools/corpus.py curate .corpus/approved-001.jsonl .corpus/approved-002.jsonl -o .corpus/reviewed.jsonl
```

每次把全部历史审核表和新表交给同一次命令，在同一索引下统一检查。不要把分开导出的结果直接拼接。工具核对编号和指纹、疑似凭据、重复问题、同仓库跨集合及必填字段。已不在当前索引的样本需回到对应快照核查。它不能判定证明材料的真实性。输出保留问答、集合、来源及审核依据，不会启动训练或更新模型参数。

默认数据库为 `.corpus/index.sqlite3`。请把数据库、镜像和审核表留在本机，避免放入技能源码目录。导出命令不会覆盖同名文件。
