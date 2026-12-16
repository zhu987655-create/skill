#!/usr/bin/env python3
"""只读列出 Keil 工程的目标、宏和源文件选择。仅使用 Python 3 标准库。"""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath

# 文件名只作定位提示。启动表和最终符号来源应查链接映射。
HINT = re.compile(
    r"^(?:startup.*|system_stm32.*|main|.*_demo|port|heap_\d+|.*_it)\.(?:c|cpp|s|asm)$",
    re.IGNORECASE,
)


def field(node, key):
    return (node.findtext(key) or "").strip()


def inspect_target(target, project_dir):
    opts = target.find("TargetOption")
    if opts is None:
        raise ValueError("目标缺少 TargetOption")
    common = "TargetCommonOption/"
    compiler = "TargetArmAds/Cads/VariousControls/"
    linker = "TargetArmAds/LDads/"
    result = {
        "target": field(target, "TargetName"),
        "device": field(opts, common + "Device"),
        "cpu": field(opts, common + "Cpu"),
        "uAC6": field(target, "uAC6"),
        "defines": field(opts, compiler + "Define"),
        "includes": field(opts, compiler + "IncludePath"),
        "scatter": field(opts, linker + "ScatterFile"),
        "use_target_memory": field(opts, linker + "umfTarg"),
        "output_dir": field(opts, common + "OutputDirectory"),
        "output_name": field(opts, common + "OutputName"),
        "create_hex": field(opts, common + "CreateHexFile"),
        "notes": [],
        "files": [],
    }
    # 仅提示明显的相对路径列表，避免把 NAME="path" 这类宏误判为目录。
    defines = [v.strip() for v in result["defines"].split(";") if v.strip()]
    if len(defines) > 1 and all(v.startswith((".\\", "..\\", "./", "../")) for v in defines):
        result["notes"].append("Define 似乎是目录列表，请核对 C/C++ 的 Define 与 IncludePath。")
    for group in target.findall("Groups/Group"):
        group_flag = field(group, "GroupOption/CommonProperty/IncludeInBuild")
        for item in group.findall("Files/File"):
            raw = field(item, "FilePath")
            file_flag = field(item, "FileOption/CommonProperty/IncludeInBuild")
            # 保留原始开关。组被排除时，不把组内文件当成有效入口。
            excluded = "0" in (group_flag, file_flag)
            winpath = PureWindowsPath(raw)
            # 跨主机或依赖工具变量的路径不可直接判为缺失。
            exists = None
            if raw and not winpath.anchor and not any(c in raw for c in "$%<>"):
                exists = project_dir.joinpath(*winpath.parts).is_file()
            result["files"].append({
                "group": field(group, "GroupName"),
                "path": raw,
                "group_flag": group_flag,
                "file_flag": file_flag,
                "excluded": excluded,
                "exists": exists,
                "hint": bool(HINT.fullmatch(winpath.name)),
            })
    return result


def inspect(project, selected):
    root = ET.parse(project).getroot()
    # 兼容声明默认命名空间的 XML。
    for tag in root.iter():
        tag.tag = tag.tag.rsplit("}", 1)[-1]
    targets = root.findall("Targets/Target")
    choices = [field(t, "TargetName") for t in targets]
    if not targets:
        raise ValueError("未找到 Targets/Target，请传入 .uvprojx 或 .uvproj 工程")
    if selected is not None and selected not in choices:
        raise ValueError("目标不存在，可选目标为 " + ", ".join(choices))
    return [inspect_target(t, project.parent) for t in targets
            if selected is None or field(t, "TargetName") == selected]


def print_target(info):
    print(f"\n[{info['target']}] {info['device']}  uAC6={info['uAC6']}")
    print(f"  CPU  {info['cpu']}")
    print(f"  目标宏  {info['defines']}")
    for note in info["notes"]:
        print(f"  [复核] {note}")
    print(f"  Scatter  {info['scatter']}  umfTarg={info['use_target_memory']}")
    print(f"  输出目录  {info['output_dir']}  名称  {info['output_name']}  HEX={info['create_hex']}")
    for item in info["files"]:
        missing = item["exists"] is False and not item["excluded"]
        if not item["hint"] and not missing:
            continue
        label = "排除" if item["excluded"] else "候选"
        if missing:
            label = "路径未找到"
        print(f"  [{label}] {item['group']}  {item['path']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="Keil XML 工程文件")
    parser.add_argument("--target", help="精确匹配一个 Target，省略则逐个列出")
    parser.add_argument("--json", action="store_true", help="包含全部文件和原始编译开关")
    args = parser.parse_args()
    try:
        items = inspect(args.project, args.target)
    except (OSError, ET.ParseError, ValueError, LookupError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        print("按工程 XML 筛选文件。用构建日志和 .map 确认实际链接结果。")
        for item in items:
            print_target(item)


if __name__ == "__main__":
    main()
