# 个性化、补丁与回滚

## 先选适合的改法

| 想做的事 | 修改位置 | 示例 |
| --- | --- | --- |
| 设定长期编程偏好 | 个人目录的 `custom/rules.md` | 公开函数写中文参数说明，演示代码单独存放 |
| 补充一种新板卡的资料 | 个人目录的 `custom/boards/my-board.md` | 在规则文件中写明使用条件和相对路径，只在任务命中时读取 |
| 修改已有手册的具体段落 | 个人目录的 `patches/010-interface.json` | [新增缓冲区复用说明](examples/patches/010-interface.json) |
| 把多行改动带到后续版本 | 个人目录的 `patches/020-verification.patch` | [补充串口验证要求](examples/patches/020-verification.patch) |

首次使用可运行 `python tools/manage_skill.py init` 创建个人目录，或直接双击更新脚本。默认个人目录是 `%USERPROFILE%\.codex\embedded-firmware-style`。自定义 `CODEX_HOME` 后，它位于该目录下的 `embedded-firmware-style`，与 `skills` 目录平级。

规则只在当前任务适用时生效。具体的用户要求、当前硬件资料和工程约束仍需遵守。在 `custom/` 中放置附加文件不会注册第二个技能。请使用规则文件说明何时查阅它们。管理器不运行补丁中的命令，但补丁可以修改以后会被调用的脚本，请检查来源和内容。

## 预览与应用

下列命令都在解压后的仓库根目录运行，使用 Python 3.9 及以上版本，无需安装依赖。

| 命令 | 行为 |
| --- | --- |
| `python tools/manage_skill.py init` | 创建个人目录和空白规则文件，已有内容保持不变 |
| `python tools/manage_skill.py status` | 显示安装版本、路径，以及直接改动过的文件 |
| `python tools/manage_skill.py preview` | 校验发布包、试用补丁和合并，列出预计新增、删除或修改的文件，不写入安装目录 |
| `python tools/manage_skill.py apply` | 执行安装或更新，与双击 `Update-Embedded-Firmware.cmd` 相同 |
| `python tools/manage_skill.py history` | 按时间从近到远列出本地快照，编号使用 UTC 时间 |
| `python tools/manage_skill.py rollback` | 恢复最近一次替换前的安装，与双击 `Rollback-Embedded-Firmware.cmd` 相同 |
| `python tools/manage_skill.py rollback --to 快照编号` | 将最后一项替换为历史列表中的实际编号，恢复指定快照 |

每次应用都会从本次下载的原版 ZIP 生成目标内容。补丁按相对文件名排序，之后加入个人资料，最后把安装目录中的直接修改合并进来。重复运行不会把同一段内容追加多次。只需修改个人目录中的规则和补丁，基础 ZIP 及清单保持原样。

## 补丁格式

用 UTF-8 保存文件。下面的 JSON 示例修改现有文档的一处文字。每条 `find` 都应当在前一步处理后的文件中出现且仅出现一次，路径从技能目录算起。

```json
{
  "edits": [
    {
      "path": "references/readability.md",
      "find": "中文注释解释约束和原因，不逐句翻译代码。",
      "replace": "中文注释解释约束和原因，不逐句翻译代码。标明异步接口何时释放缓冲区。"
    }
  ]
}
```

这段示例和仓库的 `010-interface.json` 修改同一处文字，两者选一。统一差异补丁使用 `--- a/路径` 和 `+++ b/路径` 的文件头，可带仓库的技能目录前缀。只处理已有 UTF-8 文本文件的内容变更，要求旧行和上下文完整且位置唯一。支持 LF 或 CRLF，拒绝混合行尾、二进制补丁、重命名、模式变更、带引号的文件头以及无旧行定位的插入。新增文件请放在 `custom/`。

## 已有安装如何过渡

若安装目录仍与本次原版完全一致，直接执行更新即可。首次使用管理器时，如果已有文件经过手动改动，或安装的是其他版本，请保留旧版本的原始清单和 ZIP，并指定它们所在的目录。把下面的示例路径换成真实路径。

```powershell
python tools/manage_skill.py preview --base "D:\Downloads\skill-old"
python tools/manage_skill.py apply --base "D:\Downloads\skill-old"
```

旧版本的选择决定了哪些内容算作本地改动。若找不到对应原版，请先把旧安装完整备份到技能扫描目录以外，再手动提取个人偏好。管理器不会猜测旧版内容。完成首次接管后，后续升级只需在新版本目录运行更新脚本。

## 冲突与恢复

- 补丁原文已改变时，根据提示的文件名检查新版原文，调整补丁或将其改名为 `.off`。重新预览通过后再应用。
- 双方修改了同一行，或一边删除文件、另一边修改文件时，管理器会停止。先在其他目录保存自己的修改，整理成规则或补丁，解决冲突后再应用。
- 成功替换已有安装前，会备份安装文件与上次生成的合并依据。首次全新安装没有可回退的旧文件。回滚恢复文件内容，保留外部 `custom/` 和 `patches/` 的当前内容，下一次应用时它们还会生效。若某份补丁引发问题，请先停用它。
- 回滚本身也会备份当前安装。需要连续回到更早的版本时，请使用 `history` 和 `rollback --to`。本地记录保存在个人目录的 `records/` 下，可能包含私人文件，请勿发布。备份个人设置时请包含整个个人目录。
