"""补丁合并和失败保护的内存测试。"""

import codecs
import json
import unittest

from skill_patches import apply_patches


def edit(old, new, path="SKILL.md"):
    return json.dumps({"edits": [{"path": path, "find": old, "replace": new}]}).encode()


HEADER = b"--- a/SKILL.md\n+++ b/SKILL.md\n"


class PatchTests(unittest.TestCase):
    def test_order_and_encoding(self):
        base = {"SKILL.md": codecs.BOM_UTF8 + b"one\r\ntwo\r\n"}
        before = base.copy()
        queue = {
            "03.patch": HEADER + b"@@ -1,2 +1,2 @@\n one\n-three\n+four\n",
            "01.json": edit("one\ntwo", "one\nnext"),
            "02.json": codecs.BOM_UTF8 + edit("next", "three"),
            "disabled.json.off": b"not a patch",
        }
        self.assertEqual(apply_patches(base, queue)["SKILL.md"], codecs.BOM_UTF8 + b"one\r\nfour\r\n")
        self.assertEqual(base, before)

    def test_git_diff_with_offsets_and_independent_changes(self):
        base = {"SKILL.md": b"prefix\nA\nB\nC\nD\nE\nF\n", "docs/rules": b"before"}
        diff = (b"diff --git a/SKILL.md b/SKILL.md\nindex 7f220ac..8d77e07 100644\n" + HEADER
                + b"@@ -1,2 +1,3 @@\n A\n-B\n+new\n+more\n@@ -5,2 +6 @@ example\n-E\n F\n"
                  b"--- a/docs/rules\n+++ b/docs/rules\n@@ -1 +1 @@\n"
                  b"-before\n\\ No newline at end of file\n+after\n\\ No newline at end of file\n")
        result = apply_patches(base, {"01.diff": diff.replace(b"\n", b"\r\n")})
        self.assertEqual(result["SKILL.md"], b"prefix\nA\nnew\nmore\nC\nD\nF\n")
        self.assertEqual(result["docs/rules"], b"after")

    def test_conflict_does_not_mutate_inputs(self):
        base = {"SKILL.md": b"old\n"}
        for patch in (edit("old", "bad"), HEADER + b"@@ -1 +1 @@\n-old\n+bad\n"):
            with self.assertRaisesRegex(ValueError, "02.patch|02.json"):
                suffix = "json" if patch.startswith(b"{") else "patch"
                apply_patches(base, {"01.json": edit("old", "new"), "02." + suffix: patch})
            self.assertEqual(base, {"SKILL.md": b"old\n"})

    def test_repository_relative_diff(self):
        header = HEADER.replace(b"/SKILL.md", b"/embedded-firmware-style/SKILL.md")
        patch = header + b"@@ -1 +1 @@\n-old\n+new\n"
        result = apply_patches({"SKILL.md": b"old\n"}, {"repo.diff": patch})
        self.assertEqual(result["SKILL.md"], b"new\n")

    def test_invalid_targets_and_ambiguous_edits(self):
        for path in ["../other", "C:/bad", "/absolute", ".git/config", "a\\b"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                apply_patches({path: b"a"}, {"unsafe.json": edit("a", "b", path)})
        for data, patch in [(b"aaa", edit("aa", "b")), (b"ok\0", edit("ok", "bad")),
                            (b"\xff", edit("text", "new")), (b"a", edit("", "b")),
                            (b"a", b'{"edits":[]}'), (b"a", edit("a", "b", "missing"))]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                apply_patches({"SKILL.md": data}, {"unsafe.json": patch})

    def test_invalid_diff(self):
        for diff in [b"", b"old mode 100644\nnew mode 100755\n", b"index abc..def 120000\n" + HEADER,
                     b"--- a/SKILL.md\n+++ b/other\n@@ -1 +1 @@\n-a\n+b\n",
                     HEADER + b"@@ -1 +1 @@\n-a\n+b\n",
                     HEADER + b"@@ -1,3 +1 @@\n-a\n+b\n",
                     HEADER + b"@@ -1,0 +1 @@\n+b\n"]:
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                apply_patches({"SKILL.md": b"a\na\n"}, {"unsafe.diff": diff})


if __name__ == "__main__":
    unittest.main()
