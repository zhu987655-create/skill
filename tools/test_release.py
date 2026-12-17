"""在临时目录测试打包和 Windows 安装，不读写当前用户的技能目录。"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SKILL = "embedded-firmware-style"
INSTALLER = "Install-Embedded-Firmware.cmd"
WINDOWS = unittest.skipUnless(os.name == "nt", "需要 Windows PowerShell")


def snapshot(folder):
    return {f.relative_to(folder).as_posix(): f.read_bytes()
            for f in folder.rglob("*") if f.is_file()}


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="skill release ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / SKILL
        self.src.mkdir()
        self.entry = self.src / "SKILL.md"
        self.entry.write_bytes(f"---\nname: {SKILL}\ndescription: test\n---\n# Test\n".encode())
        self.manifest = self.root / "manifest.json"
        self.target = self.root / "codex" / "skills" / SKILL
        (self.root / "profile").mkdir()
        self.env = dict(os.environ, USERPROFILE=str(self.root / "profile"),
                        HOME=str(self.root / "profile"), CODEX_HOME=str(self.root / "codex"))
        (self.root / "tools").mkdir()
        shutil.copyfile(ROOT / "tools/package_release.py", self.root / "tools/package_release.py")
        shutil.copyfile(ROOT / INSTALLER, self.root / INSTALLER)

    def invoke(self, *args, ok=True):
        result = subprocess.run(args, cwd=self.root, env=self.env, timeout=30,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode == 0, ok, (args, result.stdout))

    def package(self, *args, ok=True):
        self.invoke(sys.executable, "tools/package_release.py", *args, ok=ok)

    def install(self, ok=True):
        self.invoke(os.environ["COMSPEC"], "/d", "/c", INSTALLER, "--no-pause", ok=ok)

    def metadata(self):
        return json.loads(self.manifest.read_text(encoding="utf-8"))

    def test_rebuild_and_read_only_check(self):
        self.package()
        old = self.metadata()
        self.assertEqual(old["archive"], SKILL + ".zip")
        self.entry.write_bytes(self.entry.read_bytes() + b"changed\n")
        extra = self.src / "manual" / "notes.md"
        extra.parent.mkdir()
        extra.write_bytes(b"notes\r\n")
        before = snapshot(self.root)
        self.package("--check", ok=False)
        self.assertEqual(snapshot(self.root), before)
        self.package("--archive", "next.zip")
        self.package("--check")
        new = self.metadata()
        self.assertEqual(new["archive"], "next.zip")
        self.assertNotEqual(old["version"], new["version"])
        self.assertEqual(new["sha256"], hashlib.sha256((self.root / "next.zip").read_bytes()).hexdigest())
        self.assertEqual(new["fileCount"], len(snapshot(self.src)))
        self.assertEqual({f["path"]: f["sha256"] for f in new["files"]},
                         {p: hashlib.sha256(b).hexdigest() for p, b in snapshot(self.src).items()})
        extra.unlink()
        self.package()
        self.package("--check")
        self.assertEqual([f["path"] for f in self.metadata()["files"]], ["SKILL.md"])

    @WINDOWS
    def test_reuse_installer_for_new_release(self):
        self.package()
        original = (self.root / INSTALLER).read_bytes()
        self.entry.write_bytes(self.entry.read_bytes() + b"second release\n")
        (self.src / "新增文件.md").write_bytes(b"test")
        self.package("--archive", "release 2.zip")
        self.package()
        self.assertEqual(self.metadata()["archive"], "release 2.zip")
        self.assertEqual((self.root / INSTALLER).read_bytes(), original)
        self.install()
        self.assertEqual(snapshot(self.target), snapshot(self.src))

    @WINDOWS
    def test_wrong_file_digest_and_count(self):
        self.package()
        original = self.metadata()
        for changes in ({"fileCount": 0}, {"schema": True},
                        {"files": [dict(original["files"][0], sha256="0" * 64)]}):
            with self.subTest(changes=changes):
                self.manifest.write_text(json.dumps(dict(original, **changes)), encoding="utf-8")
                self.package("--check", ok=False)
                self.install(ok=False)
                self.assertFalse(self.target.exists())

    @WINDOWS
    def test_existing_installation_is_preserved(self):
        self.package("--archive", "first.zip")
        self.install()
        self.assertEqual(snapshot(self.target), snapshot(self.src))
        self.install()
        (self.target / "local.txt").write_bytes(b"keep")
        before = snapshot(self.target)
        self.install(ok=False)
        self.assertEqual(snapshot(self.target), before)
        (self.target / "local.txt").unlink()
        before = snapshot(self.target)
        self.entry.write_bytes(self.entry.read_bytes() + b"new version\n")
        self.package("--archive", "second.zip")
        self.install(ok=False)
        self.assertEqual(snapshot(self.target), before)

    @WINDOWS
    def test_missing_manifest_and_damaged_zip(self):
        self.package()
        archive = self.root / self.metadata()["archive"]
        original = self.manifest.read_bytes()
        self.manifest.unlink()
        self.install(ok=False)
        self.assertFalse(self.target.exists())
        self.manifest.write_bytes(original)
        with archive.open("ab") as stream:
            stream.write(b"changed")
        self.package("--check", ok=False)
        self.install(ok=False)
        self.assertFalse(self.target.exists())

    @WINDOWS
    def test_parent_path_even_with_matching_hashes(self):
        self.package()
        info = self.metadata()
        archive = self.root / info["archive"]
        with zipfile.ZipFile(archive, "a") as out:
            out.writestr(SKILL + "/../outside.txt", b"unexpected")
        info["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        info["version"] = "sha256-" + info["sha256"][:16]
        info["files"].append({"path": "../outside.txt", "sha256": hashlib.sha256(b"unexpected").hexdigest()})
        info["fileCount"] = len(info["files"])
        self.manifest.write_text(json.dumps(info), encoding="utf-8")
        self.install(ok=False)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.root.rglob("outside.txt")), [])


if __name__ == "__main__":
    unittest.main()
