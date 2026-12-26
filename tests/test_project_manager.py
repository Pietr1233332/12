import tempfile
import unittest
from pathlib import Path

from app.core.project import ProjectManager


class ProjectManagerTests(unittest.TestCase):
    def test_creates_memory_and_indexes_only_project_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            (root / "main.py").write_text("print('ok')", encoding="utf-8")
            (root / ".venv").mkdir()
            (root / ".venv" / "ignored.py").write_text("ignore", encoding="utf-8")
            manager = ProjectManager()
            manager.open(root)
            self.assertTrue((root / ".agent" / "CURRENT_STATE.json").exists())
            self.assertIn("main.py", manager.list_files())
            self.assertFalse(any(".venv" in item for item in manager.list_files()))
            self.assertIn("PROJECT.md", manager.memory_context())

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            manager = ProjectManager()
            manager.create(Path(temp) / "project")
            with self.assertRaises(ValueError):
                manager.safe_path("../outside.txt")

    def test_manual_backup_is_inside_project_and_excludes_virtualenv_and_prior_backups(self):
        import zipfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            (root / "main.py").write_text("print('backup')", encoding="utf-8")
            (root / ".venv").mkdir()
            (root / ".venv" / "huge.py").write_text("do not back up", encoding="utf-8")
            manager = ProjectManager()
            manager.create(root)
            backup = manager.create_manual_backup()
            self.assertTrue(backup.exists())
            self.assertTrue(backup.is_relative_to(root))
            with zipfile.ZipFile(backup) as archive:
                names = archive.namelist()
            self.assertIn("main.py", names)
            self.assertFalse(any(name.startswith(".venv/") for name in names))
            self.assertFalse(any("backups/" in name for name in names))

    def test_reset_clears_agent_memory_and_chats_but_preserves_source_and_backup(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            (root / "main.py").write_text("print('keep me')", encoding="utf-8")
            manager = ProjectManager()
            manager.create(root)
            memory = root / ".agent"
            (memory / "PROJECT.md").write_text("old project context", encoding="utf-8")
            (memory / "conversations" / "current.json").write_text('{"messages":[{"role":"user","content":"old chat"}]}', encoding="utf-8")
            (memory / "conversations" / "helper.json").write_text('{"messages":[{"role":"user","content":"helper chat"}]}', encoding="utf-8")
            (memory / "tasks" / "old.md").write_text("old task", encoding="utf-8")

            backup = manager.reset_project(create_backup=True, delete_source_files=False)

            self.assertTrue(backup and backup.exists())
            self.assertTrue((root / "main.py").exists())
            self.assertIn("Opis projektu", (memory / "PROJECT.md").read_text(encoding="utf-8"))
            self.assertFalse((memory / "tasks" / "old.md").exists())
            self.assertFalse((memory / "conversations" / "current.json").exists())
            self.assertTrue((memory / "backups" / "manual").exists())

    def test_reset_can_remove_source_files_but_preserves_virtual_env_git_and_node_modules(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            (root / "main.py").write_text("print('remove me')", encoding="utf-8")
            (root / "pyproject.toml").write_text("[project]", encoding="utf-8")
            (root / ".venv").mkdir()
            (root / ".venv" / "python.exe").write_text("venv", encoding="utf-8")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "keep.txt").write_text("deps", encoding="utf-8")
            (root / ".git").mkdir()
            (root / ".git" / "HEAD").write_text("ref: refs/heads/main", encoding="utf-8")
            manager = ProjectManager()
            manager.create(root)

            manager.reset_project(create_backup=True, delete_source_files=True)

            self.assertFalse((root / "main.py").exists())
            self.assertFalse((root / "pyproject.toml").exists())
            self.assertTrue((root / ".venv" / "python.exe").exists())
            self.assertTrue((root / "node_modules" / "keep.txt").exists())
            self.assertTrue((root / ".git" / "HEAD").exists())
            self.assertTrue((root / ".agent" / "PROJECT.md").exists())


if __name__ == "__main__":
    unittest.main()


class TextDotfileTests(unittest.TestCase):
    def test_git_metadata_dotfiles_are_readable_text(self):
        from app.core.project import is_supported_text_file
        self.assertTrue(is_supported_text_file(".gitignore"))
        self.assertTrue(is_supported_text_file(".gitattributes"))
        self.assertTrue(is_supported_text_file(".editorconfig"))
        self.assertTrue(is_supported_text_file("Dockerfile"))
        self.assertFalse(is_supported_text_file("image.png"))
        self.assertFalse(is_supported_text_file("archive.zip"))


class ProjectTextFileClassifierTests(unittest.TestCase):
    def test_known_dotfiles_are_included_without_treating_every_dotfile_as_text(self):
        from app.core.project import is_supported_text_file
        self.assertTrue(is_supported_text_file(".gitignore"))
        self.assertTrue(is_supported_text_file(".gitattributes"))
        self.assertTrue(is_supported_text_file(".editorconfig"))
        self.assertFalse(is_supported_text_file(".env"))
        self.assertFalse(is_supported_text_file(".secret"))


class DotNetAndXmlProjectFileTests(unittest.TestCase):
    def test_xaml_and_dotnet_project_metadata_are_readable_text(self):
        from app.core.project import is_supported_text_file
        for filename in (
            "App.axaml", "MainWindow.xaml", "LocalApp.csproj", "Solution.sln",
            "Resources.resx", "Directory.Build.props", "Directory.Build.targets",
            "app.manifest", "Info.plist", "icon.svg", "build.gradle.kts", "monitor.spec",
        ):
            with self.subTest(filename=filename):
                self.assertTrue(is_supported_text_file(filename))
        for filename in ("photo.png", "bundle.zip", "program.exe", ".env"):
            with self.subTest(filename=filename):
                self.assertFalse(is_supported_text_file(filename))
