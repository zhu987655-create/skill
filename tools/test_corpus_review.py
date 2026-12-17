"""全部使用虚构审核记录，测试不写入训练集。"""

import unittest

from corpus_review import validate_reviews


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.source = dict(id="a", fingerprint="a" * 64, host="github", repo="demo/board",
                           revision="1" * 40, path="hw.c", start=1, end=6, symbol="read_pin",
                           source_url="https://example.org/hw.c", license="MIT",
                           file_sha256="2" * 64, license_sha256="3" * 64)
        self.row = dict(id="a", fingerprint="a" * 64, status="approved", rights="confirmed",
                        rights_note="虚构授权测试", prompt="GPIO  读取", answer="示例回答",
                        verification="host_test", evidence="模拟测试通过", reviewer="示例审核员",
                        split="train")

    def test_metadata_only_from_index(self):
        for kind in ("host_test", "target_build", "hardware_test"):
            row = dict(self.row, source_url="spoof", verification=kind)
            result, = validate_reviews([row], {"a": dict(self.source, code="private")})
            self.assertEqual(result["source"], self.source)
            self.assertEqual(result["split"], "train")
            self.assertEqual(result["review"]["verification"], kind)
            self.assertEqual(result["messages"], [{"role": "user", "content": "GPIO  读取"},
                                                  {"role": "assistant", "content": "示例回答"}])

    def test_explicit_review_required(self):
        for key in self.row:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_reviews([{k: v for k, v in self.row.items() if k != key}], {"a": self.source})
        for change in ({"evidence": "  "}, {"rights": "unknown"}, {"status": "pending"},
                       {"verification": "not_run"}, {"fingerprint": "old"}, {"split": "other"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_reviews([dict(self.row, **change)], {"a": self.source})
        with self.assertRaises(ValueError):
            validate_reviews([self.row], {})

    def test_no_secret_in_error(self):
        for secret in ("ghp_" + "A" * 36, "Bearer " + "b" * 16):
            with self.assertRaises(ValueError) as error:
                validate_reviews([dict(self.row, evidence=secret)], {"a": self.source})
            self.assertNotIn(secret, str(error.exception))

    def test_no_split_or_duplicate_leaks(self):
        other = dict(self.source, id="b", repo="demo/second", fingerprint="b" * 64)
        second = dict(self.row, id="b", prompt="SPI 写入", fingerprint=other["fingerprint"], split="test")
        self.assertEqual(len(validate_reviews([self.row, second], {"a": self.source, "b": other})), 2)
        for metadata, review in (
            (dict(other, host="gitee", repo="Demo/Board.git"), second),
            (dict(other, host="gitee", repo="De-mo/Bo_ard"), second),
            (dict(other, fingerprint=self.row["fingerprint"]), dict(second, fingerprint=self.row["fingerprint"])),
            (other, dict(second, prompt=" ｇｐｉｏ 读取 ")),
        ):
            with self.assertRaisesRegex(ValueError, "第 2 条"):
                validate_reviews([self.row, review], {"a": self.source, "b": metadata})


if __name__ == "__main__":
    unittest.main()
