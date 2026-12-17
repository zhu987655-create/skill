"""将用户在安装目录里的直接改动合并到新生成的技能中。"""

from difflib import SequenceMatcher


def _changes(base, other, reverse):
    """将每段修改表示成旧版的半开行区间及替换内容。"""
    if reverse:
        base, other = base[::-1], other[::-1]
    for op, start, end, i, j in SequenceMatcher(None, base, other, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if reverse:
            yield len(base) - end, len(base) - start, other[i:j][::-1]
        else:
            yield start, end, other[i:j]


def _combine(path, base, local, new, reverse=False):
    changes = list(_changes(base, local, reverse))
    changes.extend(_changes(base, new, reverse))
    output, cursor, last = [], 0, None
    for change in sorted(changes, key=lambda part: part[:2]):
        start, end, lines = change
        if change == last:
            continue
        # 同一位置的不同插入没有明确的先后关系。区间边界上的单次插入可以保留。
        if start < cursor or (last and last[:2] == (start, end)):
            raise ValueError(f"{path} 第 {start + 1} 行存在重叠修改")
        # 一侧的插入可能已经包含在另一侧的整段替换中，不能重复插入或擅自去重。
        if last and start == cursor:
            a, b, prior = last
            if ((a == b and lines[:len(prior)] == prior)
                    or (start == end and prior[-len(lines):] == lines)):
                raise ValueError(f"{path} 第 {start + 1} 行附近的插入与替换无法区分")
        output.extend(base[cursor:start])
        output.extend(lines)
        cursor, last = end, change
    output.extend(base[cursor:])
    return output


def _merge_text(path, *versions):
    try:
        if any(b"\x00" in data for data in versions):
            raise ValueError
        lines = [data.decode("utf-8").splitlines(keepends=True) for data in versions]
    except ValueError:
        raise ValueError(f"{path} 双方都修改了二进制或非 UTF-8 文件") from None

    # 重复行可能有多种对齐方式。正反向合并结果不一致时，不猜测用户意图。
    merged = _combine(path, *lines)
    other = _combine(path, *lines, reverse=True)
    if merged != other:
        row = next((i for i, (a, b) in enumerate(zip(merged, other)) if a != b),
                   min(len(merged), len(other)))
        raise ValueError(f"{path} 第 {row + 1} 行附近的合并位置不唯一")
    for row, line in enumerate(merged[:-1], 1):
        if not line.endswith(("\n", "\r")):
            raise ValueError(f"{path} 第 {row} 行的换行符存在冲突")
    return "".join(merged).encode("utf-8")


def merge_trees(previous: dict, installed: dict, incoming: dict) -> dict:
    """按路径合并上次生成的内容、当前实装内容、本次生成的内容。冲突时不修改输入。"""
    merged = {}
    for path in sorted(previous.keys() | installed.keys() | incoming.keys()):
        base, local, new = previous.get(path), installed.get(path), incoming.get(path)
        if local == base or local == new:
            data = new
        elif new == base:
            data = local
        elif base is None:
            raise ValueError(f"{path} 两边新增了不同内容的同名文件")
        elif local is None or new is None:
            raise ValueError(f"{path} 一边删除了文件，另一边修改了文件")
        else:
            data = _merge_text(path, base, local, new)
        if data is not None:
            merged[path] = data
    if "SKILL.md" not in merged:
        raise ValueError("合并后缺少 SKILL.md")
    return merged
