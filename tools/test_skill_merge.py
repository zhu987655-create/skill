"""只在内存中测试安装目录的三方合并。"""

import unittest

from skill_merge import merge_trees


ROOT = {"SKILL.md": b"# Skill\n"}


def merge_file(base, local, new):
    trees = [{**ROOT, "guide.md": data} for data in (base, local, new)]
    return merge_trees(*trees)["guide.md"]


class MergeTests(unittest.TestCase):
    def test_first_install_and_missing_entry_point(self):
        self.assertEqual(merge_trees({}, {}, ROOT), ROOT)
        with self.assertRaisesRegex(ValueError, "SKILL.md"):
            merge_trees(ROOT, {}, ROOT)

    def test_add_remove_and_preserve_local_changes(self):
        base = {**ROOT, "obsolete": b"x", "drop": b"a", "icon": b"\x00\xff"}
        local = {**ROOT, "obsolete": b"x", "notes": b"", "icon": b"\x00\x01"}
        new = {**ROOT, "drop": b"a", "extra": b"y", "icon": b"\x00\xff"}
        output = merge_trees(base, local, new)
        self.assertEqual(output, {**ROOT, "notes": b"", "extra": b"y", "icon": b"\x00\x01"})
        self.assertEqual(merge_trees(new, output, new), output)

    def test_adjacent_edits_keep_encoding_and_endings(self):
        base = "\ufeff标题\r\n左\r\n右".encode()
        left = base.replace("左".encode(), b"left")
        right = base.replace("右".encode(), b"right")
        self.assertEqual(merge_file(base, left, right), "\ufeff标题\r\nleft\r\nright".encode())

    def test_apply_common_edit_only_once(self):
        base = b"a\nb\nc\nd\n"
        local = b"local\nb\nboth\nc\nd\n"
        new = b"a\nb\nboth\nc\nnew\n"
        expected = b"local\nb\nboth\nc\nnew\n"
        self.assertEqual(merge_file(base, local, new), expected)
        self.assertEqual(merge_file(new, expected, new), expected)
        self.assertEqual(merge_file(base, local, local), local)

    def test_ambiguous_or_overlapping_edits(self):
        for versions in [
            (b"a\nb\n", b"a\nB\n", b"a\nC\n"),
            (b"a\nb\n", b"a\nx\nb\n", b"a\ny\nb\n"),
            (b"a\nb\nc\n", b"a\n", b"a\nb\nx\nc\n"),
            (b"a\na\n", b"a\n", b"a\nx\na\n"),
            (b"a\n", b"a", b"a\nnext\n"),
            (b"a\n", b"x\na\n", b"x\nA\n"),
            (b"a\n", b"a\nx\n", b"A\nx\n"),
        ]:
            with self.subTest(versions=versions), self.assertRaisesRegex(ValueError, r"guide.md 第 \d+ 行"):
                merge_file(*versions)

    def test_binary_or_non_utf8(self):
        for marker in (b"\x00", b"\xff"):
            with self.assertRaisesRegex(ValueError, "guide.md"):
                merge_file(marker + b"\na\nb", marker + b"\nx\nb", marker + b"\na\ny")

    def test_add_add_and_delete_modify_preserve_inputs(self):
        first = {**ROOT, "x": b"local"}
        second = {**ROOT, "x": b"new"}
        for trees in [(ROOT, first, second), (first, ROOT, second), (first, second, ROOT)]:
            before = tuple(tree.copy() for tree in trees)
            with self.assertRaisesRegex(ValueError, "x"):
                merge_trees(*trees)
            self.assertEqual(trees, before)


if __name__ == "__main__":
    unittest.main()
