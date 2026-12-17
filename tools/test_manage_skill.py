"""在独立的用户目录和仓库里验证个性化、升级、补丁冲突和回滚。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import skill_storage
import corpus_index
from test_corpus_index import MIT, CODE


SKILL = "embedded-firmware-style"
NOTES = "references/notes.md"
V1 = b"upstream v1\ncontext\nold\ncontext 2\nlocal default\n"
V2 = V1.replace(b"upstream v1", b"upstream v2")


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


class ManageSkillTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="efs ")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.repo = root / "repo"
        tools = self.repo / "tools"
        tools.mkdir(parents=True)
        for script in Path(__file__).resolve().parent.glob("*.py"):
            if not script.name.startswith("test_"):
                shutil.copyfile(script, tools / script.name)
        home = root / "home"
        home.mkdir()
        codex = root / "codex"
        self.env = dict(os.environ, USERPROFILE=str(home), HOME=str(home),
                        CODEX_HOME=str(codex), PYTHONUTF8="1")
        self.target = codex / "skills" / SKILL
        self.profile = codex / SKILL
        self.rules = self.profile / "custom/rules.md"
        self.patch = self.profile / "patches/01.json"
        self.src = self.repo / SKILL
        (self.src / "references").mkdir(parents=True)
        (self.src / "SKILL.md").write_bytes(
            f"---\nname: {SKILL}\ndescription: test\n---\n\n# Firmware\n".encode())
        self.publish(V1)
        self.manage("init")
        self.assertTrue(self.rules.parent.is_dir())
        self.assertTrue(self.patch.parent.is_dir())

    def invoke(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-B", *args], cwd=self.repo, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(result.returncode == 0, ok, (args, result.stdout))
        return result.stdout

    def manage(self, action, *args, ok=True):
        return self.invoke("tools/manage_skill.py", action, *args, ok=ok)

    def publish(self, notes):
        (self.src / NOTES).write_bytes(notes)
        self.invoke("tools/package_release.py")

    def add_patch(self, find="old"):
        edits = [{"path": NOTES, "find": find, "replace": "new"}]
        self.patch.write_text(json.dumps({"edits": edits}), encoding="utf-8")

    def test_opt_in_corpus_is_local_and_survives_update(self):
        self.manage("preview", "--with-corpus", ok=False)
        catalog = self.repo / "sources.json"
        catalog.write_text(json.dumps(dict(schema=1, min_score=60, sources=[dict(
            id="one", host="github", repo="test/one", revision="a"*40, license="MIT",
            license_path="LICENSE", files=[dict(path="demo.c", tags="demo")])])), encoding="utf-8")
        with patch.object(corpus_index, "fetch_file", side_effect=[MIT, CODE]):
            corpus_index.sync(self.repo / ".corpus/index.sqlite3", catalog)
        self.manage("preview", "--with-corpus")
        self.assertFalse(self.target.exists())
        self.manage("apply", "--with-corpus")
        installed = snapshot(self.target)
        self.assertIn(str(self.repo / "tools/corpus.py").encode(), installed["SKILL.md"])
        self.assertEqual(set(installed), set(snapshot(self.src)))
        self.manage("apply")
        self.assertEqual(snapshot(self.target), installed)
        self.manage("apply", "--without-corpus")
        self.assertEqual(snapshot(self.target), snapshot(self.src))

    def test_preview_repeat_and_disable_patch(self):
        self.rules.write_bytes("只在接口声明处写参数说明。\n".encode())
        (self.rules.parent / "names.md").write_bytes(b"Use channel_id.\n")
        self.add_patch()
        self.manage("preview")
        self.assertFalse(self.target.exists())
        self.manage("apply")
        installed = snapshot(self.target)
        self.assertEqual(installed[NOTES], V1.replace(b"old", b"new"))
        self.assertIn(b"custom/rules.md", installed["SKILL.md"])
        self.assertEqual(snapshot(self.target / "custom"), snapshot(self.rules.parent))
        self.manage("status")
        self.manage("apply")
        self.assertEqual(snapshot(self.target), installed)
        self.patch.unlink()
        self.manage("apply")
        self.assertEqual((self.target / NOTES).read_bytes(), V1)

    def test_upgrade_preserves_edits_and_rollback_restores_exact_snapshot(self):
        self.rules.write_bytes(b"rules one\n")
        self.add_patch()
        self.manage("apply")
        local = self.target / NOTES
        local.write_bytes(local.read_bytes().replace(b"local default", b"local edit"))
        (self.target / "extra.md").write_bytes(b"private")
        previous = snapshot(self.target)
        self.rules.write_bytes(b"rules two\n")
        self.publish(V2)
        self.manage("preview")
        self.assertEqual(snapshot(self.target), previous)
        self.manage("apply")
        self.assertEqual(local.read_bytes(), V2.replace(b"old", b"new").replace(
            b"local default", b"local edit"))
        self.assertEqual((self.target / "extra.md").read_bytes(), b"private")
        self.assertEqual((self.target / "custom/rules.md").read_bytes(), b"rules two\n")
        self.manage("history")
        self.manage("rollback")
        self.assertEqual(snapshot(self.target), previous)
        self.assertEqual(self.rules.read_bytes(), b"rules two\n")
        self.assertTrue(self.patch.is_file())
        self.manage("apply")
        self.assertIn(b"upstream v2", local.read_bytes())
        self.assertIn(b"local edit", local.read_bytes())

    def test_conflicts_and_damaged_release_leave_live_files_intact(self):
        self.manage("apply")
        (self.target / NOTES).write_bytes(V1.replace(b"upstream v1", b"my change"))
        previous = snapshot(self.target)
        self.publish(V2)
        for action in ("preview", "apply"):
            self.assertIn("notes.md", self.manage(action, ok=False))
            self.assertEqual(snapshot(self.target), previous)
        self.publish(V1)
        self.add_patch(find="missing")
        self.manage("apply", ok=False)
        self.assertEqual(snapshot(self.target), previous)
        self.patch.unlink()
        manifest = json.loads((self.repo / "manifest.json").read_bytes())
        with (self.repo / manifest["archive"]).open("ab") as f:
            f.write(b"tampered")
        self.manage("apply", ok=False)
        self.assertEqual(snapshot(self.target), previous)

    def test_unmanaged_install_requires_known_base(self):
        old = self.repo.parent / "old"
        shutil.copytree(self.repo, old)
        shutil.copytree(self.src, self.target)
        local = self.target / NOTES
        local.write_bytes(V1.replace(b"local default", b"private"))
        self.publish(V2)
        self.manage("apply", ok=False)
        self.manage("apply", "--base", old)
        self.assertEqual(local.read_bytes(), V2.replace(b"local default", b"private"))

    def test_restore_missing_entry_and_reject_broken_snapshot(self):
        self.manage("apply")
        first = snapshot(self.target)
        self.publish(V2)
        self.manage("apply")
        (self.target / "SKILL.md").unlink()
        record = next((self.profile / "records/history").glob("*.json"))
        self.manage("rollback", "--to", record.stem)
        self.assertEqual(snapshot(self.target), first)
        key = json.loads(record.read_bytes())["installed"]
        (self.profile / "records/objects" / (key + ".zip")).write_bytes(b"damaged")
        self.manage("rollback", "--to", record.stem, ok=False)
        self.assertEqual(snapshot(self.target), first)

    def test_private_configuration_never_enters_release(self):
        self.env["CODEX_HOME"] = str(self.repo)
        before = snapshot(self.src)
        self.manage("init", ok=False)
        self.assertEqual(before, snapshot(self.src))
        (self.src / "custom").mkdir()
        (self.src / "custom/rules.md").write_bytes(b"private")
        self.invoke("tools/package_release.py", ok=False)

    def test_failed_state_write_restores_directory_and_history(self):
        self.manage("apply")
        before = snapshot(self.target)
        current = self.profile / "records/current.json"
        history = self.profile / "records/history"
        original = current.read_bytes()
        save = skill_storage.save_json

        def fail_current(path, value):
            if path == current:
                raise OSError("disk full")
            save(path, value)

        with patch.multiple(skill_storage, HOME=self.profile.parent, TARGET=self.target,
                            OBJECTS=self.profile / "records/objects", HISTORY=history,
                            CURRENT=current, save_json=fail_current):
            with self.assertRaisesRegex(OSError, "disk full"):
                skill_storage.switch(before, dict(before, extra=b"changed"),
                                     json.loads(original), {"release": "test"})
        self.assertEqual(before, snapshot(self.target))
        self.assertEqual(original, current.read_bytes())
        self.assertFalse(snapshot(history))


@unittest.skipUnless(os.name == "nt", "需要 Windows PowerShell")
class DistributionTest(unittest.TestCase):
    def test_windows_launchers_and_real_examples(self):
        repo = Path(__file__).resolve().parents[1]
        temp = tempfile.TemporaryDirectory(prefix="ef")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        home = root / "c"
        profile = home / SKILL
        target = home / "skills" / SKILL
        env = dict(os.environ, USERPROFILE=str(root), HOME=str(root), CODEX_HOME=str(home))

        def click(action):
            command = [os.environ["COMSPEC"], "/d", "/c", action + "-Embedded-Firmware.cmd", "--no-pause"]
            run = subprocess.run(command, cwd=repo, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=90)
            self.assertEqual(run.returncode, 0, run.stdout)

        click("Install")
        original = snapshot(target)
        self.assertEqual(original, snapshot(repo / SKILL))
        click("Update")
        for part in ["custom", "patches"]:
            shutil.copytree(repo / "examples" / part, profile / part, dirs_exist_ok=True)
        click("Update")
        updated = snapshot(target)
        self.assertIn(b"custom/rules.md", updated["SKILL.md"])
        self.assertIn("缓冲区什么时候可以复用", updated["references/readability.md"].decode())
        self.assertIn("收发器方向", updated["references/checks.md"].decode())
        click("Update")
        self.assertEqual(updated, snapshot(target))
        click("Rollback")
        self.assertEqual(original, snapshot(target))
        self.assertEqual(snapshot(profile / "patches"), snapshot(repo / "examples/patches"))


if __name__ == "__main__":
    unittest.main()
