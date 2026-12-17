"""只在内存中修改已有 UTF-8 文件，补丁不含可执行步骤。"""

import codecs
import json
import re

from package_release import SOURCE


HUNK = re.compile(r"@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@(?: .*)?")
NO_EOL = r"\ No newline at end of file"


def _text(data, label):
    if not isinstance(data, bytes) or b"\0" in data:
        raise ValueError(f"{label} 不是常规文本")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label} 需要 UTF-8 编码") from exc


def _target(files, path):
    if not isinstance(path, str) or re.search(r'[\\:\x00-\x1f]', path) or any(
        not part or part.endswith((" ", ".")) or part.lower() == ".git"
        for part in path.split("/")
    ):
        raise ValueError(f"无效的技能内路径 {path!r}")
    if path not in files:
        raise ValueError(f"找不到目标文件 {path}")
    data = files[path]
    original = _text(data, path)
    eol = "\r\n" if "\r\n" in original else "\n"
    text = original.replace("\r\n", "\n")
    if "\r" in text or text.replace("\n", eol) != original:
        raise ValueError(f"{path} 换行格式不统一，请先检查原文件")

    def save(updated):
        encoding = "utf-8-sig" if data.startswith(codecs.BOM_UTF8) else "utf-8"
        files[path] = updated.replace("\n", eol).encode(encoding)

    return text, save


def _json_edits(files, source):
    obj = json.loads(source)
    if (not isinstance(obj, dict) or set(obj) != {"edits"}
            or not isinstance(obj["edits"], list) or not obj["edits"]):
        raise ValueError("需要非空的 edits 列表")
    for number, edit in enumerate(obj["edits"], 1):
        if (not isinstance(edit, dict) or set(edit) != {"path", "find", "replace"}
                or not all(isinstance(v, str) and "\0" not in v for v in edit.values())
                or not edit["find"]):
            raise ValueError(f"第 {number} 项需要 path、非空 find 和 replace 三个文本字段")
        path = edit["path"]
        text, save = _target(files, path)
        old = edit["find"].replace("\r\n", "\n")
        new = edit["replace"].replace("\r\n", "\n")
        start = text.find(old)
        if start == -1 or text.find(old, start + 1) != -1:
            raise ValueError(f"{path} 第 {number} 项原文{'不存在' if start < 0 else '不唯一'}")
        save(text[:start] + new + text[start + len(old):])


def _read_hunk(rows, i, path):
    header = HUNK.fullmatch(rows[i])
    label = f"{path} 补丁第 {i + 1} 行"
    if not header:
        raise ValueError(f"{label} 缺少有效的 @@ 分块头")
    before, after = int(header[2] or 1), int(header[4] or 1)
    if not before:
        raise ValueError(f"{label} 插入内容必须带原文上下文")
    old, new = [], []
    i += 1
    while len(old) < before or len(new) < after:
        if i == len(rows) or not rows[i] or rows[i][0] not in " +-":
            raise ValueError(f"{label} 分块不完整")
        kind, value = rows[i][0], rows[i][1:] + "\n"
        i += 1
        if i < len(rows) and rows[i] == NO_EOL:
            value = value[:-1]
            i += 1
        if kind != "+":
            old.append(value)
        if kind != "-":
            new.append(value)
        if len(old) > before or len(new) > after:
            raise ValueError(f"{label} 分块行数不符")
    return old, new, i


def _unified(files, source):
    rows = source.removesuffix("\n").split("\n")
    i = 0
    while i < len(rows):
        meta = None
        if rows[i].startswith("diff --git "):
            meta = rows[i]
            i += 1
        if i < len(rows) and re.fullmatch(r"index [a-f0-9]+\.\.[a-f0-9]+(?: 100(?:644|755))?", rows[i]):
            i += 1
        if i + 1 >= len(rows) or not rows[i].startswith("--- a/"):
            raise ValueError(f"第 {i + 1} 行需要 --- a/ 文件头，仅支持修改已有文本文件")
        path = rows[i][6:].split("\t", 1)[0]
        if rows[i + 1].split("\t", 1)[0] != "+++ b/" + path or (
                meta and meta != f"diff --git a/{path} b/{path}"):
            raise ValueError(f"{path} 文件头不一致，不支持重命名")
        # 同时接受从仓库根目录和从技能目录生成的 diff。
        if path not in files:
            path = path.removeprefix(SOURCE.name + "/")
        text, save = _target(files, path)
        original = text.splitlines(keepends=True)
        result = []
        cursor = 0
        i += 2
        if i == len(rows) or not rows[i].startswith("@@"):
            raise ValueError(f"{path} 缺少补丁分块")
        while i < len(rows) and rows[i].startswith("@@"):
            label = f"{path} 补丁第 {i + 1} 行"
            old, new, i = _read_hunk(rows, i, path)
            # 上游增删行后行号可能失效，只接受原文完整且唯一的匹配。
            matches = [k for k, line in enumerate(original)
                       if line == old[0] and original[k:k + len(old)] == old]
            if len(matches) != 1 or matches[0] < cursor:
                raise ValueError(f"{label} 原文缺失、重复或与前一分块重叠")
            start = matches[0]
            result.extend(original[cursor:start])
            result.extend(new)
            cursor = start + len(old)
        result.extend(original[cursor:])
        if any(not line.endswith("\n") for line in result[:-1]):
            raise ValueError(f"{path} 无换行标记只能用于文件末尾")
        save("".join(result))


def apply_patches(base: dict[str, bytes], patches: dict[str, bytes]) -> dict[str, bytes]:
    """按相对文件名排序应用补丁，任一项冲突均不返回半成品。"""
    files = base.copy()
    for name in sorted(patches):
        suffix = name.lower().rsplit(".", 1)[-1]
        if "." not in name or suffix not in {"json", "patch", "diff"}:
            continue
        try:
            source = _text(patches[name], name).replace("\r\n", "\n")
            if suffix == "json":
                _json_edits(files, source)
            else:
                _unified(files, source)
        except ValueError as exc:
            raise ValueError(f"{name}，{exc}") from exc
    return files
