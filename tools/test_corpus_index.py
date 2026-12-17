"""在临时目录内测试采集、过滤、缓存和原子更新，全程使用合成数据。"""

from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import corpus_index as index


MIT = (b"Permission is hereby granted, free of charge, to deal in the software without restriction.\n"
       b"The above copyright notice ... copies or substantial portions. Software is provided as is.")
CODE = (b"// SPDX-License-Identifier: MIT\n"
        b"int clamp(int n) {\n    if (n < 0) return 0;\n    return n;\n}\n"
        b"int twice(int n) { return n + n; }\n")
REV = "a" * 40
PATH = "src/demo.c"


class CorpusIndexTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "index.sqlite3"
        self.checkpoint = self.dest.with_name("index.sqlite3.resume.sqlite3")
        self.catalog = Path(tmp.name) / "sources.json"
        self.src = dict(id="sample", host="github", repo="test/sample", branch="main",
                        revision=REV, license="MIT", license_path="LICENSE",
                        files=[dict(path=PATH, tags="adc")])
        self.config = dict(schema=1, min_score=60, sources=[self.src])
        self.data = {"LICENSE": MIT, PATH: CODE}
        mock = patch.object(index, "fetch_file", side_effect=lambda *key: self.data[key[-1]])
        self.fetch = mock.start()
        self.addCleanup(mock.stop)

    def sync(self, **options):
        self.catalog.write_text(json.dumps(self.config), encoding="utf-8")
        return index.sync(self.dest, self.catalog, **options)

    def test_threshold_and_offline_reindex(self):
        self.assertEqual(self.sync(), {"api": 2})
        self.fetch.reset_mock()
        with closing(index.connect(self.dest)) as db:
            score = db.execute("SELECT score FROM records WHERE symbol='twice'").fetchone()[0]
            self.assertTrue(0 < score < 60)
            self.assertEqual([r[0] for r in db.execute("SELECT symbol FROM lookup")], ["clamp"])
        self.config["min_score"] = score
        self.assertEqual(self.sync(offline=True), {"cache": 2})
        self.fetch.assert_not_called()
        with closing(index.connect(self.dest)) as db:
            query = "SELECT count(*) FROM lookup WHERE lookup MATCH 'twice'"
            self.assertEqual(db.execute(query).fetchone()[0], 1)

    def test_cold_start_offline_mirror(self):
        mirror = self.dest.parent / "mirror"
        for path, body in self.data.items():
            file = mirror / "github/test/sample" / REV / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(body)
        self.assertEqual(self.sync(offline=True, mirror=mirror), {"mirror": 2})
        self.fetch.assert_not_called()

    def test_distinct_origins_share_fingerprint(self):
        self.config["sources"].append(dict(self.src, id="copy", host="gitee", repo="test/copy"))
        self.sync()
        with closing(index.connect(self.dest)) as db:
            a, b = db.execute("SELECT * FROM records WHERE symbol='clamp' ORDER BY host DESC")
            self.assertEqual((a["source"], b["source"]), ("sample", "copy"))
            self.assertEqual(a["fingerprint"], b["fingerprint"])
            self.assertNotEqual(a["id"], b["id"])
            self.assertEqual(a["file_sha256"], hashlib.sha256(CODE).hexdigest())
            self.assertEqual(index.url(a), f"https://github.com/test/sample/blob/{REV}/{PATH}#L2-L5")
            self.assertEqual(index.url(b, True), f"https://gitee.com/test/copy/blob/{REV}/LICENSE")

    def test_license_conflict_discards_source_bytes(self):
        self.src["files"].append(dict(path="bad.c", tags="adc"))
        self.data["bad.c"] = CODE.replace(b"MIT", b"GPL-3.0-only").replace(b"clamp", b"discard_me")
        self.sync()
        with closing(index.connect(self.dest)) as db:
            self.assertEqual(tuple(db.execute("SELECT source,path FROM rejected").fetchone()),
                             ("sample", "bad.c"))
            self.assertEqual({r[0] for r in db.execute("SELECT path FROM cache")}, {PATH, "LICENSE"})
        self.assertNotIn(b"discard_me", self.dest.read_bytes())

    def check_failed_update(self):
        original = self.dest.read_bytes()
        self.fetch.reset_mock()
        with self.assertRaises(ValueError):
            self.sync(offline=True)
        self.fetch.assert_not_called()
        self.assertEqual(original, self.dest.read_bytes())
        self.assertFalse(self.dest.with_suffix(".sync.lock").exists())
        with closing(index.connect(self.dest)) as db:
            self.assertIsNotNone(db.execute("SELECT 1 FROM lookup WHERE lookup MATCH 'clamp'").fetchone())

    def test_missing_file_keeps_index(self):
        self.sync()
        self.src["files"].append(dict(path="src/absent.c", tags="adc"))
        self.check_failed_update()

    def test_resume_after_rate_limit_skips_rejected_files_and_keeps_old_index(self):
        self.sync()
        original = self.dest.read_bytes()
        self.src["revision"] = "b" * 40
        self.src["files"].extend([dict(path="bad.c", tags="adc"), dict(path="last.c", tags="adc")])
        invalid = CODE.replace(b"MIT", b"GPL-3.0-only").replace(b"clamp", b"discard_me")
        self.fetch.side_effect = [MIT, CODE, invalid, OSError("HTTP 429")]
        with self.assertRaisesRegex(ValueError, "429"):
            self.sync(resume=True)
        self.assertEqual(self.dest.read_bytes(), original)
        with closing(sqlite3.connect(self.checkpoint)) as db:
            self.assertEqual({r[0] for r in db.execute("SELECT path FROM cache")}, {PATH, "LICENSE"})
        self.assertNotIn(b"discard_me", self.checkpoint.read_bytes())
        self.fetch.reset_mock()
        self.fetch.side_effect = [invalid, CODE.replace(b"clamp", b"last")]
        self.assertEqual(self.sync(resume=True), {"resume": 2, "api": 2})
        self.assertEqual([c.args[-1] for c in self.fetch.call_args_list], ["bad.c", "last.c"])
        self.assertFalse(self.checkpoint.exists())

    def test_offline_resume_after_failed_replace(self):
        with patch.object(index.os, "replace", side_effect=OSError("busy")), self.assertRaises(OSError):
            self.sync(resume=True)
        self.assertFalse(self.dest.exists())
        self.fetch.reset_mock()
        self.assertEqual(self.sync(resume=True, offline=True), {"resume": 2})
        self.assertFalse(self.checkpoint.exists())
        self.fetch.assert_not_called()

    def test_corrupt_resume_rejected_until_refresh(self):
        self.src["files"].append(dict(path="last.c", tags="adc"))
        self.fetch.side_effect = [MIT, CODE, OSError("lost")]
        with self.assertRaisesRegex(ValueError, "lost"):
            self.sync(resume=True)
        with closing(sqlite3.connect(self.checkpoint)) as db:
            db.execute("UPDATE cache SET body=? WHERE path=?", (CODE + b"\n", PATH))
            db.commit()
        mirror = self.dest.parent / "mirror"
        for path, body in {**self.data, "last.c": CODE}.items():
            file = mirror / "github/test/sample" / REV / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(body)
        self.fetch.reset_mock()
        with self.assertRaisesRegex(ValueError, "--refresh"):
            self.sync(resume=True, offline=True, mirror=mirror)
        self.assertTrue(self.checkpoint.exists())
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.sync(resume=True, offline=True, refresh=True, mirror=mirror), {"mirror": 3})
        self.assertFalse(self.checkpoint.exists())
        self.fetch.assert_not_called()

    def test_resume_does_not_touch_unrelated_file(self):
        with closing(sqlite3.connect(self.checkpoint)) as db:
            db.execute("CREATE TABLE personal(note TEXT)")
        original = self.checkpoint.read_bytes()
        with self.assertRaises(ValueError):
            self.sync(resume=True, refresh=True)
        self.fetch.assert_not_called()
        self.assertEqual(self.checkpoint.read_bytes(), original)
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.sync(), {"api": 2})
        self.assertEqual(self.checkpoint.read_bytes(), original)

    def test_corrupt_cache_keeps_index_until_refresh(self):
        self.sync()
        with closing(sqlite3.connect(self.dest)) as db:
            db.execute("UPDATE cache SET body=? WHERE path=?", (CODE + b"\n", PATH))
            db.commit()
        self.check_failed_update()
        self.assertEqual(self.sync(refresh=True), {"api": 2})
        self.assertEqual(self.sync(offline=True), {"cache": 2})

    def test_refresh_never_replaces_unrelated_sqlite(self):
        with closing(sqlite3.connect(self.dest)) as db:
            db.executescript("PRAGMA user_version=1; CREATE TABLE notes(note TEXT);")
        original = self.dest.read_bytes()
        with self.assertRaises(ValueError):
            self.sync(refresh=True)
        self.assertEqual(original, self.dest.read_bytes())
        self.fetch.assert_not_called()

    def test_id_changes_when_license_or_surrounding_source_changes(self):
        ids = set()
        for notice, code in [(MIT, CODE), (MIT + b"\n", CODE), (MIT, CODE + b"\n")]:
            self.data.update({"LICENSE": notice, PATH: code})
            self.sync(refresh=True)
            with closing(index.connect(self.dest)) as db:
                ids.add(db.execute("SELECT id FROM blocks WHERE symbol='clamp'").fetchone()[0])
        self.assertEqual(len(ids), 3)

    def test_traversal_rejected_before_fetch(self):
        for path in ("../bad.c", "src/../bad.c", r"src\..\bad.c"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.src["files"][0]["path"] = path
                self.sync()
        self.fetch.assert_not_called()
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
