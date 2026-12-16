#!/usr/bin/env python3
"""
比对 Kconfig 与 CMakeLists.txt 中的配置符号（双向集合差），
逐项核对 sdkconfig 启用项的 Kconfig 定义与 CMake 引用，并可检查构建产物时间戳。

无第三方依赖，仅使用 Python 3 标准库。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


KCONFIG_CONFIG_RE = re.compile(r"^\s*(?:menu)?config\s+([A-Za-z0-9_]+)\b")
KCONFIG_DEFAULT_RE = re.compile(r"^\s*default\s+([A-Za-z0-9_]+)\b")
CMAKE_CONFIG_RE = re.compile(r"\bCONFIG_([A-Za-z0-9_]+)\b")
SDKCONFIG_ENABLED_RE = re.compile(r"^CONFIG_([A-Za-z0-9_]+)=(.+)$")


def strip_cmake_comment(line: str) -> str:
    """移除 CMake 行尾注释（简单处理，保留引号内 #）。"""
    in_quotes = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "#" and not in_quotes:
            return line[:idx]
    return line


def parse_kconfig(paths: List[Path], prefix: str = "") -> Tuple[Dict[str, List[str]], List[Tuple[str, str]]]:
    """提取 Kconfig 中的 config 符号（含来源文件:行号）及 choice default。"""
    symbols: Dict[str, List[str]] = {}
    defaults: List[Tuple[str, str]] = []
    for path in paths:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for lineno, raw_line in enumerate(text.splitlines(), 1):
            line = raw_line.split("#", 1)[0]
            m_cfg = KCONFIG_CONFIG_RE.match(line)
            if m_cfg:
                sym = m_cfg.group(1)
                if not prefix or sym.startswith(prefix):
                    symbols.setdefault(sym, []).append(f"{path}:{lineno}")
                continue
            m_def = KCONFIG_DEFAULT_RE.match(line)
            if m_def:
                val = m_def.group(1)
                if not prefix or val.startswith(prefix):
                    defaults.append((val, f"{path}:{lineno}"))
    return symbols, defaults


def parse_cmake(paths: List[Path], prefix: str = "") -> Dict[str, List[str]]:
    """提取 CMakeLists.txt 中去掉 CONFIG_ 前缀后的符号及来源位置。"""
    symbols: Dict[str, List[str]] = {}
    for path in paths:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for lineno, raw_line in enumerate(text.splitlines(), 1):
            line = strip_cmake_comment(raw_line)
            for m in CMAKE_CONFIG_RE.finditer(line):
                sym = m.group(1)
                if not prefix or sym.startswith(prefix):
                    symbols.setdefault(sym, []).append(f"{path}:{lineno}")
    return symbols


def parse_sdkconfig(path: Path, prefix: str = "") -> Dict[str, str]:
    """提取 sdkconfig 中已设置的 CONFIG_* 项。"""
    active: Dict[str, str] = {}
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m = SDKCONFIG_ENABLED_RE.match(line)
        if m:
            sym, val = m.group(1), m.group(2)
            if not prefix or sym.startswith(prefix):
                active[sym] = val
    return active


def check_build_freshness(
    sdkconfig_path: Optional[Path], build_dir: Optional[Path]
) -> Dict[str, object]:
    """检查 build/project_description.json、sdkconfig.h 与 sdkconfig 的时间戳。"""
    info: Dict[str, object] = {}
    if not build_dir:
        return info

    proj_desc = build_dir / "project_description.json"
    sdkconfig_h = build_dir / "config" / "sdkconfig.h"
    info["build_dir"] = str(build_dir)
    info["project_description_exists"] = proj_desc.exists()
    info["sdkconfig_h_exists"] = sdkconfig_h.exists()

    if proj_desc.exists():
        try:
            data = json.loads(proj_desc.read_text(encoding="utf-8", errors="replace"))
            info["target"] = data.get("target")
            info["project_name"] = data.get("project_name")
            info["config_file_in_build"] = data.get("config_file")
        except json.JSONDecodeError as exc:
            info["project_description_error"] = str(exc)

    warnings: List[str] = []
    if sdkconfig_path and sdkconfig_path.exists():
        sdk_mtime = sdkconfig_path.stat().st_mtime
        for label, artifact in [
            ("project_description.json", proj_desc),
            ("config/sdkconfig.h", sdkconfig_h),
        ]:
            if artifact.exists() and sdk_mtime > artifact.stat().st_mtime:
                warnings.append(
                    f"{sdkconfig_path} 修改时间晚于 {artifact}，当前构建产物可能已过期"
                )
    info["warnings"] = warnings
    return info


def build_report(args: argparse.Namespace) -> Tuple[Dict[str, object], bool]:
    kconfig_paths = [Path(p) for p in args.kconfig]
    cmake_paths = [Path(p) for p in args.cmake]

    for p in kconfig_paths + cmake_paths:
        if not p.exists():
            raise FileNotFoundError(f"文件不存在: {p}")

    kconfig_syms, kconfig_defaults = parse_kconfig(kconfig_paths, args.prefix)
    cmake_syms = parse_cmake(cmake_paths, args.prefix)

    k_set: Set[str] = set(kconfig_syms.keys())
    c_set: Set[str] = set(cmake_syms.keys())

    matched = sorted(k_set & c_set)
    only_in_kconfig = sorted(k_set - c_set)
    only_in_cmake = sorted(c_set - k_set)

    missing_defaults = [
        {"symbol": sym, "location": loc}
        for sym, loc in kconfig_defaults
        if sym not in k_set and sym not in {"y", "n", "m"}
    ]

    sdkconfig_info: Optional[Dict[str, object]] = None
    missing_in_kconfig: List[str] = []
    missing_in_cmake: List[str] = []
    sdkconfig_path = Path(args.sdkconfig) if args.sdkconfig else None
    if sdkconfig_path:
        if not sdkconfig_path.exists():
            raise FileNotFoundError(f"sdkconfig 不存在: {sdkconfig_path}")
        active = parse_sdkconfig(sdkconfig_path, args.prefix)
        # CMake 可能仍引用旧板型，必须独立核对其 Kconfig 定义。
        enabled = {sym for sym, val in active.items() if val == "y"}
        missing_in_kconfig = sorted(enabled - k_set)
        missing_in_cmake = sorted(enabled - c_set)
        sdkconfig_info = {
            "path": str(sdkconfig_path),
            "active_matching_prefix": active,
            "enabled_but_missing_in_kconfig": missing_in_kconfig,
            "enabled_but_missing_in_cmake": missing_in_cmake,
        }

    build_info = check_build_freshness(
        sdkconfig_path, Path(args.build_dir) if args.build_dir else None
    )

    has_issues = bool(
        only_in_kconfig
        or only_in_cmake
        or missing_defaults
        or missing_in_kconfig
        or missing_in_cmake
        or build_info.get("warnings")
    )

    report: Dict[str, object] = {
        "prefix": args.prefix or "(all)",
        "summary": {
            "kconfig_count": len(k_set),
            "cmake_count": len(c_set),
            "matched_count": len(matched),
            "only_in_kconfig_count": len(only_in_kconfig),
            "only_in_cmake_count": len(only_in_cmake),
        },
        "only_in_kconfig": [
            {"symbol": s, "locations": kconfig_syms[s]} for s in only_in_kconfig
        ],
        "only_in_cmake": [
            {"symbol": s, "locations": cmake_syms[s]} for s in only_in_cmake
        ],
        "missing_default_targets": missing_defaults,
    }
    if sdkconfig_info is not None:
        report["sdkconfig"] = sdkconfig_info
    if build_info:
        report["build"] = build_info

    return report, has_issues


def print_text_report(report: Dict[str, object]) -> None:
    s = report["summary"]
    print(f"过滤前缀: {report['prefix']}")
    print(
        f"统计: Kconfig={s['kconfig_count']} | CMake={s['cmake_count']} | "
        f"匹配={s['matched_count']} | 仅Kconfig={s['only_in_kconfig_count']} | "
        f"仅CMake={s['only_in_cmake_count']}"
    )

    only_k = report["only_in_kconfig"]
    if only_k:
        print("\n[仅在 Kconfig 定义，未在 CMake 引用]")
        for item in only_k:
            print(f"  - {item['symbol']} ({', '.join(item['locations'])})")

    only_c = report["only_in_cmake"]
    if only_c:
        print("\n[仅在 CMake 引用（CONFIG_*），未在 Kconfig 定义]")
        for item in only_c:
            print(f"  - CONFIG_{item['symbol']} ({', '.join(item['locations'])})")

    missing_def = report["missing_default_targets"]
    if missing_def:
        print("\n[Kconfig default 指向未定义符号]")
        for item in missing_def:
            print(f"  - {item['symbol']} ({item['location']})")

    if "sdkconfig" in report:
        sdk = report["sdkconfig"]
        print(f"\n[sdkconfig 激活项: {sdk['path']}]")
        if sdk["active_matching_prefix"]:
            for k, v in sorted(sdk["active_matching_prefix"].items()):
                print(f"  - CONFIG_{k}={v}")
        else:
            print("  (无匹配项)")
        for key, reason in (
            ("enabled_but_missing_in_kconfig", "在指定的 Kconfig 文件中未找到定义"),
            ("enabled_but_missing_in_cmake", "在指定的 CMake 文件中未找到引用"),
        ):
            if sdk[key]:
                print(f"  ! 警告：以下已启用项{reason}：")
                for sym in sdk[key]:
                    print(f"    - CONFIG_{sym}")

    if "build" in report:
        b = report["build"]
        print(f"\n[构建目录核对: {b['build_dir']}]")
        if b.get("target"):
            print(f"  - target: {b['target']} | project: {b.get('project_name')}")
        if b.get("config_file_in_build"):
            print(f"  - config_file: {b['config_file_in_build']}")
        for w in b.get("warnings", []):
            print(f"  ! 警告: {w}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="双向比对 Kconfig 与 CMakeLists.txt 中的 CONFIG_* 符号，并核对构建一致性。"
    )
    parser.add_argument(
        "--kconfig",
        nargs="+",
        required=True,
        help="一个或多个 Kconfig / Kconfig.projbuild 文件路径",
    )
    parser.add_argument(
        "--cmake",
        nargs="+",
        required=True,
        help="一个或多个 CMakeLists.txt 文件路径",
    )
    parser.add_argument(
        "--prefix",
        default="",
        help="可选符号前缀过滤（不含 CONFIG_），例如 BOARD_TYPE_",
    )
    parser.add_argument("--sdkconfig", help="核对 sdkconfig 中设为 y 的项是否有 Kconfig 定义及 CMake 引用")
    parser.add_argument("--build-dir", help="可选构建目录（如 build）以核对时间戳")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="发现差异或过期构建时返回退出码 1（适合 CI）",
    )
    args = parser.parse_args(argv)

    try:
        report, has_issues = build_report(args)
    except FileNotFoundError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_text_report(report)

    if args.strict and has_issues:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
