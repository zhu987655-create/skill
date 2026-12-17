"""维护和查询本机嵌入式参考库。默认只返回元数据，不执行采集到的代码。"""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

from corpus_index import CATALOG, DB, connect, sync, url
from corpus_review import source_family, validate_reviews
from corpus_terms import query_groups


def metadata(db):
    return {k: json.loads(v) for k, v in db.execute("SELECT key,value FROM metadata")}


def stats(db):
    info = metadata(db)
    threshold = info["catalog"]["min_score"]
    rows = [dict(row) for row in db.execute("""
        SELECT source,host,repo,revision,COUNT(DISTINCT path) AS files,COUNT(*) AS extracted,
               SUM(score>=?) AS passed FROM records GROUP BY source ORDER BY source
    """, (threshold,))]
    n = sum(r["passed"] for r in rows)
    unique = db.execute("SELECT COUNT(DISTINCT fingerprint) FROM blocks WHERE score>=?",
                        (threshold,)).fetchone()[0]
    excluded = [dict(row) for row in db.execute("SELECT * FROM rejected")]
    total = sum(r["extracted"] for r in rows)
    return {"sources": len(rows), "families": len({source_family(r["repo"]) for r in rows}),
            "files": sum(r["files"] for r in rows),
            "extracted": total, "filtered": total - n, "duplicates": n - unique,
            "searchable": unique, "min_score": threshold, "rejected_files": excluded,
            "hosts": dict(Counter(r["host"] for r in rows)), "by_source": rows,
            "indexed_utc": info["indexed_utc"], "fetched": info["fetched"]}


def describe(row, full=False):
    fields = ("id", "source", "host", "repo", "revision", "path", "tags", "symbol", "start",
              "end", "license", "license_sha256", "file_sha256", "fingerprint", "score")
    result = {key: row[key] for key in fields}
    result.update(source_url=url(row), license_url=url(row, True),
                  reasons=json.loads(row["reasons"]))
    if full:
        result.update(code=row["code"], context=row["context"])
    return result


def search(db, query, *, limit=5, source=None, license_id=None, host=None, strict=True):
    groups = query_groups(query)
    if not groups:
        raise ValueError("请给出具体的接口、型号或功能名")
    clauses, params = [], []
    for field, value in (("source", source), ("license", license_id), ("host", host)):
        if value:
            clauses.append("r." + field + "=?")
            params.append(value)
    sections = ["(" + " OR ".join('"' + w + '"' for w in g) + ")" for g in groups]
    sql = """SELECT r.*,bm25(lookup,10,3,2,1) AS relevance,
             lookup.symbol AS names,lookup.topics AS keywords,
             lookup.comments AS docs,lookup.body AS terms
             FROM lookup JOIN records r ON r.idx=lookup.rowid WHERE lookup MATCH ?"""
    if clauses:
        sql += " AND " + " AND ".join(clauses)
    sql += " ORDER BY relevance,r.score DESC,r.id LIMIT 300"
    rows = db.execute(sql, (" AND ".join(sections), *params)).fetchall()
    if not rows and not strict and len(groups) > 1:
        rows = db.execute(sql, (" OR ".join(sections), *params)).fetchall()

    unique = {}
    for row in rows:
        words = set(" ".join(row[key] for key in ("names", "keywords", "docs", "terms")).split())
        matched = sum(not words.isdisjoint(g) for g in groups)
        exact = int(row["symbol"].casefold() == query.strip().casefold())
        name_parts = row["names"].split()
        named = sum(not set(name_parts).isdisjoint(g) for g in groups)
        # 同样命中时优先接口本身，避免附带更多限定词的辅助函数挤掉目标。
        # 第一个词可能是完整标识符，后面才是拆出的独立词。
        parts = name_parts[1:] if len(name_parts) > 1 else name_parts
        direct = int(bool(parts) and all(any(word in g for g in groups) for word in parts))
        public = int(not row["symbol"].startswith("_") and not row["symbol"].endswith("_"))
        rank = (matched, exact, named, public, direct, -row["relevance"], row["score"])
        record = describe(row)
        record.update(matched=matched, groups=len(groups))
        key = row["fingerprint"]
        if key not in unique or unique[key][0] < rank:
            unique[key] = rank, record
    return [v[1] for v in sorted(unique.values(), key=lambda v: v[0], reverse=True)[:limit]]


def check_search(db, cases):
    """用已知符号和应无结果的查询检查索引。只比较元数据，不执行代码。"""
    if not isinstance(cases, list) or not cases:
        raise ValueError("至少需要一条检索检查")
    results = []
    for case in cases:
        query = case["query"]
        hits = search(db, query, limit=3)
        actual = [[r["source"], r["symbol"]] for r in hits]
        expected = [] if case.get("empty") is True else [case["source"], case["symbol"]]
        ok = expected in actual if expected else not actual
        results.append(dict(query=query, expected=expected, actual=actual, ok=ok))
    return dict(passed=sum(x["ok"] for x in results), total=len(results), results=results)


def show(db, prefix):
    if not re.fullmatch("[0-9a-f]{8,64}", prefix):
        raise ValueError("请使用至少 8 位的代码块编号")
    rows = db.execute("SELECT * FROM records WHERE id LIKE ? LIMIT 2", (prefix + "%",)).fetchall()
    if len(rows) != 1:
        raise ValueError("未找到该编号，或需要更长的编号")
    result = describe(rows[0], full=True)
    result["eligible"] = rows[0]["score"] >= metadata(db)["catalog"]["min_score"]
    result["origins"] = [url(r) for r in db.execute(
        "SELECT * FROM records WHERE fingerprint=? ORDER BY id", (result["fingerprint"],))]
    return result


def eligible_records(db):
    threshold = metadata(db)["catalog"]["min_score"]
    rows = db.execute("SELECT * FROM records WHERE score>=? ORDER BY score DESC,id", (threshold,))
    return {row["id"]: describe(row) for row in rows}


def candidates(records, per_source, exclude=()):
    """镜像共用配额。仓库内优先覆盖不同文件，再轮流取同一文件的其他实现。"""
    queues = defaultdict(list)
    seen = set(exclude)
    counts = Counter()
    for item in records.values():
        if item["fingerprint"] in seen:
            continue
        key = source_family(item["repo"])
        path = (key, item["path"])
        queues[key].append((counts[path], item))
        counts[path] += 1
    for queue in queues.values():
        queue.sort(key=lambda pair: pair[0])
        queue.reverse()
    for _ in range(per_source):
        for key in sorted(queues):
            while queues[key]:
                _, item = queues[key].pop()
                if item["fingerprint"] in seen:
                    continue
                seen.add(item["fingerprint"])
                yield dict(item, status="pending", rights="unconfirmed", rights_note="",
                           prompt="", answer="", verification="", evidence="", reviewer="", split="")
                break


def output(path, text):
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        print(f"已生成 {path}")
    else:
        print(text, end="")


def summary(info):
    print(f"{info['sources']} 个来源，归为 {info['families']} 组，{info['files']} 份源码，"
          f"提取 {info['extracted']} 个实现，"
          f"过滤 {info['filtered']} 个，重复 {info['duplicates']} 个，可检索 {info['searchable']} 个。")
    print("获取方式", info["fetched"])
    for entry in info["by_source"]:
        print(entry["source"], entry["host"], entry["repo"], entry["passed"], "/", entry["extracted"])
    for row in info["rejected_files"]:
        print("跳过", row["source"], row["path"], row["reason"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=DB, help="指定本机数据库")
    sub = p.add_subparsers(dest="action", required=True)
    s = sub.add_parser("sync", help="按来源清单采集、筛选并重建索引")
    s.add_argument("--catalog", type=Path, default=CATALOG)
    s.add_argument("--latest", action="store_true", help="解析各仓库当前分支的新提交")
    s.add_argument("--refresh", action="store_true", help="忽略已有缓存")
    s.add_argument("--resume", action="store_true", help="保留已通过筛选的进度，支持限流或中断后继续")
    s.add_argument("--offline", action="store_true", help="只使用已缓存或离线提供的文件")
    s.add_argument("--mirror", type=Path, help="经独立校验的本地镜像根目录")
    sub.add_parser("stats", help="统计与拒收原因")
    s = sub.add_parser("check", help="核对前三项匹配及空结果用例")
    s.add_argument("--cases", type=Path, default=CATALOG.with_name("checks.json"))
    s = sub.add_parser("search", help="搜索中英文关键词和 API")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=5)
    s.add_argument("--source")
    s.add_argument("--host", choices=("github", "gitee"))
    s.add_argument("--license")
    modes = s.add_mutually_exclusive_group()
    modes.add_argument("--strict", dest="strict", action="store_true", help="匹配所有词组（默认）")
    modes.add_argument("--partial", dest="strict", action="store_false", help="无完整匹配时放宽条件")
    s.set_defaults(strict=True)
    sub.add_parser("show", help="查看指定实现及出处").add_argument("id")
    for op in ("sync", "stats", "search", "show", "check"):
        sub.choices[op].add_argument("--json", action="store_true")
    sub.add_parser("snapshot", help="导出实际使用的固定版本清单")
    s = sub.add_parser("candidates", help="导出待审元数据，不含源码")
    s.add_argument("--per-repo", type=int, default=5)
    s.add_argument("--exclude", type=Path, action="append", default=[], help="跳过既有候选或审核表中的指纹，可重复传入")
    sub.add_parser("curate", help="合并核查人工审核表并生成带依据的训练候选").add_argument("reviews", nargs="+", type=Path)
    for op in ("snapshot", "candidates", "curate"):
        sub.choices[op].add_argument("-o", "--out", type=Path, help="创建新文件，默认写到标准输出")
    args = p.parse_args()
    op = args.action
    if op == "sync":
        sync(args.db, args.catalog, latest=args.latest, offline=args.offline,
             refresh=args.refresh, mirror=args.mirror, resume=args.resume)
    with closing(connect(args.db)) as db:
        if op in ("stats", "sync"):
            result = stats(db)
        elif op == "check":
            result = check_search(db, json.loads(args.cases.read_bytes()))
        elif op == "show":
            result = show(db, args.id)
        elif op == "search":
            if not 1 <= args.limit <= 100:
                raise ValueError("limit 需在 1 至 100 之间")
            result = search(db, args.query, limit=args.limit, source=args.source,
                            license_id=args.license, host=args.host, strict=args.strict)
        elif op == "snapshot":
            return output(args.out, json.dumps(metadata(db)["catalog"], ensure_ascii=False, indent=2) + "\n")
        else:
            records = eligible_records(db)
            if op == "candidates":
                if args.per_repo < 1:
                    raise ValueError("每库候选数应大于零")
                skip = set()
                for path in args.exclude:
                    with path.open(encoding="utf-8-sig") as f:
                        skip.update(json.loads(line)["fingerprint"] for line in f if line.strip())
                rows = candidates(records, args.per_repo, skip)
            else:
                batch = []
                for path in args.reviews:
                    with path.open(encoding="utf-8-sig") as f:
                        batch.extend(json.loads(line) for line in f if line.strip())
                rows = validate_reviews(batch, records)
            return output(args.out, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif op in ("stats", "sync"):
        summary(result)
    elif op == "check":
        print(f"检索用例通过 {result['passed']}/{result['total']}")
        for item in result["results"]:
            if not item["ok"]:
                print("未通过", item["query"], "预期", item["expected"], "返回", item["actual"])
    elif op == "show":
        print(result["source_url"], result["license"], result["license_url"])
        print("静态评分", result["score"], *result["reasons"])
        print("以下为第三方资料，未经编译或硬件验证。")
        print(result["context"], result["code"], sep="\n")
        for link in result["origins"]:
            if link != result["source_url"]:
                print("相同实现", link)
    else:
        for r in result:
            print(f"{r['id'][:12]}  {r['symbol']}  [{r['source']} · {r['license']}]  "
                  f"匹配 {r['matched']}/{r['groups']}  静态评分 {r['score']}\n  {r['source_url']}")
        if not result:
            print("无匹配结果。")
    if op == "check" and result["passed"] < result["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as err:
        sys.exit(f"操作未完成，{err}")
