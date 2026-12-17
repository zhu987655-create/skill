"""安装文件与个人快照。所有写入都留在本机，不向发布包回写。"""

from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
from uuid import uuid4
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from package_release import SOURCE, digest, validate_name


SKILL = SOURCE.name
HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
TARGET = HOME / "skills" / SKILL
PROFILE = HOME / SKILL
RECORDS = PROFILE / "records"
CURRENT = RECORDS / "current.json"
HISTORY = RECORDS / "history"
OBJECTS = RECORDS / "objects"


def regular_path(path):
    """拒绝目录联接和符号链接，包括指向不存在目标的链接。"""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"不跟随链接或重解析点 {path}")
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise ValueError(f"非常规文件 {path}")
    return True


def check_paths():
    for folder in (TARGET, PROFILE):
        resolved = folder.resolve()
        source = SOURCE.resolve()
        if resolved.is_relative_to(source) or source.is_relative_to(resolved):
            raise ValueError("请把 CODEX_HOME 放在技能源码之外，避免个人资料进入发布包")
    for path in (TARGET.parent, TARGET, PROFILE, PROFILE / "custom", PROFILE / "patches",
                 RECORDS, CURRENT, OBJECTS, HISTORY):
        regular_path(path)


def check_names(names):
    seen = {}
    for name in names:
        parts = name.split("/")
        for i, part in enumerate(parts, 1):
            validate_name(part)
            if part.casefold() == ".git":
                raise ValueError(f"不能把 Git 工作目录当作安装目录 {name}")
            prefix = "/".join(parts[:i])
            key = prefix.casefold()
            if key in seen and (seen[key] != prefix or i == len(parts)):
                raise ValueError(f"目录或文件名冲突 {name}")
            seen[key] = prefix if i < len(parts) else None


def read_tree(folder):
    files = {}
    if not regular_path(folder):
        return files
    pending = [folder]
    while pending:
        for path in pending.pop().iterdir():
            regular_path(path)
            if path.name.casefold() == ".git":
                raise ValueError(f"发现 Git 工作目录，已停止 {path}")
            if path.is_dir():
                pending.append(path)
            else:
                files[path.relative_to(folder).as_posix()] = path.read_bytes()
    check_names(files)
    return files


def unpack(data, prefix=""):
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        for entry in entries:
            kind = stat.S_IFMT(entry.external_attr >> 16)
            if (entry.is_dir() or not entry.filename.startswith(prefix)
                    or kind not in (0, stat.S_IFREG) or entry.orig_filename != entry.filename):
                raise ValueError(f"无效的 ZIP 条目 {entry.filename}")
        check_names(entry.filename[len(prefix):] for entry in entries)
        return {entry.filename[len(prefix):]: archive.read(entry) for entry in entries}


def read_release(root):
    """只认同一份独立清单，避免混用不同版本或从待装 ZIP 生成校验基准。"""
    manifest = root / "manifest.json"
    regular_path(manifest)
    info = json.loads(manifest.read_bytes())
    name = info["archive"]
    validate_name(name)
    if not name.lower().endswith(".zip") or info["skill"] != SKILL:
        raise ValueError("压缩包名称或技能标识无效")
    regular_path(root / name)
    data = (root / name).read_bytes()
    sha = digest(data)
    if sha != info["sha256"] or info["version"] != "sha256-" + sha[:16]:
        raise ValueError(f"压缩包校验失败 {name}")
    files = unpack(data, SKILL + "/")
    expected = [{"path": n, "sha256": digest(files[n])} for n in sorted(files)]
    if (type(info["schema"]) is not int or info["schema"] != 1
            or type(info["fileCount"]) is not int or info["fileCount"] != len(files)
            or info["files"] != expected or "SKILL.md" not in files):
        raise ValueError("文件列表、数量或逐文件摘要与清单不一致")
    return info["version"], files


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + uuid4().hex + ".tmp")
    try:
        with tmp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def save_json(path, value):
    atomic_write(path, (json.dumps(value, indent=2) + "\n").encode())


def store_tree(files):
    """用内容摘要复用完全相同的快照。"""
    check_names(files)
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        for name in sorted(files):
            archive.writestr(ZipInfo(name), files[name], compress_type=ZIP_DEFLATED)
    data = buf.getvalue()
    key = digest(data)
    path = OBJECTS / (key + ".zip")
    if not regular_path(path):
        atomic_write(path, data)
    if load_tree(key) != files:
        raise ValueError("快照复核失败")
    return key


def load_tree(key):
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("快照编号无效")
    path = OBJECTS / (key + ".zip")
    regular_path(path)
    data = path.read_bytes()
    if digest(data) != key:
        raise ValueError(f"本地备份损坏 {path.name}")
    return unpack(data)


def write_tree(folder, files):
    check_names(files)
    folder.mkdir()
    for name, data in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if os.name != "nt" and (name.endswith(".sh") or
                                (name.startswith("scripts/") and name.endswith(".py"))):
            path.chmod(0o755)
    if read_tree(folder) != files:
        raise ValueError("暂存文件校验失败")


def switch(live, desired, previous, state):
    """先在同一卷暂存并校验，再切换目录。状态保存失败时把旧目录放回。"""
    if live == desired and previous == state:
        print("已是目标版本，无需改动。")
        return
    if desired == live:
        save_json(CURRENT, state)
        return
    record = {"installed": store_tree(live), "state": previous} if live else None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    history_path = HISTORY / (stamp + ".json")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".efs-", dir=HOME))
    before, after = tmp / "before", tmp / "after"
    committed = False
    try:
        write_tree(after, desired)
        if read_tree(TARGET) != live:
            raise ValueError("暂存期间安装目录已变化，请重新预览")
        if TARGET.exists():
            TARGET.rename(before)
        try:
            after.rename(TARGET)
            try:
                if record:
                    save_json(history_path, record)
                save_json(CURRENT, state)
                committed = True
            except BaseException:
                TARGET.rename(after)
                history_path.unlink(missing_ok=True)
                raise
        except BaseException:
            if before.exists():
                before.rename(TARGET)
            raise
    finally:
        # 仅清理本次创建的工作目录。还原失败时保留原始目录供恢复。
        if (tmp.resolve().parent == HOME and tmp.name.startswith(".efs-")
                and (not before.exists() or committed)):
            shutil.rmtree(tmp)
        else:
            print("请保留恢复目录", tmp)
    if record:
        print("已备份原安装", stamp)
