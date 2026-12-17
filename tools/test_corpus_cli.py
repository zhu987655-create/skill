"""在进程内调用命令入口。所有镜像、索引和审核记录都是临时合成数据。"""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import corpus


NOTICES = {
    "MIT": ("Permission is hereby granted, free of charge, to deal in the software without "
            "restriction. The above copyright notice ... copies or substantial portions. "
            "Software is provided as is."),
    "Apache-2.0": ("Apache License Version 2.0. Terms and conditions for use. "
                   "Grant of copyright license. Grant of patent license. Redistribution. "
                   "Limitation of liability. End of terms and conditions."),
}


class CorpusCliTests(unittest.TestCase):
    def invoke(self, *args):
        argv = ["corpus.py", "--db", str(self.root / "test.db"), *map(str, args)]
        with patch("sys.argv", argv), redirect_stdout(StringIO()) as out:
            corpus.main()
        return out.getvalue()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        sources = []
        for host, name, license_id in (("github", "alpha", "MIT"), ("gitee", "beta", "Apache-2.0")):
            src = dict(id=name, host=host, repo="demo/" + name, branch="main", revision="a" * 40,
                       license=license_id, license_path="@self", files=[dict(path="io.c", tags="board")])
            sources.append(src)
            folder = self.root / "mirror" / host / src["repo"] / src["revision"]
            folder.mkdir(parents=True)
            code = f"/* {NOTICES[license_id]} */\nint stub(void) {{return 0;}}\n"
            for symbol in ("uart_receive", f"{name}_init", f"{name}_reset"):
                code += f"int {symbol}(int n) {{ if (n < 0) return 0; return n + 1; }}\n"
            (folder / "io.c").write_text(code, encoding="utf-8")
        self.config = dict(schema=1, min_score=60, sources=sources)
        catalog = self.root / "catalog.json"
        catalog.write_text(json.dumps(self.config), encoding="utf-8")
        with patch("corpus_index.fetch_file", side_effect=AssertionError("意外联网")):
            self.stats = json.loads(self.invoke("sync", "--catalog", catalog, "--offline",
                                                "--mirror", self.root / "mirror", "--json"))

    def search(self, *args):
        return json.loads(self.invoke("search", *args, "--json"))

    def test_stats_and_duplicate_origins(self):
        self.assertEqual(json.loads(self.invoke("stats", "--json")), self.stats)
        self.assertEqual(json.loads(self.invoke("snapshot")), self.config)
        self.assertEqual([self.stats[k] for k in ("extracted", "filtered", "duplicates", "searchable")],
                         [8, 2, 1, 5])
        self.assertEqual(self.search("stub"), [])
        hit, = self.search("串口接收", "--strict")
        self.assertEqual(hit["symbol"], "uart_receive")
        self.assertNotIn("code", hit)
        detail = json.loads(self.invoke("show", hit["id"][:12], "--json"))
        self.assertIn("int uart_receive(", detail["code"])
        self.assertEqual({u.split("/")[2] for u in detail["origins"]}, {"github.com", "gitee.com"})

    def test_filter_before_deduplication_and_fallback(self):
        for flag, value, expected in (("--source", "alpha", "alpha"), ("--host", "gitee", "beta"),
                                      ("--license", "MIT", "alpha"), ("--license", "Apache-2.0", "beta")):
            with self.subTest(flag=flag, value=value):
                row, = self.search("uart_receive", flag, value)
                self.assertEqual(row["source"], expected)
        self.assertEqual(self.search("uart", "--host", "gitee", "--license", "MIT"), [])
        self.assertEqual(self.search("串口 unknownword", "--strict"), [])
        self.assertEqual(self.search("串口 unknownword"), [])
        hit, = self.search("串口 unknownword", "--source", "beta", "--partial")
        self.assertEqual((hit["source"], hit["matched"], hit["groups"]), ("beta", 1, 2))
        self.assertEqual(len(self.search("board", "--limit", "2")), 2)

    def test_query_checks_include_negative_cases(self):
        path = self.root / "cases.json"
        cases = [dict(query="alpha_init", source="alpha", symbol="alpha_init"),
                 dict(query="noSuchModel", empty=True)]
        path.write_text(json.dumps(cases), encoding="utf-8")
        report = json.loads(self.invoke("check", "--cases", path, "--json"))
        self.assertEqual(report["passed"], 2)
        cases[1]["query"] = "board"
        path.write_text(json.dumps(cases), encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.invoke("check", "--cases", path)

    def test_invalid_limits_and_short_prefix(self):
        for args in (("search", "board", "--limit", "0"), ("search", "board", "--limit", "101"),
                     ("candidates", "--per-repo", "0"), ("show", "abc")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.invoke(*args)

    def test_candidate_balance_and_content(self):
        rows = [json.loads(line) for line in self.invoke("candidates").splitlines()]
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({r["fingerprint"] for r in rows}), 5)
        for row in rows:
            self.assertEqual((row["status"], row["rights"]), ("pending", "unconfirmed"))
            self.assertFalse({"code", "context"}.intersection(row))
        limited = self.invoke("candidates", "--per-repo", "1").splitlines()
        self.assertCountEqual([json.loads(line)["source"] for line in limited], ["alpha", "beta"])
        first = self.root / "first.jsonl"
        first.write_text("\n".join(limited), encoding="utf-8")
        other = self.invoke("candidates", "--exclude", first).splitlines()
        self.assertEqual(len(other), 3)
        self.assertEqual(len({json.loads(x)["fingerprint"] for x in limited + other}), 5)

    def test_mirror_shares_quota_and_files_rotate(self):
        data = {}
        for i, (repo, path) in enumerate([("Team-A/Board", "a.c"), ("Team-A/Board", "a.c"),
                                          ("TeamA/board", "b.c"), ("TeamA/board", "b.c")]):
            data[i] = dict(repo=repo, path=path, fingerprint=str(i))
        batch = list(corpus.candidates(data, 2))
        self.assertEqual([x["fingerprint"] for x in batch], ["0", "2"])
        other = list(corpus.candidates(data, 2, exclude=["0"]))
        self.assertEqual([x["fingerprint"] for x in other], ["1", "2"])

    def test_review_required_for_entire_export(self):
        reviews, output = self.root / "reviews.jsonl", self.root / "dataset.jsonl"
        self.invoke("candidates", "--per-repo", "1", "-o", reviews)
        rows = [json.loads(line) for line in reviews.read_text(encoding="utf-8").splitlines()]
        with self.assertRaises(ValueError):
            self.invoke("curate", reviews, "-o", output)
        self.assertFalse(output.exists())
        for row in rows:
            row.update(status="approved", rights="confirmed", rights_note="测试数据", split="train",
                       reviewer="模拟审核", prompt=row["symbol"], answer="合成回答",
                       verification="host_test", evidence="虚构测试结果", source_url="untrusted")
        def export(**override):
            batch = [rows[0], dict(rows[1], **override)]
            reviews.write_text("".join(json.dumps(r) + "\n" for r in batch), encoding="utf-8")
            self.invoke("curate", reviews, "-o", output)

        for override in ({"status": "pending"}, {"rights": "unconfirmed"}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                export(**override)
            self.assertFalse(output.exists())
        export()
        with self.assertRaises(ValueError):
            self.invoke("curate", reviews, reviews, "-o", self.root / "dup.jsonl")
        self.assertFalse((self.root / "dup.jsonl").exists())
        samples = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(samples), 2)
        for sample in samples:
            self.assertTrue(sample["source"]["source_url"].startswith("https://"))
        before = output.read_bytes()
        for args in (("snapshot",), ("candidates",), ("curate", reviews)):
            with self.subTest(args=args), self.assertRaises(FileExistsError):
                self.invoke(*args, "-o", output)
            self.assertEqual(output.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
