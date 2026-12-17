"""按固定版本采集文件，在独立数据库完成重建后再替换上次索引。"""

from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
from urllib.parse import quote

from corpus_blocks import extract_blocks, fingerprint
from corpus_quality import grade, inspect_file
from corpus_terms import index_terms
from corpus_transport import MAX_FILE_BYTES, fetch_file, resolve_revision, validate_source


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "corpus/sources.json"
DB = ROOT / ".corpus/index.sqlite3"
RESUME_ID = int.from_bytes(b"EFS1", "big")
CACHE_TABLE = "CREATE TABLE cache(host,repo,revision,path,sha256,body BLOB, PRIMARY KEY(host,repo,revision,path))"
SCHEMA = f"""
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
{CACHE_TABLE};
CREATE TABLE documents(doc INTEGER PRIMARY KEY, source,host,repo,revision,path,tags,
                       license,license_path,license_sha256,file_sha256, UNIQUE(host,repo,revision,path));
CREATE TABLE blocks(id TEXT UNIQUE,doc INTEGER REFERENCES documents(doc),symbol,start,end,
                    fingerprint,score,reasons,context,code);
CREATE INDEX fingerprints ON blocks(fingerprint);
CREATE TABLE rejected(source,path,reason);
CREATE VIRTUAL TABLE lookup USING fts5(symbol,topics,comments,body,tokenize='unicode61');
CREATE VIEW records AS SELECT b.rowid AS idx,b.*,d.source,d.host,d.repo,d.revision,d.path,d.tags,
    d.license,d.license_path,d.license_sha256,d.file_sha256 FROM blocks b JOIN documents d USING(doc);
PRAGMA user_version=1;
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def url(record, license_file=False):
    host = {"github": "github.com", "gitee": "gitee.com"}[record["host"]]
    path = record["license_path" if license_file else "path"]
    link = f"https://{host}/{record['repo']}/blob/{record['revision']}/{quote(path)}"
    if not license_file:
        link += f"#L{record['start']}"
        if record["host"] == "github":
            link += f"-L{record['end']}"
    return link


def connect(path):
    if not path.is_file():
        raise ValueError(f"尚无索引，请先执行 sync。预期路径 {path}")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("索引版本不兼容，请使用新的数据库路径")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"metadata", "cache", "documents", "blocks", "rejected", "lookup"} <= tables or not (
                db.execute("SELECT 1 FROM metadata WHERE key='catalog'").fetchone()):
            raise ValueError("目标并非嵌入式索引，请使用新的数据库路径")
    except Exception:
        db.close()
        raise
    return db


def load_catalog(path, latest=False):
    config = json.loads(path.read_bytes())
    if config["schema"] != 1 or not config["sources"]:
        raise ValueError("清单格式错误或未指定来源")
    if type(config["min_score"]) is not int or not 1 <= config["min_score"] <= 100:
        raise ValueError("min_score 应在 1 到 100 之间")
    seen, keys = set(), set()
    for src in config["sources"]:
        key, host, repo = src["id"], src["host"], src["repo"]
        if not re.fullmatch("[a-z0-9_-]+", key) or key in keys or not src["files"]:
            raise ValueError(f"来源编号重复、非法或缺少文件 {key}")
        keys.add(key)
        if latest:
            src["revision"] = resolve_revision(host, repo, src["branch"])
        rev = src["revision"]
        if src["license_path"] != "@self":
            validate_source(host, repo, rev, src["license_path"])
        for entry in src["files"]:
            path = entry["path"]
            validate_source(host, repo, rev, path)
            if (host, repo, path) in seen or not isinstance(entry["tags"], str):
                raise ValueError(f"条目重复或标签错误 {key}/{path}")
            seen.add((host, repo, path))
    return config


def read_bytes(key, old, mirror, offline, counts, checkpoint=None):
    host, repo, rev, path = key
    for label, db in (("resume", checkpoint), ("cache", old)):
        if db is None:
            continue
        cached = db.execute(
            "SELECT sha256,body FROM cache WHERE host=? AND repo=? AND revision=? AND path=?", key
        ).fetchone()
        if cached is not None:
            digest, body = cached
            if not isinstance(body, bytes) or len(body) > MAX_FILE_BYTES or sha(body) != digest:
                raise ValueError(f"缓存损坏，请使用 --refresh 重取 {repo}/{path}")
            counts[label] += 1
            return body
    if mirror:
        base = mirror.resolve()
        candidate = (base / host / repo / rev / path).resolve()
        if not candidate.is_relative_to(base):
            raise ValueError("镜像路径越界")
        if candidate.is_file():
            if candidate.stat().st_size > MAX_FILE_BYTES:
                raise ValueError("镜像文件过大")
            counts["mirror"] += 1
            return candidate.read_bytes()
    if offline:
        raise ValueError(f"离线缺少 {repo}@{rev}/{path}")
    try:
        data = fetch_file(*key)
    except (ValueError, OSError) as err:
        raise ValueError(f"{host}/{repo}/{path} 采集失败，{err}") from err
    counts["api"] += 1
    return data


def ingest(db, src, entry, body, notice, threshold):
    path = entry["path"]
    try:
        text = inspect_file(body, src["license"], notice)
    except ValueError as err:
        db.execute("INSERT INTO rejected VALUES (?,?,?)", (src["id"], path, str(err)))
        return False
    blocks = extract_blocks(text, path)
    if not blocks:
        db.execute("INSERT INTO rejected VALUES (?,?,?)", (src["id"], path, "未识别完整实现"))
        return False
    key = (src["host"], src["repo"], src["revision"])
    license_path = path if src["license_path"] == "@self" else src["license_path"]
    file_hash, notice_hash = sha(body), sha(notice)
    for name, digest, data in ((path, file_hash, body), (license_path, notice_hash, notice)):
        db.execute("INSERT OR IGNORE INTO cache VALUES(?,?,?,?,?,?)", (*key, name, digest, data))
    doc = db.execute("INSERT INTO documents VALUES(NULL,?,?,?,?,?,?,?,?,?,?)", (
        src["id"], *key, path, entry["tags"], src["license"], license_path, notice_hash, file_hash
    )).lastrowid
    tags = index_terms(" ".join((src["id"], src["repo"], entry["tags"], path)))
    for block in blocks:
        score, reasons = grade(block)
        code = block["code"]
        marker = fingerprint(code)
        # 同一提交的离线镜像也可能变化。来源字节或许可变化都必须重新审核。
        identity = [*key, path, file_hash, src["license"], license_path, notice_hash,
                    block["start"], block["end"], sha(code.encode())]
        uid = sha(json.dumps(identity, ensure_ascii=False).encode())
        row = db.execute("INSERT INTO blocks VALUES(?,?,?,?,?,?,?,?,?,?)", (
            uid, doc, block["name"], block["start"], block["end"], marker, score,
            json.dumps(reasons, ensure_ascii=False), block["context"], code
        )).lastrowid
        if score >= threshold:
            db.execute("INSERT INTO lookup(rowid,symbol,topics,comments,body) VALUES(?,?,?,?,?)",
                       (row, index_terms(block["name"]), tags,
                        index_terms(block["context"]), index_terms(code)))
    return True


@contextmanager
def resume_cache(destination, enabled, refresh):
    """限流或中断后保留已通过检查的原文。仅在正式索引替换成功后清理。"""
    if not enabled:
        yield None
        return
    path = destination.with_name(destination.name + ".resume.sqlite3")
    try:
        path.touch(exist_ok=False)
        new = True
    except FileExistsError:
        new = False
    identity = path.lstat()
    if not stat.S_ISREG(identity.st_mode) or identity.st_nlink != 1:
        raise ValueError(f"续传路径不是普通独立文件 {path}")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        # 限定数据库用途及唯一表结构，不对同名的其他数据库执行写入或删除。
        if new:
            db.executescript(f"BEGIN; PRAGMA application_id={RESUME_ID}; {CACHE_TABLE}; COMMIT;")
        schema = db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
        if db.execute("PRAGMA application_id").fetchone()[0] != RESUME_ID or schema != [(CACHE_TABLE,)]:
            raise ValueError(f"非本工具的续传文件，请检查 {path}")
        if refresh:
            with db:
                db.execute("DELETE FROM cache")
        yield db
    if os.path.samestat(identity, path.lstat()):
        path.unlink()


@contextmanager
def staging(destination, resume=False, refresh=False):
    destination.parent.mkdir(parents=True, exist_ok=True)
    lock = destination.with_suffix(".sync.lock")
    try:
        handle = lock.open("x")
    except FileExistsError:
        raise ValueError(f"同步进行中或上次中断，请检查 {lock}") from None
    try:
        with handle:
            handle.write(str(os.getpid()))
        with resume_cache(destination, resume, refresh) as checkpoint, \
                tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
            stage = Path(tmp) / "new.sqlite3"
            yield stage, checkpoint
            os.replace(stage, destination)
    finally:
        lock.unlink(missing_ok=True)


def sync(dest, catalog=CATALOG, *, latest=False, offline=False, refresh=False, mirror=None, resume=False):
    if offline and latest:
        raise ValueError("--latest 需要联网，无法与 --offline 同时使用")
    if dest.is_symlink() or dest.suffix not in {".sqlite3", ".db"}:
        raise ValueError("索引必须是普通 .sqlite3 或 .db 文件")
    config = load_catalog(catalog, latest)
    counts = Counter()
    with staging(dest, resume, refresh) as (stage, checkpoint):
        old = connect(dest) if dest.exists() else None
        try:
            with closing(sqlite3.connect(stage)) as db:
                db.executescript(SCHEMA)
                for src in config["sources"]:
                    # 只在一个仓库内复用下载的许可正文，拒绝的文件不落盘。
                    shared = None
                    key = (src["host"], src["repo"], src["revision"])

                    def get(path):
                        return read_bytes((*key, path), None if refresh else old,
                                          mirror, offline, counts, None if refresh else checkpoint)

                    if src["license_path"] != "@self":
                        shared = get(src["license_path"])
                    for entry in src["files"]:
                        body = get(entry["path"])
                        accepted = ingest(db, src, entry, body, body if shared is None else shared,
                                          config["min_score"])
                        if checkpoint is not None and accepted:
                            # 只转存已通过整文件筛选的条目，不复用旧评分或索引。
                            rows = db.execute(
                                "SELECT * FROM cache WHERE host=? AND repo=? AND revision=? AND path IN (?,?)",
                                (*key, entry["path"], src["license_path"]))
                            with checkpoint:
                                checkpoint.executemany("INSERT OR IGNORE INTO cache VALUES(?,?,?,?,?,?)", rows)
                if not db.execute("SELECT 1 FROM lookup LIMIT 1").fetchone():
                    raise ValueError("没有合格的检索块，未替换原索引")
                for key, value in {"catalog": config, "fetched": dict(counts),
                                   "indexed_utc": datetime.now(timezone.utc).isoformat()}.items():
                    db.execute("INSERT INTO metadata VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))
                db.commit()
                if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise ValueError("索引完整性检查未通过")
        finally:
            if old is not None:
                old.close()
    return dict(counts)
