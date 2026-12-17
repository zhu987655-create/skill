"""只接受显式提交的人工审核结果。整批通过后才返回数据，不执行样本内容。"""

import re
import unicodedata

from corpus_quality import has_credentials


_REVIEW = ("status", "rights", "rights_note", "verification", "evidence", "reviewer")
_SOURCE = ("id", "fingerprint", "host", "repo", "revision", "path", "symbol",
           "source_url", "license", "file_sha256", "license_sha256")
_VERIFIED = {"host_test", "target_build", "hardware_test"}
_BEARER = re.compile(r"\bBearer[ \t]+[A-Za-z0-9._~+/=-]{12,}", re.I)


def _check_text(data, keys):
    if not isinstance(data, dict):
        raise ValueError("记录必须是对象")
    for key in keys:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise ValueError(f"{key} 缺失或无效")
        if has_credentials(value) or _BEARER.search(value):
            raise ValueError(f"{key} 疑含凭据")


def _sample(row, records):
    _check_text(row, ("id", "fingerprint", "prompt", "answer", "split", *_REVIEW))
    if row["status"] != "approved" or row["rights"] != "confirmed":
        raise ValueError("尚未通过人工审核或尚未确认训练授权")
    if row["verification"] not in _VERIFIED:
        raise ValueError("需要主机测试、目标构建或硬件测试记录")
    if row["split"] not in {"train", "validation", "test"}:
        raise ValueError("无效的 split")

    # 只从当前索引回填来源，忽略提交者附带的源码、链接和其他任意字段。
    source = records.get(row["id"])
    if not source:
        raise ValueError("记录未入选或已不在当前索引")
    _check_text(source, _SOURCE)
    if row["id"] != source["id"] or row["fingerprint"] != source["fingerprint"]:
        raise ValueError("来源或指纹已变化，请重新审核")
    if not all(type(source.get(k)) is int for k in ("start", "end")) or not (
            1 <= source["start"] <= source["end"]):
        raise ValueError("来源行号无效")
    return {
        "messages": [{"role": "user", "content": row["prompt"]},
                     {"role": "assistant", "content": row["answer"]}],
        "split": row["split"],
        "source": {key: source[key] for key in (*_SOURCE, "start", "end")},
        "review": {key: row[key] for key in _REVIEW},
    }


def source_family(repo):
    """跨平台镜像的组织名可能仅相差连字符或下划线，保守分组。"""
    return re.sub(r"[-_.]", "", repo.casefold().removesuffix(".git"))


def validate_reviews(rows: list[dict], records: dict[str, dict]) -> list[dict]:
    """按仓库划分集合，拒绝重复代码及问题。验证字段一致性，不能替代人的授权判断。"""
    if not rows:
        raise ValueError("没有可供审核的记录")
    groups, fingerprints, prompts, result = {}, set(), set(), []
    for line, row in enumerate(rows, 1):
        try:
            item = _sample(row, records)
            repo = source_family(item["source"]["repo"])
            if groups.setdefault(repo, row["split"]) != row["split"]:
                raise ValueError("同一仓库不能跨集合")
            if row["fingerprint"] in fingerprints:
                raise ValueError("代码指纹重复")
            prompt = " ".join(unicodedata.normalize("NFKC", row["prompt"]).casefold().split())
            if prompt in prompts:
                raise ValueError("问题重复")
            fingerprints.add(row["fingerprint"])
            prompts.add(prompt)
            result.append(item)
        except ValueError as exc:
            raise ValueError(f"第 {line} 条审核记录，{exc}") from None
    return result
