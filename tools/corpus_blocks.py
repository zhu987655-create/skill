"""只读提取完整函数或 RTL 模块，不展开宏、不编译，也不执行输入文件。"""

from bisect import bisect_right
import hashlib
from pathlib import Path
import re


_C_EXT = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl", ".ino"}
_RTL_EXT = {".v", ".sv", ".vh", ".svh"}
_IDENT = re.compile(r"[a-zA-Z_$][\w$]*")
_SV_DIRECTIVE = re.compile(
    r"`(define|include|ifdef|ifndef|elsif|else|endif|timescale|undef|default_nettype)\b"
)
_BRANCH = re.compile(r"#[ \t]*(if|ifdef|ifndef|elif|elifdef|elifndef|else|endif)\b")


def _lexer(rtl):
    common = (
        r"(?P<gap>\s+)|(?P<comment>//(?:[^\\\n]|\\(?:\r?\n|.))*|/\*[\s\S]*?(?:\*/|\Z))"
    )
    if rtl:
        literals = r'|\\\S+|"(?:[^"\\\n]|\\.)*(?:"|$)|(?:\d+)?\x27[sS]?[bBoOdDhH][\w?]+'
    else:
        literals = (
            r'|(?:u8|[uUL])?R"(?P<delim>[^ ()\\\s]{0,16})\([\s\S]*?(?:\)(?P=delim)"|\Z)'
            r'|(?:u8|[uUL])?(?P<quote>["\x27])(?:(?!(?P=quote))[^\\\n]|\\(?:\r?\n|.))*(?P=quote)'
        )
    # 长运算符先匹配，避免将 x ++ 和 x + + 视为相同。
    atoms = (
        r"|[a-zA-Z_$][\w$]*|\.?[0-9](?:[eEpP][+-]|[\w.]|\x27(?=\w))*"
        r"|<<=|>>=|\.\.\.|->\*|<=>|===|!==|<<<|>>>|##|::|->|\.\*|\+\+|--|<<|>>|&&|\|\|"
        r"|[-+*/%&^|!<>=]=|."
    )
    return re.compile(common + literals + atoms, re.MULTILINE)


_C = _lexer(False)
_RTL = _lexer(True)


def fingerprint(code: str) -> str:
    """按词法单元计算指纹，忽略注释和排版，保留字面量内容及单元边界。"""
    lexer = _RTL if re.match(r"\s*module\b", code) else _C
    digest = hashlib.sha256()
    for match in lexer.finditer(code):
        if match.lastgroup in ("gap", "comment"):
            continue
        data = match.group().encode("utf-8")
        digest.update(len(data).to_bytes(4, "big"))
        digest.update(data)
    return digest.hexdigest()


def _tokens(text, rtl):
    """返回词、起止偏移和紧邻的独立注释。宏定义连同续行整体跳过。"""
    skip = 0
    doc = None
    for m in (_RTL if rtl else _C).finditer(text):
        if m.start() < skip:
            continue
        if m.lastgroup == "gap":
            if m.group().count("\n") > 1:
                doc = None
            continue
        if m.lastgroup == "comment":
            line = text.rfind("\n", 0, m.start()) + 1
            if doc is None and not text[line:m.start()].strip():
                doc = m.start()
            continue
        word = m.group()
        if (not rtl and word == "#") or (rtl and _SV_DIRECTIVE.match(text, m.start())):
            branch = _BRANCH.match(text, m.start()) if not rtl else None
            if branch:
                yield "#" + branch[1], m.start(), branch.end(), ""
            doc = None
            skip = m.end()
            while True:
                end = text.find("\n", skip)
                if end == -1:
                    return
                skip = end + 1
                if not text[max(0, end - 2):end].rstrip("\r").endswith("\\"):
                    break
            continue
        context = text[max(doc, m.start() - 1200):m.start()].strip() if doc is not None else ""
        yield word, m.start(), m.end(), context
        doc = None


_NOT_FUNCTION = {
    "if", "else", "switch", "while", "for", "do", "return", "catch", "sizeof", "alignof",
    "decltype", "noexcept", "__attribute__", "__declspec", "alignas", "asm", "requires",
}


def _function(words, owner):
    """按顶层参数括号识别常见定义，排除控制语句、调用和初始化表达式。"""
    candidates = []
    depth = 0
    for i, word in enumerate(words):
        if not depth and word in {"=", ":", ";"}:
            return None
        if word in {"(", "["}:
            if not depth and word == "(" and i and words[i - 1] not in _NOT_FUNCTION:
                if _IDENT.fullmatch(words[i - 1]):
                    start = i - 1
                    while start >= 2 and words[start - 1] == "::" and _IDENT.fullmatch(words[start - 2]):
                        start -= 2
                    # 没有返回类型的普通调用形如 ISR(NAME)，不能当成定义。
                    # 段属性常写成 int ATTR(symbol)(args)，只接受单一标识符。
                    if start and words[i + 2:i + 4] == [")", "("] and _IDENT.fullmatch(words[i + 1]):
                        candidates.append(words[i + 1])
                    elif start or words[i - 1] == owner or (i >= 3 and words[i - 1] == words[i - 3]):
                        candidates.append("".join(words[start:i]))
            depth += 1
        elif word in {")", "]"}:
            depth -= 1
            if depth < 0:
                return None
    if depth or len(candidates) != 1 or words[0] in {"typedef", "return", "new"}:
        return None
    return candidates[0]


def _guard_pair(tokens, i, text):
    """只合并函数内两段同条件的单层开、闭括号，保留原文和行号。"""
    j = i + 1
    while j < len(tokens) and not tokens[j][0].startswith("#") and tokens[j][0] not in ("{", "}"):
        j += 1
    if j + 1 >= len(tokens) or tokens[j][0] != "{" or tokens[j + 1][0] != "#endif":
        return ()
    # 公共区必须能独立配平，不能跨越当前函数的结束位置。
    k, level = j + 2, 0
    while k < len(tokens) and not tokens[k][0].startswith("#"):
        word = tokens[k][0]
        level += (word == "{") - (word == "}")
        if level < 0:
            return ()
        k += 1
    if (level or k + 2 >= len(tokens) or tokens[k][0] != tokens[i][0]
            or tokens[k + 1][0] != "}" or tokens[k + 2][0] != "#endif"):
        return ()
    # 中途的 #define、#undef 等会使条件失效。仅接受单行的常规宏条件。
    if text.count("#", tokens[i][1], tokens[k + 2][2]) != 4:
        return ()
    def condition(token):
        pos = token[2]
        return text[pos:text.find("\n", pos)].strip()
    guard = condition(tokens[i])
    if (guard != condition(tokens[k]) or not re.fullmatch(r"[A-Za-z0-9_()!&| \t]+", guard)
            or "__" in guard):
        return ()
    return j + 1, k, k + 2


def _functions(tokens, text):
    header, scopes = [], [None]
    # 每个条件块独立记住入口和各分支结束时的花括号深度，不拼加互斥分支。
    branches = []
    depth, name = 0, None
    tokens, paired = list(tokens), ()
    for i, token in enumerate(tokens):
        word = token[0]
        if i in paired:
            continue
        if word.startswith("#if"):
            if depth and name:
                paired = _guard_pair(tokens, i, text)
                if paired:
                    continue
            branches.append((depth, set(), False))
            continue
        if branches and (word.startswith("#el") or word == "#endif"):
            entry, exits, has_else = branches[-1]
            exits.add(depth)
            if word != "#endif":
                branches[-1] = entry, exits, word == "#else"
                depth = entry
            else:
                branches.pop()
                if not has_else:
                    exits.add(entry)
                # 条件不明且不同路径的括号不平衡，丢弃歧义块并恢复到入口。
                if len(exits) > 1:
                    name, depth = None, entry
            if entry == 0 and any(exits):
                name = None  # 函数签名和主体跨分支，无法给出自包含源码。
            continue
        if depth:
            if word == "{":
                depth += 1
            elif word == "}":
                depth -= 1
                if not depth and name:
                    if not branches or not branches[-1][0]:
                        yield name, first, token
                    name = None
            continue
        if word == "{":
            words = [t[0] for t in header]
            name = _function(words, scopes[-1])
            if name:
                first = header[0]
                depth = 1
            elif words[:1] == ["namespace"] or words[:2] in (["extern", '"C"'], ["inline", "namespace"]):
                scopes.append(None)
            elif words[:1] in (["class"], ["struct"]) and len(words) >= 2 and "=" not in words:
                scopes.append(words[1])
            else:
                depth = 1
            header.clear()
        elif word in {";", "}"}:
            if word == "}" and len(scopes) > 1:
                scopes.pop()
            header.clear()
        elif word == ":" and len(header) == 1 and header[0][0] in {"private", "public", "protected"}:
            header.clear()
        else:
            header.append(token)


def _modules(tokens):
    tokens = list(tokens)
    first = None
    for i, token in enumerate(tokens):
        if token[0] == "module" and (i == 0 or tokens[i - 1][0] != "extern"):
            pos = i + 1
            if pos < len(tokens) and tokens[pos][0] in {"automatic", "static"}:
                pos += 1
            if pos < len(tokens) and _IDENT.fullmatch(tokens[pos][0]):
                first, name = token, tokens[pos][0]
        elif token[0] == "endmodule" and first is not None:
            if i + 2 < len(tokens) and tokens[i + 1][0] == ":" and tokens[i + 2][0] == name:
                token = tokens[i + 2]
            yield name, first, token
            first = None


def extract_blocks(text: str, path: str) -> list[dict]:
    """返回签名到右花括号或 endmodule 的原文，行号从 1 起且包含末行。"""
    ext = Path(path).suffix.lower()
    if ext not in _C_EXT | _RTL_EXT:
        return []
    rtl = ext in _RTL_EXT
    tokens = _tokens(text, rtl)
    newlines = [m.end() for m in re.finditer("\n", text)]
    blocks = []
    for name, first, last in (_modules(tokens) if rtl else _functions(tokens, text)):
        start, end = first[1], last[2]
        blocks.append({
            "name": name, "start": bisect_right(newlines, start) + 1,
            "end": bisect_right(newlines, end - 1) + 1,
            "code": text[start:end], "context": first[3],
        })
    return blocks
