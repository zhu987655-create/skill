"""按仓库、版本和路径匿名读取公开文件，只使用托管平台的 HTTPS API。"""

import base64
import binascii
import hashlib
from http.client import HTTPException
import json
import re
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener


API = {"github": "https://api.github.com/repos", "gitee": "https://gitee.com/api/v5/repos"}
MAX_FILE_BYTES = 1024 * 1024
MAX_RESPONSE_BYTES = 2 * MAX_FILE_BYTES  # 给 Base64、换行和 JSON 元数据留出空间
TIMEOUT_SECONDS = 12
_SHA = re.compile(r"[0-9a-fA-F]{40}")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # 让 urllib 将跳转作为 HTTPError 返回


def _check_path(value):
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("无效的仓库路径")
    for part in value.split("/"):
        if (not part or part.endswith((" ", ".")) or part.casefold() == ".git"
                or re.search(r'[%\\:#?<>"|*\x00-\x1f\x7f]', part)
                or re.match(r"^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(\.|$)", part, re.I)):
            raise ValueError("无效的仓库路径")


def _repository(host, repo):
    if not isinstance(host, str) or host not in API:
        raise ValueError("仅支持 github 和 gitee")
    if not isinstance(repo, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII):
        raise ValueError("请用 owner/name 指定仓库")
    _check_path(repo)
    return f"{API[host]}/{repo}"


def _sha(value):
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ValueError("需要完整的 40 位 Git SHA")
    return value.lower()


def validate_source(host: str, repo: str, rev: str, path: str) -> None:
    _repository(host, repo)
    _sha(rev)
    _check_path(path)


def _get_json(url):
    """只对短暂的网关错误重试一次，不重试限流、权限错误或重定向。"""
    opener = build_opener(_NoRedirect())
    request = Request(url, headers={"User-Agent": "embedded-firmware-style/1",
                                    "Accept": "application/json"})
    for attempt in range(2):
        try:
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                if response.status != 200 or response.geturl() != url:
                    raise OSError("非预期的仓库响应")
                body = response.read(MAX_RESPONSE_BYTES + 1)
            break
        except HTTPError as exc:
            exc.close()
            if attempt or exc.code not in (502, 503, 504) or (exc.headers and "Retry-After" in exc.headers):
                raise OSError(f"仓库 API 返回 HTTP {exc.code}") from None
            time.sleep(1)
        except (OSError, HTTPException, ValueError):
            raise OSError("仓库 API 请求失败，请检查网络和平台访问限制") from None
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("仓库 API 响应超过大小限制")
    try:
        result = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ValueError("仓库 API 返回的 JSON 无效") from None
    if not isinstance(result, dict):
        raise ValueError("仓库 API 未返回单个对象")
    return result


def resolve_revision(host: str, repo: str, ref: str) -> str:
    """先解析分支或标签，整批文件始终使用同一提交。"""
    base = _repository(host, repo)
    if not isinstance(ref, str) or not re.fullmatch(r"[\w./+-]{1,255}", ref, re.ASCII) or ".." in ref:
        raise ValueError("无效的版本引用")
    if _SHA.fullmatch(ref):
        return ref.lower()
    _check_path(ref)
    commit = _get_json(f"{base}/commits/{quote(ref, safe='')}")
    return _sha(commit.get("sha"))


def fetch_file(host: str, repo: str, rev: str, path: str) -> bytes:
    """拒绝目录、子模块和外部下载地址。不会跟随响应内的任何 URL。"""
    validate_source(host, repo, rev, path)
    meta = _get_json(f"{API[host]}/{repo}/contents/{quote(path, safe='/')}?ref={rev.lower()}")
    if (meta.get("type") != "file" or "target" in meta or "submodule_git_url" in meta
            or meta.get("path", path) != path):
        raise ValueError("响应不是所请求的普通文件")
    content = meta.get("content")
    if meta.get("encoding") != "base64" or not isinstance(content, str):
        raise ValueError("仅支持 Contents API 返回的 Base64 文件")
    try:
        data = base64.b64decode(content.replace("\n", "").replace("\r", ""), validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("文件 Base64 编码损坏") from None
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("文件超过大小限制")
    size = meta.get("size", len(data))
    if type(size) is not int or size != len(data):
        raise ValueError("文件字节数不匹配")
    # Git 对象标识含对象类型和长度。后续数据集还会独立计算内容 SHA-256。
    blob = b"blob %d\0" % len(data) + data
    if _sha(meta.get("sha")) != hashlib.sha1(blob, usedforsecurity=False).hexdigest():
        raise ValueError("Git blob SHA 不匹配")
    return data
