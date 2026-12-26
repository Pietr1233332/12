import ast
import unittest
from pathlib import Path


class AgentFileWriteImportTests(unittest.TestCase):
    def test_agent_worker_imports_the_backup_writer_it_calls(self):
        source = Path("app/agent/agent_worker.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "app.core.file_changes":
                imported.update(alias.name for alias in node.names)
        self.assertIn("save_text_with_backup", imported)

    def test_project_reader_uses_shared_document_reader(self):
        source = Path("app/agent/agent_worker.py").read_text(encoding="utf-8")
        self.assertIn("read_project_file_content(path", source)
        # Writes still use the shared text-file classifier after the richer
        # project reader has selected a supported document format.
        self.assertIn("is_supported_text_file(target)", source)


if __name__ == "__main__":
    unittest.main()
