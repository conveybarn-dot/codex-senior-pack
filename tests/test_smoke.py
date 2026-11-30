#!/usr/bin/env python3
"""Codex 老手包冒烟测试（只用标准库 unittest）。

跑全部测试：
    python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL_PY = os.path.join(REPO, "install.py")
CHECK_DIFF_PY = os.path.join(REPO, "scripts", "check_diff.py")
SNAPSHOT_PY = os.path.join(REPO, "scripts", "snapshot.py")

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 没有 tomllib
    tomllib = None

OVERCOMMENTED_DIFF = """diff --git a/foo.py b/foo.py
--- a/foo.py
+++ b/foo.py
@@ -0,0 +1,7 @@
+# 注释一
+# 注释二
+# 注释三
+# 注释四
+def foo():
+    # 干活
+    return 1
"""

CLEAN_DIFF = """diff --git a/foo.py b/foo.py
--- a/foo.py
+++ b/foo.py
@@ -0,0 +1,8 @@
+def add(a, b):
+    # 负数场景由调用方保证，这里不处理
+    return a + b
+
+
+def sub(a, b):
+    return a - b
+
+
"""

SMALL_DIFF = """diff --git a/foo.py b/foo.py
--- a/foo.py
+++ b/foo.py
@@ -0,0 +1,5 @@
+def a():
+    return 1
+def b():
+    return 2
+def c():
+    return 3
"""


def run_python(script, args, input_text=None, cwd=None):
    return subprocess.run(
        [sys.executable, script, *args],
        input=input_text,
        capture_output=True,
        text=True,
        cwd=cwd,
    )


def git(*args, cwd):
    env = dict(os.environ)
    return subprocess.run(
        ["git", "-c", "user.email=test@example.com",
         "-c", "user.name=Test", *args],
        capture_output=True, text=True, cwd=cwd, env=env,
    )


class TemplateTests(unittest.TestCase):
    def test_agents_template_is_short(self):
        path = os.path.join(REPO, "templates", "AGENTS-senior.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        lines = text.splitlines()
        self.assertLess(len(lines), 150, f"模板 {len(lines)} 行，超过 150 行上限")
        self.assertLess(len(text.encode("utf-8")), 32768, "模板超过 Codex 默认 32 KiB 截断上限")

    def test_agents_template_has_key_rules(self):
        path = os.path.join(REPO, "templates", "AGENTS-senior.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for keyword in ("最小", "注释", "为什么", "删", "复用", "验证", "汇报", "不知道"):
            self.assertIn(keyword, text, f"模板里缺少关键词：{keyword}")

    def test_config_snippet_parses(self):
        path = os.path.join(REPO, "templates", "config-snippet.toml")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if tomllib is not None:
            data = tomllib.loads(text)
            self.assertEqual(data.get("model_verbosity"), "low")
            self.assertEqual(data.get("model_reasoning_summary"), "concise")
        else:
            self.assertIn('model_verbosity = "low"', text)
            self.assertIn('model_reasoning_summary = "concise"', text)

    def test_config_snippet_does_not_hardcode_model(self):
        path = os.path.join(REPO, "templates", "config-snippet.toml")
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        active_model = [l for l in lines if l.strip().startswith("model =")]
        self.assertEqual(active_model, [], "配置片段不应写死模型名（model 必须保持注释状态）")

    def test_hooks_json_valid(self):
        path = os.path.join(REPO, "hooks", "hooks.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        events = data["hooks"]
        self.assertIn("PreToolUse", events)
        self.assertIn("Stop", events)
        commands = [
            hook.get("command", "")
            for groups in events.values()
            for group in groups
            for hook in group.get("hooks", [])
        ]
        self.assertTrue(any("snapshot.py" in c for c in commands), "钩子应包含快照脚本")
        self.assertTrue(any("check_diff.py" in c for c in commands), "钩子应包含 diff 检查脚本")


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.target = os.path.join(self.tmp, "proj")
        self.codex_home = os.path.join(self.tmp, "codex-home")
        os.makedirs(self.target)
        os.makedirs(self.codex_home)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _install(self, *extra):
        return run_python(INSTALL_PY, [
            "--target", self.target, "--codex-home", self.codex_home, *extra,
        ])

    def test_dry_run_writes_nothing(self):
        result = self._install("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.target, "AGENTS.md")))
        self.assertFalse(os.path.exists(os.path.join(self.codex_home, "config.toml")))
        self.assertIn("试运行", result.stdout)

    def test_creates_agents_md(self):
        result = self._install()
        self.assertEqual(result.returncode, 0, result.stderr)
        path = os.path.join(self.target, "AGENTS.md")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as f:
            self.assertIn("老手工程师", f.read())

    def test_appends_to_existing_agents_md_and_is_idempotent(self):
        path = os.path.join(self.target, "AGENTS.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("# 我的项目规则\n\n- 跑测试用 npm test。\n")
        self.assertEqual(self._install().returncode, 0)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("npm test", text, "原内容必须保留")
        self.assertIn("codex-senior-pack:begin", text)
        self.assertEqual(self._install().returncode, 0)
        with open(path, encoding="utf-8") as f:
            text2 = f.read()
        self.assertEqual(text2.count("codex-senior-pack:begin"), 1, "重复安装不应追加两遍")

    def test_force_overwrites_agents_md(self):
        path = os.path.join(self.target, "AGENTS.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("# 我的项目规则\n")
        self.assertEqual(self._install("--force").returncode, 0)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("我的项目规则", text)
        self.assertIn("老手工程师", text)

    def test_config_backup_and_merge_keeps_conflicts(self):
        config = os.path.join(self.codex_home, "config.toml")
        with open(config, "w", encoding="utf-8") as f:
            f.write('model_verbosity = "high"\n')
        self.assertEqual(self._install().returncode, 0)
        backups = [n for n in os.listdir(self.codex_home) if n.startswith("config.toml.bak.")]
        self.assertEqual(len(backups), 1, "合并前必须备份原配置")
        with open(config, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('model_verbosity = "high"', text, "已有冲突值默认不应被覆盖")
        self.assertIn('model_reasoning_summary = "concise"', text, "缺失的键应该补上")

    def test_config_force_overwrites_conflict(self):
        config = os.path.join(self.codex_home, "config.toml")
        with open(config, "w", encoding="utf-8") as f:
            f.write('model_verbosity = "high"\n')
        self.assertEqual(self._install("--force").returncode, 0)
        with open(config, encoding="utf-8") as f:
            self.assertIn('model_verbosity = "low"', f.read())

    def test_git_hook_install(self):
        self.assertEqual(git("init", "-q", cwd=self.target).returncode, 0)
        self.assertEqual(self._install().returncode, 0)
        hook = os.path.join(self.target, ".git", "hooks", "pre-commit")
        self.assertTrue(os.path.exists(hook), "应装好 pre-commit 钩子")
        self.assertTrue(os.access(hook, os.X_OK), "pre-commit 钩子应有执行权限")
        self.assertTrue(os.path.exists(
            os.path.join(self.target, ".codex-senior", "scripts", "check_diff.py")))
        self.assertTrue(os.path.exists(
            os.path.join(self.target, ".codex", "hooks.json")))


class CheckDiffTests(unittest.TestCase):
    def test_overcommented_diff_fails(self):
        result = run_python(CHECK_DIFF_PY, [], input_text=OVERCOMMENTED_DIFF)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("注释占比", result.stdout)

    def test_clean_diff_passes(self):
        result = run_python(CHECK_DIFF_PY, [], input_text=CLEAN_DIFF)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("通过", result.stdout)

    def test_added_lines_budget(self):
        result = run_python(
            CHECK_DIFF_PY, ["--max-added-lines", "3"], input_text=SMALL_DIFF)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("新增行", result.stdout)

    def test_todo_is_warning_not_failure(self):
        diff = """diff --git a/foo.py b/foo.py
--- a/foo.py
+++ b/foo.py
@@ -0,0 +1,3 @@
+def foo():
+    # TODO: 以后再说
+    return 1
+"""
        result = run_python(CHECK_DIFF_PY, [], input_text=diff)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("TODO", result.stdout)

    def test_examples_student_fails_senior_passes(self):
        student = os.path.join(REPO, "examples", "student_style.py")
        senior = os.path.join(REPO, "examples", "senior_style.py")
        bad = run_python(CHECK_DIFF_PY, ["--files", student])
        good = run_python(CHECK_DIFF_PY, ["--files", senior])
        self.assertNotEqual(bad.returncode, 0, "学生写法应不通过\n" + bad.stdout)
        self.assertEqual(good.returncode, 0, "老手写法应通过\n" + good.stdout)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_copy_snapshot_create_list_restore(self):
        target = os.path.join(self.tmp, "proj")
        os.makedirs(target)
        data = os.path.join(target, "hello.txt")
        with open(data, "w", encoding="utf-8") as f:
            f.write("第一版")
        result = run_python(SNAPSHOT_PY, ["create", "--target", target])
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = run_python(SNAPSHOT_PY, ["list", "--target", target])
        self.assertIn("1 个快照", listed.stdout)
        snap_id = [l.split()[0] for l in listed.stdout.splitlines() if l.startswith("  ")][0]
        with open(data, "w", encoding="utf-8") as f:
            f.write("改坏了的第二版")
        restored = run_python(
            SNAPSHOT_PY, ["restore", snap_id, "--target", target, "--yes"])
        self.assertEqual(restored.returncode, 0, restored.stderr)
        with open(data, encoding="utf-8") as f:
            self.assertEqual(f.read(), "第一版")

    def test_two_snapshots_same_second_do_not_clobber(self):
        """回归测试：同一秒内连存两份快照，后一份不能覆盖前一份。"""
        target = os.path.join(self.tmp, "proj")
        os.makedirs(target)
        data = os.path.join(target, "hello.txt")
        with open(data, "w", encoding="utf-8") as f:
            f.write("第一版")
        self.assertEqual(
            run_python(SNAPSHOT_PY, ["create", "--target", target]).returncode, 0)
        with open(data, "w", encoding="utf-8") as f:
            f.write("第二版")
        self.assertEqual(
            run_python(SNAPSHOT_PY, ["create", "--target", target]).returncode, 0)
        listed = run_python(SNAPSHOT_PY, ["list", "--target", target])
        self.assertIn("2 个快照", listed.stdout)
        snap_ids = [l.split()[0] for l in listed.stdout.splitlines()
                    if l.startswith("  ")]
        restored = run_python(
            SNAPSHOT_PY, ["restore", snap_ids[0], "--target", target, "--yes"])
        self.assertEqual(restored.returncode, 0, restored.stderr)
        with open(data, encoding="utf-8") as f:
            self.assertEqual(f.read(), "第一版")

    def test_restore_requires_yes(self):
        target = os.path.join(self.tmp, "proj")
        os.makedirs(target)
        with open(os.path.join(target, "a.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        run_python(SNAPSHOT_PY, ["create", "--target", target])
        listed = run_python(SNAPSHOT_PY, ["list", "--target", target])
        snap_id = [l.split()[0] for l in listed.stdout.splitlines() if l.startswith("  ")][0]
        result = run_python(SNAPSHOT_PY, ["restore", snap_id, "--target", target])
        self.assertNotEqual(result.returncode, 0, "恢复必须加 --yes 才执行")

    @unittest.skipUnless(shutil.which("git"), "需要 git")
    def test_git_snapshot_create_and_restore(self):
        target = os.path.join(self.tmp, "repo")
        os.makedirs(target)
        self.assertEqual(git("init", "-q", cwd=target).returncode, 0)
        data = os.path.join(target, "app.py")
        with open(data, "w", encoding="utf-8") as f:
            f.write("print(1)\n")
        self.assertEqual(git("add", ".", cwd=target).returncode, 0)
        self.assertEqual(git("commit", "-qm", "init", cwd=target).returncode, 0)
        with open(data, "w", encoding="utf-8") as f:
            f.write("print(2)\n")
        result = run_python(SNAPSHOT_PY, ["create", "--target", target])
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = run_python(SNAPSHOT_PY, ["list", "--target", target])
        snap_id = [l.split()[0] for l in listed.stdout.splitlines() if l.startswith("  ")][0]
        with open(data, "w", encoding="utf-8") as f:
            f.write("print(999)\n")
        restored = run_python(
            SNAPSHOT_PY, ["restore", snap_id, "--target", target, "--yes"])
        self.assertEqual(restored.returncode, 0, restored.stderr)
        with open(data, encoding="utf-8") as f:
            self.assertEqual(f.read(), "print(2)\n")


class RepoTests(unittest.TestCase):
    def test_all_readme_files_exist(self):
        expected = [
            "README.md", "LICENSE", ".gitignore", "install.py",
            "templates/AGENTS-senior.md", "templates/config-snippet.toml",
            "scripts/check_diff.py", "scripts/snapshot.py",
            "hooks/hooks.json", "hooks/pre-commit",
            "tests/test_smoke.py",
            ".github/workflows/ci.yml",
            "examples/student_style.py", "examples/senior_style.py",
            "examples/README.md", "assets/banner.png",
        ]
        missing = [p for p in expected if not os.path.exists(os.path.join(REPO, p))]
        self.assertEqual(missing, [], f"README 里提到的文件缺失：{missing}")

    def test_readme_has_banner_line(self):
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("![Codex 老手包](assets/banner.png)", text)


if __name__ == "__main__":
    unittest.main()
