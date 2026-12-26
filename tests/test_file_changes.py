import tempfile
import unittest
from pathlib import Path

from app.core.project import ProjectManager
from app.core.file_changes import save_text_with_backup


class FileChangesTests(unittest.TestCase):
    def test_write_creates_new_file_without_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            project = ProjectManager()
            project.create(folder)
            backup = save_text_with_backup(project, "src/main.py", "print('hello')\n")
            self.assertEqual(backup, "")
            self.assertEqual((Path(folder) / "src/main.py").read_text(encoding="utf-8"), "print('hello')\n")

    def test_overwrite_keeps_previous_file_in_project_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            project = ProjectManager()
            project.create(folder)
            path = Path(folder) / "app.py"
            path.write_text("old", encoding="utf-8")
            backup = save_text_with_backup(project, "app.py", "new")
            self.assertTrue(backup.startswith(".agent/backups/"))
            self.assertEqual(path.read_text(encoding="utf-8"), "new")
            self.assertEqual((Path(folder) / backup).read_text(encoding="utf-8"), "old")

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as folder:
            project = ProjectManager()
            project.create(folder)
            with self.assertRaises((ValueError, RuntimeError)):
                save_text_with_backup(project, "../escape.txt", "bad")


if __name__ == "__main__":
    unittest.main()
