"""从技能源码生成 ZIP 和清单。--check 只核对已发布的文件。"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import tempfile
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "embedded-firmware-style"
MANIFEST = ROOT / "manifest.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_name(name):
    """压缩包名和每一层目录名都必须能安全地用作 Windows 文件名。"""
    if (not isinstance(name, str) or not name or name.endswith((" ", "."))
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or re.match(r'^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(\.|$)', name, re.I)):
        raise ValueError(f"无效文件名 {name!r}")


def source_files():
    files = {}
    seen = set()
    pending = [SOURCE]
    while pending:
        path = pending.pop()
        validate_name(path.name)
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"不打包符号链接或重解析点 {path}")
        rel = path.relative_to(SOURCE).as_posix()
        if rel.split("/")[0].casefold() in {"custom", "patches", "records"}:
            raise ValueError(f"个人目录不可发布，请移出源码 {path}")
        if rel.casefold() in seen:
            raise ValueError(f"Windows 文件名冲突 {rel}")
        seen.add(rel.casefold())
        if (path.name.casefold() in {".git", "__pycache__", ".env", ".corpus"}
                or path.suffix.casefold() in {".pyc", ".sqlite3", ".db", ".jsonl"}):
            raise ValueError(f"请移出本地配置或缓存后再打包 {path}")
        if stat.S_ISREG(info.st_mode):
            files[rel] = path.read_bytes()
        elif stat.S_ISDIR(info.st_mode):
            pending.extend(path.iterdir())
        else:
            raise ValueError(f"非常规文件 {path}")
    if "SKILL.md" not in files:
        raise ValueError("缺少 SKILL.md")
    return dict(sorted(files.items()))


def build(archive, files):
    with ZipFile(archive, "w") as z:
        for name, data in files.items():
            # 固定 ZIP 时间戳，避免仅因复制文件就生成新版本。
            entry = ZipInfo(f"{SOURCE.name}/{name}")
            entry.create_system = 3
            executable = name.endswith(".sh") or (name.startswith("scripts/") and name.endswith(".py"))
            entry.external_attr = (0o100755 if executable else 0o100644) << 16
            z.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def describe(archive, files):
    """清单的逐文件摘要来自源码。先读回 ZIP，确保没有遗漏或重复条目。"""
    with ZipFile(archive) as z:
        expected = {f"{SOURCE.name}/{p}" for p in files}
        if len(z.infolist()) != len(files) or set(z.namelist()) != expected:
            raise ValueError("ZIP 文件列表与源码不一致")
        for name, data in files.items():
            if z.read(f"{SOURCE.name}/{name}") != data:
                raise ValueError(f"ZIP 内容与源码不一致 {name}")
    sha = digest(archive.read_bytes())
    return {
        "schema": 1,
        "skill": SOURCE.name,
        "version": "sha256-" + sha[:16],
        "archive": archive.name,
        "sha256": sha,
        "fileCount": len(files),
        "files": [{"path": p, "sha256": digest(data)} for p, data in files.items()],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--archive", help="指定本次及后续打包使用的 ZIP 文件名")
    action.add_argument("--check", action="store_true", help="只读核对源码、清单和 ZIP")
    args = parser.parse_args()
    name = args.archive
    if name is None:
        if MANIFEST.exists() or args.check:
            previous = json.loads(MANIFEST.read_text(encoding="utf-8"))
            name = previous["archive"]
        else:
            name = SOURCE.name + ".zip"
    validate_name(name)
    if not name.lower().endswith(".zip"):
        raise ValueError("指定的文件名需要以 .zip 结尾")
    files = source_files()
    if args.check:
        info = describe(ROOT / name, files)
        if json.dumps(info, sort_keys=True) != json.dumps(previous, sort_keys=True):
            raise ValueError("清单与当前 ZIP 或源码不一致")
    else:
        # 生成和验证均在临时目录完成。最后替换清单，任何中断都不会让错配的包通过校验。
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            archive = Path(tmp) / name
            manifest = Path(tmp) / MANIFEST.name
            build(archive, files)
            info = describe(archive, files)
            manifest.write_bytes((json.dumps(info, ensure_ascii=False, indent=2) + "\n").encode())
            archive.replace(ROOT / name)
            manifest.replace(MANIFEST)
    print(info["version"], info["archive"], info["fileCount"], "files")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as exc:
        raise SystemExit(f"发布检查失败，{exc}") from exc
